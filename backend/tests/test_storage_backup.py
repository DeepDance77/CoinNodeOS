import json
import os
from pathlib import Path

import pytest

from coinnoded import apps, backup, config, run, storage

LSBLK = {"blockdevices": [
    {"name": "mmcblk0", "path": "/dev/mmcblk0", "size": 64000000000, "type": "disk", "rm": False, "tran": None, "model": "SD", "vendor": None,
     "children": [
         {"name": "mmcblk0p1", "path": "/dev/mmcblk0p1", "size": 500000000, "type": "part", "fstype": "vfat", "label": "bootfs", "uuid": "AAAA-1111", "mountpoint": "/boot/firmware"},
         {"name": "mmcblk0p2", "path": "/dev/mmcblk0p2", "size": 63000000000, "type": "part", "fstype": "ext4", "label": "rootfs", "uuid": "root-uuid", "mountpoint": "/"}]},
    {"name": "sda", "path": "/dev/sda", "size": 1000000000000, "type": "disk", "rm": False, "tran": "usb", "model": "T7", "vendor": "Samsung",
     "children": [{"name": "sda1", "path": "/dev/sda1", "size": 1000000000000, "type": "part", "fstype": "ext4", "label": "nodes", "uuid": "ssd-uuid", "mountpoint": None}]},
    {"name": "sdb", "path": "/dev/sdb", "size": 64000000000, "type": "disk", "rm": True, "tran": "usb", "model": "Stick", "vendor": None,
     "children": [{"name": "sdb1", "path": "/dev/sdb1", "size": 64000000000, "type": "part", "fstype": "vfat", "label": "STICK", "uuid": "1234-ABCD", "mountpoint": None}]},
    {"name": "loop0", "path": "/dev/loop0", "size": 1000, "type": "loop"},
]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path / "root"))
    monkeypatch.setattr(storage, "MOUNT_BASE", tmp_path / "mnt")
    monkeypatch.setattr(storage, "FSTAB", tmp_path / "fstab")
    (tmp_path / "fstab").write_text("UUID=root-uuid / ext4 defaults 0 1\n")
    mounted = set()
    calls = []

    def fake(cmd, timeout=60, env=None, cwd=None):
        calls.append(cmd)
        if cmd[0] == "lsblk":
            data = json.loads(json.dumps(LSBLK))
            for disk in data["blockdevices"]:
                for c in disk.get("children", []):
                    if c.get("uuid") in mounted:
                        c["mountpoint"] = str(storage.mount_point(c["uuid"]))
            return run.Result(0, json.dumps(data), "")
        if cmd[0] == "mount":
            uuid = cmd[-2].split("=", 1)[1] if cmd[-2].startswith("UUID=") else None
            if uuid:
                mounted.add(uuid)
            return run.Result(0, "", "")
        if cmd[0] == "umount":
            mounted.clear()
            return run.Result(0, "", "")
        if cmd[:2] == ["docker", "compose"]:
            return run.Result(0, "", "")
        return run.Result(0, "", "")

    monkeypatch.setattr(run, "RUNNER", fake)
    monkeypatch.setattr(storage, "is_mounted", lambda uuid: uuid in mounted)
    monkeypatch.setattr(storage.os.path, "ismount", lambda p: Path(p).name in mounted)
    return mounted, calls, tmp_path


def test_drives_marks_system_disk(env):
    d = {x["path"]: x for x in storage.drives()}
    assert "/dev/loop0" not in d
    assert d["/dev/mmcblk0"]["system"] is True
    assert d["/dev/sda"]["system"] is False and d["/dev/sda"]["partitions"][0]["posix"] is True
    assert d["/dev/sdb"]["partitions"][0]["posix"] is False


def test_mount_writes_fstab_and_refuses_system(env):
    mounted, calls, tmp = env
    with pytest.raises(storage.StorageError):
        storage.mount("root-uuid")
    storage.mount("ssd-uuid")
    assert "ssd-uuid" in mounted
    fstab = (tmp / "fstab").read_text()
    assert fstab.startswith("UUID=root-uuid / ext4")
    assert f"UUID=ssd-uuid {tmp / 'mnt' / 'ssd-uuid'} ext4 defaults,nofail" in fstab
    storage.mount("1234-ABCD")
    fstab = (tmp / "fstab").read_text()
    assert "vfat defaults,nofail,noatime,uid=1000" in fstab
    assert fstab.count(storage.BEGIN) == 1
    assert any(c[:2] == ["chattr", "+i"] for c in calls)


def test_format_needs_exact_confirmation(env):
    with pytest.raises(storage.StorageError):
        storage.format_disk("/dev/sda", "nodes", "sda")
    with pytest.raises(storage.StorageError):
        storage.format_disk("/dev/mmcblk0", "x", "/dev/mmcblk0")
    with pytest.raises(storage.StorageError):
        storage.format_disk("/dev/sda; rm -rf /", "x", "/dev/sda; rm -rf /")


