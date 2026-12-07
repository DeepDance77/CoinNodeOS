import { useCallback, useEffect, useState } from "react";
import { get, post } from "./api";
import { Login } from "./pages/Login";
import { Start } from "./pages/Start";
import { Store } from "./pages/Store";
import { Network } from "./pages/Network";
import { Settings } from "./pages/Settings";
import { Storage } from "./pages/Storage";
import { JobsProvider } from "./jobs";

const PAGES = [
  { id: "start", label: "Start" },
  { id: "store", label: "App Store" },
  { id: "speicher", label: "Speicher & Backup" },
  { id: "netzwerk", label: "Netzwerk" },
  { id: "einstellungen", label: "Einstellungen" },
] as const;
type PageId = (typeof PAGES)[number]["id"];

function currentPage(): PageId {
  const h = location.hash.replace(/^#\/?/, "");
  return (PAGES.find((p) => p.id === h)?.id ?? "start") as PageId;
}

type AuthState = { setup: boolean; logged_in: boolean; version: string };

export function App() {
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [page, setPage] = useState<PageId>(currentPage());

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

  if (!auth) return <div className="splash"><img src="/logo.svg" alt="" width={72} height={72} /></div>;
  if (!auth.logged_in) return <Login setup={!auth.setup} onDone={refresh} />;

  return (
    <JobsProvider>
      <header className="topbar">
        <div className="topbar-inner">
          <a className="wordmark" href="#/start" aria-label="CoinNodeOS Start">
            CoinNode<span>OS</span>
          </a>
          <nav aria-label="Hauptmenü" className="nav">
            {PAGES.map((p) => (
              <a key={p.id} href={`#/${p.id}`} aria-current={page === p.id ? "page" : undefined}>
                {p.label}
              </a>
            ))}
          </nav>
          <a className="brand" href="#/start" aria-label="DeepDance CoinNodeOS">
            <span className="brand-text">
              <b>DeepDance</b>
              <i>COINNODEOS</i>
            </span>
            <img src="/logo.svg" width={44} height={44} alt="" />
          </a>
        </div>
      </header>
      <main className="main">
        {page === "start" && <Start />}
        {page === "store" && <Store />}
        {page === "speicher" && <Storage />}
        {page === "netzwerk" && <Network />}
        {page === "einstellungen" && <Settings version={auth.version} onLogout={() => post("/api/auth/logout").finally(refresh)} />}
      </main>
      <footer className="footer">CoinNodeOS {auth.version} · Nur im Heimnetz oder über Tailscale benutzen, nie direkt ins Internet freigeben.</footer>
    </JobsProvider>
  );
}
