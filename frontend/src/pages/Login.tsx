import { FormEvent, useState } from "react";
import { post } from "../api";

export function Login({ setup, onDone }: { setup: boolean; onDone: () => void }) {
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr(null);
    if (setup && pw !== pw2) {
      setErr("Die beiden Passwörter sind nicht gleich.");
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
        <img src="/logo.svg" width={72} height={72} alt="" />
        <h1>
          CoinNode<span>OS</span>
        </h1>
        <p className="muted">{setup ? "Willkommen. Lege zuerst ein Passwort für die Oberfläche fest." : "Bitte melde dich an."}</p>
        <label htmlFor="pw">Passwort</label>
        <input id="pw" type="password" autoComplete={setup ? "new-password" : "current-password"} value={pw} onChange={(e) => setPw(e.target.value)} autoFocus required minLength={setup ? 8 : 1} />
        {setup && (
          <>
            <label htmlFor="pw2">Passwort wiederholen</label>
            <input id="pw2" type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} required minLength={8} />
            <p className="hint">Mindestens 8 Zeichen. Wer dieses Passwort kennt, kann Apps installieren und den Pi neu starten.</p>
          </>
        )}
        {err && <p className="error" role="alert">{err}</p>}
        <button className="btn primary" type="submit" disabled={busy}>
          {busy ? "Einen Moment …" : setup ? "Passwort festlegen" : "Anmelden"}
        </button>
      </form>
    </div>
  );
}
