"""SSH-Zugang: an/aus, Passwort des Benutzers coinnode, Schlüssel, Anmeldung per Passwort an/aus."""
from __future__ import annotations

import os
import pwd
import re
from pathlib import Path

from .i18n import L
from .run import run

USER = os.environ.get("COINNODEOS_SSH_USER", "coinnode")
DROPIN = Path(os.environ.get("COINNODEOS_SSHD_DROPIN", "/etc/ssh/sshd_config.d/00-coinnodeos.conf"))
KEY_RE = re.compile(r"^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/=]{40,16384}( [^\r\n]{0,200})?$")


class SshError(Exception):
    pass


def _home() -> Path:
    try:
        return Path(pwd.getpwnam(USER).pw_dir)
    except KeyError:
        return Path("/home") / USER


def _keys_file() -> Path:
    return _home() / ".ssh" / "authorized_keys"


def _keys() -> list[str]:
    try:
        return [k.strip() for k in _keys_file().read_text(encoding="utf-8").splitlines() if k.strip() and not k.startswith("#")]
    except OSError:
        return []


def _fingerprint(key: str) -> str:
    r = run(["ssh-keygen", "-lf", "-"], timeout=10, input=key + "\n")
    return r.out.strip() if r.ok else key[:40] + "…"


def _password_login() -> bool:
    try:
        text = DROPIN.read_text(encoding="utf-8")
    except OSError:
        return True
    return "PasswordAuthentication no" not in text


def status() -> dict:
    active = run(["systemctl", "is-active", "ssh"], timeout=10).out.strip() == "active"
    enabled = run(["systemctl", "is-enabled", "ssh"], timeout=10).out.strip() == "enabled"
    keys = _keys()
    return {"user": USER, "active": active, "enabled": enabled, "password_login": _password_login(),
            "keys": [{"index": i, "fingerprint": _fingerprint(k), "comment": k.split(" ", 2)[2] if k.count(" ") >= 2 else ""} for i, k in enumerate(keys)]}


def set_enabled(on: bool) -> dict:
    cmd = ["systemctl", "enable", "--now", "ssh"] if on else ["systemctl", "disable", "--now", "ssh"]
    r = run(cmd, timeout=60)
    if not on:
        run(["systemctl", "disable", "--now", "ssh.socket"], timeout=30)
    if not r.ok:
        raise SshError(L("SSH ließ sich nicht umschalten: ", "Could not switch SSH: ") + (r.err or r.out).strip()[:200])
    return status()


def set_password(password: str) -> None:
    if len(password) < 8 or "\n" in password or ":" in password:
        raise SshError(L("Das Passwort braucht mindestens 8 Zeichen und darf keinen Doppelpunkt enthalten.",
                         "The password needs at least 8 characters and must not contain a colon."))
    r = run(["chpasswd"], timeout=30, input=f"{USER}:{password}\n")
    if not r.ok:
        raise SshError(L("Passwort ließ sich nicht setzen: ", "Could not set the password: ") + (r.err or r.out).strip()[:200])


def _write_keys(keys: list[str]) -> None:
    f = _keys_file()
    f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    f.write_text("".join(k + "\n" for k in keys), encoding="utf-8")
    os.chmod(f, 0o600)
    try:
        pw = pwd.getpwnam(USER)
        os.chown(f.parent, pw.pw_uid, pw.pw_gid)
        os.chown(f, pw.pw_uid, pw.pw_gid)
    except (KeyError, PermissionError):
        pass


def add_key(key: str) -> dict:
    key = " ".join(key.strip().split())
    if not KEY_RE.match(key):
        raise SshError(L("Das sieht nicht wie ein öffentlicher SSH-Schlüssel aus (z. B. „ssh-ed25519 AAAA… name“).",
                         "This does not look like a public SSH key (e.g. \"ssh-ed25519 AAAA… name\")."))
    keys = _keys()
    if key not in keys:
        _write_keys(keys + [key])
    return status()


def remove_key(index: int) -> dict:
    keys = _keys()
    if not 0 <= index < len(keys):
        raise SshError(L("Schlüssel nicht gefunden.", "Key not found."))
    del keys[index]
    if not keys and not _password_login():
        raise SshError(L("Das ist der letzte Schlüssel. Schalte zuerst die Anmeldung per Passwort ein.",
                         "This is the last key. Turn on password login first."))
    _write_keys(keys)
    return status()


def set_password_login(on: bool) -> dict:
    if not on and not _keys():
        raise SshError(L("Trage zuerst einen SSH-Schlüssel ein, sonst kommst du nicht mehr per SSH hinein.",
                         "Add an SSH key first, otherwise you can no longer log in via SSH."))
    DROPIN.parent.mkdir(parents=True, exist_ok=True)
    DROPIN.write_text(f"# CoinNodeOS\nPasswordAuthentication {'yes' if on else 'no'}\nKbdInteractiveAuthentication {'yes' if on else 'no'}\n", encoding="utf-8")
    run(["systemctl", "reload", "ssh"], timeout=30)
    return status()
