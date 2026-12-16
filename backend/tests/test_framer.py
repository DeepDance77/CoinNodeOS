import asyncio

from coinnoded import framer


def test_fix_headers():
    r = framer.fix_response(b"HTTP/1.1 200 OK\r\nX-Frame-Options: DENY\r\nContent-Security-Policy: default-src 'self'; frame-ancestors 'self'\r\nContent-Length: 2\r\n\r\n")
    assert b"X-Frame-Options" not in r and b"frame-ancestors" not in r and b"default-src 'self'" in r and b"Content-Length: 2" in r
    q = framer.fix_request(b"GET / HTTP/1.1\r\nHost: x\r\nConnection: keep-alive\r\n\r\n")
    assert b"Connection: close" in q and b"keep-alive" not in q
    ws = b"GET /ws HTTP/1.1\r\nHost: x\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n"
    assert framer.fix_request(ws) == ws


def test_proxy_end_to_end():
    async def main():
        async def app(r, w):
            await r.readuntil(b"\r\n\r\n")
            w.write(b"HTTP/1.1 200 OK\r\nX-Frame-Options: DENY\r\nContent-Security-Policy: frame-ancestors 'self'\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhallo")
            await w.drain()
            w.close()
        srv = await asyncio.start_server(app, "127.0.0.1", 0)
        port = srv.sockets[0].getsockname()[1]
        framer.OFFSET = 1          # Test: Weiterleitung direkt neben dem freien Port
        try:
            fp = await framer.ensure(port)
        except OSError:
            return                 # Nachbarport belegt: Test überspringen
        r, w = await asyncio.open_connection("127.0.0.1", fp)
        w.write(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        await w.drain()
        data = await asyncio.wait_for(r.read(), 5)
        assert data.endswith(b"hallo") and b"X-Frame-Options" not in data and b"Content-Security-Policy" not in data
        srv.close()
        framer.OFFSET = 10000
    asyncio.run(main())
