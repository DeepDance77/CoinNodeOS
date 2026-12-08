import { useEffect, useState } from "react";
import { T } from "./i18n";

// Im Kiosk (Browser am Monitor des Geräts) gibt es keine Tabs und keinen Zurück-Knopf.
// Links, die sonst in einem neuen Tab aufgehen (Apps, Hilfe-Seiten), öffnen sich darum in einem
// Fenster über der Oberfläche, das man oben wieder schließen kann.

const params = new URLSearchParams(location.search);
export const isKiosk = params.has("kiosk") || /\bWPE\b/.test(navigator.userAgent);

export function KioskLinks() {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!isKiosk) return;
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.("a[target=_blank]") as HTMLAnchorElement | null;
      if (!a || !a.href) return;
      e.preventDefault();
      setUrl(a.href);
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  if (!url) return null;
  return (
    <div className="kiosk-frame" role="dialog" aria-modal="true">
      <div className="kiosk-bar">
        <button type="button" className="btn primary" onClick={() => setUrl(null)}>
          ← {T("Zurück zu CoinNodeOS", "Back to CoinNodeOS")}
        </button>
        <span className="muted mono">{url}</span>
      </div>
      <iframe src={url} title={url} />
      <p className="kiosk-hint muted">
        {T(
          "Bleibt die Seite leer, lässt sie sich am Gerät nicht anzeigen. Öffne sie dann am Handy oder PC.",
          "If the page stays empty, it cannot be shown on the device. Open it on your phone or PC instead.",
        )}
      </p>
    </div>
  );
}