def _install_fake_app(tmp: Path, app_id="ppc-solo-pool"):
    adir = config.apps_dir() / app_id
    adir.mkdir(parents=True)
    (adir / "docker-compose.yml").write_text("services:\n  web:\n    image: x\n    ports: ['9876:9876']\n")
    (adir / "umbrel-app.yml").write_text(f"manifestVersion: 1\nid: {app_id}\nname: Peercoin Solo Pool\nversion: '0.2.10'\n")
    ddir = config.app_data_dir() / app_id
    (ddir / "data/node/blocks").mkdir(parents=True)
    (ddir / "data/node/blocks/blk00000.dat").write_bytes(os.urandom(300_000))
    (ddir / "data/node/peers.dat").write_bytes(b"peers")
    os.symlink("blocks/blk00000.dat", ddir / "data/node/link")
    config.update(lambda d: d["installed"].__setitem__(app_id, {"store": "ppc-solo", "version": "0.2.10", "name": "Peercoin Solo Pool",
                                                                 "ports": [9876], "data_dir": str(ddir)}))
    return ddir


def test_backup_and_restore_roundtrip_with_split(env, monkeypatch):
    mounted, calls, tmp = env
    storage.mount("1234-ABCD")
    ddir = _install_fake_app(tmp)
    monkeypatch.setattr(backup, "FAT_PART", 100_000)   # zwingt mehrere Teile
    monkeypatch.setattr(apps, "is_running", lambda a: True)
    started = []
    monkeypatch.setattr(apps, "stop", lambda a, log=print: started.append(("stop", a)))
    monkeypatch.setattr(apps, "start", lambda a, log=print: started.append(("start", a)))
    (storage.mount_point("1234-ABCD")).mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(backup.SplitWriter, "SYNC_BYTES", 1000)            # oft wirklich schreiben, wie auf dem Stick
    seen = []
    def log(*_):
        pass
    log.progress = seen.append
    m = backup.create("ppc-solo-pool", "1234-ABCD", log=log)
    assert m["drive"] == "1234-ABCD" and seen and max(seen) <= 99           # 100 % erst, wenn der Auftrag fertig ist
    assert len(m["parts"]) >= 3 and started == [("stop", "ppc-solo-pool"), ("start", "ppc-solo-pool")]
    listed = backup.list_backups()
    assert listed[0]["name"] == m["name"] and listed[0]["complete"] is True

    # "anderes Gerät": App weg, Daten weg
    import shutil
    shutil.rmtree(config.apps_dir() / "ppc-solo-pool")
    shutil.rmtree(ddir)
    config.update(lambda d: d["installed"].clear())

    backup.restore("1234-ABCD", m["name"], log=lambda *_: None)
    inst = config.load()["installed"]["ppc-solo-pool"]
    assert inst["restored_from"] == m["name"] and inst["version"] == "0.2.10"
    new = Path(inst["data_dir"])
    assert (new / "data/node/blocks/blk00000.dat").stat().st_size == 300_000
    assert os.readlink(new / "data/node/link") == "blocks/blk00000.dat"
    assert (config.apps_dir() / "ppc-solo-pool/docker-compose.yml").exists()
    assert any(c[:2] == ["docker", "compose"] and "up" in c for c in calls)

    with pytest.raises(backup.BackupError):
        backup.restore("1234-ABCD", m["name"], log=lambda *_: None)   # schon installiert

    backup.delete("1234-ABCD", m["name"])
    assert backup.list_backups() == []


def test_restore_refuses_bad_names_and_missing_parts(env):
    mounted, _calls, _tmp = env
    storage.mount("1234-ABCD")
    folder = storage.mount_point("1234-ABCD") / backup.DIR
    folder.mkdir(parents=True)
    with pytest.raises(backup.BackupError):
        backup.restore("1234-ABCD", "../../etc/passwd", log=print)
    (folder / "evil.json").write_text(json.dumps({"format": 1, "name": "evil", "app_id": "x-app", "parts": ["../../x.tar.000"]}))
    with pytest.raises(backup.BackupError):
        backup.restore("1234-ABCD", "evil", log=print)


def test_tar_filter_blocks_escape(tmp_path):
    import tarfile
    ti = tarfile.TarInfo("data/../../etc/x")
    with pytest.raises(tarfile.FilterError):
        backup._filter(ti, str(tmp_path))
    assert backup._filter(tarfile.TarInfo("other/file"), str(tmp_path)) is None
    ok = tarfile.TarInfo("data/a")
    ok.uid, ok.gid = 1000, 1000
    assert backup._filter(ok, str(tmp_path)).uid == 1000
