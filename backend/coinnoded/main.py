"""HTTP-API und Auslieferung der Oberfläche."""
from __future__ import annotations

import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.responses import PlainTextResponse
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import VERSION, apps, auth, backup, cleanup, coins, framer, config, console, diagnostics, jobs, kiosk, miners, ssh, storage, stores, system, tailscale, updates, wifi
from .i18n import LANG, L, pick
from .run import run

@asynccontextmanager
async def lifespan(_app):
    system.SAMPLER.start()
    if os.environ.get("COINNODEOS_NO_MOUNT") != "1":
        try:
            storage.mount_known()
        except Exception as e:  # ein fehlendes Laufwerk darf den Start nie verhindern
            print(f"Laufwerke: {e}")
        kiosk.start_watchdog()
        # Dienst, der die Apps beim Herunterfahren sauber beendet: muss laufen (nach einem Update erstmals)
        run(["systemctl", "start", "--no-block", "coinnodeos-apps.service"], timeout=15)
    if os.environ.get("COINNODEOS_NO_UPDATE_CHECK") != "1":
        updates.start_background()
    yield


app = FastAPI(title="CoinNodeOS", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
WEB_DIR = Path(os.environ.get("COINNODEOS_WEB", "/opt/coinnodeos/web"))
OPEN_PATHS = {"/api/auth/state", "/api/auth/setup", "/api/auth/login", "/api/kiosk/log", "/api/kiosk/alive"}


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    LANG.set(pick(request.headers.get("x-lang") or request.headers.get("accept-language")))
    if path.startswith("/api/"):
        # Schutz gegen fremde Webseiten: Änderungen nur mit eigenem Header, den Browser nicht von selbst senden.
        if request.method not in ("GET", "HEAD") and request.headers.get("x-cnos") != "1":
            return JSONResponse({"detail": L("Anfrage abgelehnt.", "Request refused.")}, status_code=403)
        if path not in OPEN_PATHS and not auth.valid_session(request.cookies.get(auth.SESSION_COOKIE)):
            return JSONResponse({"detail": L("Bitte anmelden.", "Please log in.")}, status_code=401)
    response = await call_next(request)
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


def _client(request: Request) -> str:
    return request.client.host if request.client else "?"


class PasswordIn(BaseModel):
    password: str


class ChangePasswordIn(BaseModel):
    old: str
    new: str


class StoreIn(BaseModel):
    url: str


class UninstallIn(BaseModel):
    remove_data: bool = False


class MountIn(BaseModel):
    auto_mount: bool = True


class UnmountIn(BaseModel):
    forget: bool = False


class FormatIn(BaseModel):
    path: str
    label: str
    confirm: str


class DriveChoiceIn(BaseModel):
    uuid: str | None = None


class BackupIn(BaseModel):
    app_id: str
    uuid: str


class ToggleIn(BaseModel):
    on: bool


class KeyIn(BaseModel):
    key: str


class SshPasswordIn(BaseModel):
    password: str
    ui_password: str


class VersionIn(BaseModel):
    version: str


class PasswordToggleIn(BaseModel):
    on: bool
    password: str = ""


class WifiConnectIn(BaseModel):
    ssid: str
    password: str | None = None
    hidden: bool = False


class CountryIn(BaseModel):
    country: str


class RestoreIn(BaseModel):
    uuid: str
    name: str


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(auth.SESSION_COOKIE, token, max_age=auth.SESSION_SECONDS, httponly=True, samesite="strict", path="/")


# --- Anmeldung -------------------------------------------------------------------------------------------------

@app.get("/api/auth/state")
def auth_state(request: Request):
    return {"setup": auth.is_setup(), "logged_in": auth.valid_session(request.cookies.get(auth.SESSION_COOKIE)), "version": VERSION}


@app.post("/api/auth/setup")
def auth_setup(body: PasswordIn, response: Response):
    if auth.is_setup():
        raise HTTPException(409, L("Das Passwort ist schon gesetzt.", "The password is already set."))
    try:
        auth.set_password(body.password)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _set_cookie(response, auth.new_session())
    return {"ok": True}


@app.post("/api/auth/login")
def auth_login(body: PasswordIn, request: Request, response: Response):
    client = _client(request)
    if auth.too_many_failures(client):
        raise HTTPException(429, L("Zu viele Versuche. Bitte warte 5 Minuten.", "Too many attempts. Please wait 5 minutes."))
    if not auth.verify_password(body.password, config.load().get("password_hash")):
        auth.note_failure(client)
        raise HTTPException(401, L("Falsches Passwort.", "Wrong password."))
    _set_cookie(response, auth.new_session())
    return {"ok": True}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response):
    auth.end_session(request.cookies.get(auth.SESSION_COOKIE))
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return {"ok": True}


