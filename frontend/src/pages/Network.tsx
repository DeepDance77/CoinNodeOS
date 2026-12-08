import { useEffect, useState } from "react";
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
              <button type="button" className="btn danger" disabled={busy} onClick={() => confirm(T("Von Tailscale abmelden? Der Fernzugriff ist dann weg.", "Log out of Tailscale? Remote access will be gone.")) && act("/api/tailscale/logout")}>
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
