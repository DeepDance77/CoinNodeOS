"""Flotten-Übersicht: alle Miner, die auf den installierten Pool-Apps minen.

Quelle 1: die Pool-Apps selbst. Jede App mit Dashboard-Port wird unter http://127.0.0.1:<port>/api/miners gefragt
(Format der DeepDance-Solo-Pools: Worker, IP, Status, Hashrate-Fenster, Shares, beste Difficulty).
Quelle 2: Bitaxe/NerdQAxe (AxeOS) und NMMiner unter http://<IP>/api/system/info, für Temperatur, Leistung, Lüfter, Modell.
Nur wenn dort nichts kommt: Harlo-OS unter http://<IP>/api/telemetry (Feldnamen nicht offiziell dokumentiert, siehe parse_harlo).

Damit das sparsam bleibt, wird höchstens alle 15 Sekunden neu gefragt und parallel mit kurzen Zeitgrenzen.
"""
from __future__ import annotations

import ipaddress
import json
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import config

CACHE_SECONDS = 15
DEVICE_CACHE_SECONDS = 30
_lock = threading.Lock()
_cache: dict = {"t": 0.0, "data": None}
_devices: dict[str, tuple[float, dict | None]] = {}
_known_pools: set[str] = set()   # Apps, die schon einmal Miner-Daten geliefert haben


def _get_json(url: str, timeout: float = 3.0):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "CoinNodeOS"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - nur http im Heimnetz
        if r.status != 200:
            return None
        return json.loads(r.read(2_000_000).decode("utf-8", "replace"))


def _private_ip(ip: str | None) -> bool:
    try:
        a = ipaddress.ip_address(ip or "")
    except ValueError:
        return False
    return a.is_private and not a.is_loopback


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f


def parse_axeos(info: dict) -> dict:
    """AxeOS meldet die Hashrate in GH/s. Wir rechnen in H/s."""
    hr = _num(info.get("hashRate"))
    return {
        "model": info.get("deviceModel") or (f"Board {info['boardVersion']}" if info.get("boardVersion") else None),
        "asic": info.get("ASICModel"),
        "hostname": info.get("hostname"),
        "firmware": info.get("version"),
        "hashrate": hr * 1e9 if hr is not None else None,
        "temp": _num(info.get("temp")),
        "vr_temp": _num(info.get("vrTemp")),
        "power": _num(info.get("power")),
        "fan_rpm": _num(info.get("fanrpm")),
        "fan_percent": _num(info.get("fanspeed")),
        "best_diff": info.get("bestDiff"),
        "best_session_diff": info.get("bestSessionDiff"),
        "uptime_s": _num(info.get("uptimeSeconds")),
        "shares_accepted": info.get("sharesAccepted"),
        "shares_rejected": info.get("sharesRejected"),
        "stratum": f"{info.get('stratumURL')}:{info.get('stratumPort')}" if info.get("stratumURL") else None,
    }


def is_nmminer(info: dict) -> bool:
    return isinstance(info.get("miner"), dict) and "hashRate" in info["miner"] and isinstance(info.get("identity"), dict)


def parse_nmminer(info: dict) -> dict:
    """NMMiner (ESP32-Lotterieminer): gleiche Adresse wie AxeOS, aber verschachtelt. Hashrate in GH/s.
    Quelle: NMMiner API Reference (Firmware 2.1.0). Leistung meldet das Gerät nicht."""
    ident, m = info.get("identity") or {}, info.get("miner") or {}
    temps = info.get("temps") if isinstance(info.get("temps"), dict) else {}
    st = info.get("stratum") if isinstance(info.get("stratum"), dict) else {}
    hr = _num(m.get("hashRate"))
    return {
        "model": ident.get("hwModel") or "NMMiner",
        "asic": None,
        "hostname": ident.get("hostName"),
        "firmware": ident.get("fwVersion"),
        "hashrate": hr * 1e9 if hr is not None else None,
        "temp": _num(temps.get("asic")) if temps.get("asic") is not None else _num(temps.get("vcore")),
        "vr_temp": None,
        "power": None,
        "fan_rpm": None,
        "fan_percent": None,
        "best_diff": m.get("bestDiffEver"),
        "best_session_diff": m.get("bestDiffSession"),
        "uptime_s": _num(m.get("uptimeSeconds")),
        "shares_accepted": m.get("sAccepted"),
        "shares_rejected": m.get("sRejected"),
        "stratum": st.get("url"),
    }


