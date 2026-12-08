import time

import pytest
from fastapi.testclient import TestClient

from coinnoded import auth, console, diagnostics, run, wifi

H = {"x-cnos": "1"}

NM_DEVICES = "wlan0:wifi:connected:Heimnetz\\:5G\neth0:ethernet:connected:Wired connection 1\nlo:loopback:unmanaged:\n"
NM_LIST = "*:Heimnetz\\:5G:78:WPA2\n:Nachbar:40:WPA2\n:Nachbar:55:WPA2\n:Offen:30:\n::20:WPA2\n"


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("COINNODEOS_ROOT", str(tmp_path / "root"))
    auth.reset_cache()
    return tmp_path


def fake_nm(calls):
    def f(cmd, timeout=60, env=None, cwd=None, input=None):  # noqa: A002
        calls.append(cmd)
        if cmd[:2] == ["nmcli", "-t"] and "device" in cmd and "wifi" not in cmd:
            return run.Result(0, NM_DEVICES, "")
        if cmd[1:3] == ["radio", "wifi"] and len(cmd) == 3:
            return run.Result(0, "enabled\n", "")
        if "list" in cmd:
            return run.Result(0, NM_LIST, "")
        if "connection" in cmd and "show" in cmd:
            return run.Result(0, "Heimnetz\\:5G:802-11-wireless\nWired connection 1:802-3-ethernet\n", "")
        if cmd[:3] == ["iw", "reg", "get"]:
            return run.Result(0, "global\ncountry DE: DFS-ETSI\n", "")
        if "connect" in cmd and "password" in cmd and cmd[cmd.index("password") + 1] == "falschfalsch":
            return run.Result(4, "", "Error: Connection activation failed: Secrets were required, but not provided.")
        return run.Result(0, "", "")
    return f


def test_wifi_status_and_connect(root, monkeypatch):
    calls = []
    monkeypatch.setattr(run, "RUNNER", fake_nm(calls))
    st = wifi.status()
    assert st["available"] and st["device"] == "wlan0" and st["connection"] == "Heimnetz:5G" and st["country"] == "DE"
    names = [n["ssid"] for n in st["networks"]]
    assert names == ["Heimnetz:5G", "Nachbar", "Offen"]          # verbunden zuerst, doppelte zusammengefasst, leere SSID weg
    assert st["networks"][1]["signal"] == 55 and st["networks"][2]["secure"] is False
    assert st["saved"] == ["Heimnetz:5G"] and st["wired"][0]["device"] == "eth0"
    wifi.connect("Nachbar", "richtigespw1")
    assert ["nmcli", "device", "wifi", "connect", "Nachbar", "ifname", "wlan0", "password", "richtigespw1"] in calls
    with pytest.raises(wifi.WifiError, match="Passwort falsch"):
        wifi.connect("Nachbar", "falschfalsch")
    with pytest.raises(wifi.WifiError):
        wifi.connect("x", "kurz")
    with pytest.raises(wifi.WifiError):
        wifi.set_country("Deutschland")


def test_sessions_survive_restart(root):
    tok = auth.new_session()
    assert auth.valid_session(tok)
    stored = (root / "root" / "sessions.json").read_text()
    assert tok not in stored                                    # nur der Hash liegt auf der Platte
    auth.reset_cache()                                          # wie ein Neustart des Dienstes
    assert auth.valid_session(tok)
    auth.end_session(tok)
    auth.reset_cache()
    assert not auth.valid_session(tok)


def test_console(root, monkeypatch):
    monkeypatch.setattr(console, "SHELL", "/bin/sh")
    from coinnoded.main import app
    c = TestClient(app)
    c.post("/api/auth/setup", json={"password": "geheim123"}, headers=H)
    assert c.post("/api/console/ticket", json={"password": "geheim123"}, headers=H).status_code == 403   # aus
    assert c.post("/api/console/enabled", json={"on": True, "password": "falsch"}, headers=H).status_code == 401
    assert c.post("/api/console/enabled", json={"on": True, "password": "geheim123"}, headers=H).json()["enabled"] is True
    assert c.post("/api/console/ticket", json={"password": "falsch"}, headers=H).status_code == 401
    ticket = c.post("/api/console/ticket", json={"password": "geheim123"}, headers=H).json()["ticket"]

    # fremde Herkunft wird abgelehnt
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect(f"/api/console/ws?ticket={ticket}", headers={"origin": "http://evil.example"}) as ws:
            ws.receive_bytes()
    ticket = c.post("/api/console/ticket", json={"password": "geheim123"}, headers=H).json()["ticket"]
    with c.websocket_connect(f"/api/console/ws?ticket={ticket}", headers={"origin": "http://testserver"}) as ws:
        ws.send_text('{"resize": [30, 100]}')
        ws.send_text("echo CNOS_$((40+2))\n")
        seen = b""
        end = time.time() + 5
        while b"CNOS_42" not in seen and time.time() < end:
            seen += ws.receive_bytes()
        assert b"CNOS_42" in seen
        ws.send_text("exit\n")
    # Ticket gilt nur einmal
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect(f"/api/console/ws?ticket={ticket}", headers={"origin": "http://testserver"}) as ws:
            ws.receive_bytes()


def test_diagnostics_hides_secrets():
    text = "password=geheim token: abc 100.101.5.7 mein-pi.tail1234.ts.net 192.168.1.5"
    out = diagnostics._clean(text)
    assert "geheim" not in out and "abc" not in out and "100.101.5.7" not in out and "ts.net" not in out
    assert "192.168.1.5" in out


def test_kiosk_log_only_local(root):
    from coinnoded.main import app
    assert TestClient(app).post("/api/kiosk/log", json={"msg": "x"}, headers=H).status_code == 403
    local = TestClient(app, client=("127.0.0.1", 5000))
    assert local.post("/api/kiosk/log", json={"msg": "Klick"}, headers=H).json() == {"ok": True}
