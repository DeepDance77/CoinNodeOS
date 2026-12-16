import { askThen } from "../ask";
import { FormEvent, useEffect, useState } from "react";
import { CatalogApp, del, get, Store as StoreT } from "../api";
import { useJobs } from "../jobs";
import { T } from "../i18n";
import { AppIcon } from "./parts";

export function Store() {
  const { run, busy, tick } = useJobs();
  const [stores, setStores] = useState<StoreT[] | null>(null);
  const [apps, setApps] = useState<CatalogApp[] | null>(null);
  const [url, setUrl] = useState("");
  const [detail, setDetail] = useState<string | null>(null);

  const load = () => {
    get<StoreT[]>("/api/stores").then(setStores).catch(() => {});
    get<CatalogApp[]>("/api/catalog").then(setApps).catch(() => {});
  };
  useEffect(load, [tick]);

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
