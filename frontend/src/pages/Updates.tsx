import { askThen } from "../ask";
import { useEffect, useState } from "react";
import { get, post, put, UpdateSummary } from "../api";
import { locale, T } from "../i18n";
import { useJobs } from "../jobs";
import { JobProgress } from "./parts";
import { useRebootPending } from "../updateDone";

type Release = { version: string; published: string | null; prerelease: boolean; notes: string; url: string };
type OsState = { current: string; latest: string | null; update_available: boolean; releases: Release[]; local: string[]; checked: number; error: string | null; managed: boolean; auto?: boolean };
type Pk = { upgradable: string[]; checked: number };

const cmp = (a: string, b: string) => {
  const x = a.split(".").map(Number);
  const y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return 0;
};

export function Updates({ onChange }: { onChange: () => void }) {
  const { run, busy, tick } = useJobs();
  const [os, setOs] = useState<OsState | null>(null);
  const [sum, setSum] = useState<UpdateSummary | null>(null);
  const [pk, setPk] = useState<Pk | null>(null);
  const [checking, setChecking] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = (refresh = false) => {
    setErr(null);
    get<OsState>(`/api/updates/os${refresh ? "?refresh=true" : ""}`).then(setOs).catch((e) => setErr(e.message));
    get<UpdateSummary>("/api/updates").then(setSum).catch(() => {});
    get<Pk>("/api/updates/packages").then(setPk).catch(() => {});
    onChange();
  };
  useEffect(() => load(), [tick]); // eslint-disable-line react-hooks/exhaustive-deps

  const osJob = busy("os");
  const rebootPending = useRebootPending();
  const [rebootMsg, setRebootMsg] = useState<string | null>(null);
  const latest = os?.releases.find((r) => r.version === os.latest);
  const fmtDate = (d: string | null) => (d ? new Date(d).toLocaleDateString(locale()) : "");

  async function checkNow() {
    setChecking(true);
    await Promise.all([get<OsState>("/api/updates/os?refresh=true").then(setOs), get<Pk>("/api/updates/packages?refresh=true").then(setPk), post("/api/stores/refresh")]).catch((e) => setErr(e.message));
    setChecking(false);
    load();
  }

  function installOs(v: string) {
    const older = os && cmp(v, os.current) < 0;
    const text = older
      ? T(`Zurück auf Version ${v}? CoinNodeOS startet danach neu. Deine Apps und Daten bleiben.`, `Go back to version ${v}? CoinNodeOS restarts afterwards. Your apps and data stay.`)
      : T(`Version ${v} installieren? Danach fragt CoinNodeOS, ob die Oberfläche neu geladen oder das Gerät neu gestartet werden muss. Deine Apps und Nodes laufen weiter.`, `Install version ${v}? Afterwards CoinNodeOS asks whether to reload the interface or restart the device. Your apps and nodes keep running.`);
    askThen(text, () => run("/api/updates/os", { version: v }));
  }

  return (
    <div className="stack">
      {rebootPending && (
        <div className="banner" role="status">
          <span>{rebootMsg ?? T("Ein Neustart steht noch aus, damit das letzte Update ganz wirkt.", "A restart is still pending for the last update to take full effect.")}</span>
          {!rebootMsg && (
            <button
              type="button"
              className="btn small primary"
              onClick={() =>
                askThen(T("Gerät jetzt neu starten? Die Apps werden sauber beendet und danach wieder gestartet.", "Restart the device now? The apps are shut down cleanly and started again afterwards."), () => post("/api/system/reboot").catch(() => {}).then(() => setRebootMsg(T("Startet neu. Lade die Seite in 1 bis 3 Minuten neu.", "Restarting. Reload the page in 1 to 3 minutes."))))
              }
            >
              {T("Jetzt neu starten", "Restart now")}
            </button>
          )}
        </div>
      )}
      <section className="hero">
        <div>
          <h1>Updates</h1>
          <p className="muted">
            {os?.auto
              ? T("CoinNodeOS sucht alle 6 Stunden nach Updates und installiert neue CoinNodeOS-Versionen nachts selbst. Apps und Systempakete installierst du selbst.", "CoinNodeOS checks for updates every 6 hours and installs new CoinNodeOS versions by itself at night. You install apps and system packages yourself.")
              : T("CoinNodeOS sucht alle 6 Stunden nach Updates und fragt vor jeder Installation.", "CoinNodeOS checks for updates every 6 hours and asks before installing anything.")}
          </p>
        </div>
        <button type="button" className="btn" disabled={checking} onClick={checkNow}>
          {checking ? T("Sucht …", "Checking …") : T("Jetzt suchen", "Check now")}
        </button>
      </section>
      {err && <p className="banner error-banner">{err}</p>}

      <section className="card stack-sm">
        <h2>CoinNodeOS</h2>
        {os && os.managed && (
          <label className="auto-row">
            <input
              type="checkbox"
              checked={!!os.auto}
              onChange={(e) => {
                const on = e.target.checked;
                setOs({ ...os, auto: on });
                put("/api/updates/auto", { on }).catch((x) => setErr((x as Error).message));
              }}
            />
            <span>
              <b>{T("Automatisch aktualisieren", "Update automatically")}</b>
              <br />
              <span className="muted small">
                {T("Installiert neue CoinNodeOS-Versionen nachts zwischen 3 und 5 Uhr. Apps und Nodes laufen dabei weiter. Muss das Gerät danach neu starten, siehst du hier einen Hinweis.", "Installs new CoinNodeOS versions at night between 3 and 5 am. Apps and nodes keep running. If the device needs a restart afterwards, you see a notice here.")}
              </span>
            </span>
          </label>
        )}
        {os && (
          <>
            <p>
              {T("Installiert", "Installed")}: <b>{os.current}</b>
              {os.update_available ? (
                <> · {T("Neu", "New")}: <b className="gold">{os.latest}</b></>
              ) : (
                <span className="muted"> · {os.latest ? T("aktuell", "up to date") : T("keine Release-Infos", "no release info")}</span>
              )}
            </p>
            {!os.managed && (
              <p className="banner">
                {T(
                  "Diese Installation stammt aus einer Version vor 0.3 und kann sich noch nicht selbst aktualisieren. Spiele einmal ein neues Image auf, danach geht alles hier.",
                  "This installation is from a version before 0.3 and cannot update itself yet. Flash a new image once, after that everything works here.",
                )}
              </p>
            )}
            {os.update_available && latest && (
              <div className="stack-sm">
                {latest.notes && <pre className="notes">{latest.notes}</pre>}
                <div className="row">
                  <button type="button" className="btn primary" disabled={!!osJob || !os.managed} onClick={() => installOs(latest.version)}>
                    {T(`Version ${latest.version} installieren`, `Install version ${latest.version}`)}
                  </button>
                  <a href={latest.url} target="_blank" rel="noreferrer">{T("Auf GitHub ansehen", "View on GitHub")}</a>
                </div>
              </div>
            )}
            {osJob?.kind === "os-update" && <JobProgress job={osJob} />}
            {os.error && <p className="hint">{T("Letzte Suche fehlgeschlagen", "Last check failed")}: {os.error}</p>}

            <details>
              <summary>{T("Andere Version installieren oder zurückgehen", "Install another version or go back")}</summary>
              <ul className="list">
                {os.releases.map((r) => (
                  <li key={r.version}>
                    <span>
                      <b>{r.version}</b> <span className="muted small">{fmtDate(r.published)}{os.local.includes(r.version) ? ` · ${T("liegt auf dem Gerät", "on this device")}` : ""}</span>
                    </span>
                    {r.version === os.current ? (
                      <span className="status ok">● {T("läuft", "running")}</span>
                    ) : (
                      <button type="button" className="btn small" disabled={!!osJob || !os.managed} onClick={() => installOs(r.version)}>
                        {cmp(r.version, os.current) < 0 ? T("Zurück auf diese", "Go back to this") : T("Installieren", "Install")}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </details>
          </>
        )}
      </section>

      <section className="card stack-sm">
        <h2>Apps</h2>
        {sum && sum.apps.length === 0 && <p className="muted">{T("Alle Apps sind aktuell.", "All apps are up to date.")}</p>}
        <ul className="list">
          {sum?.apps.map((a) => {
            const job = busy(a.id);
            return (
              <li key={a.id}>
                <span>
                  <b>{a.name}</b> <span className="muted small">{a.installed} → {a.available}</span>
                  {job && <JobProgress job={job} lines={3} />}
                </span>
                <button
                  type="button"
                  className="btn small primary"
                  disabled={!!job}
                  onClick={() => askThen(T(`${a.name} auf ${a.available} aktualisieren? Die App startet dabei neu, ihre Daten bleiben.`, `Update ${a.name} to ${a.available}? The app restarts, its data stays.`), () => run(`/api/apps/${a.id}/install`))}
                >
                  {job ? T("Aktualisiert …", "Updating …") : T("Aktualisieren", "Update")}
                </button>
              </li>
            );
          })}
        </ul>
      </section>

      <section className="card stack-sm">
        <h2>{T("Systempakete (Debian)", "System packages (Debian)")}</h2>
        <p className="muted">
          {pk
            ? pk.upgradable.length
              ? T(`${pk.upgradable.length} Pakete können aktualisiert werden, darunter Sicherheitsupdates.`, `${pk.upgradable.length} packages can be updated, including security updates.`)
              : pk.checked
                ? T("Alle Pakete sind aktuell.", "All packages are up to date.")
                : T("Noch nicht geprüft.", "Not checked yet.")
            : T("Lädt …", "Loading …")}
        </p>
        {pk && pk.upgradable.length > 0 && (
          <>
            <details>
              <summary>{T("Pakete anzeigen", "Show packages")}</summary>
              <p className="small mono">{pk.upgradable.join(", ")}</p>
            </details>
            <button
              type="button"
              className="btn primary"
              disabled={!!osJob}
              onClick={() => askThen(T("Systempakete jetzt aktualisieren? Docker kann dabei neu starten, die Nodes sind dann kurz weg.", "Update system packages now? Docker may restart, the nodes are briefly unavailable."), () => run("/api/updates/packages"))}
            >
              {T("Pakete aktualisieren", "Update packages")}
            </button>
          </>
        )}
        {osJob?.kind === "packages" && <JobProgress job={osJob} />}
      </section>
    </div>
  );
}
