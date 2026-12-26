"""Apps beim Hochfahren starten und beim Herunterfahren sauber beenden.

Läuft als eigener Dienst (coinnodeos-apps.service) nach Docker. Beim Herunterfahren beendet systemd ihn vor Docker,
so bekommt jede App genug Zeit, ihre Daten zu schreiben.
Aufruf: python -m coinnoded.boot start | stop
"""
from __future__ import annotations

import sys
import threading
import time

from . import apps, config, storage

DRIVE_WAIT = 120   # Sekunden, die beim Start auf Laufwerke gewartet wird


def _log(msg: str) -> None:
    print(msg, flush=True)


def _migrate() -> None:
    """Ältere Installationen kennen „autostart“ noch nicht: übernehmen, ob die App gerade läuft."""
    for app_id, rec in config.load()["installed"].items():
        if "autostart" not in rec:
            apps.set_autostart(app_id, apps.is_running(app_id))


LOOP_WAIT = 90     # Sekunden, nach denen eine App, die immer wieder abstürzt, angehalten wird


def _keep_stopped(log) -> None:
    """Von Hand gestoppte Apps bleiben aus, auch wenn Docker einen ihrer Container von selbst gestartet hat."""
    for app_id, rec in config.load()["installed"].items():
        if rec.get("autostart", True) or not (apps.app_path(app_id) / apps.COMPOSE_FILE).exists():
            continue
        try:
            if apps.status(app_id) in ("running", "starting", "partial", "restarting"):
                apps._compose(app_id, "stop", "-t", str(apps.STOP_SECONDS), timeout=apps.STOP_SECONDS + 120, log=log)
                log(f"{app_id}: war gestoppt und bleibt aus")
        except Exception as e:  # noqa: BLE001
            log(f"{app_id}: Anhalten fehlgeschlagen: {e}")


def _settle(app_id: str, log, wait: int) -> None:
    """Steckt eine App nach dem Start in einer Schleife (stürzt ab, startet neu, stürzt ab …), wird sie angehalten,
    statt endlos weiterzulaufen. Beim nächsten Hochfahren wird sie wieder einmal versucht."""
    end = time.time() + wait
    while time.time() < end:
        if apps.status(app_id) != "restarting":
            return
        time.sleep(5)
    if apps.status(app_id) == "restarting":
        apps._compose(app_id, "stop", "-t", "60", timeout=300, log=log)
        log(f"{app_id}: startet nicht sauber (Neustart-Schleife), angehalten. Logs unter Start → Mehr → Logs.")


def start_all(log=_log) -> None:
    storage.mount_known(log=log)
    _migrate()
    _keep_stopped(log)
    wanted = [a for a, r in config.load()["installed"].items() if r.get("autostart", True)]
    end = time.time() + DRIVE_WAIT
    while time.time() < end and any(apps.drive_missing(a) for a in wanted):
        time.sleep(3)
        storage.mount_known(log=lambda *_: None)
    for app_id in wanted:
        if apps.drive_missing(app_id):
            log(f"{app_id}: Laufwerk fehlt, App bleibt aus")
            continue
        try:
            apps._compose(app_id, "up", "-d", timeout=900, log=log)
            # Hängt ein Container noch (z. B. weil er vor dem Laufwerk gestartet ist), einmal neu starten
            time.sleep(5)
            if apps.status(app_id) in ("restarting", "partial", "stopped"):
                log(f"{app_id}: starte neu")
                apps._compose(app_id, "restart", timeout=900, log=log)
                _settle(app_id, log, LOOP_WAIT)
            log(f"{app_id}: gestartet")
        except Exception as e:  # eine App darf die anderen nicht aufhalten
            log(f"{app_id}: Start fehlgeschlagen: {e}")


def stop_all(log=_log) -> None:
    """Alle Apps gleichzeitig beenden, jede mit genug Zeit zum Speichern. Merkt sich nichts um (autostart bleibt)."""
    def one(app_id: str) -> None:
        try:
            apps._compose(app_id, "stop", "-t", str(apps.STOP_SECONDS), timeout=apps.STOP_SECONDS + 120, log=log)
            log(f"{app_id}: sauber beendet")
        except Exception as e:
            log(f"{app_id}: Beenden fehlgeschlagen: {e}")

    threads = [threading.Thread(target=one, args=(a,)) for a in config.load()["installed"]
               if (apps.app_path(a) / apps.COMPOSE_FILE).exists()]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "start":
        start_all()
    elif cmd == "stop":
        stop_all()
    else:
        sys.exit("Aufruf: python -m coinnoded.boot start|stop")
