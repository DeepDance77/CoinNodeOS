import { useEffect } from "react";
import { createRoot } from "react-dom/client";
import { T } from "./i18n";

// Eigene Sicherheitsfrage statt window.confirm(). Der Kiosk-Browser am Monitor (WPE/cog) zeigt keine
// Browser-Dialoge an: confirm() liefert dort sofort „Nein“, und Knöpfe wie „Update installieren“ taten nichts.

type Opts = { ok?: string; danger?: boolean };

function Dialog({ text, opts, done }: { text: string; opts: Opts; done: (v: boolean) => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") done(false);
      if (e.key === "Enter") done(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [done]);
  return (
    <div className="modal-back ask-back" onClick={(e) => e.target === e.currentTarget && done(false)}>
      <div className="card modal stack-sm" role="alertdialog" aria-modal="true" aria-label={text}>
        <p style={{ whiteSpace: "pre-line", margin: 0 }}>{text}</p>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn" onClick={() => done(false)}>{T("Abbrechen", "Cancel")}</button>
          <button type="button" className={`btn ${opts.danger ? "danger" : "primary"}`} autoFocus onClick={() => done(true)}>
            {opts.ok || T("Ja, weiter", "Yes, continue")}
          </button>
        </div>
      </div>
    </div>
  );
}

/** Fragt nach und liefert true bei „Ja“. Ersetzt window.confirm(). */
export function ask(text: string, opts: Opts = {}): Promise<boolean> {
  return new Promise((resolve) => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    let closed = false;
    const done = (v: boolean) => {
      if (closed) return;
      closed = true;
      resolve(v);
      setTimeout(() => {
        root.unmount();
        host.remove();
      });
    };
    root.render(<Dialog text={text} opts={opts} done={done} />);
  });
}

/** Für Knöpfe: erst fragen, dann ausführen. */
export function askThen(text: string, fn: () => unknown, opts: Opts = {}) {
  void ask(text, opts).then((yes) => {
    if (yes) fn();
  });
}
