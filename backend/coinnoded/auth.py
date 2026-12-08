"""Anmeldung: ein Passwort für die Oberfläche, Sitzungen per Cookie.

Das Passwort wird beim ersten Aufruf gesetzt (wie bei umbrelOS). Gespeichert wird nur ein scrypt-Hash.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time

from .i18n import L
from . import config

SESSION_COOKIE = "cnos_session"
SESSION_SECONDS = 30 * 24 * 3600
MIN_PASSWORD = 8

_sessions: dict[str, float] = {}
_fails: dict[str, list[float]] = {}
_lock = threading.Lock()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algo, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(digest.hex(), digest_hex)


def is_setup() -> bool:
    return bool(config.load().get("password_hash"))


def set_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ValueError(L(f"Das Passwort braucht mindestens {MIN_PASSWORD} Zeichen.", f"The password needs at least {MIN_PASSWORD} characters."))
    h = hash_password(password)
    config.update(lambda d: d.__setitem__("password_hash", h))
    with _lock:
        _sessions.clear()
        _store()


def too_many_failures(client: str) -> bool:
    now = time.time()
    with _lock:
        recent = [t for t in _fails.get(client, []) if now - t < 300]
        _fails[client] = recent
        return len(recent) >= 10


def note_failure(client: str) -> None:
    with _lock:
        _fails.setdefault(client, []).append(time.time())


# Sitzungen überleben einen Neustart (wichtig für den Kiosk). Gespeichert wird nur ein Hash des Cookies.
_loaded = False


def _key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _file():
    return config.root() / "sessions.json"


def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        now = time.time()
        _sessions.update({k: float(v) for k, v in data.items() if float(v) > now})
    except (OSError, ValueError, TypeError):
        pass


def _store() -> None:
    try:
        f = _file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(_sessions), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, f)
    except OSError:
        pass


def new_session() -> str:
    token = secrets.token_urlsafe(32)
    with _lock:
        _load()
        now = time.time()
        for k in [k for k, v in _sessions.items() if v < now]:
            _sessions.pop(k, None)
        _sessions[_key(token)] = now + SESSION_SECONDS
        _store()
    return token


def valid_session(token: str | None) -> bool:
    if not token:
        return False
    with _lock:
        _load()
        exp = _sessions.get(_key(token))
        if exp is None:
            return False
        if exp < time.time():
            _sessions.pop(_key(token), None)
            return False
        return True


def end_session(token: str | None) -> None:
    with _lock:
        _load()
        _sessions.pop(_key(token or ""), None)
        _store()


def reset_cache() -> None:
    """Nur für Tests."""
    global _loaded
    with _lock:
        _sessions.clear()
        _loaded = False
