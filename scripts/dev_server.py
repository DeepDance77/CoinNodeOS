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
    if cmd[0] == "tailscale":
        return run.Result(0, json.dumps({"BackendState": "NeedsLogin", "AuthURL": "", "Self": {}}), "")
    return run._real(cmd, timeout=timeout, env=env, cwd=cwd)


run.RUNNER = fake

if __name__ == "__main__":
    os.environ.setdefault("COINNODEOS_PORT", "8080")
    os.environ.setdefault("COINNODEOS_HOST", "127.0.0.1")
    from coinnoded.main import serve
    serve()
