import json
import shutil
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from coinnoded import apps, auth, config, jobs, run, stores, system

H = {"x-cnos": "1"}

STORE_YML = "id: ppc-solo\nname: DeepDance Solo Pools\n"
APP_YML = """manifestVersion: 1
id: ppc-solo-pool
name: Peercoin Solo Pool
version: "0.2.10"
tagline: Peercoin node and pool
"""
COMPOSE = """version: "3.7"
services:
  app_proxy:
    environment:
      APP_HOST: ppc-solo-pool_web_1
      APP_PORT: 8780
  node:
    image: ghcr.io/x/node:v1
    volumes:
      - ${APP_DATA_DIR}/data/node:/data
    ports:
      - "9901:9901"
  web:
    image: ghcr.io/x/web:v1
    depends_on:
      - node
      - app_proxy
    ports:
      - "9876:9876"
      - "8780:8780"
"""


class FakeDocker:
    def __init__(self, store_src: Path):
        self.calls = []
        self.store_src = store_src
        self.up = set()

    def __call__(self, cmd, timeout=60, env=None, cwd=None):
        self.calls.append((cmd, env))
        if cmd[:2] == ["git", "clone"]:
            shutil.copytree(self.store_src, cmd[-1])
            return run.Result(0, "", "")
        if cmd[:2] == ["docker", "compose"]:
            project = cmd[cmd.index("--project-name") + 1]
            if "up" in cmd:
                self.up.add(project)
            if "down" in cmd or "stop" in cmd:
                self.up.discard(project)
            if "ps" in cmd:
                if project in self.up:
                    rows = [{"Service": "init", "State": "exited"}, {"Service": "node", "State": "running"}, {"Service": "web", "State": "running"}]
                    return run.Result(0, "\n".join(json.dumps(r) for r in rows), "")
                return run.Result(0, "", "")
            return run.Result(0, "ok", "")
        if cmd[:2] == ["docker", "stats"]:
            rows = [{"Name": f"{p}-node-1", "MemUsage": "512MiB / 7.8GiB", "CPUPerc": "3.5%"} for p in self.up]
            return run.Result(0, "\n".join(json.dumps(r) for r in rows), "")
        if cmd[0] == "tailscale":
            return run.Result(127, "", "")
        return run.Result(0, "", "")


