"""Flotten-Übersicht: alle Miner, die auf den installierten Pool-Apps minen.

Quelle 1: die Pool-Apps selbst. Jede App mit Dashboard-Port wird unter http://127.0.0.1:<port>/api/miners gefragt
(Format der DeepDance-Solo-Pools: Worker, IP, Status, Hashrate-Fenster, Shares, beste Difficulty).
Quelle 2: Bitaxe/NerdQAxe (AxeOS) unter http://<IP>/api/system/info, für Temperatur, Leistung, Lüfter, Modell.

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


def device_info(ip: str) -> dict | None:
    now = time.time()
    hit = _devices.get(ip)
    if hit and now - hit[0] < DEVICE_CACHE_SECONDS:
        return hit[1]
    try:
        data = _get_json(f"http://{ip}/api/system/info", timeout=2.0)
        res = parse_axeos(data) if isinstance(data, dict) and "hashRate" in data else None
    except (OSError, ValueError):
        res = None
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
    installed = [{"id": k, **v} for k, v in config.load()["installed"].items()]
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
