# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Bounded synthetic media and fault fixture. Binds loopback exclusively."""
import argparse
import asyncio
import json
from pathlib import Path
import ssl
import sys
import time
from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from media_server import media, PAYLOAD, ETAG


def create_app():
    attempts = 0
    first_attempt = 0.0

    async def starve(request):
        response = web.StreamResponse(headers={"Content-Length": str(len(PAYLOAD)), "ETag": ETAG})
        await response.prepare(request)
        await response.write(PAYLOAD[:65536])
        await asyncio.sleep(0.8)
        await response.write(PAYLOAD[65536:])
        await response.write_eof()
        return response

    async def slow(request):
        await asyncio.sleep(0.65)
        return await media(request)

    async def bad_range(request):
        return web.Response(status=206, body=PAYLOAD[:65536],
                            headers={"Content-Range": "bytes 1-65536/524288", "ETag": ETAG})

    async def short(request):
        response = web.StreamResponse(headers={"Content-Length": str(len(PAYLOAD))})
        await response.prepare(request)
        await response.write(PAYLOAD[:65536])
        request.transport.close()
        return response

    async def recover(request):
        nonlocal attempts, first_attempt
        attempts += 1
        now = time.monotonic()
        if attempts == 1:
            first_attempt = now
            return web.Response(status=503)
        print(json.dumps({"event": "recovery", "attempt": attempts,
                          "seconds_since_first": now-first_attempt}), flush=True)
        return await media(request)

    app = web.Application()
    for path, handler in [("/media.bin", media), ("/alternate.bin", media),
                          ("/starve.bin", starve), ("/slow.bin", slow),
                          ("/bad-range.bin", bad_range), ("/short.bin", short),
                          ("/recover.bin", recover)]:
        app.router.add_get(path, handler)
    return app


async def serve(args):
    context = None
    if args.tls_cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.tls_cert, args.tls_key)
    runner = web.AppRunner(create_app(), access_log=None)
    await runner.setup()
    try:
        site = web.TCPSite(runner, "127.0.0.1", args.port, ssl_context=context)
        await site.start()
        port = runner.addresses[0][1]
        origin = f"{'https' if context else 'http'}://127.0.0.1:{port}"
        if args.ready_file:
            with args.ready_file.open("x", encoding="utf-8") as f:
                f.write(origin)
        print(origin, flush=True)
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--ready-file", type=Path)
    p.add_argument("--tls-cert", type=Path)
    p.add_argument("--tls-key", type=Path)
    args = p.parse_args()
    if bool(args.tls_cert) != bool(args.tls_key):
        p.error("Provide both TLS certificate and key")
    try:
        asyncio.run(serve(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
