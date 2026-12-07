import { useEffect, useState } from "react";
import { fmtBytes, fmtUptime, get, InstalledApp, SystemInfo, Tailscale } from "../api";
import { useJobs } from "../jobs";
import { AppIcon, StatusLabel } from "./parts";

function usePoll<T>(path: string, ms: number, dep: unknown = 0): T | null {
  const [data, setData] = useState<T | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => get<T>(path).then((d) => alive && setData(d)).catch(() => {});
    load();
    const t = window.setInterval(load, ms);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, [path, ms, dep]);
  return data;
}

type Tile = { label: string; value: string; unit?: string; pct: number | null; color: string; hint: string; state?: string; warn?: boolean };

function tiles(s: SystemInfo): Tile[] {
  const memPct = s.memory.total ? (100 * s.memory.used) / s.memory.total : null;
  const data = s.disks[s.disks.length - 1];
  const temp = s.temperature_c;
  const th = s.throttled;
  const out: Tile[] = [
    { label: "CPU", value: s.cpu.total == null ? "–" : String(Math.round(s.cpu.total)), unit: "%", pct: s.cpu.total, color: "#60a5fa", hint: s.cpu.cores.length ? `Kerne: ${s.cpu.cores.map((c) => Math.round(c)).join(" · ")} %` : `${s.cpu.count} Kerne` },
    { label: "RAM", value: fmtBytes(s.memory.used).split(" ")[0], unit: `${fmtBytes(s.memory.used).split(" ")[1]} / ${fmtBytes(s.memory.total)}`, pct: memPct, color: "#a78bfa", hint: `${fmtBytes(s.memory.available)} frei`, warn: memPct != null && memPct > 90 },
    { label: "Temperatur", value: temp == null ? "–" : temp.toLocaleString("de-DE", { maximumFractionDigits: 0 }), unit: "°C", pct: temp, color: temp != null && temp >= 75 ? "#f87171" : "#fbbf24", hint: s.fan_percent == null ? "Lüfter: keine Angabe" : `Lüfter ${s.fan_percent} %`, warn: temp != null && temp >= 80 },
  ];
  if (data) out.push({ label: "Speicher", value: fmtBytes(data.used).split(" ")[0], unit: `${fmtBytes(data.used).split(" ")[1]} / ${fmtBytes(data.total)}`, pct: (100 * data.used) / data.total, color: "#34d399", hint: `${fmtBytes(data.free)} frei`, warn: data.free / data.total < 0.1 });
  out.push({ label: "Netzwerk", value: fmtBytes(s.network.rx_bps).split(" ")[0], unit: `${fmtBytes(s.network.rx_bps).split(" ")[1]}/s`, pct: null, color: "#22d3ee", hint: `↓ ${fmtBytes(s.network.rx_bps)}/s · ↑ ${fmtBytes(s.network.tx_bps)}/s` });
  if (th) {
    const problem = th.flags.length > 0;
    out.push({ label: "Strom", value: th.now ? "Achtung" : problem ? "Hinweis" : "ok", pct: null, color: th.now ? "#f87171" : problem ? "#fbbf24" : "#34d399", hint: problem ? th.flags.join(", ") : "Keine Unterspannung, keine Drosselung", warn: th.now });
  }
  return out;
}

