import { isKiosk, openInKiosk } from "../kiosk";
import { ask as askDialog } from "../ask";
import React, { useEffect, useState } from "react";
import { Fleet, FleetMiner, fmtAgo, fmtBytes, fmtDiff, fmtHash, fmtUptime, get, InstalledApp, SystemInfo, Tailscale } from "../api";
import { locale, T } from "../i18n";
import { useJobs } from "../jobs";
import { AppIcon, StatusLabel } from "./parts";

function usePoll<T>(path: string, ms: number, dep: unknown = 0): T | null {
  const [data, setData] = useState<T | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => {
      if (document.hidden) return; // im Hintergrund nicht fragen: spart Rechenzeit auf dem Gerät
      get<T>(path).then((d) => alive && setData(d)).catch(() => {});
    };
    load();
    const t = window.setInterval(load, ms);
    document.addEventListener("visibilitychange", load);
    return () => {
      alive = false;
      window.clearInterval(t);
      document.removeEventListener("visibilitychange", load);
    };
  }, [path, ms, dep]);
  return data;
}

type Tile = { label: string; value: string; unit?: string; pct: number | null; color: string; hint: string; warn?: boolean; toggle?: boolean };

// CPU-Kachel: Antippen wechselt zwischen Auslastung (%) und Stromverbrauch (W). Die Wahl bleibt im Browser gespeichert.
const CPU_MODE_KEY = "cnos-cpu-mode";
function cpuMode(): "pct" | "watt" {
  try {
    return localStorage.getItem(CPU_MODE_KEY) === "watt" ? "watt" : "pct";
  } catch {
    return "pct";
  }
}
const w1 = (v: number) => v.toLocaleString(locale(), { maximumFractionDigits: 1 });

function cpuTile(s: SystemInfo, mode: "pct" | "watt"): Tile {
  const hasPower = s.cpu.power_w != null;
  if (mode === "watt" && hasPower) {
    const cw = s.cpu.cores_w ?? [];
    const board = s.cpu.board_w != null ? ` · ${T("Board gesamt", "Board total")} ${w1(s.cpu.board_w)} W` : "";
    return {
      label: T("CPU · Strom", "CPU · Power"), value: w1(s.cpu.power_w!), unit: "W", pct: s.cpu.total, color: "#f59e0b", toggle: true,
      hint: (cw.length ? `${T("Kerne (geschätzt)", "Cores (estimated)")}: ${cw.map(w1).join(" · ")} W` : "") + board + ` · ${T("tippen für %", "tap for %")}`,
    };
  }
  return {
    label: "CPU", value: s.cpu.total == null ? "–" : String(Math.round(s.cpu.total)), unit: "%", pct: s.cpu.total, color: "#60a5fa", toggle: hasPower,
    hint: (s.cpu.cores.length ? `${T("Kerne", "Cores")}: ${s.cpu.cores.map((c) => Math.round(c)).join(" · ")} %` : `${s.cpu.count} ${T("Kerne", "cores")}`) + (hasPower ? ` · ${T("tippen für Watt", "tap for watts")}` : ""),
  };
}

