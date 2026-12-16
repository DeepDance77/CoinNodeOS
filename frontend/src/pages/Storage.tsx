import { askThen } from "../ask";
import { useEffect, useState } from "react";
import { del, fmtBytes, get, InstalledApp, post } from "../api";
import { useJobs } from "../jobs";
import { JobProgress } from "./parts";
import { locale, T } from "../i18n";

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
  apps: string[];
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

type Leftovers = { folders: { app_id: string; name: string; path: string; size: number | null }[]; images_reclaimable: number | null };

function LeftoversCard() {
  const { run, busy, tick } = useJobs();
  const [d, setD] = useState<Leftovers | null>(null);
  useEffect(() => {
    get<Leftovers>("/api/storage/leftovers").then(setD).catch(() => {});
  }, [tick]);
  const imgJob = busy("images");
  const nothing = d && d.folders.length === 0 && !d.images_reclaimable;
  return (
    <section className="card stack-sm">
      <h2>{T("Reste von Apps", "App leftovers")}</h2>
      <p className="muted small">
        {T("Daten von Apps, die entfernt wurden, und Programm-Abbilder, die keine App mehr braucht. Daten installierter Apps tauchen hier nie auf.", "Data of removed apps and program images no app needs any more. Data of installed apps never shows up here.")}
      </p>
      {!d && <p className="muted">{T("Suche Reste … (bei großen Blockchains kann das etwas dauern)", "Looking for leftovers … (can take a moment with large blockchains)")}</p>}
      {nothing && <p className="success">{T("Alles sauber, keine Reste gefunden.", "All clean, no leftovers found.")}</p>}
      {d && d.folders.length > 0 && (
        <ul className="list leftovers">
          {d.folders.map((f) => {
            const job = busy(f.path);
            return (
              <li key={f.path}>
                <div>
                  <b>{f.name}</b> <span className="muted small">{f.size != null ? fmtBytes(f.size) : ""}</span>
                  <div className="muted small">{f.path}</div>
                  {job && <pre className="log">{job.log.slice(-3).join("\n")}</pre>}
                </div>
                <button
                  type="button"
                  className="btn small danger"
                  disabled={!!job}
                  onClick={() =>
                    askThen(T(`Daten von ${f.name} endgültig löschen${f.size != null ? ` (${fmtBytes(f.size)})` : ""}? Installierst du die App neu, muss eine Node von vorn synchronisieren.`, `Permanently delete the data of ${f.name}${f.size != null ? ` (${fmtBytes(f.size)})` : ""}? If you reinstall the app, a node has to sync from scratch.`), () => run("/api/storage/leftovers/delete", { path: f.path }))
                  }
                >
                  {T("Löschen", "Delete")}
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {d && !!d.images_reclaimable && (
        <div className="row">
          <span>{T("Ungenutzte Programm-Abbilder:", "Unused program images:")} <b>{fmtBytes(d.images_reclaimable)}</b></span>
          <button type="button" className="btn small" disabled={!!imgJob} onClick={() => run("/api/storage/prune-images")}>
            {imgJob ? T("räume auf …", "cleaning …") : T("Aufräumen", "Clean up")}
          </button>
        </div>
      )}
    </section>
  );
}

export function Storage() {
  const { run, busy, tick, jobs } = useJobs();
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

  const appName = (id: string) => apps.find((a) => a.id === id)?.name || id;
  const backupJobs = Object.values(jobs).filter((j) => j.kind === "backup");
  const bkRunning = backupJobs.find((j) => j.state === "running");
  const bkDone = backupJobs.filter((j) => j.state !== "running").slice(-1)[0];
  const bkDriveId = (bkDone?.result as { drive?: string } | null)?.drive;
  const bkDrivePart = drives?.flatMap((d) => d.partitions).find((p) => p.uuid === bkDriveId);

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
    return p ? partName(p) : T("Systemlaufwerk", "System drive");
  };
  const locationOf = (a: InstalledApp & { data_dir?: string }) => {
    const m = mounted.find((p) => a.data_dir?.startsWith(`${p.mountpoint}/`));
    return m ? partName(m) : T("Systemlaufwerk", "System drive");
  };

  function formatDisk(d: Drive) {
    const confirmText = prompt(
      T(
        `ACHTUNG: ${d.path} (${d.model || "Laufwerk"}, ${fmtBytes(d.size)}) wird komplett gelöscht und mit ext4 formatiert.\n\nTippe zur Bestätigung den Gerätenamen ein: ${d.path}`,
        `WARNING: ${d.path} (${d.model || "drive"}, ${fmtBytes(d.size)}) will be wiped completely and formatted as ext4.\n\nType the device name to confirm: ${d.path}`,
      ),
    );
    if (confirmText == null) return;
    const label = prompt(T("Name für das Laufwerk (bis 16 Zeichen, z. B. nodes):", "Name for the drive (up to 16 characters, e.g. nodes):"), "nodes");
    if (label == null) return;
    run("/api/drives/format", { path: d.path, label, confirm: confirmText.trim() });
  }

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>{T("Speicher & Backup", "Storage & backup")}</h1>
          <p className="muted">{T("Externe Laufwerke einbinden, Node-Daten auslagern und Nodes auf einen Stick sichern.", "Mount external drives, move node data and back up nodes to a stick.")}</p>
        </div>
        <button type="button" className="btn" onClick={load}>{T("Aktualisieren", "Refresh")}</button>
      </section>
      {err && <p className="banner error-banner" role="alert">{err}</p>}

      <section className="stack-sm">
        <h2>{T("Laufwerke", "Drives")}</h2>
        {!drives && <p className="muted">{T("Lädt …", "Loading …")}</p>}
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
                    {d.system ? ` · ${T("Systemlaufwerk", "System drive")}` : ""}
                  </span>
                </div>
                {d.partitions.length === 0 && <p className="muted small">{T("Leer oder unbekanntes Format.", "Empty or unknown format.")}</p>}
                {d.partitions.map((p) => (
                  <div key={p.path} className="part">
                    <div className="app-meta">
                      <span>
                        <b>{partName(p)}</b> <span className="muted">{p.fstype ?? "?"} · {fmtBytes(p.size)}</span>
                      </span>
                      {p.mountpoint && !d.system && <span className="status ok">● {T("eingebunden", "mounted")}</span>}
                    </div>
                    {p.usage && (
                      <>
                        <div className="bar">
                          <div style={{ width: `${(100 * p.usage.used) / p.usage.total}%`, background: "#8b6dff" }} />
                        </div>
                        <span className="muted small">{fmtBytes(p.usage.free)} {T("frei", "free")}</span>
                      </>
                    )}
                    {p.apps.length > 0 && <span className="small">{T("Node-Daten von", "Node data of")}: {p.apps.map((id) => apps.find((a) => a.id === id)?.name ?? id).join(", ")}</span>}
                    {d.system && apps.some((a) => !mounted.some((m) => (a as InstalledApp & { data_dir?: string }).data_dir?.startsWith(`${m.mountpoint}/`))) && p.mountpoint === "/" && (
                      <span className="small">{T("Node-Daten von", "Node data of")}: {apps.filter((a) => !mounted.some((m) => (a as InstalledApp & { data_dir?: string }).data_dir?.startsWith(`${m.mountpoint}/`))).map((a) => a.name).join(", ")}</span>
                    )}
                    {!d.system && p.uuid && (
                      <div className="app-actions">
                        {p.mountpoint && p.managed ? (
                          <button type="button" className="btn small" onClick={() => act(() => post(`/api/drives/${p.uuid}/unmount`, { forget: false }))}>
                            {T("Sicher auswerfen", "Safely eject")}
                          </button>
                        ) : (
                          <button type="button" className="btn small primary" disabled={!p.supported} onClick={() => act(() => post(`/api/drives/${p.uuid}/mount`, { auto_mount: true }))}>
                            {T("Einbinden", "Mount")}
                          </button>
                        )}
                        {!p.supported && <span className="muted small">{T("Format nicht unterstützt", "Format not supported")}</span>}
                      </div>
                    )}
                  </div>
                ))}
                {!d.system && (
                  <div className="app-actions">
                    <button type="button" className="btn small danger" disabled={!!job} onClick={() => formatDisk(d)}>
                      {job ? T("Formatiert …", "Formatting …") : T("Formatieren (ext4)", "Format (ext4)")}
                    </button>
                  </div>
                )}
                {job && <pre className="log">{job.log.slice(-4).join("\n")}</pre>}
              </div>
            );
          })}
        </div>
        <p className="hint">{T("Für Node-Daten muss ein Laufwerk mit ext4 formatiert sein. Für Backups gehen auch FAT32, exFAT und NTFS (normale USB-Sticks).", "For node data a drive must be formatted as ext4. For backups FAT32, exFAT and NTFS (normal USB sticks) work too.")}</p>
      </section>

      <section className="card stack-sm">
        <h2>{T("Wo liegen die Node-Daten?", "Where is the node data?")}</h2>
        <div className="row">
          <label htmlFor="data-drive">{T("Neue Apps speichern auf", "Store new apps on")}</label>
          <select
            id="data-drive"
            value={dataDrive ?? ""}
            onChange={(e) => act(() => post("/api/settings/app-data-drive", { uuid: e.target.value || null }))}
          >
            <option value="">{T("Systemlaufwerk", "System drive")}</option>
            {posixMounted.map((p) => (
              <option key={p.uuid!} value={p.uuid!}>
                {partName(p)} ({fmtBytes(p.usage?.free)} {T("frei", "free")})
              </option>
            ))}
          </select>
        </div>
        {dataDrive && <p className="hint">{T("Neue Apps landen auf", "New apps go to")} „{nameOf(dataDrive)}“.</p>}
        <ul className="list">
          {apps.map((a) => {
            const job = busy(a.id);
            return (
              <li key={a.id}>
                <div>
                  <b>{a.name}</b>
                  <span className="muted small"> · {T("liegt auf", "stored on")} {locationOf(a as InstalledApp & { data_dir?: string })}</span>
                  {job?.kind === "move" && <pre className="log">{job.log.slice(-3).join("\n")}</pre>}
                </div>
                <select
                  aria-label={T(`Daten von ${a.name} verschieben`, `Move data of ${a.name}`)}
                  disabled={!!job}
                  value=""
                  onChange={(e) => {
                    const v = e.target.value;
                    if (!v) return;
                    const target = v === "system" ? null : v;
                    askThen(T(`Daten von ${a.name} nach „${nameOf(target)}“ verschieben? Die App wird dafür gestoppt. Bei einer großen Blockchain dauert das lange.`, `Move data of ${a.name} to "${nameOf(target)}"? The app is stopped for this. With a large blockchain this takes a long time.`), () =>
                      run(`/api/apps/${a.id}/move`, { uuid: target }));
                  }}
                >
                  <option value="">{T("Verschieben nach …", "Move to …")}</option>
                  <option value="system">{T("Systemlaufwerk", "System drive")}</option>
                  {posixMounted.map((p) => (
                    <option key={p.uuid!} value={p.uuid!}>
                      {partName(p)}
                    </option>
                  ))}
                </select>
              </li>
            );
          })}
          {apps.length === 0 && <li className="muted">{T("Keine Apps installiert.", "No apps installed.")}</li>}
        </ul>
      </section>

      <section className="card stack-sm">
        <h2>{T("Node sichern", "Back up a node")}</h2>
        <p className="muted">
          {T(
            "Sichert eine Node komplett mit Blockchain auf ein eingebundenes Laufwerk. Auf einem anderen CoinNodeOS steckst du das Laufwerk an, bindest es ein und stellst die Node unten wieder her. Sie muss dann nicht neu synchronisieren. Die Node ist während der Sicherung gestoppt.",
            "Backs up a node including its blockchain to a mounted drive. On another CoinNodeOS, connect the drive, mount it and restore the node below. It does not have to sync again. The node is stopped during the backup.",
          )}
        </p>
        <div className="row">
          <label htmlFor="bk-app" className="sr-only">App</label>
          <select id="bk-app" value={bkApp} onChange={(e) => setBkApp(e.target.value)}>
            <option value="">{T("App wählen …", "Choose app …")}</option>
            {apps.map((a) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>
          <label htmlFor="bk-drive" className="sr-only">{T("Laufwerk", "Drive")}</label>
          <select id="bk-drive" value={bkDrive} onChange={(e) => setBkDrive(e.target.value)}>
            <option value="">{T("Laufwerk wählen …", "Choose drive …")}</option>
            {mounted.map((p) => (
              <option key={p.uuid!} value={p.uuid!}>
                {partName(p)} ({fmtBytes(p.usage?.free)} {T("frei", "free")})
              </option>
            ))}
          </select>
          <button type="button" className="btn primary" disabled={!bkApp || !bkDrive || !!busy(bkApp)} onClick={() => run("/api/backups", { app_id: bkApp, uuid: bkDrive })}>
            {T("Jetzt sichern", "Back up now")}
          </button>
        </div>
        {bkRunning && (
          <div className="stack-sm">
            <b>{T(`Sicherung von ${appName(bkRunning.target)} läuft. Laufwerk nicht abziehen!`, `Backing up ${appName(bkRunning.target)}. Do not unplug the drive!`)}</b>
            <JobProgress job={bkRunning} />
          </div>
        )}
        {!bkRunning && bkDone && bkDone.state === "done" && (
          <div className="banner done-box stack-sm">
            <b>✓ {T("Backup fertig", "Backup done")}: {appName(bkDone.target)} · {fmtBytes((bkDone.result as { archive_bytes?: number } | null)?.archive_bytes)}</b>
            {bkDrivePart?.mountpoint ? (
              <>
                <span>{T("Um das Laufwerk abzuziehen, tippe zuerst auf „Sicher auswerfen“. Danach kannst du es entfernen.", "To unplug the drive, first tap \"Safely eject\". Then you can remove it.")}</span>
                <div className="row">
                  <button type="button" className="btn small primary" onClick={() => act(() => post(`/api/drives/${bkDrivePart.uuid}/unmount`, { forget: false }))}>
                    {T("Sicher auswerfen", "Safely eject")}
                  </button>
                </div>
              </>
            ) : (
              <span>{T("Das Laufwerk ist ausgeworfen. Du kannst es jetzt abziehen.", "The drive is ejected. You can unplug it now.")}</span>
            )}
          </div>
        )}
        {!bkRunning && bkDone && bkDone.state === "failed" && <p className="error">{T("Backup fehlgeschlagen", "Backup failed")}: {bkDone.error}</p>}
        {mounted.length === 0 && <p className="hint">{T("Binde zuerst oben ein Laufwerk ein.", "First mount a drive above.")}</p>}
      </section>

      <section className="card stack-sm">
        <h2>{T("Backups auf den Laufwerken", "Backups on the drives")}</h2>
        {backups.length === 0 && <p className="muted">{T("Keine Backups auf den eingebundenen Laufwerken gefunden.", "No backups found on the mounted drives.")}</p>}
        <ul className="list">
          {backups.map((b) => {
            const installed = apps.some((a) => a.id === b.app_id);
            const job = busy(b.app_id);
            return (
              <li key={`${b.drive}/${b.name}`}>
                <div>
                  <b>{b.app_name || b.app_id}</b> <span className="muted small">Version {b.version}</span>
                  <div className="muted small">
                    {new Date(b.created * 1000).toLocaleString(locale())} · {fmtBytes(b.archive_bytes)} · {T("von", "from")} {b.hostname} · {T("auf", "on")} {nameOf(b.drive)}
                    {!b.complete && ` · ${T("unvollständig", "incomplete")}`}
                  </div>
                  {job?.kind === "restore" && <pre className="log">{job.log.slice(-4).join("\n")}</pre>}
                </div>
                <div className="row">
                  <button
                    type="button"
                    className="btn small primary"
                    disabled={installed || !b.complete || !!job}
                    title={installed ? T("Diese App ist hier schon installiert", "This app is already installed here") : undefined}
                    onClick={() => askThen(T(`${b.app_name} aus diesem Backup wiederherstellen?`, `Restore ${b.app_name} from this backup?`), () => run("/api/backups/restore", { uuid: b.drive, name: b.name }))}
                  >
                    {T("Wiederherstellen", "Restore")}
                  </button>
                  <button type="button" className="btn small danger" disabled={!!job} onClick={() => askThen(T(`Backup ${b.name} löschen?`, `Delete backup ${b.name}?`), () => act(() => del(`/api/backups/${b.drive}/${b.name}`)))}>
                    {T("Löschen", "Delete")}
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      <LeftoversCard />
    </div>
  );
}
