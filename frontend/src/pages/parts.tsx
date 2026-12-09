import { InputHTMLAttributes, useState } from "react";
import type { Job } from "../api";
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

/** Passwortfeld mit Auge-Knopf zum Anzeigen und Verbergen. */
export function PasswordInput(props: Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  const [show, setShow] = useState(false);
  return (
    <span className="pw-field">
      <input {...props} type={show ? "text" : "password"} autoCapitalize="off" autoCorrect="off" spellCheck={false} />
      <button
        type="button"
        className="pw-eye"
        onClick={() => setShow(!show)}
        aria-pressed={show}
        aria-label={show ? T("Passwort verbergen", "Hide password") : T("Passwort anzeigen", "Show password")}
        title={show ? T("Passwort verbergen", "Hide password") : T("Passwort anzeigen", "Show password")}
      >
        {show ? (
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c5 0 9 4.5 10 7-.4 1-1.3 2.4-2.6 3.7M6.5 6.6C4.4 8 2.9 10 2 12c1 2.5 5 7 10 7 1.8 0 3.4-.6 4.8-1.4M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>
        ) : (
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="none" stroke="currentColor" strokeWidth="2" d="M2 12c1-2.5 5-7 10-7s9 4.5 10 7c-1 2.5-5 7-10 7S3 14.5 2 12z"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" strokeWidth="2"/></svg>
        )}
      </button>
    </span>
  );
}

/** Fortschritt eines Auftrags: Balken mit Prozent (wenn bekannt) und die letzten Meldungen. */
export function JobProgress({ job, lines = 4 }: { job: Job; lines?: number }) {
  const p = job.progress;
  return (
    <div className="job-progress">
      <div
        className={`bar${p == null ? " indeterminate" : ""}`}
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={p ?? undefined}
        aria-label={T("Fortschritt", "Progress")}
      >
        <span style={p == null ? undefined : { width: `${p}%` }} />
      </div>
      <span className="pct">{p == null ? T("läuft …", "running …") : `${p} %`}</span>
      {job.log.length > 0 && <pre className="log">{job.log.slice(-lines).join("\n")}</pre>}
    </div>
  );
}