@app.post("/api/auth/password")
def auth_password(body: ChangePasswordIn, response: Response):
    if not auth.verify_password(body.old, config.load().get("password_hash")):
        raise HTTPException(401, L("Das bisherige Passwort stimmt nicht.", "The current password is wrong."))
    try:
        auth.set_password(body.new)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _set_cookie(response, auth.new_session())
    return {"ok": True}


# --- System ----------------------------------------------------------------------------------------------------

@app.get("/api/system")
def system_info():
    return {**system.snapshot(), "version": VERSION}


@app.post("/api/system/{action}")
def system_power(action: str):
    if action not in ("reboot", "shutdown"):
        raise HTTPException(404, L("Unbekannte Aktion.", "Unknown action."))
    run(["systemctl", "reboot" if action == "reboot" else "poweroff"], timeout=15)
    return {"ok": True}


@app.get("/api/fleet")
def fleet(refresh: bool = False):
    return miners.fleet(force=refresh)


ENERGY_DEFAULTS = {"price_kwh": None, "currency": "eur", "power_w": None, "hashrate_ths": None}


class EnergyIn(BaseModel):
    price_kwh: float | None = Field(default=None, ge=0, le=10)
    currency: str = Field(default="eur", pattern="^(eur|usd)$")
    power_w: float | None = Field(default=None, ge=0, le=1_000_000)       # leer = von den Minern gemeldet
    hashrate_ths: float | None = Field(default=None, ge=0, le=10_000_000)  # leer = Hashrate der Flotte


@app.get("/api/coins")
def coins_overview(refresh: bool = False):
    """Vergleich der Coins aus den installierten Pool-Apps, mit Hashrate und Leistung der Flotte."""
    f = miners.fleet()
    return {**coins.overview(force=refresh),
            "fleet": {"hashrate": f.get("hashrate_devices") or f.get("hashrate"), "power": f.get("power"),
                      "workers_online": f.get("workers_online")},
            "energy": {**ENERGY_DEFAULTS, **(config.load().get("energy") or {})}}


@app.get("/api/blocks")
def blocks_overview(refresh: bool = False):
    """Gefundene Blöcke aller Pool-Apps, Glück der laufenden Runde und beste Shares."""
    return coins.blocks_overview(force=refresh)


class LeftoverIn(BaseModel):
    path: str = Field(max_length=1024)


@app.get("/api/storage/leftovers")
def storage_leftovers():
    """Datenordner entfernter Apps und ungenutzte Programm-Abbilder."""
    return {"folders": cleanup.leftovers(), "images_reclaimable": cleanup.docker_reclaimable()}


@app.post("/api/storage/leftovers/delete")
def storage_leftover_delete(body: LeftoverIn):
    if body.path not in {x["path"] for x in cleanup.leftovers(with_size=False)}:
        raise HTTPException(400, L("Dieser Ordner ist kein Rest einer entfernten App (mehr).", "This folder is not (or no longer) a leftover of a removed app."))
    return _job("cleanup", body.path, lambda log: cleanup.delete_leftover(body.path, log))


