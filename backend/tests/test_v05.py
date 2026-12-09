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