export function Start() {
  const { tick, run, busy } = useJobs();
  const sys = usePoll<SystemInfo>("/api/system", 3000);
  const apps = usePoll<InstalledApp[]>("/api/apps", 8000, tick);
  const ts = usePoll<Tailscale>("/api/tailscale", 30000);
  const [open, setOpen] = useState<string | null>(null);

  const allOk = apps?.every((a) => a.status === "running") ?? true;
  const host = location.hostname;

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>{!apps ? "Einen Moment …" : allOk ? "Alles läuft." : "Nicht alles läuft."}</h1>
          <p className="muted">{sys ? `${sys.model} · ${fmtBytes(sys.memory.total)} RAM · CoinNodeOS ${sys.version} · seit ${fmtUptime(sys.uptime_s)} online` : " "}</p>
        </div>
        <div className="chips">
          {ts && ts.installed && (
            <a className={`chip ${ts.state === "Running" ? "ok" : ""}`} href="#/netzwerk">
              <span className="dot" />
              {ts.state === "Running" ? "Tailscale verbunden" : "Tailscale nicht verbunden"}
            </a>
          )}
          {sys?.network.ips[0] && <span className="chip">{sys.network.ips[0]}</span>}
        </div>
      </section>

      <section className="tiles" aria-label="Auslastung">
        {sys
          ? tiles(sys).map((t) => (
              <div key={t.label} className={`tile ${t.warn ? "warn" : ""}`}>
                <div className="tile-head">
                  <span>{t.label}</span>
                </div>
                <div className="tile-value">
                  {t.value}
                  {t.unit && <small>{t.unit}</small>}
                </div>
                <div className="bar">{t.pct != null && <div style={{ width: `${Math.min(100, Math.max(0, t.pct))}%`, background: t.color }} />}</div>
                <div className="tile-hint">{t.hint}</div>
              </div>
            ))
          : Array.from({ length: 6 }, (_, i) => <div key={i} className="tile skeleton" />)}
      </section>

      <section className="stack-sm">
        <div className="section-head">
          <h2>Meine Apps</h2>
          <a className="btn" href="#/store">+ App Store</a>
        </div>
        {apps && apps.length === 0 && (
          <div className="empty">
            <p>Noch keine App installiert.</p>
            <a className="btn primary" href="#/store">Zum App Store</a>
          </div>
        )}
        <div className="apps">
          {apps?.map((a) => {
            const job = busy(a.id);
            return (
              <div key={a.id} className="app">
                <div className="app-top">
                  <AppIcon src={a.has_icon ? `/api/icons/app/${a.id}` : null} name={a.name} />
                  <div className="app-name">
                    <b>{a.name}</b>
                    <span className="muted">{a.ports.length ? `Ports ${a.ports.join(", ")}` : `Version ${a.version}`}</span>
                  </div>
                </div>
                <div className="app-meta">
                  {job ? <span className="status starting">● {job.kind === "stop" ? "stoppt …" : "arbeitet …"}</span> : <StatusLabel status={a.status} />}
                  <span className="muted">{a.mem != null ? fmtBytes(a.mem) : ""}</span>
                </div>
                <div className="app-actions">
                  {a.port && a.status !== "stopped" && (
                    <a className="btn small primary" href={`${location.protocol}//${host}:${a.port}/`} target="_blank" rel="noreferrer">
                      Öffnen
                    </a>
                  )}
                  {a.status === "stopped" ? (
                    <button type="button" className="btn small" disabled={!!job} onClick={() => run(`/api/apps/${a.id}/start`)}>Starten</button>
                  ) : (
                    <button type="button" className="btn small" disabled={!!job} onClick={() => run(`/api/apps/${a.id}/stop`)}>Stoppen</button>
                  )}
                  <button type="button" className="btn small" onClick={() => setOpen(open === a.id ? null : a.id)} aria-expanded={open === a.id}>
                    Mehr
                  </button>
                </div>
                {open === a.id && <AppMore app={a} onClose={() => setOpen(null)} />}
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function AppMore({ app, onClose }: { app: InstalledApp; onClose: () => void }) {
  const { run, busy } = useJobs();
  const [logs, setLogs] = useState<string | null>(null);
  const job = busy(app.id);
  return (
    <div className="app-more">
      <div className="row">
        <button type="button" className="btn small" disabled={!!job} onClick={() => run(`/api/apps/${app.id}/restart`)}>Neu starten</button>
        <button type="button" className="btn small" onClick={() => get<{ logs: string }>(`/api/apps/${app.id}/logs?lines=200`).then((r) => setLogs(r.logs)).catch((e) => setLogs(String(e.message)))}>
          Protokoll
        </button>
        <button
          type="button"
          className="btn small danger"
          disabled={!!job}
          onClick={() => {
            if (!confirm(`${app.name} entfernen? Die Daten (z. B. die Blockchain) bleiben erhalten.`)) return;
            run(`/api/apps/${app.id}/uninstall`, { remove_data: false });
            onClose();
          }}
        >
          Entfernen
        </button>
      </div>
      {job && job.log.length > 0 && <pre className="log">{job.log.slice(-8).join("\n")}</pre>}
      {logs != null && <pre className="log tall">{logs || "Kein Protokoll."}</pre>}
    </div>
  );
}
