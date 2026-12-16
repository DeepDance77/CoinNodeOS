import { askThen } from "../ask";
import { PasswordInput } from "./parts";
import { FormEvent, useEffect, useState } from "react";
import { del } from "../api";
import { get, post, SystemInfo, Tailscale } from "../api";
import { T } from "../i18n";

export function Network() {
  const [ts, setTs] = useState<Tailscale | null>(null);
  const [sys, setSys] = useState<SystemInfo | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = () => get<Tailscale>("/api/tailscale").then(setTs).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
    get<SystemInfo>("/api/system").then(setSys).catch(() => {});
    const t = window.setInterval(load, 5000);
    return () => window.clearInterval(t);
  }, []);

  async function act(path: string) {
    setBusy(true);
    setErr(null);
    try {
      setTs(await post<Tailscale>(path));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const connected = ts?.state === "Running";

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>{T("Netzwerk", "Network")}</h1>
          <p className="muted">{T("Im Heimnetz erreichst du CoinNodeOS unter", "In your home network CoinNodeOS is at")} http://{sys?.hostname ?? "coinnodeos"}.local</p>
        </div>
      </section>

      <section className="card stack-sm">
        <h2>{T("Heimnetz", "Home network")}</h2>
        <dl className="facts">
          <dt>{T("Name", "Name")}</dt>
          <dd>{sys?.hostname ?? "–"}</dd>
          <dt>{T("IP-Adressen", "IP addresses")}</dt>
          <dd>{sys?.network.ips.join(", ") || "–"}</dd>
        </dl>
      </section>

      <WifiSection />

      <section className="card stack-sm">
        <div className="section-head">
          <h2>Tailscale</h2>
          {ts?.installed && <span className={`status ${connected ? "ok" : "off"}`}>● {connected ? T("verbunden", "connected") : ts.state === "NeedsLogin" ? T("nicht angemeldet", "not logged in") : (ts.state ?? T("unbekannt", "unknown"))}</span>}
        </div>
        <p className="muted">{T("Mit Tailscale erreichst du CoinNodeOS und deine Dashboards von unterwegs, ohne einen Port im Router zu öffnen.", "With Tailscale you reach CoinNodeOS and your dashboards from anywhere without opening a port in your router.")}</p>
        {!ts && <p className="muted">{T("Lädt …", "Loading …")}</p>}
        {ts && !ts.installed && <p className="error">{T("Tailscale ist auf diesem Gerät nicht installiert.", "Tailscale is not installed on this device.")}</p>}
        {ts?.installed && connected && (
          <dl className="facts">
            <dt>{T("Name im Tailnet", "Name in tailnet")}</dt>
            <dd>{ts.name || "–"}</dd>
            <dt>Tailscale IP</dt>
            <dd>{ts.ips?.join(", ") || "–"}</dd>
            <dt>Tailnet</dt>
            <dd>{ts.tailnet || "–"}</dd>
            <dt>{T("Andere Geräte", "Other devices")}</dt>
            <dd>{ts.peers ?? 0}</dd>
          </dl>
        )}
        {ts?.installed && !connected && ts.auth_url && (
          <div className="banner">
            {T("Öffne diesen Link und melde dich bei Tailscale an. Danach verbindet sich CoinNodeOS von selbst.", "Open this link and log in to Tailscale. CoinNodeOS then connects by itself.")}
            <div>
              <a className="btn primary" href={ts.auth_url} target="_blank" rel="noreferrer">
                {T("Bei Tailscale anmelden", "Log in to Tailscale")}
              </a>
            </div>
          </div>
        )}
        {ts?.installed && (
          <div className="row">
            {!connected && (
              <button type="button" className="btn primary" disabled={busy} onClick={() => act("/api/tailscale/login")}>
                {busy ? T("Einen Moment …", "One moment …") : ts.auth_url ? T("Neuen Link holen", "Get a new link") : T("Verbinden", "Connect")}
              </button>
            )}
            {connected && (
              <button type="button" className="btn danger" disabled={busy} onClick={() => askThen(T("Von Tailscale abmelden? Der Fernzugriff ist dann weg.", "Log out of Tailscale? Remote access will be gone."), () => act("/api/tailscale/logout"))}>
                {T("Abmelden", "Log out")}
              </button>
            )}
          </div>
        )}
        {err && <p className="error">{err}</p>}
      </section>
    </div>
  );
}

