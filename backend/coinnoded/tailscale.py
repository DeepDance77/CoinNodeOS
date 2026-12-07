"""Tailscale ist als Systemdienst installiert. Hier wird nur der Stand gelesen und die Anmeldung angestoßen."""
from __future__ import annotations

import json
import re

from .run import run

AUTH_URL_RE = re.compile(r"https://login\.tailscale\.com/a/[A-Za-z0-9]+")


def status() -> dict:
    r = run(["tailscale", "status", "--json"], timeout=10)
    if r.code == 127:
        return {"installed": False}
    try:
        data = json.loads(r.out)
    except ValueError:
        return {"installed": True, "state": "unknown", "error": (r.err or r.out).strip()[:300]}
    me = data.get("Self") or {}
    return {
        "installed": True,
        "state": data.get("BackendState"),  # Running, NeedsLogin, Stopped, …
        "auth_url": data.get("AuthURL") or None,
        "name": (me.get("DNSName") or "").rstrip("."),
        "ips": me.get("TailscaleIPs") or [],
        "tailnet": (data.get("CurrentTailnet") or {}).get("Name"),
        "peers": len(data.get("Peer") or {}),
    }


def login() -> dict:
    """Startet die Anmeldung. tailscale up wartet sonst auf den Login; --timeout lässt es mit dem Link zurückkehren."""
    r = run(["tailscale", "up", "--timeout=8s"], timeout=20)
    m = AUTH_URL_RE.search(r.out + r.err)
    st = status()
    if m and not st.get("auth_url"):
        st["auth_url"] = m.group(0)
    return st


def logout() -> dict:
    run(["tailscale", "logout"], timeout=20)
    return status()
