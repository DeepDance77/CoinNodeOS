import { FormEvent, useEffect, useState } from "react";
import { del, get, post } from "../api";
import { LangSwitch, T } from "../i18n";

type SshState = { user: string; active: boolean; enabled: boolean; password_login: boolean; keys: { index: number; fingerprint: string; comment: string }[] };
type Msg = { ok: boolean; text: string } | null;

export function Settings({ version, onLogout }: { version: string; onLogout: () => void }) {
  const [old, setOld] = useState("");
  const [pw, setPw] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const [power, setPower] = useState<string | null>(null);

  async function change(e: FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await post("/api/auth/password", { old, new: pw });
      setOld("");
      setPw("");
      setMsg({ ok: true, text: T("Passwort geändert.", "Password changed.") });
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    }
  }

  async function doPower(action: "reboot" | "shutdown") {
    const text =
      action === "reboot"
        ? T("Gerät jetzt neu starten? Alle Nodes stoppen kurz.", "Restart the device now? All nodes stop briefly.")
        : T("Gerät jetzt ausschalten? Danach musst du den Strom kurz trennen, um es wieder einzuschalten.", "Shut the device down now? To turn it on again, briefly disconnect power.");
    if (!confirm(text)) return;
    await post(`/api/system/${action}`).catch(() => {});
    setPower(action === "reboot" ? T("Startet neu. Lade die Seite in etwa 2 Minuten neu.", "Restarting. Reload the page in about 2 minutes.") : T("Wird ausgeschaltet.", "Shutting down."));
  }

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>{T("Einstellungen", "Settings")}</h1>
          <p className="muted">CoinNodeOS {version}</p>
        </div>
        <button type="button" className="btn" onClick={onLogout}>
          {T("Abmelden", "Log out")}
        </button>
      </section>

      <section className="card stack-sm">
        <h2>{T("Sprache", "Language")}</h2>
        <div className="row">
          <LangSwitch />
          <span className="muted small">{T("Gilt für diesen Browser.", "Applies to this browser.")}</span>
        </div>
      </section>

      <section className="card stack-sm">
        <h2>{T("Passwort der Oberfläche", "Interface password")}</h2>
        <form className="stack-sm narrow" onSubmit={change}>
          <label htmlFor="old">{T("Bisheriges Passwort", "Current password")}</label>
          <input id="old" type="password" autoComplete="current-password" value={old} onChange={(e) => setOld(e.target.value)} required />
          <label htmlFor="new">{T("Neues Passwort", "New password")}</label>
          <input id="new" type="password" autoComplete="new-password" minLength={8} value={pw} onChange={(e) => setPw(e.target.value)} required />
          <button type="submit" className="btn primary">{T("Ändern", "Change")}</button>
          {msg && <p className={msg.ok ? "success" : "error"}>{msg.text}</p>}
        </form>
      </section>

      <SshSection />

      <section className="card stack-sm">
        <h2>{T("Gerät", "Device")}</h2>
        <div className="row">
          <button type="button" className="btn" onClick={() => doPower("reboot")}>{T("Neu starten", "Restart")}</button>
          <button type="button" className="btn danger" onClick={() => doPower("shutdown")}>{T("Ausschalten", "Shut down")}</button>
        </div>
        {power && <p className="banner">{power}</p>}
      </section>
    </div>
  );
}

function SshSection() {
  const [st, setSt] = useState<SshState | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const [key, setKey] = useState("");
  const [sshPw, setSshPw] = useState("");
  const [uiPw, setUiPw] = useState("");

  const load = () => get<SshState>("/api/ssh").then(setSt).catch((e) => setMsg({ ok: false, text: e.message }));
  useEffect(() => {
    load();
  }, []);

  const act = async (fn: () => Promise<unknown>, ok?: string) => {
    setMsg(null);
    try {
      const r = await fn();
      if (r && typeof r === "object" && "keys" in (r as object)) setSt(r as SshState);
      else load();
      if (ok) setMsg({ ok: true, text: ok });
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    }
  };

  return (
    <section className="card stack-sm" id="ssh">
      <div className="section-head">
        <h2>SSH</h2>
        {st && <span className={`status ${st.active ? "ok" : "off"}`}>● {st.active ? T("an", "on") : T("aus", "off")}</span>}
      </div>
      <p className="muted">
        {T("Zugang per Kommandozeile, Benutzer", "Command line access, user")} <code>{st?.user ?? "coinnode"}</code>. {T("Schalte SSH aus, wenn du es nicht brauchst.", "Turn SSH off if you do not need it.")}
      </p>
      {st && (
        <div className="row">
          <button type="button" className={`btn ${st.active ? "danger" : "primary"}`} onClick={() => act(() => post("/api/ssh/enabled", { on: !st.active }))}>
            {st.active ? T("SSH ausschalten", "Turn SSH off") : T("SSH einschalten", "Turn SSH on")}
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => act(() => post("/api/ssh/password-login", { on: !st.password_login }))}
            title={T("Ohne Passwort-Login geht SSH nur noch mit Schlüssel.", "Without password login SSH only works with a key.")}
          >
            {st.password_login ? T("Anmeldung per Passwort ausschalten", "Turn off password login") : T("Anmeldung per Passwort einschalten", "Turn on password login")}
          </button>
        </div>
      )}

      <h3>{T("SSH-Passwort ändern", "Change SSH password")}</h3>
      <form
        className="stack-sm narrow"
        onSubmit={(e) => {
          e.preventDefault();
          act(() => post("/api/ssh/password", { password: sshPw, ui_password: uiPw }), T("SSH-Passwort geändert.", "SSH password changed.")).then(() => {
            setSshPw("");
            setUiPw("");
          });
        }}
      >
        <label htmlFor="ssh-pw">{T("Neues SSH-Passwort", "New SSH password")}</label>
        <input id="ssh-pw" type="password" autoComplete="new-password" minLength={8} value={sshPw} onChange={(e) => setSshPw(e.target.value)} required />
        <label htmlFor="ui-pw">{T("Zur Bestätigung: Passwort der Oberfläche", "To confirm: interface password")}</label>
        <input id="ui-pw" type="password" autoComplete="current-password" value={uiPw} onChange={(e) => setUiPw(e.target.value)} required />
        <button type="submit" className="btn">{T("SSH-Passwort setzen", "Set SSH password")}</button>
      </form>

      <h3>{T("SSH-Schlüssel", "SSH keys")}</h3>
      <ul className="list">
        {st?.keys.map((k) => (
          <li key={k.index}>
            <span className="small mono">{k.fingerprint}</span>
            <button type="button" className="btn small danger" onClick={() => confirm(T("Schlüssel entfernen?", "Remove key?")) && act(() => del(`/api/ssh/keys/${k.index}`))}>
              {T("Entfernen", "Remove")}
            </button>
          </li>
        ))}
        {st && st.keys.length === 0 && <li className="muted">{T("Noch kein Schlüssel eingetragen.", "No key added yet.")}</li>}
      </ul>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          act(() => post("/api/ssh/keys", { key })).then(() => setKey(""));
        }}
      >
        <label htmlFor="ssh-key" className="sr-only">{T("Öffentlicher Schlüssel", "Public key")}</label>
        <input id="ssh-key" placeholder="ssh-ed25519 AAAA… name" value={key} onChange={(e) => setKey(e.target.value)} required />
        <button type="submit" className="btn">{T("Schlüssel hinzufügen", "Add key")}</button>
      </form>
      {msg && <p className={msg.ok ? "success" : "error"}>{msg.text}</p>}
    </section>
  );
}
