from pathlib import Path

from coinnoded import apps, boot, config, jobs, run, storage


def test_mount_unit_name():
    assert storage.mount_unit(Path("/mnt/coinnodeos/1234-ABCD")) == "mnt-coinnodeos-1234\\x2dABCD.mount"


def test_job_progress():
    def work(log):
        log.progress(42)
        log("halb")

    j = jobs.wait(jobs.start("test", "fortschritt", work)["id"])
    assert j["state"] == "done" and j["progress"] == 100


def test_boot_starts_wanted_and_stops_all(tmp_path, monkeypatch):
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path / "root"))
    monkeypatch.setattr(storage, "mount_known", lambda log=print: None)
    monkeypatch.setattr(apps, "status", lambda a: "running")
    calls = []
    monkeypatch.setattr(run, "RUNNER", lambda cmd, **kw: calls.append(cmd) or run.Result(0, "", ""))
    for a, auto in (("an", True), ("aus", False)):
        apps.app_path(a).mkdir(parents=True)
        (apps.app_path(a) / apps.COMPOSE_FILE).write_text("services: {}\n")
        config.update(lambda d, a=a, auto=auto: d["installed"].__setitem__(a, {"data_dir": str(tmp_path / a), "autostart": auto}))
    monkeypatch.setattr(boot.time, "sleep", lambda s: None)
    boot.start_all(log=lambda *_: None)
    ups = [c for c in calls if "up" in c]
    assert len(ups) == 1 and "an" in ups[0]
    calls.clear()
    boot.stop_all(log=lambda *_: None)
    stops = sorted(c[c.index("--project-name") + 1] for c in calls if "stop" in c)
    assert stops == ["an", "aus"] and all("-t" in c for c in calls)
    # Stoppen von Hand merkt sich: beim nächsten Start aus lassen
    apps.stop("an", log=lambda *_: None)
    assert config.load()["installed"]["an"]["autostart"] is False


def test_kiosk_watchdog_restarts_when_page_gone(monkeypatch):
    from coinnoded import kiosk
    calls = []
    monkeypatch.setattr(kiosk, "monitors", lambda: ["HDMI-A-1"])
    monkeypatch.setattr(kiosk, "_active", lambda: True)
    monkeypatch.setattr(kiosk, "run", lambda cmd, **kw: calls.append(cmd) or run.Result(0, "", ""))
    kiosk.alive()
    t = kiosk._last_alive
    assert kiosk.watch_once(t + 30) is False            # meldet sich noch
    assert kiosk.watch_once(t + 70) is False            # fehlt: ab jetzt zählen
    assert kiosk.watch_once(t + 100) is False           # noch keine Minute
    assert kiosk.watch_once(t + 135) is True            # eine Minute ohne Meldung → neu starten
    assert any("restart" in c for c in calls)
    monkeypatch.setattr(kiosk, "monitors", lambda: [])  # ohne Monitor nie neu starten
    assert kiosk.watch_once(t + 1000) is False


def test_offline_miners_hidden():
    from coinnoded import miners as M
    M._offline_since.clear()
    def mk(app, w, ip, online, ago=None):
        return {"app": app, "worker": w, "ip": ip, "online": online, "last_share_ago": ago}
    ms = [mk("a", "x", "192.168.1.5", True), mk("b", "x", "192.168.1.5", False),   # gleiche IP, anderer Coin
          mk("a", "y", "192.168.1.6", False), mk("a", "z", "192.168.1.7", False, ago=900)]
    v = M.visible(ms, now=1000)
    assert [(m["app"], m["worker"]) for m in v] == [("a", "x"), ("a", "y")]
    v = M.visible(ms, now=1000 + 301)                                              # y ist jetzt über 5 Min. offline
    assert [(m["app"], m["worker"]) for m in v] == [("a", "x")]
    ms[2]["online"] = True                                                         # y wieder da
    assert ("a", "y") in [(m["app"], m["worker"]) for m in M.visible(ms, now=2000)]


def test_harlo_fallback(monkeypatch):
    from coinnoded import miners as M
    M._devices.clear(); M._harlo_ips.clear()
    harlo = {"miner_name": "harlo-b30", "firmware_version": "0.2.101", "hashrate_ghs": 30000, "device_power_w": 430,
             "asic_temp_c": 58, "vr_temp_c": 49, "fans": [{"channel": 1, "rpm": 4200, "percent": 70}],
             "pools": [{"slot": 1, "host": "192.168.1.2", "port": 9881, "accepted_shares": 10, "rejected_shares": 1}]}
    axe = {"hashRate": 1210.5, "temp": 61.5, "power": 18.2}
    calls = []
    def fake(url, timeout=3.0):
        calls.append(url)
        if url.startswith("http://10.0.0.1/"):                       # AxeOS-Miner
            return axe if url.endswith("/api/system/info") else None
        if url.endswith("/api/system/info"):
            raise OSError("404")
        return harlo
    monkeypatch.setattr(M, "_get_json", fake)
    a = M.device_info("10.0.0.1")
    assert a["hashrate"] == 1210.5e9 and calls == ["http://10.0.0.1/api/system/info"]   # AxeOS unverändert, kein Zusatzaufruf
    h = M.device_info("10.0.0.2")
    assert h["hostname"] == "harlo-b30" and h["hashrate"] == 30e12 and h["power"] == 430 and h["temp"] == 58
    assert h["fan_rpm"] == 4200 and h["shares_accepted"] == 10 and h["stratum"] == "192.168.1.2:9881"
    assert M.is_harlo({"foo": 1}) is False and M.is_harlo({"hashRate": 5}) is False


