"""Reste entfernter Apps finden und löschen.

Zwei Arten von Resten:
1. Datenordner (z. B. die Blockchain) von Apps, die entfernt wurden, deren Daten aber behalten wurden.
   Gesucht wird nur in den Datenordnern, die CoinNodeOS selbst anlegt: <root>/app-data und
   <Laufwerk>/coinnodeos-app-data. Ein Ordner gilt als Rest, wenn keine installierte App ihn benutzt.
2. Programm-Abbilder (Docker-Images), die keine App mehr braucht. Docker löscht dabei nur Images,
   die von keinem Container verwendet werden, also auch nicht von gestoppten Apps.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from . import config, jobs, storage
from .i18n import L
from .run import run

ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,80}$")


class CleanupError(Exception):
    pass


def _roots() -> list[Path]:
    roots = [config.app_data_dir()]
    for uuid in sorted(config.load().get("drives", {})):
        try:
            if storage.is_mounted(uuid):
                roots.append(storage.mount_point(uuid) / "coinnodeos-app-data")
        except Exception:  # noqa: BLE001 - ein kaputtes Laufwerk soll die Liste nicht verhindern
            continue
    return roots


def _size(path: Path) -> int:
    total = 0
    for dirpath, _dirs, files in os.walk(path, onerror=lambda e: None):
        for f in files:
            try:
                total += os.lstat(os.path.join(dirpath, f)).st_size
            except OSError:
                pass
    return total


def _busy_ids() -> set[str]:
    return {j.get("target") for j in jobs.active()}


def app_name(app_id: str) -> str:
    """Lesbarer Name einer (entfernten) App statt der Kennung wie „ppc-solo-bitcoin“."""
    name = (config.load().get("removed_names") or {}).get(app_id)
    if name:
        return name
    try:
        from . import stores
        src = stores.find_app(app_id)
        if src:
            return stores.read_app(src, src.parent.name).get("name") or app_id
    except Exception:  # noqa: BLE001 - nur für die Anzeige
        pass
    from .coins import COINS
    if app_id in COINS:
        return f"{COINS[app_id]['name']} Solo Pool"
    return app_id


def leftovers(with_size: bool = True) -> list[dict]:
    """Datenordner ohne installierte App."""
    installed = config.load()["installed"]
    used = {os.path.realpath(r.get("data_dir")) for r in installed.values() if r.get("data_dir")}
    busy = _busy_ids()
    out = []
    for root in _roots():
        try:
            entries = sorted(root.iterdir())
        except OSError:
            continue
        for p in entries:
            name = p.name
            if not ID_RE.match(name) or not p.is_dir() or p.is_symlink():
                continue                                   # versteckte Arbeitsordner (.restore-…) und Fremdes auslassen
            if name in installed or name in busy or os.path.realpath(p) in used:
                continue
            out.append({"app_id": name, "name": app_name(name) if with_size else name, "path": str(p),
                        "size": _size(p) if with_size else None})
    return out


def delete_leftover(path: str, log=print) -> None:
    hit = next((x for x in leftovers(with_size=False) if x["path"] == path), None)
    if not hit:
        raise CleanupError(L("Dieser Ordner ist kein Rest einer entfernten App (mehr).", "This folder is not (or no longer) a leftover of a removed app."))
    log(L(f"Lösche {path}", f"Deleting {path}"))
    shutil.rmtree(path)
    log(L("Gelöscht", "Deleted"))


def docker_reclaimable() -> int | None:
    """Wie viel Platz ungenutzte Images belegen (Bytes), laut docker system df."""
    r = run(["docker", "system", "df", "--format", "{{.Type}}\t{{.Reclaimable}}"], timeout=60)
    if not r.ok:
        return None
    for line in r.out.splitlines():
        typ, _, rec = line.partition("\t")
        if typ.strip() == "Images":
            return parse_size(rec.split("(")[0].strip())
    return None


_UNITS = {"B": 1, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12, "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4}


def parse_size(s: str) -> int | None:
    m = re.match(r"^([\d.]+)\s*([KMGT]?i?B)$", s.strip(), re.I)
    if not m:
        return None
    return int(float(m.group(1)) * _UNITS[m.group(2).upper()])


def prune_images(log=print) -> None:
    log(L("Entferne Programm-Abbilder, die keine App mehr braucht", "Removing program images no app needs any more"))
    r = run(["docker", "image", "prune", "-a", "-f"], timeout=1800)
    log(r.out.strip().splitlines()[-1] if r.out.strip() else "")
    if not r.ok:
        raise CleanupError(L(f"Aufräumen fehlgeschlagen: {(r.err or r.out).strip()[-300:]}", f"Clean-up failed: {(r.err or r.out).strip()[-300:]}"))
    run(["docker", "builder", "prune", "-f"], timeout=600)
    log(L("Fertig", "Done"))