@pytest.fixture
def env(tmp_path, monkeypatch):
    src = tmp_path / "src"
    (src / "ppc-solo-pool").mkdir(parents=True)
    (src / "umbrel-app-store.yml").write_text(STORE_YML)
    (src / "ppc-solo-pool" / "umbrel-app.yml").write_text(APP_YML)
    (src / "ppc-solo-pool" / "docker-compose.yml").write_text(COMPOSE)
    (src / "ppc-solo-pool" / "icon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path / "root"))
    fake = FakeDocker(src)
    monkeypatch.setattr(run, "RUNNER", fake)
    auth.reset_cache()
    auth._fails.clear()
    from coinnoded.main import app
    return TestClient(app), fake


def login(client):
    r = client.post("/api/auth/setup", json={"password": "geheim123"}, headers=H)
    assert r.status_code == 200


def test_setup_and_login(env):
    client, _ = env
    assert client.get("/api/auth/state").json()["setup"] is False
    assert client.get("/api/system").status_code == 401
    r = client.post("/api/auth/setup", json={"password": "kurz"}, headers=H)
    assert r.status_code == 400
    login(client)
    assert client.post("/api/auth/setup", json={"password": "nochmal123"}, headers=H).status_code == 409
    assert client.get("/api/system").status_code == 200
    client.post("/api/auth/logout", headers=H)
    assert client.get("/api/system").status_code == 401
    assert client.post("/api/auth/login", json={"password": "falsch!!"}, headers=H).status_code == 401
    assert client.post("/api/auth/login", json={"password": "geheim123"}, headers=H).status_code == 200
    stored = config.load()["password_hash"]
    assert "geheim123" not in stored and stored.startswith("scrypt$")


def test_post_without_header_is_refused(env):
    client, _ = env
    r = client.post("/api/auth/setup", json={"password": "geheim123"})
    assert r.status_code == 403


def test_login_rate_limit(env):
    client, _ = env
    login(client)
    client.post("/api/auth/logout", headers=H)
    for _ in range(10):
        client.post("/api/auth/login", json={"password": "falsch!!"}, headers=H)
    assert client.post("/api/auth/login", json={"password": "geheim123"}, headers=H).status_code == 429


def test_store_install_flow(env):
    client, fake = env
    login(client)
    job = client.post("/api/stores/refresh", headers=H).json()
    assert jobs.wait(job["id"])["state"] == "done"
    st = client.get("/api/stores").json()
    assert st[0]["id"] == "ppc-solo" and st[0]["loaded"] and st[0]["apps"] == 1
    cat = client.get("/api/catalog").json()
    assert cat[0]["id"] == "ppc-solo-pool" and cat[0]["port"] == 8780 and cat[0]["ports"] == [8780, 9876, 9901]
    assert client.get("/api/icons/store/ppc-solo/ppc-solo-pool").status_code == 200

    job = client.post("/api/apps/ppc-solo-pool/install", headers=H).json()
    done = jobs.wait(job["id"])
    assert done["state"] == "done", done
    compose = yaml.safe_load((config.apps_dir() / "ppc-solo-pool" / "docker-compose.yml").read_text())
    assert "app_proxy" not in compose["services"]
    assert compose["services"]["web"]["depends_on"] == ["node"]
    up_calls = [(c, e) for c, e in fake.calls if c[:2] == ["docker", "compose"] and "up" in c]
    assert up_calls and up_calls[0][1]["APP_DATA_DIR"].endswith("app-data/ppc-solo-pool")
    assert (config.app_data_dir() / "ppc-solo-pool").is_dir()

    inst = client.get("/api/apps").json()
    assert inst[0]["status"] == "running" and inst[0]["mem"] == 512 * 1024**2
    assert client.get("/api/catalog").json()[0]["installed"] is True

    job = client.post("/api/apps/ppc-solo-pool/stop", headers=H).json()
    jobs.wait(job["id"])
    assert client.get("/api/apps").json()[0]["status"] == "stopped"

    job = client.post("/api/apps/ppc-solo-pool/uninstall", json={"remove_data": False}, headers=H).json()
    assert jobs.wait(job["id"])["state"] == "done"
    assert client.get("/api/apps").json() == []
    assert (config.app_data_dir() / "ppc-solo-pool").is_dir()
    assert any(c[:3] == ["docker", "image", "rm"] for c, _ in fake.calls)            # Programm-Abbilder werden gelöscht

    # Behaltene Daten tauchen als Rest auf und lassen sich löschen
    (config.app_data_dir() / "ppc-solo-pool" / "chain.dat").write_bytes(b"x" * 1000)
    (config.app_data_dir() / ".restore-x").mkdir()
    left = client.get("/api/storage/leftovers").json()["folders"]
    assert [x["app_id"] for x in left] == ["ppc-solo-pool"] and left[0]["size"] == 1000
    assert "ppc" not in left[0]["name"].lower().split()[0]                            # Name statt Kennung
    assert client.post("/api/storage/leftovers/delete", json={"path": "/etc"}, headers=H).status_code == 400
    job = client.post("/api/storage/leftovers/delete", json={"path": left[0]["path"]}, headers=H).json()
    assert jobs.wait(job["id"])["state"] == "done"
    assert not (config.app_data_dir() / "ppc-solo-pool").exists()
    assert client.get("/api/storage/leftovers").json()["folders"] == []


def test_installed_data_is_not_leftover(env):
    client, _ = env
    login(client)
    jobs.wait(client.post("/api/stores/refresh", headers=H).json()["id"])
    assert jobs.wait(client.post("/api/apps/ppc-solo-pool/install", headers=H).json()["id"])["state"] == "done"
    assert client.get("/api/storage/leftovers").json()["folders"] == []
    job = client.post("/api/apps/ppc-solo-pool/uninstall", json={"remove_data": True}, headers=H).json()
    assert jobs.wait(job["id"])["state"] == "done"
    assert not (config.app_data_dir() / "ppc-solo-pool").exists()


def test_port_conflict(env):
    client, _ = env
    login(client)
    jobs.wait(client.post("/api/stores/refresh", headers=H).json()["id"])
    config.update(lambda d: d["installed"].__setitem__("other", {"name": "Andere App", "ports": [9876]}))
    job = client.post("/api/apps/ppc-solo-pool/install", headers=H).json()
    done = jobs.wait(job["id"])
    assert done["state"] == "failed" and "9876" in done["error"]


def test_bad_inputs(env):
    client, _ = env
    login(client)
    assert client.post("/api/stores", json={"url": "file:///etc"}, headers=H).status_code == 400
    assert client.post("/api/stores", json={"url": "https://x.y/../a"}, headers=H).status_code == 400
    assert client.post("/api/apps/..%2Fetc/install", headers=H).status_code in (404, 405)
    assert client.post("/api/apps/Bad_ID/install", headers=H).status_code == 404
    assert client.get("/api/icons/app/..").status_code == 404


def test_static_no_traversal(env, tmp_path, monkeypatch):
    client, _ = env
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("INDEX")
    (tmp_path / "secret.txt").write_text("SECRET")
    import coinnoded.main as m
    monkeypatch.setattr(m, "WEB_DIR", web)
    assert client.get("/").text == "INDEX"
    assert client.get("/einstellungen").text == "INDEX"
    assert "SECRET" not in client.get("/../secret.txt").text
    assert "SECRET" not in client.get("/%2e%2e/secret.txt").text


def test_parsers():
    cpu = system.parse_cpu_times("cpu  100 0 100 800 0 0 0 0 0 0\ncpu0 50 0 50 400 0 0 0 0 0 0\n")
    assert cpu["cpu"] == (200, 1000)
    mem = system.parse_meminfo("MemTotal:  8000 kB\nMemAvailable: 3000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
    assert mem["used"] == 5000 * 1024
    th = system.parse_throttled("throttled=0x50005\n")
    assert th["now"] is True and "Unterspannung jetzt" in th["flags"] and "Unterspannung seit dem Start" in th["flags"]
    assert system.parse_throttled("throttled=0x0")["flags"] == []
    net = system.parse_net_dev("h1\nh2\n  eth0: 100 0 0 0 0 0 0 0 200 0 0 0 0 0 0 0\n    lo: 5 0 0 0 0 0 0 0 5 0 0 0 0 0 0 0\ndocker0: 1 0 0 0 0 0 0 0 1 0 0 0 0 0 0 0\n")
    assert net == {"eth0": (100, 200)}
    assert apps.parse_mem("1.5GiB") == int(1.5 * 1024**3)
    assert apps.parse_mem("0B") == 0
    assert apps.parse_ps('[{"Service":"web","State":"running"}]') == [{"Service": "web", "State": "running"}]
    assert stores.published_ports({"services": {"a": {"ports": ["8080:80", "127.0.0.1:9000:9000/tcp", 7000, {"published": 6000}]}}}) == [6000, 8080, 9000]


def test_sampler(tmp_path, monkeypatch):
    proc = tmp_path / "proc"
    (proc / "net").mkdir(parents=True)
    monkeypatch.setattr(system, "PROC", proc)
    (proc / "stat").write_text("cpu  100 0 100 800 0 0 0 0\n")
    (proc / "net/dev").write_text("a\nb\n eth0: 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n")
    s = system.Sampler()
    s.sample()
    (proc / "stat").write_text("cpu  150 0 150 900 0 0 0 0\n")
    s.sample()
    assert s.cpu["cpu"] == 50.0


def test_blocks_seen(env):
    client, _ = env
    login(client)
    d = client.get("/api/blocks").json()
    assert d["seen_at"] <= d["now"] - 7 * 86400 + 5          # ohne Eintrag zählen die letzten 7 Tage als neu
    assert client.post("/api/blocks/seen", headers=H).status_code == 200
    assert client.get("/api/blocks").json()["seen_at"] >= d["now"]
