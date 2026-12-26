"""Installierte Apps: anlegen, starten, stoppen, entfernen, Status.

Jede App läuft als eigenes Docker-Compose-Projekt mit dem Namen der App-ID. Den Umbrel-Dienst `app_proxy`
entfernt CoinNodeOS aus der Compose-Datei: Er ist dort nur ein Platzhalter für den Umbrel-Proxy. Das Dashboard
einer App öffnet CoinNodeOS direkt über <IP>:<Port>.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import time
from pathlib import Path

import yaml

from . import config, stores
from .i18n import L
from .run import run

COMPOSE_FILE = "docker-compose.yml"


class AppError(Exception):
    pass


def _check_id(app_id: str) -> None:
    if not stores.ID_RE.match(app_id):
        raise AppError(L("Ungültige App-ID.", "Invalid app ID."))


def app_path(app_id: str) -> Path:
    _check_id(app_id)
    return config.apps_dir() / app_id


def default_data_path(app_id: str) -> Path:
    _check_id(app_id)
    root = config.load().get("app_data_drive")
    if root:
        from . import storage
        if not storage.is_mounted(root):
            raise AppError(L("Das Laufwerk für App-Daten ist nicht eingebunden. Schließe es an oder ändere den Speicherort.", "The drive for app data is not mounted. Connect it or change the storage location."))
        return storage.mount_point(root) / "coinnodeos-app-data" / app_id
    return config.app_data_dir() / app_id


def data_path(app_id: str) -> Path:
    """Datenordner einer App. Installierte Apps merken sich ihren Ordner (er kann auf einem externen Laufwerk liegen)."""
    _check_id(app_id)
    rec = config.load()["installed"].get(app_id) or {}
    if rec.get("data_dir"):
        return Path(rec["data_dir"])
    return default_data_path(app_id)


def drive_missing(app_id: str) -> bool:
    """True, wenn die Daten der App auf einem Laufwerk liegen, das gerade nicht eingebunden ist."""
    d = str(data_path(app_id))
    from . import storage
    base = str(storage.MOUNT_BASE) + "/"
    if not d.startswith(base):
        return False
    uuid = d[len(base):].split("/", 1)[0]
    return not storage.is_mounted(uuid)


def compose_env(app_id: str) -> dict:
    host = socket.gethostname()
    env = dict(os.environ)
    env.update({
        "APP_ID": app_id,
        "APP_DATA_DIR": str(data_path(app_id)),
        "DEVICE_HOSTNAME": host,
        "DEVICE_DOMAIN_NAME": f"{host}.local",
    })
    return env


def compose_cmd(app_id: str, *args: str) -> list[str]:
    p = app_path(app_id)
    return ["docker", "compose", "--project-name", app_id, "--project-directory", str(p), "-f", str(p / COMPOSE_FILE), *args]


def _compose(app_id: str, *args: str, timeout: float = 1800, log=print) -> None:
    r = run(compose_cmd(app_id, *args), timeout=timeout, env=compose_env(app_id))
    log(r.out)
    log(r.err)
    if not r.ok:
        raise AppError(L(f"docker compose {' '.join(args)} ist fehlgeschlagen: {(r.err or r.out).strip()[-400:]}", f"docker compose {' '.join(args)} failed: {(r.err or r.out).strip()[-400:]}"))


def prepare_compose(src: Path) -> str:
    """Liest die Compose-Datei des Stores und entfernt den Dienst app_proxy samt Verweisen darauf."""
    data = yaml.safe_load(src.read_text(encoding="utf-8"))
    services = data.get("services") or {}
    services.pop("app_proxy", None)
    for svc in services.values():
        dep = (svc or {}).get("depends_on")
        if isinstance(dep, list) and "app_proxy" in dep:
            dep.remove("app_proxy")
        elif isinstance(dep, dict):
            dep.pop("app_proxy", None)
    data.pop("version", None)
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def port_conflicts(app_id: str, ports: list[int]) -> list[str]:
    out = []
    for other in installed():
        if other["id"] == app_id:
            continue
        clash = sorted(set(ports) & set(other.get("ports", [])))
        if clash:
            out.append(f"{other['name']} nutzt schon Port {', '.join(map(str, clash))}")
    return out


def install(app_id: str, log=print) -> None:
    """Installiert oder aktualisiert eine App aus dem Store. Die Daten der App bleiben dabei erhalten."""
    src = stores.find_app(app_id)
    if not src:
        raise AppError(L("Die App ist in keinem eingetragenen Store.", "The app is not in any added store."))
    info = stores.read_app(src, src.parent.name)
    conflicts = port_conflicts(app_id, info["ports"])
    if conflicts:
        raise AppError(L("Port belegt: ", "Port in use: ") + "; ".join(conflicts) + L(". Stoppe oder entferne die andere App zuerst.", ". Stop or remove the other app first."))
    dest = app_path(app_id)
    staging = dest.with_name(dest.name + ".new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    for name in ("umbrel-app.yml", "icon.svg"):
        if (src / name).exists():
            shutil.copy2(src / name, staging / name)
    (staging / COMPOSE_FILE).write_text(prepare_compose(src / COMPOSE_FILE), encoding="utf-8")
    ddir = data_path(app_id)
    if drive_missing(app_id):
        raise AppError(L("Das Laufwerk mit den Daten dieser App ist nicht eingebunden.", "The drive with this app's data is not mounted."))
    ddir.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    staging.rename(dest)
    log(L(f"{info['name']} {info['version']}: lade Programme herunter, das kann einige Minuten dauern", f"{info['name']} {info['version']}: downloading programs, this can take a few minutes"))
    _compose(app_id, "pull", log=log)
    log(L("Starte die App", "Starting the app"))
    _compose(app_id, "up", "-d", "--remove-orphans", log=log)

    def rec(d):
        d["installed"][app_id] = {"store": info["store"], "version": info["version"], "name": info["name"],
                                  "port": info["port"], "ports": info["ports"], "installed_at": int(time.time()),
                                  "data_dir": str(ddir), "autostart": True}
    config.update(rec)
    log(L("Fertig", "Done"))


def uninstall(app_id: str, remove_data: bool, log=print) -> None:
    if app_id not in config.load()["installed"]:
        raise AppError(L("Die App ist nicht installiert.", "The app is not installed."))
    images: list[str] = []
    ddir = data_path(app_id)
    if (app_path(app_id) / COMPOSE_FILE).exists():
        r = run(compose_cmd(app_id, "config", "--images"), timeout=60, env=compose_env(app_id))
        images = [x.strip() for x in r.out.splitlines() if x.strip()] if r.ok else []
        _compose(app_id, "down", "--remove-orphans", *(["--volumes"] if remove_data else []), timeout=600, log=log)
    shutil.rmtree(app_path(app_id), ignore_errors=True)
    # Programm-Abbilder der App löschen, damit der Platz frei wird. Braucht eine andere App dasselbe Abbild,
    # lehnt Docker das Löschen ab und es bleibt einfach liegen.
    freed = 0
    for img in images:
        if run(["docker", "image", "rm", img], timeout=300).ok:
            freed += 1
    if freed:
        log(L(f"{freed} Programm-Abbild(er) gelöscht", f"Deleted {freed} program image(s)"))
    if remove_data:
        log(L("Lösche die Daten der App", "Deleting the app's data"))
        shutil.rmtree(ddir, ignore_errors=True)
    else:
        log(L(f"Daten bleiben erhalten in {ddir}. Löschen kannst du sie später unter Speicher & Backup → Reste von Apps.",
              f"Data is kept in {ddir}. You can delete it later under Storage & Backup → App leftovers."))
    def rec(d):
        gone = d["installed"].pop(app_id, None) or {}
        names = d.setdefault("removed_names", {})
        if remove_data:
            names.pop(app_id, None)
        elif gone.get("name"):
            names[app_id] = gone["name"]          # damit „Reste von Apps“ den Namen statt der Kennung zeigt
    config.update(rec)
    log(L("Entfernt", "Removed"))


def start(app_id: str, log=print) -> None:
    _require(app_id)
    if drive_missing(app_id):
        raise AppError(L("Das Laufwerk mit den Daten dieser App ist nicht eingebunden.", "The drive with this app's data is not mounted."))
    _compose(app_id, "up", "-d", log=log)
    set_autostart(app_id, True)


# Nodes brauchen beim Beenden Zeit, um ihre Datenbank sauber zu schreiben. Sonst prüfen sie beim nächsten Start
# lange alles nach oder müssen neu synchronisieren.
STOP_SECONDS = 300


def stop(app_id: str, log=print) -> None:
    _require(app_id)
    # Zuerst merken, dass die App aus bleiben soll. Hakt das Stoppen (Zeitüberschreitung, Fehler), startet sie
    # beim nächsten Hochfahren trotzdem nicht wieder.
    set_autostart(app_id, False)
    _compose(app_id, "stop", "-t", str(STOP_SECONDS), timeout=STOP_SECONDS + 300, log=log)


def restart(app_id: str, log=print) -> None:
    _require(app_id)
    _compose(app_id, "restart", "-t", str(STOP_SECONDS), timeout=STOP_SECONDS + 300, log=log)
    set_autostart(app_id, True)


def set_autostart(app_id: str, on: bool) -> None:
    """Merkt, ob die App beim Hochfahren starten soll (wer sie von Hand stoppt, will sie aus lassen)."""
    def f(d):
        if app_id in d["installed"]:
            d["installed"][app_id]["autostart"] = on
    config.update(f)


def _require(app_id: str) -> None:
    if app_id not in config.load()["installed"]:
        raise AppError(L("Die App ist nicht installiert.", "The app is not installed."))


def logs(app_id: str, lines: int = 200) -> str:
    _require(app_id)
    r = run(compose_cmd(app_id, "logs", "--no-color", "--tail", str(max(1, min(lines, 2000)))), timeout=30, env=compose_env(app_id))
    return (r.out + r.err)[-200_000:]


def parse_ps(text: str) -> list[dict]:
    """`docker compose ps --format json` liefert je nach Version eine Liste oder eine Zeile pro Container."""
    text = text.strip()
    if not text:
        return []
    try:
        data = json.loads(text)
        return data if isinstance(data, list) else [data]
    except ValueError:
        return [json.loads(line) for line in text.splitlines() if line.strip().startswith("{")]


def status(app_id: str) -> str:
    if drive_missing(app_id):
        return "drive_missing"
    r = run(compose_cmd(app_id, "ps", "-a", "--format", "json"), timeout=20, env=compose_env(app_id))
    if not r.ok:
        return "unknown"
    containers = [c for c in parse_ps(r.out) if c.get("Service") != "init"]
    if not containers:
        return "stopped"
    states = {str(c.get("State", "")).lower() for c in containers}
    if states == {"running"}:
        health = {str(c.get("Health", "")).lower() for c in containers}
        return "starting" if "starting" in health else "running"
    if "restarting" in states:
        return "restarting"
    if "running" in states:
        return "partial"
    return "stopped"


MEM_RE = re.compile(r"^\s*([\d.]+)\s*([KMGT]?i?B)")
UNITS = {"B": 1, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12, "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4}


def parse_mem(text: str) -> int | None:
    m = MEM_RE.match(text or "")
    if not m:
        return None
    return int(float(m.group(1)) * UNITS.get(m.group(2).upper(), 1))


def container_usage() -> dict[str, dict]:
    """CPU und RAM je Container-Name. Auf dem Pi braucht das die Speicher-Cgroup (setzt CoinNodeOS ab Werk)."""
    r = run(["docker", "stats", "--no-stream", "--format", "{{json .}}"], timeout=30)
    out = {}
    if not r.ok:
        return out
    for line in r.out.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        mem = parse_mem(str(row.get("MemUsage", "")).split("/")[0])
        try:
            cpu = float(str(row.get("CPUPerc", "0")).rstrip("%"))
        except ValueError:
            cpu = 0.0
        out[row.get("Name", "")] = {"mem": mem, "cpu": cpu}
    return out


def installed(with_status: bool = False) -> list[dict]:
    data = config.load()["installed"]
    usage = container_usage() if with_status else {}
    out = []
    for app_id, rec in sorted(data.items()):
        item = {"id": app_id, **rec, "has_icon": (config.apps_dir() / app_id / "icon.svg").exists()}
        item["data_dir"] = str(data_path(app_id))
        if with_status:
            item["status"] = status(app_id)
            mine = [v for k, v in usage.items() if k.startswith(f"{app_id}-")]
            mems = [v["mem"] for v in mine if v["mem"] is not None]
            item["mem"] = sum(mems) if mems else None
            item["cpu"] = round(sum(v["cpu"] for v in mine), 1) if mine else None
        out.append(item)
    return out


def is_running(app_id: str) -> bool:
    return status(app_id) in ("running", "starting", "partial", "restarting")


def move_data(app_id: str, target_uuid: str | None, log=print) -> None:
    """Verschiebt die Daten einer App auf ein eingebundenes Laufwerk (oder zurück auf das Systemlaufwerk, target_uuid=None)."""
    from . import storage
    _require(app_id)
    src = data_path(app_id)
    if target_uuid:
        _disk, part = storage.find_partition(target_uuid)
        if not storage.is_mounted(target_uuid):
            raise AppError(L("Das Ziellaufwerk ist nicht eingebunden.", "The destination drive is not mounted."))
        if not part["posix"]:
            raise AppError(L("Für Node-Daten muss das Laufwerk mit ext4 formatiert sein (FAT, exFAT und NTFS gehen nicht).", "For node data the drive must be formatted as ext4 (FAT, exFAT and NTFS do not work)."))
        dest = storage.mount_point(target_uuid) / "coinnodeos-app-data" / app_id
    else:
        dest = config.app_data_dir() / app_id
    if dest == src:
        raise AppError(L("Die Daten liegen schon dort.", "The data is already there."))
    if dest.exists() and any(dest.iterdir()):
        raise AppError(L(f"Am Ziel liegen schon Daten ({dest}).", f"There is already data at the destination ({dest})."))
    size = dir_size(src)
    free = shutil.disk_usage(dest.parent if dest.parent.exists() else dest.parent.parent).free
    if size * 1.05 > free:
        raise AppError(L(f"Nicht genug Platz am Ziel: gebraucht {size/1e9:.1f} GB, frei {free/1e9:.1f} GB.", f"Not enough space at the destination: needs {size/1e9:.1f} GB, free {free/1e9:.1f} GB."))
    was_running = is_running(app_id)
    if was_running:
        log(L("Stoppe die App", "Stopping the app"))
        stop(app_id, log)
    dest.mkdir(parents=True, exist_ok=True)
    log(L(f"Kopiere {size/1e9:.1f} GB nach {dest}. Das kann lange dauern.", f"Copying {size/1e9:.1f} GB to {dest}. This can take a long time."))
    r = run(["rsync", "-aHAX", "--numeric-ids", f"{src}/", f"{dest}/"], timeout=7 * 24 * 3600)
    if not r.ok:
        raise AppError(L("Kopieren fehlgeschlagen: ", "Copying failed: ") + (r.err or r.out).strip()[-300:] + L(" Die App nutzt weiter die alten Daten.", " The app keeps using the old data."))
    config.update(lambda d: d["installed"][app_id].__setitem__("data_dir", str(dest)))
    if was_running:
        log(L("Starte die App", "Starting the app"))
        start(app_id, log)
    log(L("Lösche die alten Daten", "Deleting the old data"))
    shutil.rmtree(src, ignore_errors=True)
    log(L("Fertig", "Done"))


def dir_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total
