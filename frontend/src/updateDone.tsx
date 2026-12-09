import { useCallback, useEffect, useState } from "react";
import { get, post, UpdateResult } from "./api";
import { T } from "./i18n";
import { useJobs } from "./jobs";

// Nach einem Update: fragt, ob die Oberfläche neu geladen oder das Gerät neu gestartet werden muss.
// Das Ergebnis liegt im Gerät (unter /run) und verschwindet beim Neustart von selbst.

type State = { result: UpdateResult | null; running: string };

export function UpdateDone() {
  const { tick } = useJobs();
  const [st, setSt] = useState<State | null>(null);
  const [rebooting, setRebooting] = useState(false);

  const load = useCallback(() => get<State>("/api/updates/result").then(setSt).catch(() => {}), []);
  useEffect(() => {
    load();
  }, [tick, load]);

  const r = st?.result;
  const show = !!r && !r.acked;
  const restarting = !!r && r.kind === "os" && st?.running !== r.version;

  // Während CoinNodeOS nach dem Update neu startet, regelmäßig nachfragen
  useEffect(() => {
    if (!show || !restarting) return;
    const t = window.setInterval(load, 2000);
    return () => window.clearInterval(t);
  }, [show, restarting, load]);

  if (rebooting) {
    return (
      <Dialog title={T("Gerät startet neu", "Device is restarting")}>
        <p>{T("Die Apps werden sauber beendet und nach dem Start wieder gestartet. Die Seite lädt sich von selbst neu, sobald das Gerät wieder da ist (meist 1 bis 3 Minuten).", "The apps are shut down cleanly and started again after the restart. The page reloads by itself as soon as the device is back (usually 1 to 3 minutes).")}</p>
        <div className="bar indeterminate"><span /></div>
      </Dialog>
    );
  }
  if (!show || !r) return null;

  const ack = () => post("/api/updates/result/ack").catch(() => {});
  const reboot = async () => {
    await ack();
    setRebooting(true);
    await post("/api/system/reboot").catch(() => {});
    // warten, bis das Gerät weg war und wieder antwortet
    let gone = false;
    const t = window.setInterval(async () => {
      try {
        await get("/api/auth/state");
        if (gone) {
          window.clearInterval(t);
          location.reload();
        }
      } catch {
        gone = true;
      }
    }, 3000);
  };
  const what = r.kind === "os" ? T(`CoinNodeOS ${r.version}`, `CoinNodeOS ${r.version}`) : T("Die Systempakete", "The system packages");

  if (restarting) {
    return (
      <Dialog title={T("Update installiert", "Update installed")}>
        <p>{T(`${what} ist installiert. CoinNodeOS startet gerade neu, einen Moment …`, `${what} is installed. CoinNodeOS is restarting, one moment …`)}</p>
        <div className="bar indeterminate"><span /></div>
      </Dialog>
    );
  }
  if (r.reboot) {
    return (
      <Dialog title={T("Neustart nötig", "Restart required")}>
        <p>
          {T(
            `${what} ${r.kind === "os" ? "ist" : "sind"} installiert. Damit alle Änderungen wirken, muss das Gerät neu starten. Die Apps werden dabei sauber beendet und danach wieder gestartet.`,
            `${what} ${r.kind === "os" ? "is" : "are"} installed. The device must restart for all changes to take effect. The apps are shut down cleanly and started again afterwards.`,
          )}
        </p>
        <div className="row">
          <button type="button" className="btn primary" onClick={reboot}>{T("Jetzt neu starten", "Restart now")}</button>
          <button type="button" className="btn" onClick={() => ack().then(load)}>{T("Später", "Later")}</button>
        </div>
      </Dialog>
    );
  }
  if (r.kind === "os") {
    return (
      <Dialog title={T("Update fertig", "Update done")}>
        <p>{T(`${what} läuft. Ein Neustart des Geräts ist nicht nötig, es reicht, die Oberfläche neu zu laden.`, `${what} is running. No device restart is needed, reloading the interface is enough.`)}</p>
        <div className="row">
          <button type="button" className="btn primary" onClick={() => ack().then(() => location.reload())}>{T("Oberfläche neu laden", "Reload interface")}</button>
        </div>
      </Dialog>
    );
  }
  return (
    <Dialog title={T("Update fertig", "Update done")}>
      <p>{T("Die Systempakete sind aktuell. Ein Neustart ist nicht nötig.", "The system packages are up to date. No restart is needed.")}</p>
      <div className="row">
        <button type="button" className="btn primary" onClick={() => ack().then(load)}>OK</button>
      </div>
    </Dialog>
  );
}

/** Hinweis auf der Updates-Seite, wenn ein Neustart auf „Später“ verschoben wurde. */
export function useRebootPending() {
  const { tick } = useJobs();
  const [pending, setPending] = useState(false);
  useEffect(() => {
    get<State>("/api/updates/result").then((s) => setPending(!!s.result?.reboot && s.result.acked)).catch(() => {});
  }, [tick]);
  return pending;
}

function Dialog({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="modal-back">
      <div className="modal card stack-sm" role="dialog" aria-modal="true" aria-label={title}>
        <h2>{title}</h2>
        {children}
      </div>
    </div>
  );
}
