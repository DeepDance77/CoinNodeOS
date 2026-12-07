"""Pfade und gespeicherte Einstellungen.

Alles liegt unter COINNODEOS_ROOT (Standard /var/lib/coinnodeos):
  config.json          Passwort-Hash, Stores, installierte Apps
  stores/<store-id>/   Klon des Store-Repositorys
  apps/<app-id>/       Kopie von Manifest und Compose-Datei der installierten App
  app-data/<app-id>/   Daten der App (APP_DATA_DIR)
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

DEFAULT_STORE = "https://github.com/DeepDance77/deepdance-solo-pools-store"


def root() -> Path:
    return Path(os.environ.get("COINNODEOS_ROOT", "/var/lib/coinnodeos"))


def stores_dir() -> Path:
    return root() / "stores"


def apps_dir() -> Path:
    return root() / "apps"


def app_data_dir() -> Path:
    return root() / "app-data"


_lock = threading.RLock()


def _path() -> Path:
    return root() / "config.json"


def _defaults() -> dict:
    return {"password_hash": None, "stores": [DEFAULT_STORE], "installed": {}}


def load() -> dict:
    with _lock:
        p = _path()
        if not p.exists():
            return _defaults()
        data = json.loads(p.read_text(encoding="utf-8"))
        base = _defaults()
        base.update(data)
        return base


def save(data: dict) -> None:
    with _lock:
        p = _path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, p)


def update(fn) -> dict:
    """Liest die Einstellungen, ändert sie mit fn(data) und speichert sie in einem Schritt."""
    with _lock:
        data = load()
        fn(data)
        save(data)
        return data
