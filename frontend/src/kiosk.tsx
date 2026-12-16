import { useEffect, useState } from "react";
import { T } from "./i18n";
import { isKiosk, klog } from "./klog";

export { isKiosk };

// Im Kiosk (Browser am Monitor des Geräts) gibt es keine Tabs, keinen Zurück-Knopf und kein Fenster-Schließen.
// Darum öffnet sich hier alles, was die Oberfläche verlassen würde (Apps, Hilfe-Seiten, fremde Links), in einem
// Fenster über der Oberfläche. Oben links „Zurück“, oben rechts ✕: schließt nur dieses Fenster.
// Die App im Fenster darf die Oberfläche nicht ersetzen und keine weiteren Fenster öffnen (sandbox ohne
// allow-top-navigation und allow-popups). Falls doch einmal etwas entkommt, holt der Wächter im Gerät den
// Kiosk nach einer Minute zurück (siehe KioskHeartbeat).

function leavesUi(a: HTMLAnchorElement): boolean {
  if (!a.href || a.hasAttribute("download")) return false;
  if (a.target === "_blank") return true;
  try {
    return new URL(a.href, location.href).origin !== location.origin;
  } catch {
    return false;
  }
}

// Seiten aus dem Internet (GitHub, Wallets, …) verbieten meist das Einbetten. Im Fenster blieben sie leer oder,
// schlimmer, der Kiosk-Browser verließe die Oberfläche. Darum zeigt der Kiosk nur Seiten auf dem Gerät selbst
// (Apps auf anderen Ports) im Fenster; für alles andere steht dort die Adresse zum Öffnen am Handy oder PC.
function onDevice(u: string): boolean {
  try {
    const h = new URL(u, location.href).hostname;
    return h === location.hostname || h === "localhost" || h === "127.0.0.1" || /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(h) || h.endsWith(".local");
  } catch {
    return false;
  }
}

// Direkt öffnen, ohne Link: im Kiosk sind „Öffnen“-Knöpfe keine Links, damit der Browser die Seite nie selbst öffnen kann.
let openFn: ((u: string) => void) | null = null;
export function openInKiosk(u: string) {
  klog(`Fenster öffnet: ${u}`);
  if (openFn) openFn(u);
}

// Apps auf dem Gerät verbieten das Einbetten. Über die lokale Weiterleitung des Geräts (framer.py) geht es doch.
async function frameSrc(u: string): Promise<string> {
  try {
    const x = new URL(u, location.href);
    const local = ["127.0.0.1", "localhost", location.hostname].includes(x.hostname);
    if (!local || !x.port || x.port === location.port) return u;
    const r = await fetch("/api/kiosk/frame", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CNOS": "1" },
      body: JSON.stringify({ port: Number(x.port) }),
    });
    if (!r.ok) return u;
    const { port } = (await r.json()) as { port: number };
    return `http://127.0.0.1:${port}${x.pathname}${x.search}${x.hash}`;
  } catch {
    return u;
  }
}

export function KioskLinks() {
  const [url, setUrlRaw] = useState<string | null>(null);
  const [src, setSrc] = useState<string | null>(null);
  const setUrl = (u: string | null) => {
    setUrlRaw(u);
    setSrc(null);
    if (u && onDevice(u)) void frameSrc(u).then((s) => setSrc(s));
  };
  useEffect(() => {
    openFn = setUrl;
    return () => {
      openFn = null;
    };
  }, []);

  useEffect(() => {
    if (!isKiosk) return;
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!a || !leavesUi(a)) return;
      e.preventDefault();
      e.stopPropagation();
      klog(`Link abgefangen: ${a.href}`);
      setUrl(a.href);
    };
    document.addEventListener("click", onClick, true);
    // Auch window.open darf die Oberfläche nicht ersetzen
    const orig = window.open;
    window.open = ((u?: string | URL) => {
      if (u) setUrl(String(u));
      return null;
    }) as typeof window.open;
    return () => {
      document.removeEventListener("click", onClick, true);
      window.open = orig;
    };
  }, []);

  useEffect(() => {
    if (!url) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setUrl(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [url]);

  if (!url) return null;
  const close = () => setUrl(null);
  return (
    <div className="kiosk-frame" role="dialog" aria-modal="true" aria-label={url}>
      <div className="kiosk-bar">
        <button type="button" className="btn primary" onClick={close}>
          ← {T("Zurück zu CoinNodeOS", "Back to CoinNodeOS")}
        </button>
        <span className="muted mono">{url}</span>
        <button type="button" className="kiosk-x" onClick={close} aria-label={T("Fenster schließen", "Close window")} title={T("Fenster schließen", "Close window")}>
          ✕
        </button>
      </div>
      {onDevice(url) ? (
        <>
          {src && <iframe
            src={src}
            title={url}
            sandbox="allow-scripts allow-same-origin allow-forms allow-modals allow-downloads"
            referrerPolicy="no-referrer"
          />}
          <p className="kiosk-hint muted">
            {T(
              "Bleibt die Seite leer, lässt sie sich am Gerät nicht anzeigen. Öffne sie dann am Handy oder PC.",
              "If the page stays empty, it cannot be shown on the device. Open it on your phone or PC instead.",
            )}
          </p>
        </>
      ) : (
        <div className="kiosk-away">
          <p>{T("Diese Seite aus dem Internet lässt sich am Monitor des Geräts nicht anzeigen. Öffne sie am Handy oder PC:", "This internet page cannot be shown on the device's monitor. Open it on your phone or PC:")}</p>
          <p className="mono">{url}</p>
          <div>
            <button type="button" className="btn primary" onClick={close}>{T("Zurück zu CoinNodeOS", "Back to CoinNodeOS")}</button>
          </div>
        </div>
      )}
    </div>
  );
}

/** Meldet dem Gerät regelmäßig „Oberfläche ist da“. Fehlt das eine Minute lang, startet der Kiosk neu
 *  und zeigt wieder die Startseite (falls eine fremde Seite die Oberfläche doch einmal ersetzt hat). */
export function KioskHeartbeat() {
  useEffect(() => {
    if (!isKiosk) return;
    const beat = () =>
      fetch("/api/kiosk/alive", { method: "POST", headers: { "X-CNOS": "1" } }).catch(() => {});
    beat();
    const t = window.setInterval(beat, 15_000);
    klog("Oberfläche geladen");
    return () => window.clearInterval(t);
  }, []);
  return null;
}
