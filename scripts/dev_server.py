"""Startet coinnoded lokal zum Ausprobieren, ohne Docker und ohne Tailscale.

Docker, git und tailscale werden simuliert. Aufruf:
  COINNODEOS_ROOT=/tmp/cnos COINNODEOS_WEB=frontend/dist STORE_SRC=/pfad/zum/store python scripts/dev_server.py
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from coinnoded import run  # noqa: E402

UP = set()
MOUNTED = set()
LSBLK = {"blockdevices": [
    {"name": "mmcblk0", "path": "/dev/mmcblk0", "size": 64000000000, "type": "disk", "rm": False, "model": "SD-Karte",
     "children": [{"name": "mmcblk0p2", "path": "/dev/mmcblk0p2", "size": 63000000000, "type": "part", "fstype": "ext4", "label": "rootfs", "uuid": "root", "mountpoint": "/"}]},
    {"name": "sda", "path": "/dev/sda", "size": 2000000000000, "type": "disk", "rm": False, "tran": "usb", "model": "T7", "vendor": "Samsung",
     "children": [{"name": "sda1", "path": "/dev/sda1", "size": 2000000000000, "type": "part", "fstype": "ext4", "label": "nodes", "uuid": "1f2e-ssd", "mountpoint": None}]},
    {"name": "sdb", "path": "/dev/sdb", "size": 128000000000, "type": "disk", "rm": True, "tran": "usb", "model": "Ultra Fit", "vendor": "SanDisk",
     "children": [{"name": "sdb1", "path": "/dev/sdb1", "size": 128000000000, "type": "part", "fstype": "exfat", "label": "BACKUP", "uuid": "AB12-CD34", "mountpoint": None}]},
]}


def fake(cmd, timeout=60, env=None, cwd=None):
    if cmd[:2] == ["git", "clone"]:
        shutil.copytree(os.environ["STORE_SRC"], cmd[-1], ignore=shutil.ignore_patterns(".git"))
        return run.Result(0, "", "")
    if cmd[:2] == ["docker", "compose"]:
        p = cmd[cmd.index("--project-name") + 1]
        if "up" in cmd:
            UP.add(p)
        if "stop" in cmd or "down" in cmd:
            UP.discard(p)
        if "ps" in cmd:
            return run.Result(0, json.dumps([{"Service": "web", "State": "running"}]) if p in UP else "", "")
        if "logs" in cmd:
            return run.Result(0, "web-1  | Pool bereit\nnode-1 | Sync 42 %\n", "")
        return run.Result(0, f"{' '.join(cmd[-2:])} ok", "")
    if cmd[:2] == ["docker", "stats"]:
        return run.Result(0, "\n".join(json.dumps({"Name": f"{p}-node-1", "MemUsage": "612MiB / 7.8GiB", "CPUPerc": "4%"}) for p in UP), "")
    if cmd[0] == "lsblk":
        from coinnoded import storage
        data = json.loads(json.dumps(LSBLK))
        for d in data["blockdevices"]:
            for c in d.get("children", []):
                if c["uuid"] in MOUNTED:
                    c["mountpoint"] = str(storage.mount_point(c["uuid"]))
        return run.Result(0, json.dumps(data), "")
    if cmd[0] == "mount":
        if cmd[-2].startswith("UUID="):
            MOUNTED.add(cmd[-2][5:])
        return run.Result(0, "", "")
    if cmd[0] == "umount":
        MOUNTED.discard(cmd[-1].rsplit("/", 1)[-1])
        return run.Result(0, "", "")
    if cmd[0] in ("chattr", "chown", "systemctl", "sync", "rsync"):
        return run.Result(0, "", "")
    if cmd[0] == "tailscale":
        return run.Result(0, json.dumps({"BackendState": "NeedsLogin", "AuthURL": "", "Self": {}}), "")
    return run._real(cmd, timeout=timeout, env=env, cwd=cwd)


run.RUNNER = fake
os.environ.setdefault("COINNODEOS_MOUNTS", "/tmp/cnos-mnt")
os.environ.setdefault("COINNODEOS_FSTAB", "/tmp/cnos-fstab")
os.environ.setdefault("COINNODEOS_NO_MOUNT", "1")
from coinnoded import storage  # noqa: E402
storage.MOUNT_BASE = __import__("pathlib").Path(os.environ["COINNODEOS_MOUNTS"])
storage.FSTAB = __import__("pathlib").Path(os.environ["COINNODEOS_FSTAB"])
storage.is_mounted = lambda uuid: uuid in MOUNTED
_real_ismount = storage.os.path.ismount
storage.os.path.ismount = lambda p: os.path.basename(str(p)) in MOUNTED or _real_ismount(p)

if __name__ == "__main__":
    os.environ.setdefault("COINNODEOS_PORT", "8080")
    os.environ.setdefault("COINNODEOS_HOST", "127.0.0.1")
    from coinnoded.main import serve
    serve()
