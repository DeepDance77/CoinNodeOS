import { useEffect, useState } from "react";
import { get, post, SystemInfo, Tailscale } from "../api";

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
          <h1>Netzwerk</h1>
          <p className="muted">Im Heimnetz erreichst du CoinNodeOS unter http://{sys?.hostname ?? "coinnodeos"}.local</p>
        </div>
      </section>

      <section className="card stack-sm">
        <h2>Heimnetz</h2>
        <dl className="facts">
          <dt>Name</dt>
          <dd>{sys?.hostname ?? "–"}</dd>
          <dt>IP-Adressen</dt>
          <dd>{sys?.network.ips.join(", ") || "–"}</dd>
        </dl>
      </section>

      <section className="card stack-sm">
        <div className="section-head">
          <h2>Tailscale</h2>
          {ts?.installed && <span className={`status ${connected ? "ok" : "off"}`}>● {connected ? "verbunden" : ts.state === "NeedsLogin" ? "nicht angemeldet" : (ts.state ?? "unbekannt")}</span>}
        </div>
        <p className="muted">Mit Tailscale erreichst du CoinNodeOS und deine Dashboards von unterwegs, ohne einen Port im Router zu öffnen.</p>
        {!ts && <p className="muted">Lädt …</p>}
        {ts && !ts.installed && <p className="error">Tailscale ist auf diesem Gerät nicht installiert.</p>}
        {ts?.installed && connected && (
          <dl className="facts">
            <dt>Name im Tailnet</dt>
            <dd>{ts.name || "–"}</dd>
            <dt>Tailscale-IP</dt>
            <dd>{ts.ips?.join(", ") || "–"}</dd>
            <dt>Tailnet</dt>
            <dd>{ts.tailnet || "–"}</dd>
            <dt>Andere Geräte</dt>
            <dd>{ts.peers ?? 0}</dd>
          </dl>
        )}
        {ts?.installed && !connected && ts.auth_url && (
          <div className="banner">
            Öffne diesen Link und melde dich bei Tailscale an. Danach verbindet sich CoinNodeOS von selbst.
            <div>
              <a className="btn primary" href={ts.auth_url} target="_blank" rel="noreferrer">
                Bei Tailscale anmelden
              </a>
            </div>
          </div>
        )}
        {ts?.installed && (
          <div className="row">
            {!connected && (
              <button type="button" className="btn primary" disabled={busy} onClick={() => act("/api/tailscale/login")}>
                {busy ? "Einen Moment …" : ts.auth_url ? "Neuen Link holen" : "Verbinden"}
              </button>
            )}
            {connected && (
              <button type="button" className="btn danger" disabled={busy} onClick={() => confirm("Von Tailscale abmelden? Der Fernzugriff ist dann weg.") && act("/api/tailscale/logout")}>
                Abmelden
              </button>
            )}
          </div>
        )}
        {err && <p className="error">{err}</p>}
      </section>
    </div>
  );
}
