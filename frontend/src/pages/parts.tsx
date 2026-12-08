import { useState } from "react";
import { T } from "../i18n";

export function AppIcon({ src, name }: { src: string | null; name: string }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) {
    const letters = name.replace(/[^A-Za-z0-9]/g, "").slice(0, 2).toUpperCase() || "?";
    return (
      <span className="icon fallback" aria-hidden="true">
        {letters}
      </span>
    );
  }
  return <img className="icon" src={src} alt="" width={48} height={48} onError={() => setFailed(true)} />;
}

export function StatusLabel({ status }: { status: string }) {
  const labels: Record<string, [string, string]> = {
    running: [T("läuft", "running"), "ok"],
    starting: [T("startet", "starting"), "starting"],
    partial: [T("teilweise", "partial"), "warn"],
    restarting: [T("startet neu", "restarting"), "warn"],
    stopped: [T("gestoppt", "stopped"), "off"],
    unknown: [T("unbekannt", "unknown"), "off"],
    drive_missing: [T("Laufwerk fehlt", "drive missing"), "warn"],
  };
  const [text, cls] = labels[status] ?? labels.unknown;
  return <span className={`status ${cls}`}>● {text}</span>;
}