@app.post("/api/storage/prune-images")
def storage_prune_images():
    return _job("cleanup", "images", lambda log: cleanup.prune_images(log))


@app.post("/api/blocks/seen")
def blocks_seen():
    """Hinweis „Neuer Block gefunden“ wegklicken: gilt für alle Geräte, die CoinNodeOS öffnen."""
    now = int(time.time())
    config.update(lambda d: d.__setitem__("blocks_seen_at", now))
    return {"seen_at": now}


@app.put("/api/coins/energy")
def coins_energy(body: EnergyIn):
    data = body.model_dump()
    config.update(lambda d: d.__setitem__("energy", data))
    return {"energy": data}


# --- Stores und Apps -------------------------------------------------------------------------------------------

def _job(kind: str, target: str, fn):
    try:
        return jobs.start(kind, target, fn)
    except jobs.Busy as e:
        raise HTTPException(409, str(e))


@app.get("/api/stores")
def list_stores():
    return stores.list_stores()


@app.post("/api/stores")
def add_store(body: StoreIn):
    if not stores.valid_url(body.url.strip().rstrip("/")):
        raise HTTPException(400, L("Die Store-Adresse muss mit https:// beginnen.", "The store address must start with https://."))
    return _job("store-add", "stores", lambda log: stores.add(body.url, log))


@app.post("/api/stores/refresh")
def refresh_stores():
    def work(log):
        errors = stores.refresh_all(log)
        if errors:
            raise RuntimeError("; ".join(errors))
    return _job("store-refresh", "stores", work)


@app.delete("/api/stores/{store_id}")
def delete_store(store_id: str):
    try:
        stores.remove(store_id)
    except stores.StoreError as e:
        raise HTTPException(404, str(e))
    return {"ok": True}


@app.get("/api/catalog")
def catalog():
    inst = config.load()["installed"]
    return [{**a, "installed": a["id"] in inst, "installed_version": (inst.get(a["id"]) or {}).get("version")} for a in stores.catalog()]


@app.get("/api/apps")
def installed_apps():
    return apps.installed(with_status=True)


@app.post("/api/apps/{app_id}/install")
def install_app(app_id: str):
    if not stores.find_app(app_id):
        raise HTTPException(404, L("Die App ist in keinem eingetragenen Store.", "The app is not in any added store."))
    return _job("install", app_id, lambda log: apps.install(app_id, log))


@app.post("/api/apps/{app_id}/uninstall")
def uninstall_app(app_id: str, body: UninstallIn):
    return _job("uninstall", app_id, lambda log: apps.uninstall(app_id, body.remove_data, log))


@app.post("/api/apps/{app_id}/move")
def move_app(app_id: str, body: DriveChoiceIn):
    return _job("move", app_id, lambda log: apps.move_data(app_id, body.uuid, log))


@app.post("/api/apps/{app_id}/{action}")
def app_action(app_id: str, action: str):
    fn = {"start": apps.start, "stop": apps.stop, "restart": apps.restart}.get(action)
    if not fn:
        raise HTTPException(404, L("Unbekannte Aktion.", "Unknown action."))
    return _job(action, app_id, lambda log: fn(app_id, log))


@app.get("/api/apps/{app_id}/logs")
def app_logs(app_id: str, lines: int = 200):
    try:
        return {"logs": apps.logs(app_id, lines)}
    except apps.AppError as e:
        raise HTTPException(404, str(e))


@app.get("/api/jobs")
def active_jobs():
    out = jobs.active()
    if not any(j["kind"] == "backup" for j in out):
        last = jobs.last_finished("backup")
        if last:
            out.append(last)
    return out


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, L("Auftrag nicht gefunden.", "Task not found."))
    return j


