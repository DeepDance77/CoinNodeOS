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
