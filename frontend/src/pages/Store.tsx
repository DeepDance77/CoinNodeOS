import { askThen } from "../ask";
import { FormEvent, useEffect, useState } from "react";
import { CatalogApp, del, get, InstalledApp, Store as StoreT } from "../api";
import { useJobs } from "../jobs";
import { T } from "../i18n";
import { AppIcon, StatusLabel } from "./parts";
import { AppMore } from "./Start";

export function Store() {
  const { run, busy, tick } = useJobs();
  const [stores, setStores] = useState<StoreT[] | null>(null);
  const [apps, setApps] = useState<CatalogApp[] | null>(null);
  const [url, setUrl] = useState("");
  const [detail, setDetail] = useState<string | null>(null);
  const [installed, setInstalled] = useState<InstalledApp[]>([]);
  const [more, setMore] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);

  const load = () => {
    get<StoreT[]>("/api/stores").then(setStores).catch(() => {});
    get<CatalogApp[]>("/api/catalog").then(setApps).catch(() => {});
    get<InstalledApp[]>("/api/apps").then(setInstalled).catch(() => {});
  };
  useEffect(load, [tick]);
  useEffect(() => {
    const t = window.setInterval(() => get<InstalledApp[]>("/api/apps").then(setInstalled).catch(() => {}), 10_000);
    return () => window.clearInterval(t);
  }, []);
  const paused = installed.filter((a) => a.status === "stopped" || (busy(a.id) && a.status !== "running"));
  const statusOf = (id: string) => installed.find((x) => x.id === id)?.status;

  const storeJob = busy("stores");
  const notLoaded = stores?.some((s) => !s.loaded);

  async function addStore(e: FormEvent) {
    e.preventDefault();
    if (await run("/api/stores", { url })) setUrl("");
  }

  return (
    <div className="stack">
      <section className="hero">
        <div>
          <h1>App Store</h1>
          <p className="muted">{T("Apps aus deinen Stores. Das Format ist dasselbe wie bei umbrelOS und 5tratumOS.", "Apps from your stores. The format is the same as on umbrelOS and 5tratumOS.")}</p>
        </div>
        <button type="button" className="btn" disabled={!!storeJob} onClick={() => run("/api/stores/refresh")}>
          {storeJob ? T("Lädt …", "Loading …") : T("Stores neu laden", "Reload stores")}
        </button>
      </section>

      {notLoaded && !storeJob && (
        <div className="banner">
          {T("Mindestens ein Store ist noch nicht geladen. Tippe auf „Stores neu laden“. Das Gerät braucht dafür Internet.", "At least one store is not loaded yet. Tap \"Reload stores\". The device needs internet for this.")}
        </div>
      )}

      {paused.length > 0 && (
        <section className="stack-sm">
          <h2>{T("Pausierte Apps", "Paused apps")}</h2>
          <p className="muted small">{T("Installiert, aber gestoppt. Nach dem Starten erscheinen sie wieder auf der Startseite.", "Installed but stopped. Once started, they show up on the start page again.")}</p>
          <div className="apps">
            {paused.map((a) => {
              const job = busy(a.id);
              return (
                <div key={a.id} className="app">
                  <div className="app-top">
                    <AppIcon src={a.has_icon ? `/api/icons/app/${a.id}` : null} name={a.name} />
                    <div className="app-name">
                      <b>{a.name}</b>
                      <span className="muted">Version {a.version}</span>
                    </div>
                  </div>
                  <div className="app-meta">{job ? <span className="status starting">● {T("startet …", "starting …")}</span> : <StatusLabel status={a.status} />}</div>
                  <div className="app-actions">
                    <button type="button" className="btn small primary" disabled={!!job} onClick={() => run(`/api/apps/${a.id}/start`)}>{T("Starten", "Start")}</button>
                    <button type="button" className="btn small" onClick={() => { setRemoving(null); setMore(more === a.id ? null : a.id); }} aria-expanded={more === a.id && removing !== a.id}>{T("Mehr", "More")}</button>
                    <button type="button" className="btn small danger" disabled={!!job} onClick={() => { setRemoving(a.id); setMore(a.id); }}>{T("Deinstallieren", "Uninstall")}</button>
                  </div>
                  {job && job.log.length > 0 && <pre className="log">{job.log.slice(-4).join("\n")}</pre>}
                  {more === a.id && <AppMore key={`${a.id}-${removing === a.id}`} app={a} remove={removing === a.id} onClose={() => { setMore(null); setRemoving(null); }} />}
                </div>
              );
            })}
          </div>
          <h2>{T("Alle Apps", "All apps")}</h2>
        </section>
      )}

      <section className="apps store">
        {apps?.map((a) => {
          const job = busy(a.id);
          const update = a.installed && a.installed_version !== a.version;
          return (
            <div key={`${a.store}/${a.id}`} className="app">
              <div className="app-top">
                <AppIcon src={a.has_icon ? `/api/icons/store/${a.store}/${a.id}` : null} name={a.name} />
                <div className="app-name">
                  <b>{a.name}</b>
                  <span className="muted">
                    Version {a.version} · {a.store_name}
                  </span>
                </div>
              </div>
              <p className="tagline">{a.tagline}</p>
              {a.ports.length > 0 && <p className="muted small">Ports: {a.ports.join(", ")}</p>}
              <div className="app-actions">
                {job ? (
                  <span className="status starting">● {job.kind === "install" ? T("installiert …", "installing …") : T("arbeitet …", "working …")}</span>
                ) : a.installed && !update && statusOf(a.id) === "stopped" ? (
                  <button type="button" className="btn small primary" onClick={() => run(`/api/apps/${a.id}/start`)}>{T("Starten", "Start")}</button>
                ) : a.installed && !update ? (
                  <span className="status ok">● {T("installiert", "installed")}</span>
                ) : (
                  <button type="button" className="btn small primary" onClick={() => run(`/api/apps/${a.id}/install`)}>
                    {update ? T(`Auf ${a.version} aktualisieren`, `Update to ${a.version}`) : T("Installieren", "Install")}
                  </button>
                )}
                <button type="button" className="btn small" aria-expanded={detail === a.id} onClick={() => setDetail(detail === a.id ? null : a.id)}>
                  {T("Details", "Details")}
                </button>
              </div>
              {job && job.log.length > 0 && <pre className="log">{job.log.slice(-6).join("\n")}</pre>}
              {detail === a.id && <p className="description">{a.description}</p>}
            </div>
          );
        })}
        {apps && apps.length === 0 && <div className="empty">{T("Noch keine Apps geladen.", "No apps loaded yet.")}</div>}
      </section>

      <section className="card stack-sm">
        <h2>Stores</h2>
        <ul className="list">
          {stores?.map((s) => (
            <li key={s.url}>
              <div>
                <b>{s.loaded ? s.name : T("Noch nicht geladen", "Not loaded yet")}</b>
                <span className="muted small"> · {s.url}{s.loaded ? ` · ${s.apps} Apps` : ""}</span>
              </div>
              {s.id && (
                <button type="button" className="btn small" onClick={() => askThen(T(`Store „${s.name}“ entfernen? Installierte Apps laufen weiter.`, `Remove store "${s.name}"? Installed apps keep running.`), () => del(`/api/stores/${s.id}`).then(load))}>
                  {T("Entfernen", "Remove")}
                </button>
              )}
            </li>
          ))}
        </ul>
        <form className="row" onSubmit={addStore}>
          <label htmlFor="store-url" className="sr-only">{T("Adresse eines Stores", "Store address")}</label>
          <input id="store-url" type="url" placeholder="https://github.com/…/mein-store" value={url} onChange={(e) => setUrl(e.target.value)} required />
          <button type="submit" className="btn primary" disabled={!!storeJob}>
            {T("Store hinzufügen", "Add store")}
          </button>
        </form>
        <p className="hint">{T("Füge nur Stores hinzu, denen du vertraust. Apps laufen mit vollem Zugriff auf ihre Daten und das Netzwerk.", "Only add stores you trust. Apps run with full access to their data and the network.")}</p>
      </section>
    </div>
  );
}
