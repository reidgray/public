# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Ephemeral local-only fixture; reuse the deterministic media example."""
import asyncio
import json
from pathlib import Path
import sys

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
from media_server import create_app


async def serve(ready):
    runner = web.AppRunner(create_app(), access_log=None, shutdown_timeout=1)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    tmp = ready.with_suffix(".tmp")
    tmp.write_text(json.dumps({"port": runner.addresses[0][1]}))
    tmp.replace(ready)
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(serve(Path(sys.argv[1])))