def _icon(path: Path):
    if not path.is_file():
        raise HTTPException(404, L("Kein Symbol.", "No icon."))
    # SVG aus fremden Stores: als Bild ausliefern und Skripte sperren.
    return FileResponse(path, media_type="image/svg+xml", headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'", "Cache-Control": "max-age=300"})


@app.get("/api/icons/store/{store_id}/{app_id}")
def store_icon(store_id: str, app_id: str):
    if not (stores.ID_RE.match(store_id) and stores.ID_RE.match(app_id)):
        raise HTTPException(404, L("Kein Symbol.", "No icon."))
    return _icon(config.stores_dir() / store_id / app_id / "icon.svg")


@app.get("/api/icons/app/{app_id}")
def app_icon(app_id: str):
    if not stores.ID_RE.match(app_id):
        raise HTTPException(404, L("Kein Symbol.", "No icon."))
    return _icon(config.apps_dir() / app_id / "icon.svg")


# --- Laufwerke und Backups ------------------------------------------------------------------------------------

def _storage(fn):
    try:
        return fn()
    except (storage.StorageError, backup.BackupError) as e:
        raise HTTPException(400, str(e))


@app.get("/api/drives")
def list_drives():
    return {"drives": _storage(storage.drives), "app_data_drive": config.load().get("app_data_drive")}


@app.post("/api/drives/format")
def format_drive(body: FormatIn):
    return _job("format", body.path, lambda log: storage.format_disk(body.path, body.label, body.confirm, log))


@app.post("/api/drives/{uuid}/mount")
def mount_drive(uuid: str, body: MountIn):
    return _storage(lambda: storage.mount(uuid, body.auto_mount))


@app.post("/api/drives/{uuid}/unmount")
def unmount_drive(uuid: str, body: UnmountIn):
    _storage(lambda: storage.unmount(uuid, body.forget))
    return {"ok": True}


@app.post("/api/settings/app-data-drive")
def set_app_data_drive(body: DriveChoiceIn):
    if body.uuid:
        def check():
            _disk, part = storage.find_partition(body.uuid)
            if not storage.is_mounted(body.uuid):
                raise storage.StorageError(L("Das Laufwerk ist nicht eingebunden.", "The drive is not mounted."))
            if not part["posix"]:
                raise storage.StorageError(L("Für Node-Daten muss das Laufwerk mit ext4 formatiert sein.", "For node data the drive must be formatted as ext4."))
        _storage(check)
    config.update(lambda d: d.__setitem__("app_data_drive", body.uuid))
    return {"ok": True}


@app.get("/api/backups")
def list_backups():
    return _storage(backup.list_backups)


@app.post("/api/backups")
def create_backup(body: BackupIn):
    if body.app_id not in config.load()["installed"]:
        raise HTTPException(404, L("Die App ist nicht installiert.", "The app is not installed."))
    return _job("backup", body.app_id, lambda log: backup.create(body.app_id, body.uuid, log))


@app.post("/api/backups/restore")
def restore_backup(body: RestoreIn):
    _folder, m = _storage(lambda: backup._load(body.uuid, body.name))
    return _job("restore", m["app_id"], lambda log: backup.restore(body.uuid, body.name, log))


@app.delete("/api/backups/{uuid}/{name}")
def delete_backup(uuid: str, name: str):
    _storage(lambda: backup.delete(uuid, name))
    return {"ok": True}


# --- SSH ----------------------------------------------------------------------------------------------------

def _ssh(fn):
    try:
        return fn()
    except ssh.SshError as e:
        raise HTTPException(400, str(e))


@app.get("/api/ssh")
def ssh_status():
    return ssh.status()


@app.post("/api/ssh/enabled")
def ssh_enabled(body: ToggleIn):
    return _ssh(lambda: ssh.set_enabled(body.on))


@app.post("/api/ssh/password-login")
def ssh_password_login(body: ToggleIn):
    return _ssh(lambda: ssh.set_password_login(body.on))


@app.post("/api/ssh/password")
def ssh_password(body: SshPasswordIn):
    if not auth.verify_password(body.ui_password, config.load().get("password_hash")):
        raise HTTPException(401, L("Das Passwort der Oberfläche stimmt nicht.", "The interface password is wrong."))
    _ssh(lambda: ssh.set_password(body.password))
    return {"ok": True}


@app.post("/api/ssh/keys")
def ssh_add_key(body: KeyIn):
    return _ssh(lambda: ssh.add_key(body.key))


@app.delete("/api/ssh/keys/{index}")
def ssh_remove_key(index: int):
    return _ssh(lambda: ssh.remove_key(index))


# --- Updates ------------------------------------------------------------------------------------------------

@app.get("/api/updates")
def updates_summary():
    return updates.summary()


@app.get("/api/updates/os")
def updates_os(refresh: bool = False):
    return updates.check(force=refresh)


@app.post("/api/updates/os")
def updates_os_install(body: VersionIn):
    return _job("os-update", "os", lambda log: updates.install(body.version, log))


class AutoIn(BaseModel):
    on: bool


@app.put("/api/updates/auto")
def updates_auto(body: AutoIn):
    updates.set_auto(body.on)
    return {"auto": body.on}


@app.get("/api/updates/result")
def updates_result():
    """Letztes Update seit dem Start (für die Frage „neu laden oder neu starten?“). running = laufende Version."""
    return {"result": updates.result(), "running": VERSION}


@app.post("/api/updates/result/ack")
def updates_result_ack():
    return {"result": updates.ack_result(), "running": VERSION}


@app.get("/api/updates/packages")
def updates_packages(refresh: bool = False):
    return updates.packages(refresh=refresh)


@app.post("/api/updates/packages")
def updates_packages_install():
    return _job("packages", "os", lambda log: updates.upgrade_packages(log))


# --- WLAN ---------------------------------------------------------------------------------------------------

def _wifi(fn):
    try:
        return fn()
    except wifi.WifiError as e:
        raise HTTPException(400, str(e))


@app.get("/api/wifi")
def wifi_status(rescan: bool = False):
    return wifi.status(rescan=rescan)


@app.post("/api/wifi/enabled")
def wifi_enabled(body: ToggleIn):
    _wifi(lambda: wifi.set_enabled(body.on))
    return wifi.status()


@app.post("/api/wifi/country")
def wifi_country(body: CountryIn):
    _wifi(lambda: wifi.set_country(body.country))
    return wifi.status()


@app.post("/api/wifi/connect")
def wifi_connect(body: WifiConnectIn):
    _wifi(lambda: wifi.connect(body.ssid, body.password, body.hidden))
    return wifi.status()


@app.post("/api/wifi/disconnect")
def wifi_disconnect():
    wifi.disconnect()
    return wifi.status()


@app.delete("/api/wifi/saved/{name}")
def wifi_forget(name: str):
    _wifi(lambda: wifi.forget(name))
    return wifi.status()


# --- Kiosk und Konsole ---------------------------------------------------------------------------------------

_kiosk_log_times: list[float] = []


class KioskLogIn(BaseModel):
    msg: str


class FrameIn(BaseModel):
    port: int


@app.post("/api/kiosk/frame")
async def kiosk_frame(body: FrameIn, request: Request):
    """Nur für den Monitor am Gerät: App über die lokale Weiterleitung im Kiosk-Fenster zeigen (siehe framer.py)."""
    if _client(request) not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "nur am Gerät")
    ports = {r.get("port") for r in config.load()["installed"].values()}
    if body.port not in ports:
        raise HTTPException(404, L("Keine installierte App auf diesem Port.", "No installed app on this port."))
    return {"port": await framer.ensure(body.port)}


