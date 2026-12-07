import { useState } from "react";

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

const LABELS: Record<string, [string, string]> = {
  running: ["läuft", "ok"],
  starting: ["startet", "starting"],
  partial: ["teilweise", "warn"],
  restarting: ["startet neu", "warn"],
  stopped: ["gestoppt", "off"],
  unknown: ["unbekannt", "off"],
  drive_missing: ["Laufwerk fehlt", "warn"],
};

export function StatusLabel({ status }: { status: string }) {
  const [text, cls] = LABELS[status] ?? LABELS.unknown;
  return <span className={`status ${cls}`}>● {text}</span>;
}
