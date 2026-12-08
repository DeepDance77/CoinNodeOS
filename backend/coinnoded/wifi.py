"""WLAN über NetworkManager (nmcli). Auf Pi und PC gleich."""
from __future__ import annotations

import re
from pathlib import Path

from .i18n import L
from .run import run

COUNTRY_RE = re.compile(r"^[A-Z]{2}$")


class WifiError(Exception):
    pass


def split_terse(line: str) -> list[str]:
    """nmcli -t trennt mit ':' und schützt ':' und '\\' im Inhalt mit '\\'."""
    out, cur, esc = [], [], False
    for ch in line:
        if esc:
            cur.append(ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def _nmcli(*args: str, timeout: float = 30):
    return run(["nmcli", *args], timeout=timeout)


def device() -> str | None:
    r = _nmcli("-t", "-f", "DEVICE,TYPE,STATE", "device")
    if not r.ok:
        return None
    for line in r.out.splitlines():
        f = split_terse(line)
        if len(f) >= 2 and f[1] == "wifi":
            return f[0]
    return None


def country() -> str | None:
    r = run(["iw", "reg", "get"], timeout=10)
    m = re.search(r"country ([A-Z]{2})", r.out)
    return m.group(1) if m and m.group(1) != "00" else None


def status(rescan: bool = False) -> dict:
    r = _nmcli("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device")
    if r.code == 127:
        return {"available": False, "reason": "no-nmcli", "networks": [], "wired": []}
    dev, wired, current, state = None, [], None, None
    for line in r.out.splitlines():
        f = split_terse(line)
        if len(f) < 4:
            continue
        if f[1] == "wifi" and not dev:
            dev, state, current = f[0], f[2], (f[3] or None)
        elif f[1] == "ethernet":
            wired.append({"device": f[0], "state": f[2]})
    if not dev:
        return {"available": False, "reason": "no-device", "networks": [], "wired": wired}
    enabled = _nmcli("radio", "wifi").out.strip() == "enabled"
    nets: dict[str, dict] = {}
    if enabled:
        r = _nmcli("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes" if rescan else "auto", timeout=40)
        for line in r.out.splitlines():
            f = split_terse(line)
            if len(f) < 4 or not f[1]:
                continue
            ssid = f[1]
            sig = int(f[2]) if f[2].isdigit() else 0
            prev = nets.get(ssid)
            if prev is None or sig > prev["signal"] or f[0] == "*":
                nets[ssid] = {"ssid": ssid, "signal": sig, "secure": bool(f[3] and f[3] != "--"), "in_use": f[0] == "*" or (prev or {}).get("in_use", False)}
    saved = set()
    r = _nmcli("-t", "-f", "NAME,TYPE", "connection", "show")
    for line in r.out.splitlines():
        f = split_terse(line)
        if len(f) >= 2 and f[1] in ("802-11-wireless", "wifi"):
            saved.add(f[0])
    return {"available": True, "device": dev, "enabled": enabled, "state": state, "connection": current,
            "country": country(), "saved": sorted(saved),
            "networks": sorted(nets.values(), key=lambda n: (not n["in_use"], -n["signal"])), "wired": wired}


def set_country(code: str) -> None:
    code = code.upper()
    if not COUNTRY_RE.match(code):
        raise WifiError(L("Ungültiges Land.", "Invalid country."))
    if Path("/usr/bin/raspi-config").exists():
        run(["raspi-config", "nonint", "do_wifi_country", code], timeout=60)
    else:
        run(["iw", "reg", "set", code], timeout=10)
        Path("/etc/modprobe.d").mkdir(parents=True, exist_ok=True)
        Path("/etc/modprobe.d/coinnodeos-wifi.conf").write_text(f"options cfg80211 ieee80211_regdom={code}\n", encoding="utf-8")
    run(["rfkill", "unblock", "wifi"], timeout=10)


def set_enabled(on: bool) -> None:
    if on:
        run(["rfkill", "unblock", "wifi"], timeout=10)
    _nmcli("radio", "wifi", "on" if on else "off")


def connect(ssid: str, password: str | None, hidden: bool = False) -> None:
    if not ssid or len(ssid) > 32 or "\n" in ssid:
        raise WifiError(L("Ungültiger Netzwerkname.", "Invalid network name."))
    if password is not None and password != "" and not (8 <= len(password) <= 63):
        raise WifiError(L("Das WLAN-Passwort hat 8 bis 63 Zeichen.", "The Wi-Fi password has 8 to 63 characters."))
    dev = device()
    if not dev:
        raise WifiError(L("Kein WLAN-Gerät gefunden.", "No Wi-Fi device found."))
    run(["rfkill", "unblock", "wifi"], timeout=10)
    args = ["device", "wifi", "connect", ssid, "ifname", dev]
    if password:
        args += ["password", password]
    if hidden:
        args += ["hidden", "yes"]
    r = _nmcli(*args, timeout=60)
    if not r.ok:
        msg = (r.err or r.out).strip()
        if "Secrets were required" in msg or "802-1x" in msg or "psk" in msg.lower():
            raise WifiError(L("Verbindung fehlgeschlagen: Passwort falsch?", "Connection failed: wrong password?"))
        raise WifiError(L("Verbindung fehlgeschlagen: ", "Connection failed: ") + msg[:200])


def disconnect() -> None:
    dev = device()
    if dev:
        _nmcli("device", "disconnect", dev)


def forget(name: str) -> None:
    if not name or len(name) > 64:
        raise WifiError(L("Ungültiger Name.", "Invalid name."))
    r = _nmcli("connection", "delete", "id", name)
    if not r.ok:
        raise WifiError(L("Netzwerk nicht gefunden.", "Network not found."))