def _first(*vals):
    for v in vals:
        if v not in (None, ""):
            return v
    return None


def is_harlo(t: dict) -> bool:
    if str(t.get("firmware") or "").lower().startswith("harlo-os"):
        return True
    return "hashrate_ghs" in t and any(k in t for k in ("asic_temp_c", "device_power_w", "miner_name", "asic_paused"))


def parse_harlo(t: dict) -> dict:
    """Harlo-OS /api/telemetry. Hashrate in GH/s. Die Feldnamen sind nicht offiziell dokumentiert; sie stammen aus
    der Firmware-Analyse des Projekts HashFleet (SMWARREN/HashFleet, MinerHarloOSDriver.swift)."""
    hr = _num(t.get("hashrate_ghs"))
    profile = t.get("profile") if isinstance(t.get("profile"), dict) else {}
    fans = [f for f in (t.get("fans") or []) if isinstance(f, dict)] if isinstance(t.get("fans"), list) else []
    fan = fans[0] if fans else {}
    pools = [p for p in (t.get("pools") or []) if isinstance(p, dict)] if isinstance(t.get("pools"), list) else []
    p1 = pools[0] if pools else {}
    acc = [p.get("accepted_shares") for p in pools if isinstance(p.get("accepted_shares"), (int, float))]
    rej = [p.get("rejected_shares") for p in pools if isinstance(p.get("rejected_shares"), (int, float))]
    return {
        "model": _first(profile.get("name"), t.get("device_model"), profile.get("id"), "Harlo-OS"),
        "asic": _first(profile.get("asic_model"), t.get("asic_model")),
        "hostname": _first(t.get("miner_name"), profile.get("name")),
        "firmware": _first(t.get("firmware_version"), t.get("version"), t.get("firmware")),
        "hashrate": hr * 1e9 if hr is not None else None,
        "temp": _num(t.get("asic_temp_c")),
        "vr_temp": _num(t.get("vr_temp_c")),
        "power": _num(_first(t.get("device_power_w"), t.get("asic_rail_power_w"))),
        "fan_rpm": _num(fan.get("rpm")),
        "fan_percent": _num(_first(fan.get("percent"), fan.get("applied_percent"), t.get("fan_duty_pct"))),
        "best_diff": t.get("best_share_all_time"),
        "best_session_diff": t.get("best_share_session"),
        "uptime_s": _num(t.get("uptime_seconds")),
        "shares_accepted": int(sum(acc)) if acc else None,
        "shares_rejected": int(sum(rej)) if rej else None,
        "stratum": f"{p1.get('host')}:{p1.get('port')}" if p1.get("host") and p1.get("port") else p1.get("host"),
    }


_harlo_ips: set[str] = set()   # IPs, die AxeOS nicht kennen, aber Harlo-OS sprechen


def _harlo(ip: str) -> dict | None:
    try:
        t = _get_json(f"http://{ip}/api/telemetry", timeout=2.0)
    except (OSError, ValueError):
        return None
    return parse_harlo(t) if isinstance(t, dict) and is_harlo(t) else None


def device_info(ip: str) -> dict | None:
    now = time.time()
    hit = _devices.get(ip)
    if hit and now - hit[0] < DEVICE_CACHE_SECONDS:
        return hit[1]
    res = None
    if ip in _harlo_ips:
        res = _harlo(ip)
    if res is None:
        try:
            data = _get_json(f"http://{ip}/api/system/info", timeout=2.0)
            if isinstance(data, dict) and "hashRate" in data:
                res = parse_axeos(data)
            elif isinstance(data, dict) and is_nmminer(data):
                res = parse_nmminer(data)
        except (OSError, ValueError):
            res = None
        if res is None:                       # kein AxeOS: vielleicht Harlo-OS
            res = _harlo(ip)
            (_harlo_ips.add if res else _harlo_ips.discard)(ip)
        else:
            _harlo_ips.discard(ip)
    _devices[ip] = (now, res)
    return res


