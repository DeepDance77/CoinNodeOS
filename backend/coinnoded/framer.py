"""Apps im Kiosk-Fenster anzeigen.

Die Pool-Apps verbieten das Einbetten in fremde Seiten (X-Frame-Options / CSP frame-ancestors 'self'). Im Kiosk
blieb das Fenster darum weiß. Für den Kiosk reicht CoinNodeOS eine App deshalb über eine kleine Weiterleitung
durch: 127.0.0.1:<Port+10000> -> 127.0.0.1:<Port>. Dabei fallen nur die zwei Einbettungs-Sperren weg, alles andere
(auch WebSockets) geht unverändert durch. Die Weiterleitung lauscht nur auf 127.0.0.1, ist also von keinem anderen
Gerät erreichbar, und startet erst, wenn jemand am Monitor eine App öffnet.
"""
from __future__ import annotations

import asyncio
import re

OFFSET = 10000
MAX_HEAD = 64 * 1024
_servers: dict[int, asyncio.AbstractServer] = {}


def frame_port(port: int) -> int:
    return port + OFFSET


async def _read_head(reader: asyncio.StreamReader) -> bytes:
    try:
        return await reader.readuntil(b"\r\n\r\n")
    except asyncio.LimitOverrunError:
        raise ValueError("Kopfzeilen zu groß") from None


def fix_request(head: bytes) -> bytes:
    """Eine Anfrage pro Verbindung (Connection: close), außer bei WebSockets. Dann ist jede Antwort einzeln zu lesen."""
    lines = head.decode("latin-1").split("\r\n")
    upgrade = any(l.lower().startswith("upgrade:") for l in lines[1:])
    if upgrade:
        return head
    out = [lines[0]] + [l for l in lines[1:] if l and not l.lower().startswith(("connection:", "keep-alive:"))]
    return ("\r\n".join(out) + "\r\nConnection: close\r\n\r\n").encode("latin-1")


_FA = re.compile(r"\s*frame-ancestors[^;]*;?", re.I)


def fix_response(head: bytes) -> bytes:
    lines = head.decode("latin-1").split("\r\n")
    out = [lines[0]]
    for l in lines[1:]:
        if not l:
            continue
        name, _, value = l.partition(":")
        n = name.strip().lower()
        if n == "x-frame-options":
            continue
        if n == "content-security-policy":
            value = _FA.sub("", value).strip().rstrip(";").strip()
            if not value:
                continue
            l = f"{name}: {value}"
        out.append(l)
    return ("\r\n".join(out) + "\r\n\r\n").encode("latin-1")


async def _pipe(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except (ConnectionError, asyncio.IncompleteReadError):
        pass
    finally:
        try:
            w.close()
        except Exception:  # noqa: BLE001
            pass


def _handler(target: int):
    async def handle(cr: asyncio.StreamReader, cw: asyncio.StreamWriter) -> None:
        try:
            head = await _read_head(cr)
            ur, uw = await asyncio.open_connection("127.0.0.1", target, limit=MAX_HEAD)
        except Exception:  # noqa: BLE001 - App aus, Verbindung abgebrochen
            cw.close()
            return
        uw.write(fix_request(head))
        await uw.drain()
        up = asyncio.create_task(_pipe(cr, uw))
        try:
            resp = await _read_head(ur)
            cw.write(fix_response(resp))
            await cw.drain()
            await _pipe(ur, cw)
        except Exception:  # noqa: BLE001
            cw.close()
        finally:
            up.cancel()
            uw.close()
    return handle


async def ensure(port: int) -> int:
    """Startet die Weiterleitung für einen App-Port (falls nötig) und gibt den Kiosk-Port zurück."""
    if not 1 <= port <= 65535 - OFFSET:
        raise ValueError("Port ungültig")
    fp = frame_port(port)
    if fp not in _servers:
        _servers[fp] = await asyncio.start_server(_handler(port), "127.0.0.1", fp, limit=MAX_HEAD)
    return fp
