"""Node-Backup auf ein externes Laufwerk und Wiederherstellung auf einem anderen CoinNodeOS.

Ein Backup liegt auf dem Laufwerk unter coinnodeos-backups/:
  <name>.json          Beschreibung (App, Version, Store, Größe, Teile)
  <name>.tar.000 …     Archiv mit app/ (Manifest, Compose-Datei, Symbol) und data/ (alle Daten der App)

Das Archiv wird in Teile von höchstens 3,9 GB geteilt, wenn das Laufwerk FAT32 nutzt (dort sind Dateien auf 4 GB
begrenzt). Die Beschreibung wird erst geschrieben, wenn das Archiv fertig ist: halbe Backups tauchen nie in der Liste auf.
Während der Sicherung ist die App gestoppt, damit die Datenbank der Node in einem sauberen Zustand ist.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import socket
import tarfile
import time
from pathlib import Path

from .i18n import L
from . import VERSION, apps, config, storage, stores

DIR = "coinnodeos-backups"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,120}$")
FAT_PART = 3_900_000_000
NO_SPLIT = 1 << 62


class BackupError(Exception):
    pass


class SplitWriter(io.RawIOBase):
    """Schreibt fortlaufend in base.000, base.001, … mit höchstens part_size Bytes pro Datei.

    Alle SYNC_BYTES wird wirklich aufs Laufwerk geschrieben (fdatasync). Sonst landet viel im Zwischenspeicher:
    die Anzeige stünde schnell bei 100 %, und am Ende hinge die Sicherung lange, ohne dass man sieht, warum.
    """

    SYNC_BYTES = 128 * 1024 * 1024

    def __init__(self, base: Path, part_size: int, progress=None):
        self.base, self.part_size, self.progress = base, part_size, progress
        self.parts: list[str] = []
        self.written = 0
        self._f = None
        self._in_part = 0
        self._unsynced = 0

    def _next(self):
        if self._f:
            self._f.flush()
            os.fsync(self._f.fileno())
            self._f.close()
        name = f"{self.base.name}.{len(self.parts):03d}"
        self.parts.append(name)
        self._f = open(self.base.parent / name, "wb")
        self._in_part = 0

    def writable(self):
        return True

    def write(self, b):
        mv = memoryview(b)
        n = 0
        while n < len(mv):
            if self._f is None or self._in_part >= self.part_size:
                self._next()
            k = min(len(mv) - n, self.part_size - self._in_part)
            self._f.write(mv[n:n + k])
            self._in_part += k
            self._unsynced += k
            n += k
            if self._unsynced >= self.SYNC_BYTES:
                self._f.flush()
                os.fdatasync(self._f.fileno())
                self._unsynced = 0
        self.written += n
        if self.progress:
            self.progress(self.written)
        return n

    def close(self):
        if self._f:
            self._f.flush()
            os.fsync(self._f.fileno())
            self._f.close()
            self._f = None
        super().close()


class SplitReader(io.RawIOBase):
    def __init__(self, folder: Path, parts: list[str], progress=None):
        self.folder, self.parts, self.progress = folder, list(parts), progress
        self.read_bytes = 0
        self._f = None
        self._i = 0

    def readable(self):
        return True

    def readinto(self, b):
        while True:
            if self._f is None:
                if self._i >= len(self.parts):
                    return 0
                p = self.folder / self.parts[self._i]
                if not p.is_file():
                    raise BackupError(L(f"Teil {self.parts[self._i]} fehlt.", f"Part {self.parts[self._i]} is missing."))
                self._f = open(p, "rb")
                self._i += 1
            n = self._f.readinto(b)
            if n:
                self.read_bytes += n
                if self.progress:
                    self.progress(self.read_bytes)
                return n
            self._f.close()
            self._f = None

    def close(self):
        if self._f:
            self._f.close()
        super().close()


def _throttled(log, total: int, verb: str):
    state = {"t": 0.0}
    prog = getattr(log, "progress", None)

    def report(done: int):
        if prog and total:
            prog(min(99, 100 * done / total))         # 100 % erst, wenn wirklich alles fertig ist
        now = time.time()
        if now - state["t"] >= 5 or done >= total:
            state["t"] = now
            pct = 100 * done / total if total else 100
            log(L(f"{verb}: {done/1e9:.1f} von {total/1e9:.1f} GB ({pct:.0f} %)", f"{verb}: {done/1e9:.1f} of {total/1e9:.1f} GB ({pct:.0f} %)"))
    return report


def _backup_dir(uuid: str) -> Path:
    if not storage.is_mounted(uuid):
        raise BackupError(L("Das Laufwerk ist nicht eingebunden.", "The drive is not mounted."))
    return storage.mount_point(uuid) / DIR


def create(app_id: str, uuid: str, log=print) -> dict:
    inst = config.load()["installed"].get(app_id)
    if not inst:
        raise BackupError(L("Die App ist nicht installiert.", "The app is not installed."))
    if apps.drive_missing(app_id):
        raise BackupError(L("Das Laufwerk mit den Daten dieser App fehlt.", "The drive with this app's data is missing."))
    _disk, part = storage.find_partition(uuid)
    data_dir = apps.data_path(app_id)
    app_dir = apps.app_path(app_id)
    target = _backup_dir(uuid)
    if str(data_dir).startswith(str(storage.mount_point(uuid)) + "/"):
        log(L("Hinweis: Die Daten der App liegen auf demselben Laufwerk wie das Backup.", "Note: the app's data is on the same drive as the backup."))
    data_bytes = apps.dir_size(data_dir)
    free = shutil.disk_usage(storage.mount_point(uuid)).free
    if data_bytes * 1.02 + 50_000_000 > free:
        raise BackupError(L(f"Nicht genug Platz auf dem Laufwerk: gebraucht etwa {data_bytes/1e9:.1f} GB, frei {free/1e9:.1f} GB.", f"Not enough space on the drive: needs about {data_bytes/1e9:.1f} GB, free {free/1e9:.1f} GB."))
    target.mkdir(parents=True, exist_ok=True)
    name = f"{app_id}-{inst.get('version') or 'x'}-{time.strftime('%Y%m%d-%H%M')}".lower()
    name = re.sub(r"[^a-z0-9.-]", "-", name)
    split = FAT_PART if part["fstype"] in ("vfat",) else NO_SPLIT

    was_running = apps.is_running(app_id)
    if was_running:
        log(L("Stoppe die App, damit die Daten in einem sauberen Zustand gesichert werden (eine Node braucht dafür bis zu 5 Minuten)", "Stopping the app so the data is saved in a clean state (a node can take up to 5 minutes)"))
        apps.stop(app_id, log)
    writer = SplitWriter(target / f"{name}.tar", split, _throttled(log, data_bytes, L("Gesichert", "Saved")))
    ok = False
    try:
        with tarfile.open(fileobj=writer, mode="w|", format=tarfile.PAX_FORMAT) as tar:
            tar.add(str(app_dir), arcname="app")
            tar.add(str(data_dir), arcname="data")
        log(L("Schreibe die letzten Daten auf das Laufwerk …", "Writing the last data to the drive …"))
        writer.close()
        store_url = None
        for s in stores.list_stores():
            if s["id"] == inst.get("store"):
                store_url = s["url"]
        manifest = {
            "format": 1, "name": name, "app_id": app_id, "app_name": inst.get("name"), "version": inst.get("version"),
            "store_id": inst.get("store"), "store_url": store_url, "created": int(time.time()),
            "hostname": socket.gethostname(), "coinnodeos": VERSION, "data_bytes": data_bytes,
            "archive_bytes": writer.written, "parts": writer.parts,
        }
        tmp = target / f".{name}.json.tmp"
        tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, target / f"{name}.json")
        os.sync()
        ok = True
        log(L(f"Backup fertig: {name} ({writer.written/1e9:.1f} GB)", f"Backup done: {name} ({writer.written/1e9:.1f} GB)"))
        return {**manifest, "drive": uuid}
    finally:
        if not writer.closed:
            writer.close()
        if not ok:
            for p in writer.parts:
                (target / p).unlink(missing_ok=True)
        if was_running:
            log(L("Starte die App wieder", "Starting the app again"))
            try:
                apps.start(app_id, log)
            except apps.AppError as e:
                log(L(f"Neustart fehlgeschlagen: {e}", f"Restart failed: {e}"))


def list_backups() -> list[dict]:
    out = []
    for uuid, _d in config.load().get("drives", {}).items():
        if not storage.is_mounted(uuid):
            continue
        folder = storage.mount_point(uuid) / DIR
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.json"), reverse=True):
            try:
                m = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if m.get("format") != 1 or not NAME_RE.match(str(m.get("name", ""))):
                continue
            complete = all((folder / p).is_file() for p in m.get("parts", []))
            out.append({**m, "drive": uuid, "complete": complete})
    return out


def _load(uuid: str, name: str) -> tuple[Path, dict]:
    if not NAME_RE.match(name):
        raise BackupError(L("Ungültiger Name.", "Invalid name."))
    folder = _backup_dir(uuid)
    try:
        m = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise BackupError(L("Backup nicht gefunden.", "Backup not found.")) from e
    if m.get("format") != 1 or not stores.ID_RE.match(str(m.get("app_id", ""))):
        raise BackupError(L("Unbekanntes Backup-Format.", "Unknown backup format."))
    for p in m.get("parts", []):
        if not re.match(r"^[a-z0-9.-]+\.tar\.\d{3}$", p) or not (folder / p).is_file():
            raise BackupError(L(f"Teil {p} fehlt oder ist ungültig.", f"Part {p} is missing or invalid."))
    return folder, m


def delete(uuid: str, name: str) -> None:
    folder, m = _load(uuid, name)
    for p in m["parts"]:
        (folder / p).unlink(missing_ok=True)
    (folder / f"{name}.json").unlink(missing_ok=True)


def _filter(member: tarfile.TarInfo, path: str):
    """Sicheres Entpacken (keine Pfade außerhalb, keine Geräte), Besitzer aber wie im Archiv (Apps laufen als 1000)."""
    if not (member.name == "app" or member.name == "data" or member.name.startswith(("app/", "data/"))):
        return None
    data_filter = getattr(tarfile, "data_filter", None)
    if data_filter is None:
        raise BackupError(L("Diese Python-Version kann Archive nicht sicher entpacken.", "This Python version cannot unpack archives safely."))
    safe = data_filter(member, path)
    if safe is None:
        return None
    return safe.replace(uid=member.uid, gid=member.gid, uname=member.uname, gname=member.gname, deep=False)


def restore(uuid: str, name: str, log=print) -> None:
    folder, m = _load(uuid, name)
    app_id = m["app_id"]
    if app_id in config.load()["installed"]:
        raise BackupError(L(f"{m.get('app_name') or app_id} ist hier schon installiert. Entferne die App zuerst (die Daten mit löschen).", f"{m.get('app_name') or app_id} is already installed here. Remove the app first (including its data)."))
    if m.get("store_url") and stores.valid_url(m["store_url"]) and m["store_url"] not in config.load()["stores"]:
        log(L(f"Trage den Store {m['store_url']} ein", f"Adding the store {m['store_url']}"))
        try:
            stores.add(m["store_url"], log)
        except stores.StoreError as e:
            log(L(f"Store konnte nicht geladen werden ({e}). Die App wird trotzdem aus dem Backup eingerichtet.", f"The store could not be loaded ({e}). The app is set up from the backup anyway."))
    data_dir = apps.default_data_path(app_id)
    if data_dir.exists() and any(data_dir.iterdir()):
        raise BackupError(L(f"Im Datenordner {data_dir} liegen schon Daten. Lösche sie zuerst.", f"The data folder {data_dir} already contains data. Delete it first."))
    data_dir.parent.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(data_dir.parent).free
    if m.get("data_bytes", 0) * 1.02 > free:
        raise BackupError(L(f"Nicht genug Platz: gebraucht {m['data_bytes']/1e9:.1f} GB, frei {free/1e9:.1f} GB.", f"Not enough space: needs {m['data_bytes']/1e9:.1f} GB, free {free/1e9:.1f} GB."))
    work = data_dir.parent / f".restore-{app_id}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    reader = SplitReader(folder, m["parts"], _throttled(log, int(m.get("archive_bytes") or 1), L("Wiederhergestellt", "Restored")))
    try:
        with tarfile.open(fileobj=reader, mode="r|") as tar:
            tar.extractall(path=work, filter=_filter)
        if not (work / "app" / "docker-compose.yml").is_file() or not (work / "data").is_dir():
            raise BackupError(L("Das Archiv ist unvollständig.", "The archive is incomplete."))
        os.chmod(work / "data", 0o755)
        if data_dir.exists():
            data_dir.rmdir()
        (work / "data").rename(data_dir)
        dest = apps.app_path(app_id)
        shutil.rmtree(dest, ignore_errors=True)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(work / "app", dest)
    finally:
        reader.close()
        shutil.rmtree(work, ignore_errors=True)

    try:
        info = stores.read_app(apps.app_path(app_id), m.get("store_id"))
    except stores.StoreError:
        info = {"name": m.get("app_name") or app_id, "version": m.get("version"), "port": None, "ports": []}

    def rec(d):
        d["installed"][app_id] = {"store": m.get("store_id"), "version": m.get("version"), "name": info.get("name"),
                                  "port": info.get("port"), "ports": info.get("ports", []), "installed_at": int(time.time()),
                                  "data_dir": str(data_dir), "restored_from": m["name"]}
    conflicts = apps.port_conflicts(app_id, info.get("ports", []))
    config.update(rec)
    if conflicts:
        log(L("Nicht gestartet, Port belegt: ", "Not started, port in use: ") + "; ".join(conflicts))
        return
    log(L("Lade die Programme der App und starte sie", "Downloading the app's programs and starting it"))
    apps._compose(app_id, "pull", log=log)
    apps._compose(app_id, "up", "-d", "--remove-orphans", log=log)
    log(L("Fertig. Die Node macht dort weiter, wo das Backup aufgehört hat.", "Done. The node continues where the backup left off."))
