"""Diagnose zum Kopieren in den Discord-Support: Version, Gerät, Auslastung, Apps, Laufwerke, letzte Fehler.

Enthält keine Passwörter, keine Schlüssel, keine Auszahlungsadressen und keine Tailscale-Namen.
"""
from __future__ import annotations

import re
import time

from . import VERSION, apps, config, kiosk, storage, system
from .run import run

SECRET_RE = re.compile(r"(password|passwort|token|secret|key|psk)\s*[=:]\s*\S+", re.I)
TS_RE = re.compile(r"\b100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b|[a-z0-9-]+\.ts\.net", re.I)


def _clean(text: str) -> str:
    return TS_RE.sub("[tailscale]", SECRET_RE.sub(r"\1=[entfernt]", text))


def report() -> str:
    s = system.snapshot()
    lines = [f"CoinNodeOS {VERSION} · {s['model']} · {time.strftime('%Y-%m-%d %H:%M %Z')}",
             f"Uptime {s['uptime_s']} s · Load {s['load']} · CPU {s['cpu']['total']} % · "
             f"RAM {s['memory']['used'] // 1_000_000}/{s['memory']['total'] // 1_000_000} MB · Temp {s['temperature_c'] if s['temperature_c'] is not None else '-'} °C",
             f"Drosselung: {s['throttled']}" if s["throttled"] else "Drosselung: (kein Pi)"]
    for d in s["disks"]:
        lines.append(f"Disk {d['path']}: {d['used'] // 1_000_000_000}/{d['total'] // 1_000_000_000} GB")
    lines.append("")
    r = run(["systemctl", "is-active", "coinnodeos-apps.service"], timeout=10)
    lines.append(f"Apps-Dienst (sauberes Herunterfahren): {r.out.strip() or 'unbekannt'}")
    lines.append("Apps:")
    for a in apps.installed(with_status=True):
        mem = f"{a['mem'] // 1_000_000} MB" if a.get("mem") else "-"
        auto = "startet beim Hochfahren" if a.get("autostart", True) else "bleibt beim Hochfahren aus"
        lines.append(f"  {a['id']} {a.get('version')} · {a['status']} · {auto} · RAM {mem} · Ports {a.get('ports')}")
    r = run(["journalctl", "-u", "coinnodeos-apps", "-b", "-n", "25", "--no-pager", "-o", "cat"], timeout=15)
    if r.ok and r.out.strip():
        lines.append("Apps-Dienst beim letzten Hochfahren:")
        lines.extend("  " + l for l in r.out.strip().splitlines()[-25:])
    lines.append("Stores: " + ", ".join(config.load()["stores"]))
    try:
        lines.append("")
        lines.append("Laufwerke:")
        for d in storage.drives():
            parts = ", ".join(f"{p['fstype']} {p['size'] // 1_000_000_000} GB{' eingebunden' if p['mountpoint'] else ''}" for p in d["partitions"])
            lines.append(f"  {d['path']} {d['model']} {'(System)' if d['system'] else ''}: {parts}")
    except storage.StorageError as e:
        lines.append(f"  Fehler: {e}")
    r = run(["journalctl", "-u", "coinnoded", "-p", "warning", "-n", "30", "--no-pager", "-o", "short-iso"], timeout=15)
    if r.ok and r.out.strip():
        lines += ["", "Letzte Warnungen von coinnoded:", r.out.strip()[-6000:]]
    if kiosk.status().get("enabled"):
        r = run(["journalctl", "-u", "coinnodeos-kiosk", "-b", "-n", "40", "--no-pager", "-o", "short-iso"], timeout=15)
        if r.ok and r.out.strip():
            lines += ["", "Kiosk (letzte Meldungen):", r.out.strip()[-6000:]]
    r = run(["systemctl", "--failed", "--no-legend", "--plain"], timeout=10)
    if r.ok and r.out.strip():
        lines += ["", "Fehlgeschlagene Dienste:", r.out.strip()]
    return _clean("\n".join(str(x) for x in lines))