function tiles(s: SystemInfo, mode: "pct" | "watt" = "pct"): Tile[] {
  const memPct = s.memory.total ? (100 * s.memory.used) / s.memory.total : null;
  const data = s.disks[s.disks.length - 1];
  const temp = s.temperature_c;
  const th = s.throttled;
  const [mv, mu] = fmtBytes(s.memory.used).split(" ");
  const out: Tile[] = [
    cpuTile(s, mode),
    { label: "RAM", value: mv, unit: `${mu} / ${fmtBytes(s.memory.total)}`, pct: memPct, color: "#a78bfa", hint: `${fmtBytes(s.memory.available)} ${T("frei", "free")}`, warn: memPct != null && memPct > 90 },
    { label: T("Temperatur", "Temperature"), value: temp == null ? "–" : temp.toLocaleString(locale(), { maximumFractionDigits: 0 }), unit: "°C", pct: temp, color: temp != null && temp >= 75 ? "#f87171" : "#fbbf24", hint: s.fan_percent == null ? T("Lüfter: keine Angabe", "Fan: not reported") : `${T("Lüfter", "Fan")} ${s.fan_percent} %`, warn: temp != null && temp >= 80 },
  ];
  if (data) {
    const [dv, du] = fmtBytes(data.used).split(" ");
    out.push({ label: T("Speicher", "Storage"), value: dv, unit: `${du} / ${fmtBytes(data.total)}`, pct: (100 * data.used) / data.total, color: "#34d399", hint: `${fmtBytes(data.free)} ${T("frei", "free")}`, warn: data.free / data.total < 0.1 });
  }
  const [nv, nu] = fmtBytes(s.network.rx_bps).split(" ");
  out.push({ label: T("Netzwerk", "Network"), value: nv, unit: `${nu}/s`, pct: null, color: "#22d3ee", hint: `↓ ${fmtBytes(s.network.rx_bps)}/s · ↑ ${fmtBytes(s.network.tx_bps)}/s` });
  if (th) {
    const problem = th.flags.length > 0;
    out.push({ label: T("Strom", "Power"), value: th.now ? T("Achtung", "Warning") : problem ? T("Hinweis", "Note") : "ok", pct: null, color: "#34d399", hint: problem ? th.flags.join(", ") : T("Keine Unterspannung, keine Drosselung", "No undervoltage, no throttling"), warn: th.now });
  }
  return out;
}

