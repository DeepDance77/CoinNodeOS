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

export function KioskLinks() {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!isKiosk) return;
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!a || !leavesUi(a)) return;
      e.preventDefault();
      e.stopPropagation();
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
      <iframe
        src={url}
        title={url}
        sandbox="allow-scripts allow-same-origin allow-forms allow-modals allow-downloads"
        referrerPolicy="no-referrer"
      />
      <p className="kiosk-hint muted">
        {T(
          "Bleibt die Seite leer, lässt sie sich am Gerät nicht anzeigen. Öffne sie dann am Handy oder PC.",
          "If the page stays empty, it cannot be shown on the device. Open it on your phone or PC instead.",
        )}
      </p>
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