@app.post("/api/kiosk/log")
def kiosk_log(body: KioskLogIn, request: Request):
    """Meldungen der Kiosk-Seite ins Protokoll (nur vom Gerät selbst, höchstens 60 pro Minute)."""
    if _client(request) not in ("127.0.0.1", "::1"):
        raise HTTPException(403, L("Nur vom Gerät selbst.", "Only from the device itself."))
    now = time.time()
    _kiosk_log_times[:] = [t for t in _kiosk_log_times if now - t < 60]
    if len(_kiosk_log_times) < 60:
        _kiosk_log_times.append(now)
        # <4> = Warnung im Systemprotokoll, damit es in der Diagnose erscheint
        print("<4>Kiosk: " + body.msg.replace("\n", " ")[:300], file=sys.stderr, flush=True)
    return {"ok": True}


@app.post("/api/kiosk/alive")
def kiosk_alive(request: Request):
    """Lebenszeichen der Kiosk-Seite (nur vom Gerät selbst)."""
    if _client(request) not in ("127.0.0.1", "::1"):
        raise HTTPException(403, L("Nur vom Gerät selbst.", "Only from the device itself."))
    kiosk.alive()
    return {"ok": True}


@app.get("/api/kiosk")
def kiosk_status():
    return kiosk.status()


