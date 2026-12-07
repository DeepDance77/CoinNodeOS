import { FormEvent, useState } from "react";
import { post } from "../api";

export function Settings({ version, onLogout }: { version: string; onLogout: () => void }) {
  const [old, setOld] = useState("");
  const [pw, setPw] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [power, setPower] = useState<string | null>(null);

  async function change(e: FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await post("/api/auth/password", { old, new: pw });
      setOld("");
      setPw("");
      setMsg({ ok: true, text: "Passwort geändert." });
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    }
  }

  async function doPower(action: "reboot" | "shutdown") {
    const text = action === "reboot" ? "Gerät jetzt neu starten? Alle Nodes stoppen kurz." : "Gerät jetzt ausschalten? Danach musst du den Strom kurz trennen, um es wieder einzuschalten.";
    if (!confirm(text)) return;
    await post(`/api/system/${action}`).catch(() => {});
    setPower(action === "reboot" ? "Startet neu. Lade die Seite in etwa 2 Minuten neu." : "Wird ausgeschaltet.");
  }

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>Einstellungen</h1>
          <p className="muted">CoinNodeOS {version}</p>
        </div>
        <button type="button" className="btn" onClick={onLogout}>
          Abmelden
        </button>
      </section>

      <section className="card stack-sm">
        <h2>Passwort ändern</h2>
        <form className="stack-sm narrow" onSubmit={change}>
          <label htmlFor="old">Bisheriges Passwort</label>
          <input id="old" type="password" autoComplete="current-password" value={old} onChange={(e) => setOld(e.target.value)} required />
          <label htmlFor="new">Neues Passwort</label>
          <input id="new" type="password" autoComplete="new-password" minLength={8} value={pw} onChange={(e) => setPw(e.target.value)} required />
          <button type="submit" className="btn primary">Ändern</button>
          {msg && <p className={msg.ok ? "success" : "error"}>{msg.text}</p>}
        </form>
      </section>

      <section className="card stack-sm">
        <h2>Gerät</h2>
        <div className="row">
          <button type="button" className="btn" onClick={() => doPower("reboot")}>Neu starten</button>
          <button type="button" className="btn danger" onClick={() => doPower("shutdown")}>Ausschalten</button>
        </div>
        {power && <p className="banner">{power}</p>}
      </section>
    </div>
  );
}
