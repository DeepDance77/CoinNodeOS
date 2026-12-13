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
    if cmd[0] == "nmcli":
        if "device" in cmd and "wifi" not in cmd and "-t" in cmd:
            return run.Result(0, "wlan0:wifi:connected:FRITZ!Box 7590\neth0:ethernet:connected:Wired connection 1\n", "")
        if cmd[1:3] == ["radio", "wifi"] and len(cmd) == 3:
            return run.Result(0, "enabled\n", "")
        if "list" in cmd:
            return run.Result(0, "*:FRITZ!Box 7590:82:WPA2\n:Vodafone-5G:61:WPA2 WPA3\n:Gast:44:\n:Telekom-ABCD:28:WPA2\n", "")
        if "show" in cmd:
            return run.Result(0, "FRITZ!Box 7590:802-11-wireless\n", "")
        return run.Result(0, "", "")
    if cmd[:3] == ["iw", "reg", "get"]:
        return run.Result(0, "country DE: DFS-ETSI\n", "")
    if cmd[:2] == ["systemctl", "is-enabled"] or cmd[:2] == ["systemctl", "is-active"]:
        return run.Result(1, "disabled\n", "")
    if cmd[0] in ("chattr", "chown", "systemctl", "sync", "rsync", "rfkill", "journalctl"):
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

def fake_pool():
    """Simulierter Pool auf Port 8780 und simulierte Bitaxe/NerdQAxe für die Flotten-Ansicht."""
    import http.server
    import threading

    miners = {"totals": {"hashrate": {"5m": {"hashrate": 6.1e12}}}, "miners": [
        {"worker": "nerdqaxe", "ip": "192.168.178.41", "online": True, "status": "online", "hashrate_current": 4.9e12, "accepted": 18234, "rejected": 12,
         "best_share_difficulty": 2.31e9, "last_share_ago": 4.2, "blocks_accepted": 0, "user_agent": "NerdQAxe++/1.0"},
        {"worker": "bitaxe", "ip": "192.168.178.42", "online": True, "status": "online", "hashrate_current": 1.2e12, "accepted": 4512, "rejected": 3,
         "best_share_difficulty": 8.7e8, "last_share_ago": 11, "blocks_accepted": 1, "user_agent": "bitaxe/BM1370"},
        {"worker": "alt", "ip": "192.168.178.43", "online": False, "status": "offline"}]}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            b = json.dumps(miners).encode() if self.path == "/api/miners" else b"{}"
            self.send_response(200 if self.path == "/api/miners" else 404); self.end_headers(); self.wfile.write(b)

        def log_message(self, *a):
            pass
    try:
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8780), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    except OSError:
        pass
    from coinnoded import miners as m
    devs = {"192.168.178.41": {"hashRate": 4870.2, "temp": 58.4, "vrTemp": 61, "power": 72.3, "fanspeed": 64, "fanrpm": 5120, "ASICModel": "BM1370", "deviceModel": "NerdQAxe++", "hostname": "nerdqaxe", "bestDiff": "2.31G"},
            "192.168.178.42": {"hashRate": 1213.9, "temp": 71.2, "vrTemp": 55, "power": 18.6, "fanspeed": 48, "fanrpm": 3900, "ASICModel": "BM1370", "deviceModel": "Gamma 601", "hostname": "bitaxe-gamma", "bestDiff": "870M"}}
    m.device_info = lambda ip: m.parse_axeos(devs[ip]) if ip in devs else None
    # Seite „Difficulty“: Beispielwerte (frei erfunden) für drei Pool-Apps, ohne Internet
    from coinnoded import coins
    demo = {"ppc-solo-pool": {"state": "synced", "difficulty_pow": 1.9e8, "pow_reward_ppc": "45.6"},
            "ppc-solo-digibyte": {"state": "synced", "difficulty_pow": 3.1e10, "pow_reward_dgb": "277.38"},
            "ppc-solo-ecash": {"state": "syncing", "difficulty_tip": 5.6e11, "next_reward_xec": "3125000"}}
    class _DemoCfg:  # nur für die Coin-Seite: so tun, als wären die drei Apps installiert
        @staticmethod
        def load():
            return {"installed": {a: {"port": 8780} for a in demo}}
    coins.config = _DemoCfg
    import time as _t
    _now = _t.time()
    _demo_blocks = {
        "ppc-solo-pool": {"reachable": True, "total": 2, "difficulty": 1.9e8, "hashrate": 6e12,
                          "round": {"since": _now - 20 * 3600, "best_difficulty": 4.1e7, "best_worker": "bitaxe-1", "prev_best_difficulty": 2.2e8},
                          "blocks": [coins.parse_block({"hash": "a1", "height": 812345, "found_at": _now - 3 * 86400, "worker": "bitaxe-1", "status": "network_confirmed", "reward_ppc": "45.61", "blocks_to_maturity": 412}, coins.COINS["ppc-solo-pool"]),
                                     coins.parse_block({"hash": "a0", "height": 809001, "found_at": _now - 12 * 86400, "worker": "nerdqaxe", "status": "mature", "reward_ppc": "46.02"}, coins.COINS["ppc-solo-pool"])]},
        "ppc-solo-digibyte": {"reachable": True, "total": 0, "difficulty": 3.1e10, "hashrate": 6e12,
                              "round": {"since": _now - 40 * 86400, "best_difficulty": 9.9e9, "best_worker": "bitaxe-2", "prev_best_difficulty": None}, "blocks": []},
        "ppc-solo-ecash": {"reachable": True, "total": 1, "difficulty": 5.6e11, "hashrate": 6e12,
                           "round": {"since": _now - 90 * 86400, "best_difficulty": 1.2e11, "best_worker": "nerdqaxe", "prev_best_difficulty": None},
                           "blocks": [coins.parse_block({"hash": "c1", "height": 901000, "found_at": _now - 95 * 86400, "worker": "nerdqaxe", "status": "rejected", "reward_xec": "3125000"}, coins.COINS["ppc-solo-ecash"])]},
    }
    coins._pool_blocks = lambda app, port, coin, now: _demo_blocks.get(app, {"reachable": False, "blocks": [], "total": 0, "round": None, "difficulty": None, "hashrate": None})
    coins._node = lambda app, port, coin: coins.parse_node(demo[app], coin) if app in demo else None
    coins.prices = lambda ids, force=False: ({"peercoin": {"eur": 0.31, "usd": 0.34, "usd_24h_change": 2.4},
                                              "digibyte": {"eur": 0.0098, "usd": 0.0107, "usd_24h_change": -1.1},
                                              "ecash": {"eur": 0.0000265, "usd": 0.0000289, "usd_24h_change": 0.3}}, None, __import__("time").time())


if __name__ == "__main__":
    fake_pool()
    os.environ.setdefault("COINNODEOS_PORT", "8080")
    os.environ.setdefault("COINNODEOS_HOST", "127.0.0.1")
    from coinnoded.main import serve
    serve()
