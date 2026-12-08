"""App-Stores im Umbrel-Format.

Ein Store ist ein Git-Repository mit `umbrel-app-store.yml` (id, name) und einem Ordner pro App.
Jeder App-Ordner enthält `umbrel-app.yml`, `docker-compose.yml` und meist `icon.svg`.
"""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

import yaml

from . import config
from .i18n import L
from .run import run

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
URL_RE = re.compile(r"^https://[A-Za-z0-9.-]+(:\d+)?/[A-Za-z0-9._~/%-]+$")


class StoreError(Exception):
    pass


def valid_url(url: str) -> bool:
    return bool(URL_RE.match(url)) and ".." not in url


def _read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise StoreError(L(f"{path.name} lässt sich nicht lesen: {e}", f"{path.name} cannot be read: {e}")) from e
    if not isinstance(data, dict):
        raise StoreError(L(f"{path.name} hat kein gültiges Format.", f"{path.name} does not have a valid format."))
    return data


def store_meta(path: Path) -> dict:
    meta = _read_yaml(path / "umbrel-app-store.yml")
    sid = str(meta.get("id", ""))
    if not ID_RE.match(sid):
        raise StoreError(L(f"Ungültige Store-ID „{sid}“.", f"Invalid store ID \"{sid}\"."))
    return {"id": sid, "name": str(meta.get("name") or sid)}


def _clone(url: str, log=print) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="store-", dir=config.root()))
    r = run(["git", "clone", "--depth", "1", "--quiet", "--", url, str(tmp / "repo")], timeout=180)
    if not r.ok:
        shutil.rmtree(tmp, ignore_errors=True)
        raise StoreError(L(f"Store konnte nicht geladen werden: {(r.err or r.out).strip()[:300]}", f"The store could not be loaded: {(r.err or r.out).strip()[:300]}"))
    log(L(f"{url} geladen", f"{url} loaded"))
    return tmp


def sync(url: str, log=print) -> dict:
    """Lädt einen Store neu und legt ihn unter stores/<id> ab."""
    if not valid_url(url):
        raise StoreError(L("Die Store-Adresse muss mit https:// beginnen.", "The store address must start with https://."))
    config.root().mkdir(parents=True, exist_ok=True)
    tmp = _clone(url, log)
    try:
        repo = tmp / "repo"
        meta = store_meta(repo)
        dest = config.stores_dir() / meta["id"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        (repo / ".coinnodeos-url").write_text(url, encoding="utf-8")
        old = dest.with_name(dest.name + ".old")
        shutil.rmtree(old, ignore_errors=True)
        if dest.exists():
            prev = (dest / ".coinnodeos-url")
            if prev.exists() and prev.read_text(encoding="utf-8").strip() != url:
                raise StoreError(L(f"Ein anderer Store mit der ID „{meta['id']}“ ist schon eingetragen.", f"Another store with the ID \"{meta['id']}\" is already added."))
            dest.rename(old)
        repo.rename(dest)
        shutil.rmtree(old, ignore_errors=True)
        return meta
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def add(url: str, log=print) -> dict:
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    meta = sync(url, log)
    config.update(lambda d: d["stores"].append(url) if url not in d["stores"] else None)
    return meta


def remove(store_id: str) -> None:
    for s in list_stores():
        if s["id"] == store_id:
            config.update(lambda d: d.__setitem__("stores", [u for u in d["stores"] if u != s["url"]]))
            shutil.rmtree(config.stores_dir() / store_id, ignore_errors=True)
            return
    raise StoreError(L("Store nicht gefunden.", "Store not found."))


def refresh_all(log=print) -> list[str]:
    errors = []
    for url in config.load()["stores"]:
        try:
            sync(url, log)
        except StoreError as e:
            errors.append(f"{url}: {e}")
            log(L(f"Fehler bei {url}: {e}", f"Error with {url}: {e}"))
    return errors


def list_stores() -> list[dict]:
    out = []
    urls = config.load()["stores"]
    loaded = {}
    d = config.stores_dir()
    if d.exists():
        for p in sorted(d.iterdir()):
            if p.is_dir() and not p.name.endswith(".old") and (p / ".coinnodeos-url").exists():
                loaded[(p / ".coinnodeos-url").read_text(encoding="utf-8").strip()] = p
    for url in urls:
        p = loaded.get(url)
        if p:
            try:
                meta = store_meta(p)
                out.append({**meta, "url": url, "loaded": True, "apps": len(app_dirs(p))})
                continue
            except StoreError:
                pass
        out.append({"id": None, "name": url, "url": url, "loaded": False, "apps": 0})
    return out


def app_dirs(store_path: Path) -> list[Path]:
    return sorted(p for p in store_path.iterdir() if p.is_dir() and (p / "umbrel-app.yml").exists())


def compose_port(compose: dict) -> int | None:
    proxy = (compose.get("services") or {}).get("app_proxy") or {}
    env = proxy.get("environment") or {}
    if isinstance(env, list):
        env = dict(e.split("=", 1) for e in env if "=" in e)
    try:
        return int(env.get("APP_PORT")) if env.get("APP_PORT") else None
    except (TypeError, ValueError):
        return None


def published_ports(compose: dict) -> list[int]:
    """Host-Ports, die eine App öffnet (z. B. "9876:9876" oder "8780:8780/tcp")."""
    out = []
    for svc in (compose.get("services") or {}).values():
        for p in (svc or {}).get("ports") or []:
            if isinstance(p, dict):
                hp = p.get("published")
            else:
                parts = str(p).split("/")[0].split(":")
                hp = parts[-2] if len(parts) >= 2 else None
            if hp and str(hp).isdigit():
                out.append(int(hp))
    return sorted(set(out))


def read_app(app_path: Path, store_id: str | None) -> dict:
    m = _read_yaml(app_path / "umbrel-app.yml")
    app_id = str(m.get("id", ""))
    if not ID_RE.match(app_id) or app_id != app_path.name:
        raise StoreError(L(f"Ungültige App-ID in {app_path.name}.", f"Invalid app ID in {app_path.name}."))
    compose = _read_yaml(app_path / "docker-compose.yml")
    port = m.get("port") if isinstance(m.get("port"), int) else compose_port(compose)
    return {
        "id": app_id,
        "store": store_id,
        "name": str(m.get("name") or app_id),
        "version": str(m.get("version") or ""),
        "tagline": str(m.get("tagline") or ""),
        "description": str(m.get("description") or ""),
        "category": str(m.get("category") or ""),
        "website": str(m.get("website") or ""),
        "port": port,
        "ports": published_ports(compose),
        "has_icon": (app_path / "icon.svg").exists(),
    }


def catalog() -> list[dict]:
    apps = []
    for s in list_stores():
        if not s["loaded"]:
            continue
        for p in app_dirs(config.stores_dir() / s["id"]):
            try:
                apps.append({**read_app(p, s["id"]), "store_name": s["name"]})
            except StoreError:
                continue
    return apps


def find_app(app_id: str) -> Path | None:
    if not ID_RE.match(app_id):
        return None
    for s in list_stores():
        if s["loaded"]:
            p = config.stores_dir() / s["id"] / app_id
            if (p / "umbrel-app.yml").exists():
                return p
    return None
