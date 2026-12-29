import hashlib
import http.server
import io
import json
import tarfile
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coinnoded import auth, config, miners, run, ssh, updates

H = {"x-cnos": "1"}


class Handler(http.server.BaseHTTPRequestHandler):
    routes: dict = {}

    def do_GET(self):  # noqa: N802
        body = self.routes.get(self.path)
        if body is None:
            self.send_response(404); self.end_headers(); return
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path / "root"))
    auth.reset_cache()
    return tmp_path


def test_fleet_combines_pool_and_device(root, server, monkeypatch):
    port = server.server_address[1]
    Handler.routes = {
        "/api/miners": {"totals": {"hashrate": {"5m": {"hashrate": 6.0e12}}}, "miners": [
            {"worker": "bitaxe", "ip": "192.168.1.42", "online": True, "status": "online", "hashrate_current": 1.2e12,
             "accepted": 100, "rejected": 1, "best_share_difficulty": 5e9},
            {"worker": "old", "ip": "8.8.8.8", "online": False, "status": "offline"}]},
    }
    config.update(lambda d: d["installed"].__setitem__("ppc-solo-pool", {"name": "Peercoin", "port": port}))
    monkeypatch.setattr(miners, "device_info", lambda ip: miners.parse_axeos({"hashRate": 1210.5, "temp": 61.5, "power": 18.2, "ASICModel": "BM1370", "bestDiff": "5.1G"}))
    f = miners.fleet(force=True)
    assert f["hashrate"] == 6.0e12 and f["workers_online"] == 1 and f["workers_total"] == 2
    m = f["miners"][0]
    assert m["worker"] == "bitaxe" and m["device"]["temp"] == 61.5 and round(m["device"]["hashrate"]) == 1210500000000
    assert f["miners"][1]["ip"] is None          # öffentliche IPs werden nicht angezeigt
    assert f["power"] == 18.2
    # Pool aus: bleibt als offline sichtbar
    config.update(lambda d: d["installed"]["ppc-solo-pool"].__setitem__("port", 1))
    f = miners.fleet(force=True)
    assert f["pools"][0]["reachable"] is False and f["hashrate"] is None
    # Pausiert (von Hand gestoppt): verschwindet ganz aus der Flotte
    config.update(lambda d: d["installed"]["ppc-solo-pool"].__setitem__("autostart", False))
    f = miners.fleet(force=True)
    assert f["pools"] == [] and f["miners"] == []


def test_language_switch(root):
    from coinnoded.main import app
    c = TestClient(app)
    r = c.post("/api/auth/setup", json={"password": "kurz"}, headers={**H, "x-lang": "en"})
    assert "at least" in r.json()["detail"]
    r = c.post("/api/auth/setup", json={"password": "kurz"}, headers=H)
    assert "mindestens" in r.json()["detail"]


def test_ssh(root, monkeypatch):
    home = root / "home"
    monkeypatch.setattr(ssh, "_home", lambda: home)
    monkeypatch.setattr(ssh, "DROPIN", root / "sshd" / "00-coinnodeos.conf")
    calls = []

    def fake(cmd, timeout=60, env=None, cwd=None, input=None):  # noqa: A002
        calls.append((cmd, input))
        if cmd[:2] == ["ssh-keygen", "-lf"]:
            return run.Result(0, "256 SHA256:abc test (ED25519)", "")
        if cmd[:2] == ["systemctl", "is-active"]:
            return run.Result(0, "active\n", "")
        return run.Result(0, "", "")
    monkeypatch.setattr(run, "RUNNER", fake)
    with pytest.raises(ssh.SshError):
        ssh.set_password_login(False)           # ohne Schlüssel nicht erlaubt
    with pytest.raises(ssh.SshError):
        ssh.add_key("hallo welt")
    key = "ssh-ed25519 " + "A" * 68 + " laptop"
    st = ssh.add_key(key)
    assert st["keys"][0]["comment"] == "laptop" and (home / ".ssh/authorized_keys").read_text() == key + "\n"
    st = ssh.set_password_login(False)
    assert st["password_login"] is False and "PasswordAuthentication no" in (root / "sshd/00-coinnodeos.conf").read_text()
    with pytest.raises(ssh.SshError):
        ssh.remove_key(0)                       # letzter Schlüssel, Passwort-Login aus
    ssh.set_password("neuespasswort")
    assert ("coinnode:neuespasswort\n") in [i for _c, i in calls]
    with pytest.raises(ssh.SshError):
        ssh.set_password("a:b:cdefgh")


def _package(version: str) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in {"VERSION": version + "\n", "backend/coinnoded/__init__.py": f'VERSION = "{version}"\n',
                           "web/index.html": "<html>CoinNodeOS</html>"}.items():
            b = data.encode()
            ti = tarfile.TarInfo(name)
            ti.size = len(b)
            tar.addfile(ti, io.BytesIO(b))
    return buf.getvalue()


def test_os_update_and_rollback(root, server, monkeypatch):
    port = server.server_address[1]
    pkg = _package("9.9.9")
    base = f"http://127.0.0.1:{port}"
    Handler.routes = {
        "/releases": [{"tag_name": "v9.9.9", "draft": False, "prerelease": True, "body": "neu",
                       "assets": [{"name": "coinnodeos-9.9.9-update.tar.gz", "browser_download_url": base + "/pkg"},
                                  {"name": "coinnodeos-9.9.9-update.tar.gz.sha256", "browser_download_url": base + "/sum"}]},
                      {"tag_name": "v0.1.0", "draft": False, "assets": []}],
        "/pkg": pkg, "/sum": (hashlib.sha256(pkg).hexdigest() + "  coinnodeos-9.9.9-update.tar.gz\n").encode(),
    }
    inst = root / "opt"
    (inst / "versions" / updates.VERSION / "backend").mkdir(parents=True)
    (inst / "current").symlink_to(Path("versions") / updates.VERSION)
    monkeypatch.setattr(updates, "BASE", inst)
    monkeypatch.setattr(updates, "RELEASES_URL", base + "/releases")
    monkeypatch.setattr(run, "RUNNER", lambda cmd, **kw: run.Result(0, "", ""))
    monkeypatch.setattr(updates, "RUN_DIR", root / "run")
    monkeypatch.setattr(updates, "REBOOT_FLAGS", [root / "reboot-required"])
    c = updates.check(force=True)
    assert c["latest"] == "9.9.9" and c["update_available"] is True and len(c["releases"]) == 1
    seen = []

    def log(*_):
        pass

    log.progress = seen.append
    updates.install("9.9.9", log=log)
    assert seen[-1] == 100 and seen == sorted(seen)
    assert updates.result() == {**updates.result(), "kind": "os", "version": "9.9.9", "reboot": False, "acked": False}
    assert updates.ack_result()["acked"] is True
    assert (inst / "current").resolve() == (inst / "versions/9.9.9").resolve()
    assert (inst / "versions/9.9.9/web/index.html").exists()
    # zurück auf die laufende Version: liegt lokal, kein Download nötig
    monkeypatch.setattr(updates, "VERSION", "9.9.9")
    updates.install(c["current"], log=lambda *_: None)
    assert (inst / "current").resolve().name == c["current"]
    # beschädigtes Paket wird abgelehnt
    import shutil
    shutil.rmtree(inst / "versions/9.9.9")
    monkeypatch.setattr(updates, "VERSION", c["current"])
    Handler.routes["/sum"] = b"0" * 64
    with pytest.raises(updates.UpdateError):
        updates.install("9.9.9", log=lambda *_: None)
    assert (inst / "current").resolve().name == c["current"]
