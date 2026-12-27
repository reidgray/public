# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Local synthetic payload server. This is a transport fixture, not a video codec."""
import re
from aiohttp import web

PAYLOAD = bytes(range(256)) * 2048  # 512 KiB, non-media deterministic data
ETAG = '"glidephase-fixture-v1"'
RANGE = re.compile(r"bytes=(\d+)-(\d+)")


async def media(request):
    headers = {"ETag": ETAG, "Accept-Ranges": "bytes"}
    raw_range = request.headers.get("Range")
    if not raw_range or request.headers.get("If-Range", ETAG) != ETAG:
        return web.Response(body=PAYLOAD, headers=headers)
    match = RANGE.fullmatch(raw_range)
    if not match:
        return web.Response(status=416, headers={"Content-Range": f"bytes */{len(PAYLOAD)}"})
    start, end = map(int, match.groups())
    end = min(end, len(PAYLOAD) - 1)
    if start > end:
        return web.Response(status=416, headers={"Content-Range": f"bytes */{len(PAYLOAD)}"})
    headers["Content-Range"] = f"bytes {start}-{end}/{len(PAYLOAD)}"
    return web.Response(status=206, body=PAYLOAD[start:end + 1], headers=headers)


def create_app():
    app = web.Application()
    app.router.add_get("/media.bin", media)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="127.0.0.1", port=8765)
