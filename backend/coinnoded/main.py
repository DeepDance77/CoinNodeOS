"""HTTP-API und Auslieferung der Oberfläche."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from . import VERSION, apps, auth, config, jobs, stores, system, tailscale
from .run import run

@asynccontextmanager
async def lifespan(_app):
    system.SAMPLER.start()
    yield


app = FastAPI(title="CoinNodeOS", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
WEB_DIR = Path(os.environ.get("COINNODEOS_WEB", "/opt/coinnodeos/web"))
OPEN_PATHS = {"/api/auth/state", "/api/auth/setup", "/api/auth/login"}


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/"):
        # Schutz gegen fremde Webseiten: Änderungen nur mit eigenem Header, den Browser nicht von selbst senden.
        if request.method not in ("GET", "HEAD") and request.headers.get("x-cnos") != "1":
            return JSONResponse({"detail": "Anfrage abgelehnt."}, status_code=403)
        if path not in OPEN_PATHS and not auth.valid_session(request.cookies.get(auth.SESSION_COOKIE)):
            return JSONResponse({"detail": "Bitte anmelden."}, status_code=401)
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


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(auth.SESSION_COOKIE, token, max_age=auth.SESSION_SECONDS, httponly=True, samesite="strict", path="/")


# --- Anmeldung -------------------------------------------------------------------------------------------------

@app.get("/api/auth/state")
def auth_state(request: Request):
    return {"setup": auth.is_setup(), "logged_in": auth.valid_session(request.cookies.get(auth.SESSION_COOKIE)), "version": VERSION}


@app.post("/api/auth/setup")
def auth_setup(body: PasswordIn, response: Response):
    if auth.is_setup():
        raise HTTPException(409, "Das Passwort ist schon gesetzt.")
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
        raise HTTPException(429, "Zu viele Versuche. Bitte warte 5 Minuten.")
    if not auth.verify_password(body.password, config.load().get("password_hash")):
        auth.note_failure(client)
        raise HTTPException(401, "Falsches Passwort.")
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
        raise HTTPException(401, "Das bisherige Passwort stimmt nicht.")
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
        raise HTTPException(404, "Unbekannte Aktion.")
    run(["systemctl", "reboot" if action == "reboot" else "poweroff"], timeout=15)
    return {"ok": True}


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
        raise HTTPException(400, "Die Store-Adresse muss mit https:// beginnen.")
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
        raise HTTPException(404, "Die App ist in keinem eingetragenen Store.")
    return _job("install", app_id, lambda log: apps.install(app_id, log))


@app.post("/api/apps/{app_id}/uninstall")
def uninstall_app(app_id: str, body: UninstallIn):
    return _job("uninstall", app_id, lambda log: apps.uninstall(app_id, body.remove_data, log))


@app.post("/api/apps/{app_id}/{action}")
def app_action(app_id: str, action: str):
    fn = {"start": apps.start, "stop": apps.stop, "restart": apps.restart}.get(action)
    if not fn:
        raise HTTPException(404, "Unbekannte Aktion.")
    return _job(action, app_id, lambda log: fn(app_id, log))


@app.get("/api/apps/{app_id}/logs")
def app_logs(app_id: str, lines: int = 200):
    try:
        return {"logs": apps.logs(app_id, lines)}
    except apps.AppError as e:
        raise HTTPException(404, str(e))


@app.get("/api/jobs")
def active_jobs():
    return jobs.active()


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "Auftrag nicht gefunden.")
    return j


def _icon(path: Path):
    if not path.is_file():
        raise HTTPException(404, "Kein Symbol.")
    # SVG aus fremden Stores: als Bild ausliefern und Skripte sperren.
    return FileResponse(path, media_type="image/svg+xml", headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'", "Cache-Control": "max-age=300"})


@app.get("/api/icons/store/{store_id}/{app_id}")
def store_icon(store_id: str, app_id: str):
    if not (stores.ID_RE.match(store_id) and stores.ID_RE.match(app_id)):
        raise HTTPException(404, "Kein Symbol.")
    return _icon(config.stores_dir() / store_id / app_id / "icon.svg")


@app.get("/api/icons/app/{app_id}")
def app_icon(app_id: str):
    if not stores.ID_RE.match(app_id):
        raise HTTPException(404, "Kein Symbol.")
    return _icon(config.apps_dir() / app_id / "icon.svg")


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
        raise HTTPException(404, "Nicht gefunden.")
    base = WEB_DIR.resolve()
    target = (base / path).resolve()
    if path and target.is_file() and base in target.parents:
        return FileResponse(target)
    index = base / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Oberfläche nicht gebaut."}, status_code=503)


def serve() -> None:
    import uvicorn
    uvicorn.run(app, host=os.environ.get("COINNODEOS_HOST", "0.0.0.0"), port=int(os.environ.get("COINNODEOS_PORT", "80")), log_level="info", proxy_headers=False)


if __name__ == "__main__":
    serve()