@app.post("/api/kiosk/enabled")
def kiosk_enabled(body: ToggleIn):
    try:
        return kiosk.set_enabled(body.on)
    except kiosk.KioskError as e:
        raise HTTPException(400, str(e))


def _check_ui_password(pw: str) -> None:
    if not auth.verify_password(pw, config.load().get("password_hash")):
        raise HTTPException(401, L("Das Passwort der Oberfläche stimmt nicht.", "The interface password is wrong."))


@app.get("/api/console")
def console_state():
    return {"enabled": console.enabled()}


@app.post("/api/console/enabled")
def console_enabled(body: PasswordToggleIn):
    if body.on:
        _check_ui_password(body.password)
    console.set_enabled(body.on)
    return {"enabled": console.enabled()}


@app.post("/api/console/ticket")
def console_ticket(body: PasswordIn):
    if not console.enabled():
        raise HTTPException(403, L("Die Konsole ist ausgeschaltet.", "The console is turned off."))
    _check_ui_password(body.password)
    return {"ticket": console.new_ticket()}


@app.websocket("/api/console/ws")
async def console_ws(ws: WebSocket):
    # WebSockets laufen nicht durch die Middleware oben: alles hier prüfen.
    host = (ws.headers.get("host") or "").lower()
    origin = (ws.headers.get("origin") or "").lower()
    ok = (console.enabled() and auth.valid_session(ws.cookies.get(auth.SESSION_COOKIE))
          and origin.split("://", 1)[-1] == host and console.use_ticket(ws.query_params.get("ticket")))
    if not ok:
        await ws.close(code=4403)
        return
    await ws.accept()
    await console.session(ws)


@app.get("/api/diagnostics", response_class=PlainTextResponse)
def diagnostics_report():
    return diagnostics.report()


# --- Tailscale -------------------------------------------------------------------------------------------------

@app.get("/api/tailscale")
def ts_status():
    return tailscale.status()


@app.post("/api/tailscale/login")
def ts_login():
    return tailscale.login()


@app.post("/api/tailscale/logout")
def ts_logout():
    return tailscale.logout()


# --- Oberfläche ------------------------------------------------------------------------------------------------

@app.get("/{path:path}", include_in_schema=False)
def web(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, L("Nicht gefunden.", "Not found."))
    base = WEB_DIR.resolve()
    target = (base / path).resolve()
    if path and target.is_file() and base in target.parents:
        return FileResponse(target)
    index = base / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": L("Oberfläche nicht gebaut.", "Interface not built.")}, status_code=503)


def serve() -> None:
    import uvicorn
    uvicorn.run(app, host=os.environ.get("COINNODEOS_HOST", "0.0.0.0"), port=int(os.environ.get("COINNODEOS_PORT", "80")), log_level="info", proxy_headers=False)


if __name__ == "__main__":
    serve()