type Net = { ssid: string; signal: number; secure: boolean; in_use: boolean };
type WifiState = {
  available: boolean;
  reason?: string;
  device?: string;
  enabled?: boolean;
  state?: string;
  connection?: string | null;
  country?: string | null;
  saved?: string[];
  networks: Net[];
  wired: { device: string; state: string }[];
};

const COUNTRIES = ["DE", "AT", "CH", "NL", "BE", "LU", "FR", "IT", "ES", "PL", "CZ", "DK", "SE", "NO", "FI", "GB", "IE", "US", "CA"];

function Bars({ s }: { s: number }) {
  const n = s >= 75 ? 4 : s >= 50 ? 3 : s >= 30 ? 2 : 1;
  return (
    <span className="signal" aria-label={`${s} %`}>
      {[1, 2, 3, 4].map((i) => (
        <i key={i} className={i <= n ? "on" : ""} style={{ height: `${i * 25}%` }} />
      ))}
    </span>
  );
}

function WifiSection() {
  const [st, setSt] = useState<WifiState | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const [pick, setPick] = useState<Net | null>(null);
  const [pw, setPw] = useState("");
  const [hiddenSsid, setHiddenSsid] = useState("");

  const load = (rescan = false) => get<WifiState>(`/api/wifi${rescan ? "?rescan=true" : ""}`).then(setSt).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
  }, []);

  const act = async (label: string, fn: () => Promise<WifiState>, okText?: string) => {
    setBusy(label);
    setErr(null);
    setOk(null);
    try {
      setSt(await fn());
      if (okText) setOk(okText);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  function connect(e: FormEvent, ssid: string, hidden = false) {
    e.preventDefault();
    act("connect", () => post<WifiState>("/api/wifi/connect", { ssid, password: pw || null, hidden }), T(`Mit „${ssid}“ verbunden.`, `Connected to "${ssid}".`)).then(() => {
      setPw("");
      setPick(null);
      setHiddenSsid("");
    });
  }

  return (
    <section className="card stack-sm">
      <div className="section-head">
        <h2>WLAN</h2>
        {st?.available && <span className={`status ${st.connection ? "ok" : "off"}`}>● {st.connection ? `${T("verbunden mit", "connected to")} ${st.connection}` : st.enabled ? T("nicht verbunden", "not connected") : T("aus", "off")}</span>}
      </div>
      {!st && <p className="muted">{T("Lädt …", "Loading …")}</p>}
      {st && !st.available && (
        <p className="muted">
          {st.reason === "no-device" ? T("Dieses Gerät hat kein WLAN. Ein USB-WLAN-Stick funktioniert, wenn Linux ihn kennt.", "This device has no Wi-Fi. A USB Wi-Fi stick works if Linux supports it.") : T("WLAN wird hier nicht unterstützt.", "Wi-Fi is not supported here.")}
        </p>
      )}
      {st?.available && (
        <>
          <p className="hint">
            {T("Für Nodes ist ein Netzwerkkabel stabiler und schneller. WLAN ist praktisch, wenn kein Kabel hinkommt.", "For nodes a network cable is more stable and faster. Wi-Fi is handy where no cable reaches.")}
            {st.wired.some((w) => w.state === "connected") ? ` ${T("Ein Kabel ist gerade verbunden.", "A cable is connected right now.")}` : ""}
          </p>
          <div className="row">
            <button type="button" className="btn" disabled={!!busy} onClick={() => act("toggle", () => post<WifiState>("/api/wifi/enabled", { on: !st.enabled }))}>
              {st.enabled ? T("WLAN ausschalten", "Turn Wi-Fi off") : T("WLAN einschalten", "Turn Wi-Fi on")}
            </button>
            {st.enabled && (
              <button type="button" className="btn" disabled={!!busy} onClick={() => act("scan", () => get<WifiState>("/api/wifi?rescan=true"))}>
                {busy === "scan" ? T("Sucht …", "Scanning …") : T("Netze suchen", "Scan networks")}
              </button>
            )}
            {st.connection && (
              <button type="button" className="btn" disabled={!!busy} onClick={() => act("disc", () => post<WifiState>("/api/wifi/disconnect"))}>
                {T("Trennen", "Disconnect")}
              </button>
            )}
            <label htmlFor="wifi-country" className="sr-only">{T("Land", "Country")}</label>
            <select id="wifi-country" value={st.country ?? ""} onChange={(e) => act("country", () => post<WifiState>("/api/wifi/country", { country: e.target.value }))}>
              <option value="">{T("Land wählen …", "Choose country …")}</option>
              {COUNTRIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          {!st.country && <p className="hint">{T("Wähle zuerst dein Land. Ohne Land bleibt das WLAN beim Raspberry Pi gesperrt.", "Choose your country first. Without it, Wi-Fi stays blocked on the Raspberry Pi.")}</p>}
          {st.enabled && (
            <ul className="list wifi-list">
              {st.networks.map((n) => (
                <li key={n.ssid}>
                  <span>
                    <Bars s={n.signal} />
                    <b>{n.ssid}</b> <span className="muted small">{n.secure ? T("geschützt", "secured") : T("offen", "open")}{n.in_use ? ` · ${T("verbunden", "connected")}` : ""}</span>
                  </span>
                  {!n.in_use && pick?.ssid !== n.ssid && (
                    <button type="button" className="btn small" disabled={!!busy} onClick={() => { setPick(n); setPw(""); }}>
                      {T("Verbinden", "Connect")}
                    </button>
                  )}
                  {pick?.ssid === n.ssid && (
                    <form className="row" style={{ width: "100%" }} onSubmit={(e) => connect(e, n.ssid)}>
                      {n.secure && (
                        <>
                          <label htmlFor="wifi-pw" className="sr-only">{T("WLAN-Passwort", "Wi-Fi password")}</label>
                          <PasswordInput id="wifi-pw" placeholder={T("WLAN-Passwort", "Wi-Fi password")} value={pw} onChange={(e) => setPw(e.target.value)} required minLength={8} autoFocus />
                        </>
                      )}
                      <button type="submit" className="btn primary" disabled={!!busy}>{busy === "connect" ? T("Verbindet …", "Connecting …") : T("Verbinden", "Connect")}</button>
                      <button type="button" className="btn" onClick={() => setPick(null)}>{T("Abbrechen", "Cancel")}</button>
                    </form>
                  )}
                </li>
              ))}
              {st.networks.length === 0 && <li className="muted">{T("Keine Netze gefunden. Tippe auf „Netze suchen“.", "No networks found. Tap \"Scan networks\".")}</li>}
            </ul>
          )}
          <details>
            <summary>{T("Verstecktes Netz und gespeicherte Netze", "Hidden network and saved networks")}</summary>
            <form className="row" onSubmit={(e) => connect(e, hiddenSsid, true)}>
              <label htmlFor="h-ssid" className="sr-only">{T("Netzwerkname", "Network name")}</label>
              <input id="h-ssid" placeholder={T("Netzwerkname (SSID)", "Network name (SSID)")} value={hiddenSsid} onChange={(e) => setHiddenSsid(e.target.value)} required />
              <label htmlFor="h-pw" className="sr-only">{T("WLAN-Passwort", "Wi-Fi password")}</label>
              <PasswordInput id="h-pw" placeholder={T("WLAN-Passwort", "Wi-Fi password")} value={pw} onChange={(e) => setPw(e.target.value)} />
              <button type="submit" className="btn" disabled={!!busy}>{T("Verbinden", "Connect")}</button>
            </form>
            <ul className="list">
              {st.saved?.map((name) => (
                <li key={name}>
                  <span>{name}</span>
                  <button type="button" className="btn small danger" onClick={() => askThen(T(`„${name}“ vergessen?`, `Forget "${name}"?`), () => act("forget", () => del<WifiState>(`/api/wifi/saved/${encodeURIComponent(name)}`)))}>
                    {T("Vergessen", "Forget")}
                  </button>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
      {ok && <p className="success">{ok}</p>}
      {err && <p className="error">{err}</p>}
    </section>
  );
}
