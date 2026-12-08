"""Konsole im Browser: eine Shell als root über einen WebSocket.

Das ist volle Kontrolle über das Gerät. Deshalb: ab Werk aus, Einschalten nur mit dem Passwort der Oberfläche,
und jedes Öffnen braucht ein Einmal-Ticket, das es nur gegen das Passwort gibt (5 Minuten gültig).
"""
from __future__ import annotations

import asyncio
import fcntl
import json
import os
import pty
import secrets
import signal
import struct
import subprocess
import termios
import threading
import time

from . import config

TICKET_SECONDS = 300
_tickets: dict[str, float] = {}
_lock = threading.Lock()
SHELL = os.environ.get("COINNODEOS_CONSOLE_SHELL", "/bin/bash")


def enabled() -> bool:
    return bool(config.load().get("console_enabled"))


def set_enabled(on: bool) -> None:
    config.update(lambda d: d.__setitem__("console_enabled", on))


def new_ticket() -> str:
    t = secrets.token_urlsafe(24)
    with _lock:
        now = time.time()
        for k in [k for k, v in _tickets.items() if v < now]:
            _tickets.pop(k, None)
        _tickets[t] = now + TICKET_SECONDS
    return t


def use_ticket(t: str | None) -> bool:
    with _lock:
        exp = _tickets.pop(t or "", None)
    return bool(exp and exp > time.time())


def _set_size(fd: int, rows: int, cols: int) -> None:
    rows = max(5, min(int(rows), 500))
    cols = max(20, min(int(cols), 500))
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


async def session(ws) -> None:
    """Verbindet einen WebSocket mit einer neuen Shell. Nachrichten vom Browser: Text = Eingabe,
    JSON {"resize": [rows, cols]} = Fenstergröße."""
    # Kein fork() im laufenden Dienst (der hat Threads): setsid startet die Shell in einer neuen Sitzung
    # und macht das Terminal zu ihrem Steuerterminal (Strg+C, Jobs).
    fd, slave = pty.openpty()
    env = {"TERM": "xterm-256color", "HOME": "/root", "LANG": os.environ.get("LANG", "C.UTF-8"),
           "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"}
    proc = subprocess.Popen(["setsid", "--ctty", SHELL, "-l"], stdin=slave, stdout=slave, stderr=slave, env=env,
                            cwd="/root" if os.access("/root", os.X_OK) else "/", close_fds=True)
    os.close(slave)
    pid = proc.pid
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[bytes | None] = asyncio.Queue()

    def readable():
        try:
            data = os.read(fd, 65536)
        except OSError:
            data = b""
        queue.put_nowait(data or None)
        if not data:
            loop.remove_reader(fd)

    loop.add_reader(fd, readable)

    async def pump_out():
        while True:
            data = await queue.get()
            if data is None:
                await ws.close()
                return
            await ws.send_bytes(data)

    out_task = asyncio.create_task(pump_out())
    try:
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            text = msg.get("text")
            data = msg.get("bytes")
            if text is not None:
                if text.startswith("{"):
                    try:
                        j = json.loads(text)
                        if "resize" in j:
                            _set_size(fd, *j["resize"])
                            continue
                    except (ValueError, TypeError):
                        pass
                data = text.encode()
            if data:
                os.write(fd, data)
    finally:
        out_task.cancel()
        try:
            loop.remove_reader(fd)
        except (ValueError, OSError):
            pass
        try:
            os.killpg(pid, signal.SIGHUP)
        except (ProcessLookupError, PermissionError):
            pass
        os.close(fd)
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
