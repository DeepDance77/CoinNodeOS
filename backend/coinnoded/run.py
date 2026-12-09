"""Startet Programme ohne Shell. Tests ersetzen RUNNER durch eine Attrappe."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass
class Result:
    code: int
    out: str
    err: str

    @property
    def ok(self) -> bool:
        return self.code == 0


def _real(cmd: list[str], timeout: float = 60, env: dict | None = None, cwd: str | None = None, input: str | None = None) -> Result:  # noqa: A002
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd, input=input)
        return Result(p.returncode, p.stdout, p.stderr)
    except FileNotFoundError:
        return Result(127, "", f"{cmd[0]} nicht gefunden")
    except subprocess.TimeoutExpired:
        return Result(124, "", f"Zeitüberschreitung nach {timeout:.0f} s")


RUNNER = _real


def _stream(cmd: list[str], timeout: float, env: dict | None, cwd: str | None, on_line) -> Result:
    """Wie _real, meldet aber jede Ausgabezeile sofort (für Fortschrittsanzeigen)."""
    import threading
    import time

    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, cwd=cwd, bufsize=1)
    except FileNotFoundError:
        return Result(127, "", f"{cmd[0]} nicht gefunden")
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    start, out = time.time(), []
    try:
        for line in p.stdout:
            out.append(line)
            try:
                on_line(line.rstrip("\n"))
            except Exception:  # Anzeige darf die Arbeit nicht stören
                pass
        code = p.wait()
    finally:
        timer.cancel()
    if code < 0 and time.time() - start >= timeout:
        return Result(124, "".join(out), f"Zeitüberschreitung nach {timeout:.0f} s")
    return Result(code, "".join(out), "" if code == 0 else "".join(out[-20:]))


def run(cmd: list[str], timeout: float = 60, env: dict | None = None, cwd: str | None = None, input: str | None = None, on_line=None) -> Result:  # noqa: A002
    if on_line is not None:
        if RUNNER is _real:
            return _stream(cmd, timeout, env, cwd, on_line)
        r = RUNNER(cmd, timeout=timeout, env=env, cwd=cwd)
        for line in r.out.splitlines():
            on_line(line)
        return r
    if input is None:
        return RUNNER(cmd, timeout=timeout, env=env, cwd=cwd)
    return RUNNER(cmd, timeout=timeout, env=env, cwd=cwd, input=input)
