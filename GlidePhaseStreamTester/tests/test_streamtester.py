# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
import asyncio
import copy
import unittest

from aiohttp import web

from glidephase_streamtester.cli import is_loopback
from glidephase_streamtester.config import parse_config
from glidephase_streamtester.engine import run
from glidephase_streamtester.metrics import Latency
from glidephase_streamtester.playback import Playback

BASE = {
    "test": {"duration": 2, "statistics_interval": 0.05, "request_timeout": 1},
    "server": {"url": "http://127.0.0.1:8765"},
    "groups": [{"id": "g", "paths": ["/media"], "clients": 2,
                "media_bitrate_bps": 8_000_000, "startup_buffer_seconds": 0.01,
                "max_buffer_seconds": 2, "range_bytes": 4096, "max_session_bytes": 65536}],
}
DATA = b"m" * 16384


class UnitTests(unittest.TestCase):
    def test_playback_timing(self):
        p = Playback(8000, 1, 3, 0)
        p.receive(1000, 2)
        self.assertEqual(p.startup_latency, 2)
        p.advance(2.5)
        self.assertAlmostEqual(p.buffer, 0.5)
        p.advance(4)
        self.assertAlmostEqual(p.played, 1)
        self.assertAlmostEqual(p.stalled, 1)
        self.assertEqual(p.stall_events, 1)
        p.receive(2000, 4)
        p.advance(5)
        self.assertAlmostEqual(p.played, 2)
        self.assertEqual(p.stall_events, 1)

    def test_bounded_latency(self):
        lat = Latency(9, 4)
        for i in range(20):
            lat.add(i / 1000)
        out = lat.summary()
        self.assertEqual(out["sample_size"], 4)
        self.assertEqual(out["count"], 20)
        self.assertTrue(out["approximate_percentiles"])
        self.assertEqual(out["mean_ms"], 9.5)

    def test_config_valid(self):
        config = parse_config(BASE)
        self.assertEqual(config.groups[0].paths, ("/media",))

    def test_reject_config(self):
        for field, value in [("clients", 0), ("clients", True),
                             ("mode", "hls"), ("paths", ["//remote"]),
                             ("startup_buffer_seconds", float("nan")),
                             ("media_bitrate_bps", 0), ("unknown", 0)]:
            raw = copy.deepcopy(BASE)
            raw["groups"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                parse_config(raw)
        for origin in ("ftp://localhost", "http://me:secret@localhost",
                       "http://localhost/path", "http://localhost#frag"):
            raw = copy.deepcopy(BASE)
            raw["server"]["url"] = origin
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                parse_config(raw)

    def test_loopback_guards(self):
        self.assertTrue(is_loopback("http://127.0.0.1:8765"))
        self.assertTrue(is_loopback("http://[::1]:8765"))
        self.assertFalse(is_loopback("https://localhost.example.org"))


class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hits = 0
        self.ignore_range = False
        self.change_etag = False
        self.bad_range = False
        self.ranges = []
        self.redirect_hits = 0
        app = web.Application()
        app.router.add_get("/media", self.media)
        app.router.add_get("/slow", self.slow)
        app.router.add_get("/redirect", self.redirect)
        app.router.add_get("/forbidden", self.forbidden)
        self.runner = web.AppRunner(app, shutdown_timeout=0.1)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await self.site.start()
        self.port = self.runner.addresses[0][1]

    async def asyncTearDown(self):
        await self.runner.cleanup()

    async def media(self, request):
        self.hits += 1
        raw = request.headers.get("Range")
        if raw and not self.ignore_range:
            a, b = map(int, raw.removeprefix("bytes=").split("-"))
            b = min(b, len(DATA) - 1)
            self.ranges.append((a, b))
            content_range = f"bytes {a}-{b}/{len(DATA)}"
            if self.bad_range:
                content_range = f"bytes {a+1}-{b}/{len(DATA)}"
            etag = '"v2"' if self.change_etag and a else '"v1"'
            return web.Response(status=206, body=DATA[a:b + 1],
                                headers={"Content-Range": content_range, "ETag": etag})
        return web.Response(body=DATA)

    async def slow(self, request):
        await asyncio.sleep(0.3)
        return web.Response(body=DATA)

    async def redirect(self, request):
        raise web.HTTPFound("/forbidden")

    async def forbidden(self, request):
        self.redirect_hits += 1
        return web.Response(body=DATA)

    async def execute(self, test=None, **group):
        raw = copy.deepcopy(BASE)
        raw["server"]["url"] = f"http://127.0.0.1:{self.port}"
        raw["groups"][0].update(group)
        raw["test"].update(test or {})
        events = []
        result = await run(parse_config(raw), events.append)
        self.assertEqual(events[-1]["type"], "final")
        return result["groups"]["g"]

    async def test_progressive(self):
        out = await self.execute()
        self.assertEqual(out["bytes_received"], len(DATA) * 2)
        self.assertEqual(out["sessions_completed"], 2)
        self.assertEqual(out["requests_completed"], 2)
        self.assertEqual(out["latency"]["startup"]["count"], 2)

    async def test_range(self):
        out = await self.execute(mode="range")
        self.assertEqual(out["sessions_completed"], 2)
        self.assertEqual(out["requests_completed"], 8)
        self.assertEqual(out["bytes_received"], len(DATA) * 2)
        self.assertEqual(set(self.ranges), {(i, i + 4095) for i in range(0, len(DATA), 4096)})

    async def test_range_ignored(self):
        self.ignore_range = True
        out = await self.execute(mode="range")
        self.assertEqual(out["sessions_failed"], 2)
        self.assertEqual(out["errors"], {"expected_206": 2})

    async def test_invalid_content_range(self):
        self.bad_range = True
        out = await self.execute(mode="range")
        self.assertEqual(out["errors"], {"invalid_content_range": 2})

    async def test_etag_change(self):
        self.change_etag = True
        out = await self.execute(mode="range")
        self.assertEqual(out["errors"], {"range_etag_changed": 2})

    async def test_session_byte_limit(self):
        out = await self.execute(max_session_bytes=4096)
        self.assertEqual(out["bytes_received"], 8192)
        self.assertEqual(out["sessions_byte_limited"], 2)
        self.assertEqual(out["requests_completed"], 0)

    async def test_timeout(self):
        out = await self.execute(test={"request_timeout": 0.05}, paths=["/slow"])
        self.assertEqual(out["sessions_failed"], 2)
        self.assertEqual(out["requests_failed"], 2)

    async def test_duration_cancels(self):
        out = await self.execute(test={"duration": 0.08}, paths=["/slow"])
        self.assertEqual(out["sessions_cancelled"], 2)
        self.assertEqual(out["requests_cancelled"], 2)
        self.assertEqual(out["sessions_failed"], 0)

    async def test_redirect_is_not_followed(self):
        out = await self.execute(paths=["/redirect"])
        self.assertEqual(out["errors"], {"expected_200": 2})
        self.assertEqual(self.redirect_hits, 0)


if __name__ == "__main__":
    unittest.main()
