import { ask, askThen } from "../ask";
import { PasswordInput } from "./parts";
import { FormEvent, useEffect, useState } from "react";
import { del, get, post } from "../api";
import { fmtBytes } from "../api";
import { LangSwitch, T } from "../i18n";
import { HelpSection } from "./Help";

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
        ? T("Gerät jetzt neu starten? Die Apps werden sauber beendet und danach wieder gestartet.", "Restart the device now? The apps are shut down cleanly and started again afterwards.")
        : T("Gerät jetzt ausschalten? Danach musst du den Strom kurz trennen, um es wieder einzuschalten.", "Shut the device down now? To turn it on again, briefly disconnect power.");
    if (!(await ask(text, { danger: action === "shutdown" }))) return;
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
          <PasswordInput id="old" autoComplete="current-password" value={old} onChange={(e) => setOld(e.target.value)} required />
          <label htmlFor="new">{T("Neues Passwort", "New password")}</label>
          <PasswordInput id="new" autoComplete="new-password" minLength={8} value={pw} onChange={(e) => setPw(e.target.value)} required />
          <button type="submit" className="btn primary">{T("Ändern", "Change")}</button>
          {msg && <p className={msg.ok ? "success" : "error"}>{msg.text}</p>}
        </form>
      </section>

      <HelpSection />

      <SshSection />

      <KioskSection />

      <ConsoleSection />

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
        <PasswordInput id="ssh-pw" autoComplete="new-password" minLength={8} value={sshPw} onChange={(e) => setSshPw(e.target.value)} required />
        <label htmlFor="ui-pw">{T("Zur Bestätigung: Passwort der Oberfläche", "To confirm: interface password")}</label>
        <PasswordInput id="ui-pw" autoComplete="current-password" value={uiPw} onChange={(e) => setUiPw(e.target.value)} required />
        <button type="submit" className="btn">{T("SSH-Passwort setzen", "Set SSH password")}</button>
      </form>

      <h3>{T("SSH-Schlüssel", "SSH keys")}</h3>
      <ul className="list">
        {st?.keys.map((k) => (
          <li key={k.index}>
            <span className="small mono">{k.fingerprint}</span>
            <button type="button" className="btn small danger" onClick={() => askThen(T("Schlüssel entfernen?", "Remove key?"), () => act(() => del(`/api/ssh/keys/${k.index}`)))}>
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

type KioskState = { installed: boolean; enabled: boolean; active: boolean; monitors: string[]; memory: number | null };

function KioskSection() {
  const [st, setSt] = useState<KioskState | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => get<KioskState>("/api/kiosk").then(setSt).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
  }, []);
  const toggle = async () => {
    if (!st) return;
    setErr(null);
    try {
      setSt(await post<KioskState>("/api/kiosk/enabled", { on: !st.enabled }));
    } catch (e) {
      setErr((e as Error).message);
    }
  };
  return (
    <section className="card stack-sm">
      <div className="section-head">
        <h2>{T("Kiosk am Monitor", "Kiosk on a monitor")}</h2>
        {st && <span className={`status ${st.active ? "ok" : "off"}`}>● {st.active ? T("läuft", "running") : st.enabled ? T("an, wartet auf Monitor", "on, waiting for a monitor") : T("aus", "off")}</span>}
      </div>
      <p className="muted">
        {T(
          "Zeigt die Oberfläche direkt auf einem Monitor am Gerät, mit Tastatur und Maus. Der Zugang über den Browser bleibt. Braucht etwa 150 bis 250 MB RAM, solange ein Monitor angeschlossen ist.",
          "Shows the interface directly on a monitor connected to the device, with keyboard and mouse. Browser access stays. Needs about 150 to 250 MB RAM while a monitor is connected.",
        )}
      </p>
      {st && (
        <p className="small">
          {st.monitors.length ? `${T("Monitor erkannt", "Monitor detected")}: ${st.monitors.join(", ")}` : T("Kein Monitor erkannt.", "No monitor detected.")}
          {st.memory ? ` · ${T("RAM jetzt", "RAM now")}: ${fmtBytes(st.memory)}` : ""}
        </p>
      )}
      {st && (
        <div className="row">
          <button type="button" className={`btn ${st.enabled ? "" : "primary"}`} disabled={!st.installed} onClick={toggle}>
            {st.enabled ? T("Kiosk ausschalten", "Turn kiosk off") : T("Kiosk einschalten", "Turn kiosk on")}
          </button>
          {!st.installed && <span className="muted small">{T("In diesem Image nicht enthalten.", "Not included in this image.")}</span>}
        </div>
      )}
      {err && <p className="error">{err}</p>}
    </section>
  );
}

function ConsoleSection() {
  const [on, setOn] = useState<boolean | null>(null);
  const [pw, setPw] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    get<{ enabled: boolean }>("/api/console").then((r) => setOn(r.enabled)).catch(() => {});
  }, []);
  const set = async (value: boolean) => {
    setErr(null);
    try {
      const r = await post<{ enabled: boolean }>("/api/console/enabled", { on: value, password: pw });
      setOn(r.enabled);
      setPw("");
    } catch (e) {
      setErr((e as Error).message);
    }
  };
  return (
    <section className="card stack-sm" id="konsole">
      <div className="section-head">
        <h2>{T("Konsole", "Console")}</h2>
        {on != null && <span className={`status ${on ? "warn" : "off"}`}>● {on ? T("an", "on") : T("aus", "off")}</span>}
      </div>
      <p className="muted">
        {T(
          "Eine Kommandozeile als root im Browser. Damit lässt sich alles auf dem Gerät ändern. Schalte sie nur ein, wenn du sie brauchst. Vor jedem Öffnen fragt CoinNodeOS nach dem Passwort.",
          "A root command line in the browser. It can change everything on the device. Only turn it on when you need it. CoinNodeOS asks for the password before every session.",
        )}
      </p>
      {on === false && (
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            set(true);
          }}
        >
          <label htmlFor="con-on-pw" className="sr-only">{T("Passwort der Oberfläche", "Interface password")}</label>
          <PasswordInput id="con-on-pw" placeholder={T("Passwort der Oberfläche", "Interface password")} value={pw} onChange={(e) => setPw(e.target.value)} required />
          <button type="submit" className="btn">{T("Konsole einschalten", "Turn console on")}</button>
        </form>
      )}
      {on && (
        <div className="row">
          <a className="btn primary" href="#/konsole">{T("Konsole öffnen", "Open console")}</a>
          <button type="button" className="btn" onClick={() => set(false)}>{T("Konsole ausschalten", "Turn console off")}</button>
        </div>
      )}
      {err && <p className="error">{err}</p>}
    </section>
  );
}