export function Start() {
  const { tick, run, busy } = useJobs();
  const fleet = usePoll<Fleet>("/api/fleet", 15000);
  const sys = usePoll<SystemInfo>("/api/system", 5000);
  const apps = usePoll<InstalledApp[]>("/api/apps", 15000, tick);
  const ts = usePoll<Tailscale>("/api/tailscale", 60000);
  const [open, setOpen] = useState<string | null>(null);
  const [mode, setMode] = useState<"pct" | "watt">(cpuMode);
  const switchMode = () => {
    const next = mode === "pct" ? "watt" : "pct";
    setMode(next);
    try {
      localStorage.setItem(CPU_MODE_KEY, next);
    } catch {
      /* egal */
    }
  };

  // Überschrift: Gestoppte Apps sind kein Fehler. „Braucht Aufmerksamkeit“ nur bei echten Problemen.
  const PROBLEM = ["partial", "restarting", "drive_missing", "unknown"];
  const running = apps?.filter((a) => a.status === "running").length ?? 0;
  const starting = apps?.filter((a) => a.status === "starting").length ?? 0;
  const paused = apps?.filter((a) => a.status === "stopped").length ?? 0;
  const problems = apps?.filter((a) => PROBLEM.includes(a.status)) ?? [];
  const PROBLEM_TEXT: Record<string, [string, string]> = {
    partial: ["läuft nur teilweise", "only partly running"],
    restarting: ["startet ständig neu", "keeps restarting"],
    drive_missing: ["Laufwerk fehlt", "drive missing"],
    unknown: ["Zustand unbekannt", "state unknown"],
  };
  const headline = !apps
    ? T("Einen Moment …", "One moment …")
    : problems.length === 1
      ? T("1 App braucht Aufmerksamkeit.", "1 app needs attention.")
      : problems.length > 1
        ? T(`${problems.length} Apps brauchen Aufmerksamkeit.`, `${problems.length} apps need attention.`)
        : apps.length === 0
          ? T("Bereit für deine erste App.", "Ready for your first app.")
          : starting > 0
            ? T("Apps starten …", "Apps are starting …")
            : running === apps.length
              ? T("Alles läuft.", "Everything is running.")
              : T("Alles in Ordnung.", "All good.");
  // Gestoppte Apps erscheinen nur im App Store unter „Pausierte Apps“, außer gerade läuft ein Auftrag für sie.
  const shown = (apps ?? []).filter((a) => a.status !== "stopped" || busy(a.id));
  const subline = !apps || apps.length === 0
    ? ""
    : problems.length > 0
      ? problems.map((a) => `${a.name}: ${T(...(PROBLEM_TEXT[a.status] ?? ["Problem", "problem"]))}`).join(" · ")
      : paused > 0
        ? T(`${running} von ${apps.length} Apps laufen · ${paused} pausiert (im App Store)`, `${running} of ${apps.length} apps running · ${paused} paused (in the App Store)`)
        : "";
  const host = location.hostname;

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>{headline}</h1>
          {subline && <p className={problems.length ? "warn-line" : "muted"}>{subline}</p>}
          <p className="muted">{sys ? `${sys.model} · ${fmtBytes(sys.memory.total)} RAM · CoinNodeOS ${sys.version} · ${T("seit", "up")} ${fmtUptime(sys.uptime_s)}` : " "}</p>
        </div>
        <div className="chips">
          {ts && ts.installed && (
            <a className={`chip ${ts.state === "Running" ? "ok" : ""}`} href="#/netzwerk">
              <span className="dot" />
              {ts.state === "Running" ? T("Tailscale verbunden", "Tailscale connected") : T("Tailscale nicht verbunden", "Tailscale not connected")}
            </a>
          )}
          {sys?.network.ips[0] && <span className="chip">{sys.network.ips[0]}</span>}
        </div>
      </section>

      <FleetCard fleet={fleet} />
      {fleet && fleet.miners.length > 0 && <MinerList miners={fleet.miners} />}

      <section className="tiles" aria-label={T("Auslastung", "Load")}>
        {sys ? tiles(sys, mode).map((t) => (
          <div
            key={t.label}
            className={`tile ${t.warn ? "warn" : ""} ${t.toggle ? "tile-toggle" : ""}`}
            {...(t.toggle ? {
              role: "button", tabIndex: 0,
              title: T("Zwischen Prozent und Watt wechseln", "Switch between percent and watts"),
              onClick: switchMode,
              onKeyDown: (e: React.KeyboardEvent) => (e.key === "Enter" || e.key === " ") && switchMode(),
            } : {})}
          >
            <div className="tile-head"><span>{t.label}</span></div>
            <div className="tile-value">{t.value}{t.unit && <small>{t.unit}</small>}</div>
            <div className="bar">{t.pct != null && <div style={{ width: `${Math.min(100, Math.max(0, t.pct))}%`, background: t.color }} />}</div>
            <div className="tile-hint">{t.hint}</div>
          </div>
        )) : Array.from({ length: 6 }, (_, i) => <div key={i} className="tile skeleton" />)}
      </section>

      <section className="stack-sm">
        <div className="section-head">
          <h2>{T("Meine Apps", "My apps")}</h2>
          <a className="btn" href="#/store">+ App Store</a>
        </div>
        {apps && apps.length === 0 && (
          <div className="empty">
            <p>{T("Noch keine App installiert.", "No app installed yet.")}</p>
            <a className="btn primary" href="#/store">{T("Zum App Store", "Go to the App Store")}</a>
          </div>
        )}
        {apps && apps.length > 0 && shown.length === 0 && (
          <div className="empty">
            <p>{T("Alle Apps sind pausiert. Starten kannst du sie im App Store unter „Pausierte Apps“.", "All apps are paused. You can start them in the App Store under \"Paused apps\".")}</p>
            <a className="btn primary" href="#/store">{T("Zum App Store", "Go to the App Store")}</a>
          </div>
        )}
        <div className="apps">
          {shown.map((a) => {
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
                  {job ? <span className="status starting">● {T("arbeitet …", "working …")}</span> : <StatusLabel status={a.status} />}
                  <span className="muted">{a.mem != null ? fmtBytes(a.mem) : ""}</span>
                </div>
                <div className="app-actions">
                  {a.port && a.status !== "stopped" && (
                    isKiosk ? (
                      <button type="button" className="btn small primary" onClick={() => openInKiosk(`${location.protocol}//${host}:${a.port}/`)}>{T("Öffnen", "Open")}</button>
                    ) : (
                      <a className="btn small primary" href={`${location.protocol}//${host}:${a.port}/`} target="_blank" rel="noreferrer">{T("Öffnen", "Open")}</a>
                    )
                  )}
                  {a.status === "stopped" ? (
                    <button type="button" className="btn small" disabled={!!job} onClick={() => run(`/api/apps/${a.id}/start`)}>{T("Starten", "Start")}</button>
                  ) : (
                    <button type="button" className="btn small" disabled={!!job} onClick={() => run(`/api/apps/${a.id}/stop`)}>{T("Stoppen", "Stop")}</button>
                  )}
                  <button type="button" className="btn small" onClick={() => setOpen(open === a.id ? null : a.id)} aria-expanded={open === a.id}>{T("Mehr", "More")}</button>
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

function FleetCard({ fleet }: { fleet: Fleet | null }) {
  const pools = fleet?.pools ?? [];
  const max = Math.max(1, ...pools.map((p) => p.hashrate ?? 0));
  const rate = fleet?.hashrate ?? fleet?.hashrate_devices ?? null;
  return (
    <section className="fleet" aria-label={T("Flotten-Hashrate", "Fleet hashrate")}>
      <div className="fleet-head">
        <span className="eyebrow">{T("Flotten-Hashrate", "Fleet hashrate")}</span>
        <span className="muted small">{fleet ? `${T("Aktualisiert", "Updated")} ${new Date(fleet.updated * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" })}` : ""}</span>
      </div>
      <div className="fleet-main">
        <div className="fleet-rate">{fleet ? fmtHash(rate ?? 0) : "…"}</div>
        <div className="fleet-facts">
          <span><b>{fleet?.workers_online ?? 0}</b> {T("Miner online", "miners online")}</span>
          {fleet?.power ? <span><b>{fleet.power.toLocaleString(locale(), { maximumFractionDigits: 0 })} W</b></span> : null}
        </div>
      </div>
      {fleet && fleet.hashrate != null && fleet.hashrate_devices != null && (
        <p className="muted small">{T("Laut Pools (aus den Shares geschätzt)", "According to the pools (estimated from shares)")} · {T("laut Minern", "reported by miners")}: {fmtHash(fleet.hashrate_devices)}</p>
      )}
      <div className="pool-bars">
        {pools.map((p) => (
          <div key={p.app} className="pool-bar">
            <span className="pool-name">{p.name}</span>
            <div className="bar"><div style={{ width: `${p.reachable && p.hashrate ? (100 * p.hashrate) / max : 0}%`, background: "linear-gradient(90deg,#67e8f9,#a78bfa)" }} /></div>
            <span className={p.reachable ? "" : "status warn"}>{p.reachable ? `${fmtHash(p.hashrate)} · ${p.online}` : T("offline", "offline")}</span>
          </div>
        ))}
        {fleet && pools.length === 0 && <p className="muted">{T("Noch kein Pool installiert, der Miner meldet.", "No installed pool reports miners yet.")}</p>}
      </div>
    </section>
  );
}

function MinerList({ miners }: { miners: FleetMiner[] }) {
  return (
    <section className="stack-sm">
      <h2>{T("Miner", "Miners")}</h2>
      <div className="miners">
        {miners.map((m) => {
          const d = m.device;
          const rate = d?.hashrate ?? m.hashrate;
          const eff = d?.power && rate ? d.power / (rate / 1e12) : null;
          return (
            <div key={`${m.app}/${m.worker}`} className={`miner ${m.online ? "" : "off"}`}>
              <div className="miner-head">
                <div className="app-name">
                  <b>{d?.hostname || m.worker}</b>
                  <span className="muted small">{[d?.model, d?.asic].filter(Boolean).join(" · ") || m.user_agent || m.worker} · {m.app_name}</span>
                </div>
                <span className={`status ${m.online ? (m.status === "silent" ? "warn" : "ok") : "off"}`}>● {m.online ? (m.status === "silent" ? T("still", "silent") : "online") : "offline"}</span>
              </div>
              <div className="miner-rate">{fmtHash(rate)}</div>
              <dl className="miner-facts">
                {d?.temp != null && (<><dt>{T("Temperatur", "Temperature")}</dt><dd className={d.temp >= 70 ? "hot" : ""}>{d.temp.toLocaleString(locale(), { maximumFractionDigits: 1 })} °C{d.vr_temp ? ` · VR ${Math.round(d.vr_temp)} °C` : ""}</dd></>)}
                {d?.power != null && (<><dt>{T("Leistung", "Power")}</dt><dd>{d.power.toLocaleString(locale(), { maximumFractionDigits: 1 })} W{eff ? ` · ${eff.toLocaleString(locale(), { maximumFractionDigits: 1 })} J/TH` : ""}</dd></>)}
                {d?.fan_percent != null && (<><dt>{T("Lüfter", "Fan")}</dt><dd>{Math.round(d.fan_percent)} %{d.fan_rpm ? ` · ${Math.round(d.fan_rpm)} rpm` : ""}</dd></>)}
                <dt>{T("Beste Diff.", "Best diff.")}</dt><dd>{fmtDiff(d?.best_diff ?? m.best_share)}</dd>
                <dt>Shares</dt><dd>{m.accepted ?? 0} ✓ · {m.rejected ?? 0} ✗</dd>
                <dt>{T("Letzter Share", "Last share")}</dt><dd>{fmtAgo(m.last_share_ago)}</dd>
                {m.blocks ? (<><dt>{T("Blöcke", "Blocks")}</dt><dd className="gold">{m.blocks}</dd></>) : null}
                {m.ip && (<><dt>IP</dt><dd><a href={`http://${m.ip}/`} target="_blank" rel="noreferrer">{m.ip}</a></dd></>)}
              </dl>
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function AppMore({ app, onClose, remove = false }: { app: InstalledApp; onClose: () => void; remove?: boolean }) {
  const { run, busy } = useJobs();
  const [logs, setLogs] = useState<string | null>(null);
  const [ask, setAsk] = useState(remove);
  const job = busy(app.id);
  return (
    <div className="app-more">
      <div className="row">
        <button type="button" className="btn small" disabled={!!job} onClick={() => run(`/api/apps/${app.id}/restart`)}>{T("Neu starten", "Restart")}</button>
        <button type="button" className="btn small" onClick={() => get<{ logs: string }>(`/api/apps/${app.id}/logs?lines=200`).then((r) => setLogs(r.logs)).catch((e) => setLogs(String(e.message)))}>{T("Protokoll", "Log")}</button>
        <button type="button" className="btn small danger" disabled={!!job} onClick={() => setAsk(!ask)}>
          {T("Entfernen", "Remove")}
        </button>
      </div>
      {ask && !job && (
        <div className="remove-ask stack-sm">
          <p className="small">
            {T(`${app.name} entfernen. Was soll mit den Daten passieren (z. B. der Blockchain)?`, `Remove ${app.name}. What should happen to the data (e.g. the blockchain)?`)}
          </p>
          <div className="row">
            <button type="button" className="btn small" onClick={() => { run(`/api/apps/${app.id}/uninstall`, { remove_data: false }); onClose(); }}>
              {T("Daten behalten", "Keep data")}
            </button>
            <button
              type="button"
              className="btn small danger"
              onClick={async () => {
                if (!(await askDialog(T(`Alle Daten von ${app.name} endgültig löschen? Eine Node muss danach neu synchronisieren.`, `Permanently delete all data of ${app.name}? A node has to sync again afterwards.`), { danger: true }))) return;
                run(`/api/apps/${app.id}/uninstall`, { remove_data: true });
                onClose();
              }}
            >
              {T("Daten löschen und Platz freigeben", "Delete data and free space")}
            </button>
            <button type="button" className="btn small" onClick={() => setAsk(false)}>{T("Abbrechen", "Cancel")}</button>
          </div>
          <p className="muted small">{T("Behaltene Daten kannst du später unter Speicher & Backup → Reste von Apps löschen.", "Kept data can be deleted later under Storage & Backup → App leftovers.")}</p>
        </div>
      )}
      {job && job.log.length > 0 && <pre className="log">{job.log.slice(-8).join("\n")}</pre>}
      {logs != null && <pre className="log tall">{logs || T("Kein Protokoll.", "No log.")}</pre>}
    </div>
  );
}
