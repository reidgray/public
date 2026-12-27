# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Run CLI against a loopback TLS fixture using a private test certificate."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
import unittest

import yaml
from aiohttp import web


@unittest.skipUnless(shutil.which("openssl"), "openssl CLI required for TLS fixture")
class TLSTest(unittest.IsolatedAsyncioTestCase):
    async def test_tls_verification(self):
        with tempfile.TemporaryDirectory() as d:
            here = Path(d)
            certificate = here / "cert.pem"
            key = here / "key.pem"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                            "-nodes", "-keyout", str(key), "-out", str(certificate),
                            "-days", "1", "-subj", "/CN=localhost",
                            "-addext", "subjectAltName=IP:127.0.0.1"],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certificate, key)
            async def media(_):
                return web.Response(body=b"x" * 4096)
            app = web.Application()
            app.router.add_get("/media", media)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=context)
            await site.start()
            try:
                port = runner.addresses[0][1]
                config = here / "test.yaml"
                config.write_text(yaml.safe_dump({"server":{"url":f"https://127.0.0.1:{port}"},
                    "test":{"duration":3,"request_timeout":1},
                    "groups":[{"id":"tls","clients":1,"paths":["/media"],"media_bitrate_bps":8000}]}))
                async def execute(trusted):
                    env = os.environ.copy()
                    if trusted:
                        env["SSL_CERT_FILE"] = str(certificate)
                    proc = await asyncio.create_subprocess_exec(sys.executable, "-m",
                        "glidephase_streamtester.cli", str(config),
                        env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                    stdout, stderr = await asyncio.wait_for(proc.communicate(), 8)
                    self.assertEqual(stderr, b"")
                    return proc.returncode, json.loads(stdout.splitlines()[-1])["groups"]["tls"]
                rc, rejected = await execute(False)
                self.assertEqual(rc, 1)
                self.assertEqual(rejected["sessions_failed"], 1)
                self.assertEqual(rejected["bytes_received"], 0)
                rc, trusted = await execute(True)
                self.assertEqual(rc, 0)
                self.assertEqual(trusted["sessions_completed"], 1)
                self.assertEqual(trusted["bytes_received"], 4096)
            finally:
                await runner.cleanup()


if __name__ == "__main__":
    unittest.main()
