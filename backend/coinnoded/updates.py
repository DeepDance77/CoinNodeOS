"""Updates: CoinNodeOS selbst (auch zurück auf eine ältere Version), Debian-Pakete und Apps.

CoinNodeOS liegt in /opt/coinnodeos/versions/<version>/, /opt/coinnodeos/current zeigt auf die aktive Version.
Ein Update lädt <version>-update.tar.gz aus dem GitHub-Release, prüft die SHA-256-Summe, entpackt es daneben und
schaltet den Verweis um. Die letzten Versionen bleiben liegen, so geht der Weg zurück ohne Download.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

from . import VERSION, config, stores
from .i18n import L
from .run import run

RELEASES_URL = os.environ.get("COINNODEOS_RELEASES_URL", "https://api.github.com/repos/DeepDance77/CoinNodeOS/releases")
BASE = Path(os.environ.get("COINNODEOS_INSTALL", "/opt/coinnodeos"))
VER_RE = re.compile(r"^\d+\.\d+\.\d+$")
KEEP = 3
CHECK_EVERY = 6 * 3600

_lock = threading.Lock()
_state: dict = {"releases": None, "checked": 0, "error": None, "packages": None, "packages_checked": 0}


class UpdateError(Exception):
    pass


def _vkey(v: str) -> tuple:
    return tuple(int(x) for x in v.split("."))


def _http(url: str, timeout: float = 30):
    req = urllib.request.Request(url, headers={"User-Agent": f"CoinNodeOS/{VERSION}", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - nur https zu GitHub


def fetch_releases() -> list[dict]:
    with _http(RELEASES_URL) as r:
        data = json.loads(r.read(5_000_000))
    out = []
    for rel in data:
        tag = str(rel.get("tag_name", ""))
        v = tag[1:] if tag.startswith("v") else tag
        if rel.get("draft") or not VER_RE.match(v):
            continue
        assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
        pkg = f"coinnodeos-{v}-update.tar.gz"
        out.append({"version": v, "published": rel.get("published_at"), "prerelease": bool(rel.get("prerelease")),
                    "notes": (rel.get("body") or "")[:4000], "url": rel.get("html_url"),
                    "package": assets.get(pkg), "checksum": assets.get(pkg + ".sha256")})
    out.sort(key=lambda r: _vkey(r["version"]), reverse=True)
    return out


def local_versions() -> list[str]:
    d = BASE / "versions"
    if not d.is_dir():
        return []
    return sorted((p.name for p in d.iterdir() if p.is_dir() and VER_RE.match(p.name) and (p / "backend").is_dir()), key=_vkey, reverse=True)


def check(force: bool = False) -> dict:
    with _lock:
        stale = time.time() - _state["checked"] > CHECK_EVERY
    if force or stale or _state["releases"] is None:
        try:
            rel = fetch_releases()
            with _lock:
                _state.update(releases=rel, checked=time.time(), error=None)
        except (OSError, ValueError) as e:
            with _lock:
                _state.update(checked=time.time(), error=str(e)[:200])
    with _lock:
        rel = _state["releases"] or []
        latest = next((r for r in rel if r["package"]), None)
        return {
            "current": VERSION,
            "latest": latest["version"] if latest else None,
            "update_available": bool(latest and _vkey(latest["version"]) > _vkey(VERSION)),
            "releases": [r for r in rel if r["package"]],
            "local": local_versions(),
            "checked": int(_state["checked"]),
            "error": _state["error"],
            "managed": (BASE / "current").is_symlink(),
            "auto": bool(config.load().get("auto_update", False)),
        }


# Ergebnis des letzten Updates: liegt unter /run und verschwindet darum beim Neustart von selbst.
RUN_DIR = Path(os.environ.get("COINNODEOS_RUN", "/run/coinnodeos"))
REBOOT_FLAGS = [Path("/run/coinnodeos-reboot-required"), Path("/run/reboot-required")]
REBOOT_PKG_RE = re.compile(r"^(linux-|raspberrypi-kernel|raspi-firmware|firmware-|systemd$|libc6$|udev$|dbus$|containerd|docker-ce$)")


def _progress(log, p: float) -> None:
    f = getattr(log, "progress", None)
    if f:
        f(p)


def _reboot_flagged() -> bool:
    return any(f.exists() for f in REBOOT_FLAGS)


def _write_result(kind: str, version: str, reboot: bool) -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    tmp = RUN_DIR / "update-result.json.tmp"
    tmp.write_text(json.dumps({"kind": kind, "version": version, "reboot": reboot, "at": int(time.time()), "acked": False}))
    os.replace(tmp, RUN_DIR / "update-result.json")


def result() -> dict | None:
    """Letztes Update seit dem Start: Version, ob ein Neustart nötig ist und ob die Meldung schon gesehen wurde."""
    try:
        return json.loads((RUN_DIR / "update-result.json").read_text())
    except (OSError, ValueError):
        return None


def ack_result() -> dict | None:
    r = result()
    if r:
        r["acked"] = True
        tmp = RUN_DIR / "update-result.json.tmp"
        tmp.write_text(json.dumps(r))
        os.replace(tmp, RUN_DIR / "update-result.json")
    return r


def _download(url: str, dest: Path, log) -> None:
    with _http(url, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        last = 0.0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                _progress(log, 2 + 68 * done / total)
            if time.time() - last > 3:
                last = time.time()
                log(L(f"Lade herunter: {done/1e6:.0f} MB", f"Downloading: {done/1e6:.0f} MB") + (f" / {total/1e6:.0f} MB" if total else ""))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _activate(version: str, log) -> None:
    target = BASE / "versions" / version
    req = target / "backend" / "requirements.txt"
    if req.exists() and (BASE / "venv/bin/pip").exists():
        log(L("Prüfe Python-Pakete", "Checking Python packages"))
        _progress(log, 82)
        r = run([str(BASE / "venv/bin/pip"), "install", "--no-cache-dir", "-q", "-r", str(req)], timeout=1800)
        if not r.ok:
            raise UpdateError(L("Python-Pakete ließen sich nicht installieren: ", "Python packages could not be installed: ") + r.err.strip()[-300:])
    hook = target / "image" / "update.sh"
    if hook.exists():
        log(L("Passe das System an", "Adjusting the system"))
        _progress(log, 86)
        r = run(["bash", str(hook), str(target)], timeout=3600, on_line=log)
        if not r.ok:
            raise UpdateError(L("Anpassung fehlgeschlagen: ", "Adjustment failed: ") + (r.err or r.out).strip()[-300:])
    tmp = BASE / "current.new"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    tmp.symlink_to(Path("versions") / version)
    os.replace(tmp, BASE / "current")
    _write_result("os", version, _reboot_flagged())
    _progress(log, 100)
    log(L(f"Version {version} ist aktiv. CoinNodeOS startet in wenigen Sekunden neu.", f"Version {version} is active. CoinNodeOS restarts in a few seconds."))
    run(["systemd-run", "--on-active=3", "--unit", f"coinnoded-restart-{int(time.time())}", "systemctl", "restart", "coinnoded.service"], timeout=30)


def _prune(keep_version: str) -> None:
    versions = local_versions()
    keep = set(versions[:KEEP]) | {keep_version, VERSION}
    for v in versions:
        if v not in keep:
            shutil.rmtree(BASE / "versions" / v, ignore_errors=True)


def install(version: str, log=print) -> None:
    """Installiert eine Version (neuer oder älter). Liegt sie schon auf dem Gerät, wird nur umgeschaltet."""
    if not VER_RE.match(version):
        raise UpdateError(L("Ungültige Version.", "Invalid version."))
    if not (BASE / "current").is_symlink():
        raise UpdateError(L("Diese Installation kann sich noch nicht selbst aktualisieren. Spiele einmal ein neues Image auf.",
                            "This installation cannot update itself yet. Flash a new image once."))
    if version == VERSION:
        raise UpdateError(L("Diese Version läuft schon.", "This version is already running."))
    target = BASE / "versions" / version
    if not (target / "backend").is_dir():
        rel = next((r for r in check(force=True)["releases"] if r["version"] == version), None)
        if not rel or not rel["package"] or not rel["checksum"]:
            raise UpdateError(L("Für diese Version gibt es kein Update-Paket.", "There is no update package for this version."))
        work = BASE / "versions" / f".dl-{version}"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        try:
            pkg = work / "update.tar.gz"
            log(L("Lade das Update herunter", "Downloading the update"))
            _progress(log, 1)
            _download(rel["package"], pkg, log)
            with _http(rel["checksum"]) as r:
                expected = r.read(1000).decode().split()[0].strip().lower()
            actual = _sha256(pkg)
            if actual != expected:
                raise UpdateError(L("Die Prüfsumme stimmt nicht. Das Paket ist beschädigt.", "The checksum does not match. The package is damaged."))
            log(L("Prüfsumme stimmt, entpacke", "Checksum OK, unpacking"))
            _progress(log, 74)
            out = work / "x"
            with tarfile.open(pkg, "r:gz") as tar:
                tar.extractall(out, filter="data")
            got = (out / "VERSION").read_text().strip() if (out / "VERSION").exists() else ""
            if got != version or not (out / "backend").is_dir() or not (out / "web" / "index.html").is_file():
                raise UpdateError(L("Das Paket ist unvollständig.", "The package is incomplete."))
            shutil.rmtree(target, ignore_errors=True)
            out.rename(target)
            _progress(log, 80)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    else:
        log(L(f"Version {version} liegt schon auf dem Gerät", f"Version {version} is already on the device"))
    _activate(version, log)
    _prune(version)


# --- Debian-Pakete ----------------------------------------------------------------------------------------------

def packages(refresh: bool = False) -> dict:
    """Liefert den letzten Stand. Nur mit refresh=True wird apt gefragt (dauert, darum nie beim normalen Anzeigen)."""
    if refresh:
        run(["apt-get", "update", "-qq"], timeout=600)
        r = run(["apt", "list", "--upgradable"], timeout=120)
        names = [line.split("/")[0] for line in r.out.splitlines() if "/" in line and "upgradable" in line]
        with _lock:
            _state.update(packages=names, packages_checked=time.time())
    with _lock:
        return {"upgradable": _state["packages"] or [], "checked": int(_state["packages_checked"])}


def upgrade_packages(log=print) -> None:
    log(L("Lade Paketlisten", "Loading package lists"))
    _progress(log, 1)
    names = packages(refresh=True)["upgradable"]
    _progress(log, 5)
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    log(L("Installiere Updates. Docker kann dabei neu starten, die Nodes laufen danach weiter.",
          "Installing updates. Docker may restart, the nodes continue afterwards."))
    # Fortschritt: je Paket wird heruntergeladen, entpackt und eingerichtet
    steps = max(1, 3 * len(names))
    seen = [0]

    def on_line(line: str) -> None:
        if line.startswith(("Get:", "Unpacking ", "Setting up ")):
            seen[0] += 1
            _progress(log, 5 + 93 * min(1.0, seen[0] / steps))
        if line.startswith(("Unpacking ", "Setting up ")) or "error" in line.lower():
            log(line)

    r = run(["apt-get", "-y", "-o", "Dpkg::Options::=--force-confold", "-o", "Dpkg::Options::=--force-confdef", "upgrade"],
            timeout=7200, env=env, on_line=on_line)
    if not r.ok:
        raise UpdateError(L("Paket-Update fehlgeschlagen: ", "Package update failed: ") + (r.err or r.out).strip()[-300:])
    packages(refresh=True)
    reboot = _reboot_flagged() or any(REBOOT_PKG_RE.match(n) for n in names)
    if names:
        _write_result("packages", "", reboot)
    log(L("Fertig", "Done"))


# --- Apps ---------------------------------------------------------------------------------------------------------

def app_updates() -> list[dict]:
    inst = config.load()["installed"]
    out = []
    for a in stores.catalog():
        rec = inst.get(a["id"])
        if rec and a["version"] and rec.get("version") != a["version"]:
            out.append({"id": a["id"], "name": a["name"], "installed": rec.get("version"), "available": a["version"]})
    return out


def summary() -> dict:
    os_ = check()
    with _lock:
        pk = _state["packages"] or []
    apps = app_updates()
    return {"os": {k: os_[k] for k in ("current", "latest", "update_available")}, "apps": apps, "packages": len(pk),
            "count": int(os_["update_available"]) + len(apps)}


AUTO_HOURS = (3, 4)          # nachts zwischen 3 und 5 Uhr (Ortszeit des Geräts)


def set_auto(on: bool) -> None:
    config.update(lambda d: d.__setitem__("auto_update", bool(on)))


def auto_once(now: float | None = None) -> str | None:
    """Automatisches Update (nur wenn eingeschaltet): einmal pro Nacht die neueste CoinNodeOS-Version installieren.
    Nur CoinNodeOS selbst, keine Apps und keine Systempakete. Die Apps laufen dabei weiter. Gibt die Version zurück."""
    from . import jobs
    now = time.time() if now is None else now
    if not config.load().get("auto_update"):
        return None
    if time.localtime(now).tm_hour not in AUTO_HOURS or now - _state.get("auto_tried", 0) < 12 * 3600:
        return None
    st = check(force=True)
    if not st["update_available"] or not st["managed"] or not st["latest"]:
        return None
    _state["auto_tried"] = now
    try:
        jobs.start("os-update", "os", lambda log: install(st["latest"], log))
    except jobs.Busy:
        return None
    return st["latest"]


def start_background() -> None:
    """Prüft alle 6 Stunden auf Updates (Stores, CoinNodeOS) und einmal am Tag die Debian-Pakete. Installiert nichts."""
    def loop():
        time.sleep(120)
        while True:
            try:
                stores.refresh_all(lambda *_: None)
                check(force=True)
                if time.time() - _state["packages_checked"] > 24 * 3600:
                    packages(refresh=True)
            except Exception:  # noqa: BLE001 - Netzfehler dürfen den Dienst nicht stören
                pass
            time.sleep(CHECK_EVERY)
    threading.Thread(target=loop, name="update-check", daemon=True).start()

    def auto_loop():
        while True:
            time.sleep(1800)
            try:
                auto_once()
            except Exception:  # noqa: BLE001
                pass
    threading.Thread(target=auto_loop, name="update-auto", daemon=True).start()
