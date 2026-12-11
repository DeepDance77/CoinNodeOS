"""Kiosk: Die Oberfläche erscheint direkt am angeschlossenen Monitor (cage + cog, ohne Desktop).

Der Dienst coinnodeos-kiosk startet nur, wenn ein Monitor angeschlossen ist, und läuft nur, wenn er eingeschaltet
wurde. Ab Werk ist er aus, damit der Arbeitsspeicher den Nodes bleibt.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from .i18n import L
from .run import run

SERVICE = "coinnodeos-kiosk.service"
DRM = Path("/sys/class/drm")


class KioskError(Exception):
    pass


def monitors() -> list[str]:
    out = []
    for p in sorted(DRM.glob("card*-*")):
        try:
            if (p / "status").read_text().strip() == "connected":
                out.append(p.name.split("-", 1)[1])
        except OSError:
            continue
    return out


def status() -> dict:
    installed = Path("/usr/bin/cage").exists() and (Path("/usr/bin/cog").exists() or Path("/usr/bin/cog-launcher").exists())
    enabled = run(["systemctl", "is-enabled", SERVICE], timeout=10).out.strip() == "enabled"
    active = run(["systemctl", "is-active", SERVICE], timeout=10).out.strip() == "active"
    mem = None
    r = run(["systemctl", "show", SERVICE, "-p", "MemoryCurrent", "--value"], timeout=10)
    if r.ok and r.out.strip().isdigit():
        mem = int(r.out.strip())
    return {"installed": installed, "enabled": enabled, "active": active, "monitors": monitors(), "memory": mem}


def set_enabled(on: bool) -> dict:
    if on and not status()["installed"]:
        raise KioskError(L("Der Kiosk ist in diesem Image nicht enthalten.", "The kiosk is not included in this image."))
    # Starten ohne zu warten: Der Kiosk wartet selbst auf die Oberfläche, die Anfrage soll nicht hängen.
    cmd = ["systemctl", "enable", SERVICE] if on else ["systemctl", "disable", "--now", SERVICE]
    r = run(cmd, timeout=60)
    if r.ok and on:
        r = run(["systemctl", "start", "--no-block", SERVICE], timeout=30)
    if not r.ok:
        raise KioskError(L("Kiosk ließ sich nicht umschalten: ", "Could not switch the kiosk: ") + (r.err or r.out).strip()[:200])
    if not on:
        run(["systemctl", "start", "getty@tty1.service"], timeout=30)
    return status()


# Wächter: Die Kiosk-Seite meldet sich alle 15 Sekunden. Hat eine fremde Seite die Oberfläche ersetzt (eine App,
# die sich nicht ins Fenster einsperren ließ), bleibt die Meldung aus. Dann startet der Kiosk nach einer Minute
# neu und zeigt wieder CoinNodeOS.
WATCH_SECONDS = 60
_last_alive = 0.0
_missing_since: float | None = None


def alive() -> None:
    global _last_alive, _missing_since
    _last_alive = time.time()
    _missing_since = None


def _active() -> bool:
    return run(["systemctl", "is-active", "--quiet", SERVICE], timeout=10).ok


def watch_once(now: float | None = None) -> bool:
    """Ein Durchgang des Wächters. True, wenn der Kiosk neu gestartet wurde."""
    global _missing_since
    now = now or time.time()
    if not monitors() or not _active():
        _missing_since = None
        return False
    if now - _last_alive < WATCH_SECONDS:
        return False
    if _missing_since is None:      # erst ab jetzt zählen (z. B. gerade gestartet)
        _missing_since = now
        return False
    if now - _missing_since < WATCH_SECONDS:
        return False
    print("<4>Kiosk: Oberfläche meldet sich nicht mehr, starte den Kiosk neu", flush=True)
    run(["systemctl", "restart", "--no-block", SERVICE], timeout=15)
    _missing_since = None
    alive()   # Zeit zum Starten geben
    return True


def start_watchdog() -> None:
    def loop():
        while True:
            time.sleep(15)
            try:
                watch_once()
            except Exception as e:  # der Wächter darf nie den Dienst stören
                print(f"Kiosk-Wächter: {e}", flush=True)

    threading.Thread(target=loop, name="kiosk-watchdog", daemon=True).start()
