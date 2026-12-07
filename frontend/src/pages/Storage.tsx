import { useEffect, useState } from "react";
import { del, fmtBytes, get, InstalledApp, post } from "../api";
import { useJobs } from "../jobs";

type Part = {
  path: string;
  size: number;
  fstype: string | null;
  label: string | null;
  uuid: string | null;
  mountpoint: string | null;
  usage: { total: number; used: number; free: number } | null;
  managed: boolean;
  auto_mount: boolean;
  supported: boolean;
  posix: boolean;
};
type Drive = { path: string; size: number; model: string; tran: string | null; removable: boolean; system: boolean; partitions: Part[] };
type Backup = {
  name: string;
  app_id: string;
  app_name: string;
  version: string;
  created: number;
  data_bytes: number;
  archive_bytes: number;
  hostname: string;
  drive: string;
  complete: boolean;
};

const partName = (p: Part) => p.label || p.path.replace("/dev/", "");

export function Storage() {
  const { run, busy, tick } = useJobs();
  const [drives, setDrives] = useState<Drive[] | null>(null);
  const [dataDrive, setDataDrive] = useState<string | null>(null);
  const [apps, setApps] = useState<InstalledApp[]>([]);
  const [backups, setBackups] = useState<Backup[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [bkApp, setBkApp] = useState("");
  const [bkDrive, setBkDrive] = useState("");

  const load = () => {
    get<{ drives: Drive[]; app_data_drive: string | null }>("/api/drives")
      .then((r) => {
        setDrives(r.drives);
        setDataDrive(r.app_data_drive);
      })
      .catch((e) => setErr(e.message));
    get<InstalledApp[]>("/api/apps").then(setApps).catch(() => {});
    get<Backup[]>("/api/backups").then(setBackups).catch(() => {});
  };
  useEffect(load, [tick]);

  const act = async (fn: () => Promise<unknown>) => {
    setErr(null);
    try {
      await fn();
    } catch (e) {
      setErr((e as Error).message);
    }
    load();
  };

  const mounted = (drives ?? []).flatMap((d) => d.partitions.filter((p) => p.uuid && p.mountpoint && p.managed && !d.system).map((p) => ({ ...p, disk: d })));
  const posixMounted = mounted.filter((p) => p.posix);
  const nameOf = (uuid: string | null) => {
    const p = mounted.find((m) => m.uuid === uuid);
    return p ? partName(p) : "Systemlaufwerk";
  };
  const locationOf = (a: InstalledApp & { data_dir?: string }) => {
    const m = mounted.find((p) => a.data_dir?.startsWith(`${p.mountpoint}/`));
    return m ? partName(m) : "Systemlaufwerk";
  };

  function formatDisk(d: Drive) {
    const confirmText = prompt(
      `ACHTUNG: ${d.path} (${d.model || "Laufwerk"}, ${fmtBytes(d.size)}) wird komplett gelöscht und mit ext4 formatiert.\n\nTippe zur Bestätigung den Gerätenamen ein: ${d.path}`,
    );
    if (confirmText == null) return;
    const label = prompt("Name für das Laufwerk (bis 16 Zeichen, z. B. nodes):", "nodes");
    if (label == null) return;
    run("/api/drives/format", { path: d.path, label, confirm: confirmText.trim() });
  }

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>Speicher &amp; Backup</h1>
          <p className="muted">Externe Laufwerke einbinden, Node-Daten auslagern und Nodes auf einen Stick sichern.</p>
        </div>
        <button type="button" className="btn" onClick={load}>Aktualisieren</button>
      </section>
      {err && <p className="banner error-banner" role="alert">{err}</p>}

      <section className="stack-sm">
        <h2>Laufwerke</h2>
        {!drives && <p className="muted">Lädt …</p>}
        <div className="apps">
          {drives?.map((d) => {
            const job = busy(d.path);
            return (
              <div key={d.path} className="app">
                <div className="app-name">
                  <b>{d.model || d.path}</b>
                  <span className="muted">
                    {d.path} · {fmtBytes(d.size)}
                    {d.tran ? ` · ${d.tran.toUpperCase()}` : ""}
                    {d.system ? " · Systemlaufwerk" : ""}
                  </span>
                </div>
                {d.partitions.length === 0 && <p className="muted small">Leer oder unbekanntes Format.</p>}
                {d.partitions.map((p) => (
                  <div key={p.path} className="part">
                    <div className="app-meta">
                      <span>
                        <b>{partName(p)}</b> <span className="muted">{p.fstype ?? "?"} · {fmtBytes(p.size)}</span>
                      </span>
                      {p.mountpoint && !d.system && <span className="status ok">● eingebunden</span>}
                    </div>
                    {p.usage && (
                      <>
                        <div className="bar">
                          <div style={{ width: `${(100 * p.usage.used) / p.usage.total}%`, background: "#8b6dff" }} />
                        </div>
                        <span className="muted small">{fmtBytes(p.usage.free)} frei</span>
                      </>
                    )}
                    {!d.system && p.uuid && (
                      <div className="app-actions">
                        {p.mountpoint && p.managed ? (
                          <button type="button" className="btn small" onClick={() => act(() => post(`/api/drives/${p.uuid}/unmount`, { forget: false }))}>
                            Sicher auswerfen
                          </button>
                        ) : (
                          <button type="button" className="btn small primary" disabled={!p.supported} onClick={() => act(() => post(`/api/drives/${p.uuid}/mount`, { auto_mount: true }))}>
                            Einbinden
                          </button>
                        )}
                        {!p.supported && <span className="muted small">Format nicht unterstützt</span>}
                      </div>
                    )}
                  </div>
                ))}
                {!d.system && (
                  <div className="app-actions">
                    <button type="button" className="btn small danger" disabled={!!job} onClick={() => formatDisk(d)}>
                      {job ? "Formatiert …" : "Formatieren (ext4)"}
                    </button>
                  </div>
                )}
                {job && <pre className="log">{job.log.slice(-4).join("\n")}</pre>}
              </div>
            );
          })}
        </div>
        <p className="hint">Für Node-Daten muss ein Laufwerk mit ext4 formatiert sein. Für Backups gehen auch FAT32, exFAT und NTFS (normale USB-Sticks).</p>
      </section>

      <section className="card stack-sm">
        <h2>Wo liegen die Node-Daten?</h2>
        <div className="row">
          <label htmlFor="data-drive">Neue Apps speichern auf</label>
          <select
            id="data-drive"
            value={dataDrive ?? ""}
            onChange={(e) => act(() => post("/api/settings/app-data-drive", { uuid: e.target.value || null }))}
          >
            <option value="">Systemlaufwerk</option>
            {posixMounted.map((p) => (
              <option key={p.uuid!} value={p.uuid!}>
                {partName(p)} ({fmtBytes(p.usage?.free)} frei)
              </option>
            ))}
          </select>
        </div>
        {dataDrive && <p className="hint">Neue Apps landen auf „{nameOf(dataDrive)}“.</p>}
        <ul className="list">
          {apps.map((a) => {
            const job = busy(a.id);
            return (
              <li key={a.id}>
                <div>
                  <b>{a.name}</b>
                  <span className="muted small"> · liegt auf {locationOf(a as InstalledApp & { data_dir?: string })}</span>
                  {job?.kind === "move" && <pre className="log">{job.log.slice(-3).join("\n")}</pre>}
                </div>
                <select
                  aria-label={`Daten von ${a.name} verschieben`}
                  disabled={!!job}
                  value=""
                  onChange={(e) => {
                    const v = e.target.value;
                    if (!v) return;
                    const target = v === "system" ? null : v;
                    if (confirm(`Daten von ${a.name} nach „${nameOf(target)}“ verschieben? Die App wird dafür gestoppt. Bei einer großen Blockchain dauert das lange.`))
                      run(`/api/apps/${a.id}/move`, { uuid: target });
                  }}
                >
                  <option value="">Verschieben nach …</option>
                  <option value="system">Systemlaufwerk</option>
                  {posixMounted.map((p) => (
                    <option key={p.uuid!} value={p.uuid!}>
                      {partName(p)}
                    </option>
                  ))}
                </select>
              </li>
            );
          })}
          {apps.length === 0 && <li className="muted">Keine Apps installiert.</li>}
        </ul>
      </section>

      <section className="card stack-sm">
        <h2>Node sichern</h2>
        <p className="muted">
          Sichert eine Node komplett mit Blockchain auf ein eingebundenes Laufwerk. Auf einem anderen CoinNodeOS steckst du das Laufwerk an, bindest es ein und stellst die Node unten wieder her. Sie muss dann nicht neu synchronisieren. Die Node ist während der Sicherung gestoppt.
        </p>
        <div className="row">
          <label htmlFor="bk-app" className="sr-only">App</label>
          <select id="bk-app" value={bkApp} onChange={(e) => setBkApp(e.target.value)}>
            <option value="">App wählen …</option>
            {apps.map((a) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>
          <label htmlFor="bk-drive" className="sr-only">Laufwerk</label>
          <select id="bk-drive" value={bkDrive} onChange={(e) => setBkDrive(e.target.value)}>
            <option value="">Laufwerk wählen …</option>
            {mounted.map((p) => (
              <option key={p.uuid!} value={p.uuid!}>
                {partName(p)} ({fmtBytes(p.usage?.free)} frei)
              </option>
            ))}
          </select>
          <button type="button" className="btn primary" disabled={!bkApp || !bkDrive || !!busy(bkApp)} onClick={() => run("/api/backups", { app_id: bkApp, uuid: bkDrive })}>
            Jetzt sichern
          </button>
        </div>
        {bkApp && busy(bkApp)?.kind === "backup" && <pre className="log">{busy(bkApp)!.log.slice(-4).join("\n")}</pre>}
        {mounted.length === 0 && <p className="hint">Binde zuerst oben ein Laufwerk ein.</p>}
      </section>

      <section className="card stack-sm">
        <h2>Backups auf den Laufwerken</h2>
        {backups.length === 0 && <p className="muted">Keine Backups auf den eingebundenen Laufwerken gefunden.</p>}
        <ul className="list">
          {backups.map((b) => {
            const installed = apps.some((a) => a.id === b.app_id);
            const job = busy(b.app_id);
            return (
              <li key={`${b.drive}/${b.name}`}>
                <div>
                  <b>{b.app_name || b.app_id}</b> <span className="muted small">Version {b.version}</span>
                  <div className="muted small">
                    {new Date(b.created * 1000).toLocaleString("de-DE")} · {fmtBytes(b.archive_bytes)} · von {b.hostname} · auf {nameOf(b.drive)}
                    {!b.complete && " · unvollständig"}
                  </div>
                  {job?.kind === "restore" && <pre className="log">{job.log.slice(-4).join("\n")}</pre>}
                </div>
                <div className="row">
                  <button
                    type="button"
                    className="btn small primary"
                    disabled={installed || !b.complete || !!job}
                    title={installed ? "Diese App ist hier schon installiert" : undefined}
                    onClick={() => confirm(`${b.app_name} aus diesem Backup wiederherstellen?`) && run("/api/backups/restore", { uuid: b.drive, name: b.name })}
                  >
                    Wiederherstellen
                  </button>
                  <button type="button" className="btn small danger" disabled={!!job} onClick={() => confirm(`Backup ${b.name} löschen?`) && act(() => del(`/api/backups/${b.drive}/${b.name}`))}>
                    Löschen
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
