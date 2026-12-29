"""Coin-Vergleich für die Seite „Difficulty“: Difficulty, Blockbelohnung und Kurs je installierter Pool-App.

Difficulty und Belohnung kommen aus der Pool-App selbst (GET /api/node, aus dem Block-Template der eigenen Node).
Kurse kommen von CoinGecko (ohne Konto), höchstens alle 10 Minuten. Alles andere rechnet die Oberfläche aus
der Hashrate der Flotte.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import config
from .miners import _get_json, _num

# App-ID → Coin. decimals: Nachkommastellen der kleinsten Einheit (für pow_reward_units / next_reward_units).
COINS: dict[str, dict] = {
    "ppc-solo-bitcoin": {"symbol": "BTC", "name": "Bitcoin", "gecko": "bitcoin", "decimals": 8},
    "ppc-solo-pool": {"symbol": "PPC", "name": "Peercoin", "gecko": "peercoin", "decimals": 6},
    "ppc-solo-digibyte": {"symbol": "DGB", "name": "DigiByte", "gecko": "digibyte", "decimals": 8},
    "ppc-solo-ecash": {"symbol": "XEC", "name": "eCash", "gecko": "ecash", "decimals": 2},
    "ppc-solo-bitcoincash": {"symbol": "BCH", "name": "Bitcoin Cash", "gecko": "bitcoin-cash", "decimals": 8},
    "ppc-solo-bitcoinsilver": {"symbol": "BTCS", "name": "Bitcoin Silver", "gecko": "bitcoin-silver-2", "decimals": 8},
    "ppc-solo-fractalbitcoin": {"symbol": "FB", "name": "Fractal Bitcoin", "gecko": "fractal-bitcoin", "decimals": 8},
    "ppc-solo-cheetahcoin": {"symbol": "CHTA", "name": "Cheetahcoin", "gecko": "cheetahcoin", "decimals": 8},
    "ppc-solo-emark": {"symbol": "DEM", "name": "Deutsche eMark", "gecko": "deutsche-emark", "decimals": 6},
    "ppc-solo-bitcoinsv": {"symbol": "BSV", "name": "Bitcoin SV", "gecko": "bitcoin-cash-sv", "decimals": 8},
    "ppc-solo-bch2": {"symbol": "BCH2", "name": "Bitcoin Cash II", "gecko": "bitcoin-cash-ii", "decimals": 8},
}

PRICE_URL = "https://api.coingecko.com/api/v3/simple/price"
PRICE_SECONDS = 600
NODE_SECONDS = 60
DIFF1 = 0xFFFF * 2 ** 208          # Ziel bei Difficulty 1 (SHA256d)

_lock = threading.Lock()
_prices: dict = {"t": 0.0, "data": {}, "error": None}
_nodes: dict[str, tuple[float, dict | None]] = {}


def target_difficulty(target_hex) -> float | None:
    """Difficulty aus dem Ziel des nächsten Blocks (genauer als die des letzten Blocks)."""
    try:
        t = int(str(target_hex), 16)
    except (TypeError, ValueError):
        return None
    return DIFF1 / t if t > 0 else None


def parse_node(data: dict, coin: dict) -> dict:
    sym = coin["symbol"].lower()
    reward = None
    for key in (f"pow_reward_{sym}", f"next_reward_{sym}"):
        reward = _num(data.get(key))
        if reward is not None:
            break
    if reward is None:
        units = data.get("pow_reward_units", data.get("next_reward_units"))
        if isinstance(units, int) and not isinstance(units, bool):
            reward = units / 10 ** coin["decimals"]
    diff = target_difficulty(data.get("next_target"))
    source = "template"
    if diff is None:
        diff = _num(data.get("difficulty_pow")) or _num(data.get("difficulty_tip"))
        source = "node"
    return {
        "state": data.get("state"),
        "synced": data.get("state") == "synced",
        "height": data.get("template_height") or data.get("blocks"),
        "difficulty": diff,
        "difficulty_source": source if diff is not None else None,
        "reward": reward,
        "network_hashrate": _num(data.get("network_hashps")) or ((_num(data.get("network_ghps")) or 0) * 1e9 or None),
    }


def _node(app_id: str, port, coin: dict) -> dict | None:
    now = time.time()
    hit = _nodes.get(app_id)
    if hit and now - hit[0] < NODE_SECONDS:
        return hit[1]
    res = None
    if port:
        try:
            data = _get_json(f"http://127.0.0.1:{int(port)}/api/node", timeout=4.0)
            res = parse_node(data, coin) if isinstance(data, dict) else None
        except (OSError, ValueError):
            res = None
    _nodes[app_id] = (now, res)
    return res


def prices(ids: list[str], force: bool = False) -> tuple[dict, str | None, float]:
    with _lock:
        fresh = time.time() - _prices["t"] < PRICE_SECONDS and set(ids) <= set(_prices["data"])
        if fresh and not force:
            return _prices["data"], _prices["error"], _prices["t"]
    q = urllib.parse.urlencode({"ids": ",".join(sorted(set(ids))), "vs_currencies": "eur,usd", "include_24hr_change": "true"})
    try:
        req = urllib.request.Request(f"{PRICE_URL}?{q}", headers={"Accept": "application/json", "User-Agent": "CoinNodeOS"})
        with urllib.request.urlopen(req, timeout=8) as r:  # noqa: S310 - feste HTTPS-Adresse
            data = json.loads(r.read(500_000).decode("utf-8", "replace"))
        if not isinstance(data, dict):
            raise ValueError("Antwort ohne Daten")
        with _lock:
            _prices.update(t=time.time(), data=data, error=None)
    except (OSError, ValueError) as e:
        with _lock:
            _prices["error"] = str(e)[:200]
            # Alte Kurse behalten und in einer Minute erneut versuchen
            _prices["t"] = time.time() - PRICE_SECONDS + 60
    with _lock:
        return _prices["data"], _prices["error"], _prices["t"]


def overview(force: bool = False) -> dict:
    installed = config.load()["installed"]
    mine = [(a, rec, COINS[a]) for a, rec in installed.items() if a in COINS]
    with ThreadPoolExecutor(max_workers=6) as ex:
        nodes = list(ex.map(lambda x: _node(x[0], x[1].get("port"), x[2]), mine))
    px, err, at = prices([c["gecko"] for _, _, c in mine], force=force) if mine else ({}, None, 0.0)
    out = []
    for (app_id, rec, coin), node in zip(mine, nodes):
        p = px.get(coin["gecko"]) or {}
        out.append({
            "app": app_id, "symbol": coin["symbol"], "name": coin["name"],
            "node": node,
            "price": {"eur": _num(p.get("eur")), "usd": _num(p.get("usd")), "change_24h": _num(p.get("usd_24h_change"))},
        })
    return {"coins": out, "prices_at": int(at) if at else None, "prices_error": err, "source": "CoinGecko"}


# ---------------------------------------------------------------- Blockfunde und Glück (Seite „Blöcke“)
GOOD = {"node_accepted", "network_confirmed", "mature"}
BAD = {"rejected", "orphaned", "orphan", "stale", "invalid", "failed"}
BLOCKS_SECONDS = 60
_blocks_cache: dict[str, tuple[float, dict]] = {}


def _hashrate_long(totals: dict) -> float | None:
    """Hashrate des Pools über möglichst lange Zeit (für die Schätzung des Aufwands)."""
    win = (totals or {}).get("hashrate") or {}
    for k in ("24h", "1h", "15m", "5m", "1m"):
        v = _num((win.get(k) or {}).get("hashrate")) if isinstance(win.get(k), dict) else None
        if v:
            return v
    return None


def parse_block(b: dict, coin: dict) -> dict:
    sym = coin["symbol"].lower()
    reward = _num(b.get(f"reward_{sym}"))
    if reward is None and isinstance(b.get("reward_units"), int):
        reward = b["reward_units"] / 10 ** coin["decimals"]
    st = str(b.get("status") or "")
    return {
        "hash": b.get("hash"), "height": b.get("height"), "found_at": _num(b.get("found_at")),
        "worker": (str(b.get("worker"))[:80] if b.get("worker") else None), "reward": reward, "status": st,
        "result": "good" if st in GOOD else "bad" if st in BAD else "pending",
        "payout_status": b.get("payout_status"), "confirmations": b.get("confirmations"),
        "blocks_to_maturity": b.get("blocks_to_maturity"), "reject_reason": b.get("reject_reason"),
    }


def _pool_blocks(app_id: str, port, coin: dict, now: float) -> dict:
    hit = _blocks_cache.get(app_id)
    if hit and now - hit[0] < BLOCKS_SECONDS:
        return hit[1]
    out = {"reachable": False, "blocks": [], "total": 0, "round": None, "difficulty": None, "hashrate": None}
    if port:
        base = f"http://127.0.0.1:{int(port)}"
        try:
            data = _get_json(f"{base}/api/blocks?limit=500", timeout=5.0)
            if isinstance(data, dict) and isinstance(data.get("blocks"), list):
                out["reachable"] = True
                out["blocks"] = [parse_block(b, coin) for b in data["blocks"] if isinstance(b, dict)]
                out["total"] = int(data.get("total") or len(out["blocks"]))
        except (OSError, ValueError):
            pass
        try:
            node = _get_json(f"{base}/api/node", timeout=4.0)
            if isinstance(node, dict):
                out["difficulty"] = parse_node(node, coin)["difficulty"]
                r = node.get("round_best") if isinstance(node.get("round_best"), dict) else {}
                out["round"] = {"since": _num(r.get("since")), "best_difficulty": _num(r.get("best_difficulty")),
                                "best_worker": r.get("best_worker"), "prev_best_difficulty": _num(r.get("prev_best_difficulty"))}
        except (OSError, ValueError):
            pass
        try:
            m = _get_json(f"{base}/api/miners", timeout=4.0)
            if isinstance(m, dict):
                out["hashrate"] = _hashrate_long(m.get("totals") or {})
        except (OSError, ValueError):
            pass
    _blocks_cache[app_id] = (now, out)
    return out


def blocks_overview(force: bool = False) -> dict:
    now = time.time()
    if force:
        _blocks_cache.clear()
    installed = config.load()["installed"]
    mine = [(a, rec, COINS[a]) for a, rec in installed.items() if a in COINS]
    with ThreadPoolExecutor(max_workers=6) as ex:
        pools = list(ex.map(lambda x: _pool_blocks(x[0], x[1].get("port"), x[2], now), mine))
    px, err, at = prices([c["gecko"] for _, _, c in mine]) if mine else ({}, None, 0.0)
    out = []
    for (app_id, _rec, coin), p in zip(mine, pools):
        rnd, effort = p["round"], None
        # Aufwand der laufenden Runde: erwartete Arbeit seit dem letzten Block im Verhältnis zur Difficulty.
        # 100 % = so lange wie im Schnitt nötig; unter 100 % ist noch nichts verloren, über 100 % fehlt Glück.
        if rnd and rnd.get("since") and p["difficulty"] and p["hashrate"]:
            effort = 100 * p["hashrate"] * max(0.0, now - rnd["since"]) / (p["difficulty"] * 2 ** 32)
        pr = px.get(coin["gecko"]) or {}
        out.append({"app": app_id, "symbol": coin["symbol"], "name": coin["name"], "reachable": p["reachable"],
                    "blocks": p["blocks"], "total": p["total"], "round": rnd, "difficulty": p["difficulty"],
                    "hashrate": p["hashrate"], "effort": effort,
                    "price": {"eur": _num(pr.get("eur")), "usd": _num(pr.get("usd"))}})
    seen = config.load().get("blocks_seen_at")
    seen = int(seen) if isinstance(seen, (int, float)) else int(now) - 7 * 86400   # ohne Eintrag: letzte 7 Tage zählen als neu
    return {"coins": out, "now": int(now), "seen_at": seen, "prices_at": int(at) if at else None, "prices_error": err}