def test_parse_size():
    from coinnoded.cleanup import parse_size
    assert parse_size("1.5GB") == 1_500_000_000 and parse_size("0B") == 0 and parse_size("12.3MB") == 12_300_000 and parse_size("x") is None


def test_nmminer(monkeypatch):
    from coinnoded import miners as M
    M._devices.clear(); M._harlo_ips.clear()
    nm = {"identity": {"hwModel": "NMMiner", "hostName": "NMMiner-ABCD", "fwVersion": "2.1.0", "rssi": -62},
          "miner": {"hashRate": 2.45, "sAccepted": 42, "sRejected": 0, "uptimeSeconds": 5025, "bestDiffSession": "45.20K", "bestDiffEver": "1.23M"},
          "stratum": {"url": "192.168.1.2:9881", "user": "addr.worker"}, "temps": {"vcore": 42.5, "asic": None}}
    calls = []
    def fake(url, timeout=3.0):
        calls.append(url)
        return nm
    monkeypatch.setattr(M, "_get_json", fake)
    d = M.device_info("10.0.0.9")
    assert d["hostname"] == "NMMiner-ABCD" and d["hashrate"] == 2.45e9 and d["temp"] == 42.5 and d["power"] is None
    assert d["shares_accepted"] == 42 and d["stratum"] == "192.168.1.2:9881" and d["best_diff"] == "1.23M"
    assert calls == ["http://10.0.0.9/api/system/info"]                     # kein zusätzlicher Aufruf


def test_auto_update(tmp_path, monkeypatch):
    import time as _t
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path / "root"))
    from coinnoded import updates as U, jobs
    started = []
    monkeypatch.setattr(jobs, "start", lambda kind, target, fn: started.append((kind, target)) or {})
    monkeypatch.setattr(U, "check", lambda force=False: {"update_available": True, "managed": True, "latest": "9.9.9"})
    U._state.pop("auto_tried", None)
    night = _t.mktime((2026, 12, 16, 3, 30, 0, 0, 0, -1))
    day = _t.mktime((2026, 12, 16, 14, 0, 0, 0, 0, -1))
    U.set_auto(False)
    assert U.auto_once(night) is None and started == []                  # ab Werk aus
    U.set_auto(True)
    assert U.auto_once(day) is None                                       # nur nachts
    assert U.auto_once(night) == "9.9.9" and started == [("os-update", "os")]
    assert U.auto_once(night + 600) is None                               # nur einmal pro Nacht


def test_boot_keeps_stopped_apps_off_and_breaks_loops(tmp_path, monkeypatch):
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path / "root"))
    monkeypatch.setattr(storage, "mount_known", lambda log=print: None)
    monkeypatch.setattr(boot.time, "sleep", lambda s: None)
    monkeypatch.setattr(boot, "LOOP_WAIT", 0)
    calls = []
    monkeypatch.setattr(run, "RUNNER", lambda cmd, **kw: calls.append(cmd) or run.Result(0, "", ""))
    for a, auto in (("node", True), ("pause", False)):
        apps.app_path(a).mkdir(parents=True)
        (apps.app_path(a) / apps.COMPOSE_FILE).write_text("services: {}\n")
        config.update(lambda d, a=a, auto=auto: d["installed"].__setitem__(a, {"data_dir": str(tmp_path / a), "autostart": auto}))
    # Docker hat die gestoppte App von selbst gestartet, die andere steckt in einer Neustart-Schleife
    monkeypatch.setattr(apps, "status", lambda a: "running" if a == "pause" else "restarting")
    boot.start_all(log=lambda *_: None)
    def name(c):
        return c[c.index("--project-name") + 1]
    assert [name(c) for c in calls if "up" in c] == ["node"]                       # gestoppte App wird nicht gestartet
    assert "pause" in [name(c) for c in calls if "stop" in c]                      # … und angehalten, falls sie lief
    assert "node" in [name(c) for c in calls if "stop" in c]                       # Schleife wird beendet statt endlos


def test_stop_remembers_even_if_compose_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path / "root"))
    apps.app_path("x").mkdir(parents=True)
    (apps.app_path("x") / apps.COMPOSE_FILE).write_text("services: {}\n")
    config.update(lambda d: d["installed"].__setitem__("x", {"data_dir": str(tmp_path / "x"), "autostart": True}))
    monkeypatch.setattr(run, "RUNNER", lambda cmd, **kw: run.Result(1, "", "Zeitüberschreitung"))
    try:
        apps.stop("x", log=lambda *_: None)
    except Exception:
        pass
    assert config.load()["installed"]["x"]["autostart"] is False


def test_cpu_power():
    from coinnoded import system
    t = "  VDD_CORE_A current(7)=2.50000000A\n  VDD_CORE_V volt(15)=0.80000000V\n  3V3_SYS_A current(1)=0.10000000A\n  3V3_SYS_V volt(9)=3.30000000V\n  EXT5V_V volt(24)=5.10000000V\n"
    p = system.parse_pmic(t)
    assert p["cpu_w"] == 2.0 and p["board_w"] == 2.33
    s = system.power_split({"cpu_w": 4.0}, [10.0, 30.0, 0.0, 0.0])
    assert s["power_w"] == 4.0 and s["cores_w"] == [1.0, 3.0, 0.0, 0.0]
    assert system.power_split({}, [5.0])["power_w"] is None
    assert system.power_split({"cpu_w": 2.0}, [0.0, 0.0])["cores_w"] == [1.0, 1.0]
