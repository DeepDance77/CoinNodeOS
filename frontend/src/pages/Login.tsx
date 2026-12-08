import { PasswordInput } from "./parts";
import { FormEvent, useState } from "react";
import { post } from "../api";
import { LangSwitch, T } from "../i18n";

export function Login({ setup, onDone }: { setup: boolean; onDone: () => void }) {
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    if (setup && pw !== pw2) {
      setErr(T("Die beiden Passwörter sind nicht gleich.", "The two passwords do not match."));
      return;
    }
    setBusy(true);
    try {
      await post(setup ? "/api/auth/setup" : "/api/auth/login", { password: pw });
      onDone();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <form className="login-card" onSubmit={submit}>
        <div className="login-lang">
          <LangSwitch />
        </div>
        <img src="/logo.svg" width={72} height={72} alt="" />
        <h1>
          CoinNode<span>OS</span>
        </h1>
        <p className="muted">
          {setup ? T("Willkommen. Lege zuerst ein Passwort für die Oberfläche fest.", "Welcome. First set a password for the interface.") : T("Bitte melde dich an.", "Please log in.")}
        </p>
        <label htmlFor="pw">{T("Passwort", "Password")}</label>
        <PasswordInput id="pw" autoComplete={setup ? "new-password" : "current-password"} value={pw} onChange={(e) => setPw(e.target.value)} autoFocus required minLength={setup ? 8 : 1} />
        {setup && (
          <>
            <label htmlFor="pw2">{T("Passwort wiederholen", "Repeat password")}</label>
            <PasswordInput id="pw2" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} required minLength={8} />
            <p className="hint">
              {T(
                "Mindestens 8 Zeichen. Wer dieses Passwort kennt, kann Apps installieren und das Gerät neu starten.",
                "At least 8 characters. Anyone who knows this password can install apps and restart the device.",
              )}
            </p>
          </>
        )}
        {err && <p className="error" role="alert">{err}</p>}
        <button className="btn primary" type="submit" disabled={busy}>
          {busy ? T("Einen Moment …", "One moment …") : setup ? T("Passwort festlegen", "Set password") : T("Anmelden", "Log in")}
        </button>
      </form>
    </div>
  );
}
