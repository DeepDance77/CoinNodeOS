import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { get, post, UpdateSummary } from "./api";
import { LangProvider, LangSwitch, T } from "./i18n";
import { JobsProvider } from "./jobs";
import { UpdateDone } from "./updateDone";
import { NewBlockBanner } from "./newBlock";
import { Fireworks } from "./fireworks";
import { KioskHeartbeat, KioskLinks } from "./kiosk";
import { Login } from "./pages/Login";
import { Network } from "./pages/Network";
import { Settings } from "./pages/Settings";
import { Start } from "./pages/Start";
import { Difficulty } from "./pages/Difficulty";
import { Wallet } from "./pages/Wallet";
import { Donate } from "./pages/Donate";
import { Storage } from "./pages/Storage";
import { Store } from "./pages/Store";
import { Updates } from "./pages/Updates";

const Console = lazy(() => import("./pages/Console"));

const PAGE_IDS = ["start", "difficulty", "wallet", "store", "speicher", "netzwerk", "updates", "einstellungen", "unterstuetzen"] as const;
type PageId = (typeof PAGE_IDS)[number] | "konsole";

function currentPage(): PageId {
  const h = location.hash.replace(/^#\/?/, "").split("/")[0];
  if (h === "konsole") return "konsole";
  return (PAGE_IDS as readonly string[]).includes(h) ? (h as PageId) : "start";
}

type AuthState = { setup: boolean; logged_in: boolean; version: string };

export function App() {
  return (
    <LangProvider>
      <Shell />
      <KioskLinks />
      <KioskHeartbeat />
    </LangProvider>
  );
}

function Shell() {
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [page, setPage] = useState<PageId>(currentPage());
  const [upd, setUpd] = useState<UpdateSummary | null>(null);

  const refresh = useCallback(() => {
    get<AuthState>("/api/auth/state").then(setAuth).catch(() => setAuth({ setup: true, logged_in: false, version: "" }));
  }, []);

  useEffect(() => {
    refresh();
    const onHash = () => setPage(currentPage());
    const onLogout = () => setAuth((a) => (a ? { ...a, logged_in: false } : a));
    window.addEventListener("hashchange", onHash);
    window.addEventListener("cnos-logout", onLogout);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("cnos-logout", onLogout);
    };
  }, [refresh]);

  const loadUpd = useCallback(() => get<UpdateSummary>("/api/updates").then(setUpd).catch(() => {}), []);
  useEffect(() => {
    if (!auth?.logged_in) return;
    loadUpd();
    const t = window.setInterval(loadUpd, 10 * 60 * 1000);
    return () => window.clearInterval(t);
  }, [auth?.logged_in, loadUpd]);

  if (!auth) return <div className="splash"><img src="/logo.svg" alt="" width={72} height={72} /></div>;
  if (!auth.logged_in) return <Login setup={!auth.setup} onDone={refresh} />;

  const labels: Record<(typeof PAGE_IDS)[number], string> = {
    start: T("Start", "Home"),
    difficulty: "Difficulty",
    wallet: "Wallet",
    unterstuetzen: T("Unterstützen", "Support"),
    store: "App Store",
    speicher: T("Speicher & Backup", "Storage & backup"),
    netzwerk: T("Netzwerk", "Network"),
    updates: "Updates",
    einstellungen: T("Einstellungen", "Settings"),
  };

  return (
    <JobsProvider>
      <header className="topbar">
        <div className="topbar-inner">
          <a className="wordmark" href="#/start" aria-label="CoinNodeOS">
            CoinNode<span>OS</span>
          </a>
          <nav aria-label={T("Hauptmenü", "Main menu")} className="nav">
            {PAGE_IDS.map((id) => (
              <a key={id} href={`#/${id}`} aria-current={page === id || (id === "einstellungen" && page === "konsole") ? "page" : undefined}>
                {labels[id]}
                {id === "updates" && upd && upd.count > 0 && <span className="badge">{upd.count}</span>}
              </a>
            ))}
          </nav>
          <div className="topbar-right">
            <LangSwitch />
            <a className="brand" href="#/start" aria-label="DeepDance CoinNodeOS">
              <span className="brand-text">
                <b>DeepDance</b>
                <i>COINNODEOS</i>
              </span>
              <img src="/logo.svg" width={44} height={44} alt="" />
            </a>
          </div>
        </div>
      </header>
      <main className="main">
        <NewBlockBanner />
        <Fireworks />
        {page !== "updates" && upd && <UpdateBanner upd={upd} />}
        {page === "start" && <Start />}
        {page === "difficulty" && <Difficulty />}
        {page === "wallet" && <Wallet />}
        {page === "unterstuetzen" && <Donate />}
        {page === "store" && <Store />}
        {page === "speicher" && <Storage />}
        {page === "netzwerk" && <Network />}
        {page === "updates" && <Updates onChange={loadUpd} />}
        {page === "konsole" && (
          <Suspense fallback={<p className="muted">…</p>}>
            <Console />
          </Suspense>
        )}
        {page === "einstellungen" && <Settings version={auth.version} onLogout={() => post("/api/auth/logout").finally(refresh)} />}
      </main>
      <footer className="footer">
        CoinNodeOS {auth.version} · {T("Nur im Heimnetz oder über Tailscale benutzen, nie direkt ins Internet freigeben.", "Use only in your home network or via Tailscale, never expose it to the internet.")}
      </footer>
      <UpdateDone />
    </JobsProvider>
  );
}

function UpdateBanner({ upd }: { upd: UpdateSummary }) {
  // „Später“ merkt sich, welche Updates weggeklickt wurden. Ein neues Update fragt wieder.
  const sig = `${upd.os.update_available ? upd.os.latest : ""}|${upd.apps.map((a) => `${a.id}@${a.available}`).join(",")}`;
  const [hidden, setHidden] = useState(() => {
    try {
      return localStorage.getItem("cnos-upd-later") === sig;
    } catch {
      return false;
    }
  });
  if (upd.count === 0 || hidden) return null;
  const parts: string[] = [];
  if (upd.os.update_available) parts.push(`CoinNodeOS ${upd.os.latest}`);
  if (upd.apps.length) parts.push(upd.apps.map((a) => `${a.name} ${a.available}`).join(", "));
  return (
    <div className="banner update-banner" role="status">
      <span>
        <b>{T("Updates verfügbar:", "Updates available:")}</b> {parts.join(" · ")}. {T("Jetzt installieren?", "Install now?")}
      </span>
      <div className="row">
        <a className="btn small primary" href="#/updates">
          {T("Ansehen und installieren", "Review and install")}
        </a>
        <button
          type="button"
          className="btn small"
          onClick={() => {
            try {
              localStorage.setItem("cnos-upd-later", sig);
            } catch {
              /* egal */
            }
            setHidden(true);
          }}
        >
          {T("Später", "Later")}
        </button>
      </div>
    </div>
  );
}