def _pool(app: dict) -> dict:
    out = {"app": app["id"], "name": app.get("name") or app["id"], "reachable": False, "miners": [], "hashrate": None}
    port = app.get("port")
    if not port:
        return out
    try:
        data = _get_json(f"http://127.0.0.1:{int(port)}/api/miners")
    except (OSError, ValueError):
        return out
    if not isinstance(data, dict) or not isinstance(data.get("miners"), list):
        return out
    out["reachable"] = True
    totals = data.get("totals") or {}
    win = (totals.get("hashrate") or {}).get("5m") or {}
    out["hashrate"] = _num(win.get("hashrate"))
    for m in data["miners"]:
        if not isinstance(m, dict):
            continue
        out["miners"].append({
            "app": app["id"], "app_name": out["name"], "worker": str(m.get("worker") or "?")[:80],
            "ip": m.get("ip") if _private_ip(m.get("ip")) else None, "status": m.get("status"), "online": bool(m.get("online")),
            "hashrate": _num(m.get("hashrate_current")), "hashrate_avg": _num(m.get("hashrate_average")),
            "accepted": m.get("accepted"), "rejected": m.get("rejected"), "best_share": m.get("best_share_difficulty"),
            "last_share_ago": _num(m.get("last_share_ago")), "connected_for": _num(m.get("connected_for")),
            "blocks": m.get("blocks_accepted"), "user_agent": str(m.get("user_agent") or "")[:80],
        })
    return out


OFFLINE_HIDE_SECONDS = 300          # Offline-Miner nach ca. 5 Minuten ausblenden
_offline_since: dict[tuple[str, str], float] = {}


def visible(miners: list[dict], now: float | None = None) -> list[dict]:
    """Blendet Offline-Miner aus, die schon über 5 Minuten weg sind oder mit derselben IP auf einem anderen Coin minen."""
    now = time.time() if now is None else now
    online_ips = {m["ip"] for m in miners if m["online"] and m["ip"]}
    out, seen = [], set()
    for m in miners:
        key = (m["app"], m["worker"])
        if m["online"]:
            _offline_since.pop(key, None)
            out.append(m)
            continue
        seen.add(key)
        since = _offline_since.setdefault(key, now)
        gone = max(now - since, m.get("last_share_ago") or 0)
        if m["ip"] and m["ip"] in online_ips:
            continue                    # derselbe Miner mint gerade auf einem anderen Coin
        if gone >= OFFLINE_HIDE_SECONDS:
            continue
        out.append(m)
    for key in [k for k in _offline_since if k not in seen]:
        _offline_since.pop(key, None)
    return out


def fleet(force: bool = False) -> dict:
    with _lock:
        if not force and _cache["data"] is not None and time.time() - _cache["t"] < CACHE_SECONDS:
            return _cache["data"]
    # Pausierte Apps (von Hand gestoppt, bleiben beim Hochfahren aus) gehören nicht in die Flotte, auch wenn sie
    # früher einmal Daten geliefert haben oder ihr Container noch nicht ganz heruntergefahren ist.
    recs = config.load()["installed"]
    paused = {k for k, v in recs.items() if not v.get("autostart", True)}
    _known_pools.difference_update(paused)
    installed = [{"id": k, **v} for k, v in recs.items() if k not in paused]
    with ThreadPoolExecutor(max_workers=8) as ex:
        pools = list(ex.map(_pool, installed))
        miners = [m for p in pools for m in p["miners"]]
        ips = sorted({m["ip"] for m in miners if m["ip"] and m["online"]})
        infos = dict(zip(ips, ex.map(device_info, ips)))
    _known_pools.update(p["app"] for p in pools if p["reachable"])
    miners = visible(miners)
    for m in miners:
        m["device"] = infos.get(m["ip"]) if m["online"] else None
    online = [m for m in miners if m["online"]]
    pool_rates = [p["hashrate"] for p in pools if p["reachable"] and p["hashrate"] is not None]
    device_rate = sum(m["device"]["hashrate"] for m in online if m["device"] and m["device"]["hashrate"])
    data = {
        "updated": int(time.time()),
        "hashrate": sum(pool_rates) if pool_rates else None,          # aus den Shares der Pools (Schätzung)
        "hashrate_devices": device_rate or None,                       # wie die Miner sie selbst melden
        "power": sum(m["device"]["power"] for m in online if m["device"] and m["device"]["power"]) or None,
        "workers_online": len(online),
        "workers_total": len(miners),
        "pools": [{k: p[k] for k in ("app", "name", "reachable", "hashrate")} | {"online": sum(1 for m in p["miners"] if m["online"])}
                  for p in pools if p["reachable"] or p["app"] in _known_pools],
        "miners": sorted(miners, key=lambda m: (not m["online"], -(m["hashrate"] or 0))),
    }
    with _lock:
        _cache.update(t=time.time(), data=data)
    return data
