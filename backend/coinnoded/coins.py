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
