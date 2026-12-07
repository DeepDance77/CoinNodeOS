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


def _real(cmd: list[str], timeout: float = 60, env: dict | None = None, cwd: str | None = None) -> Result:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
        return Result(p.returncode, p.stdout, p.stderr)
    except FileNotFoundError:
        return Result(127, "", f"{cmd[0]} nicht gefunden")
    except subprocess.TimeoutExpired:
        return Result(124, "", f"Zeitüberschreitung nach {timeout:.0f} s")


RUNNER = _real


def run(cmd: list[str], timeout: float = 60, env: dict | None = None, cwd: str | None = None) -> Result:
    return RUNNER(cmd, timeout=timeout, env=env, cwd=cwd)
