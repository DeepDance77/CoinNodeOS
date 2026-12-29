from coinnoded import coins, config, main  # noqa: F401


def test_target_difficulty():
    # Ziel bei Difficulty 1 → 1; halbes Ziel → 2
    assert coins.target_difficulty(format(coins.DIFF1, "x")) == 1
    assert abs(coins.target_difficulty(format(coins.DIFF1 // 2, "x")) - 2) < 1e-9
    assert coins.target_difficulty("nicht-hex") is None


def test_parse_node_variants():
    ppc = coins.COINS["ppc-solo-pool"]
    r = coins.parse_node({"state": "synced", "difficulty_pow": 1234.5, "pow_reward_units": 45_120_000, "template_height": 7}, ppc)
    assert r["difficulty"] == 1234.5 and r["reward"] == 45.12 and r["synced"] and r["height"] == 7
    xec = coins.COINS["ppc-solo-ecash"]
    r = coins.parse_node({"state": "syncing", "difficulty_tip": 9.0, "next_reward_xec": "3125000",
                          "next_target": format(coins.DIFF1 // 4, "x")}, xec)
    assert r["reward"] == 3125000 and abs(r["difficulty"] - 4) < 1e-9 and r["difficulty_source"] == "template" and not r["synced"]
    fb = coins.COINS["ppc-solo-fractalbitcoin"]          # Fractal-Pool nennt seine Felder „…_btc“: Einheiten zählen
    r = coins.parse_node({"state": "synced", "difficulty_pow": 5.0, "pow_reward_btc": "999", "pow_reward_units": 625_000_000}, fb)
    assert r["reward"] == 6.25 and fb["gecko"] == "fractal-bitcoin"
    chta = coins.COINS["ppc-solo-cheetahcoin"]
    r = coins.parse_node({"state": "synced", "difficulty_pow": 5.0, "next_reward_chta": "50000"}, chta)
    assert r["reward"] == 50000 and chta["gecko"] == "cheetahcoin"
    dem = coins.COINS["ppc-solo-emark"]                  # eMark: 1 DEM = 1.000.000 Einheiten (wie Peercoin)
    r = coins.parse_node({"state": "synced", "difficulty_pow": 5.0, "pow_reward_units": 2_500_000}, dem)
    assert r["reward"] == 2.5 and dem["gecko"] == "deutsche-emark"
    bsv = coins.COINS["ppc-solo-bitcoinsv"]              # BSV-Pool nennt seine Felder „…_bch“: Einheiten zählen
    r = coins.parse_node({"state": "synced", "difficulty_pow": 5.0, "next_reward_bch": "999", "next_reward_units": 312_500_000}, bsv)
    assert r["reward"] == 3.125 and bsv["gecko"] == "bitcoin-cash-sv"


def test_overview_with_fake_pool_and_prices(tmp_path, monkeypatch):
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path))
    config.update(lambda d: d["installed"].update({"ppc-solo-pool": {"port": 8780}, "andere-app": {"port": 1}}))
    monkeypatch.setattr(coins, "_get_json", lambda url, timeout=3: {"state": "synced", "difficulty_pow": 100.0, "pow_reward_ppc": "50"})
    coins._nodes.clear()
    monkeypatch.setattr(coins, "prices", lambda ids, force=False: ({"peercoin": {"eur": 0.25, "usd": 0.27, "usd_24h_change": -1.5}}, None, 1.0))
    o = coins.overview()
    assert [c["symbol"] for c in o["coins"]] == ["PPC"]
    c = o["coins"][0]
    assert c["node"]["reward"] == 50 and c["price"]["eur"] == 0.25 and c["price"]["change_24h"] == -1.5


def test_blocks_overview(tmp_path, monkeypatch):
    import time
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path))
    config.update(lambda d: d["installed"].update({"ppc-solo-pool": {"port": 8780}}))
    now = time.time()

    def fake(url, timeout=3):
        if url.endswith("/api/node"):
            return {"state": "synced", "difficulty_pow": 1000.0, "round_best": {"since": now - 1000, "best_difficulty": 250.0}}
        if "/api/miners" in url:
            return {"miners": [], "totals": {"hashrate": {"24h": {"hashrate": 2 ** 32 * 0.5}}}}
        return {"total": 2, "blocks": [
            {"hash": "aa", "height": 5, "found_at": now - 5000, "status": "mature", "reward_ppc": "45.5"},
            {"hash": "bb", "height": 3, "found_at": now - 9000, "status": "rejected", "reward_units": 1_000_000}]}

    monkeypatch.setattr(coins, "_get_json", fake)
    monkeypatch.setattr(coins, "prices", lambda ids, force=False: ({"peercoin": {"eur": 0.3}}, None, now))
    coins._blocks_cache.clear()
    c = coins.blocks_overview()["coins"][0]
    assert [b["result"] for b in c["blocks"]] == ["good", "bad"]
    assert c["blocks"][0]["reward"] == 45.5 and c["blocks"][1]["reward"] == 1.0
    # 0,5·2^32 H/s über 1000 s bei Difficulty 1000 → 50 % Aufwand
    assert abs(c["effort"] - 50) < 1
    assert c["round"]["best_difficulty"] == 250.0
