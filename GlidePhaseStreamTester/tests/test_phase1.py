# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Security and response-integrity regression cases; no external load traffic."""
import asyncio
import copy
from dataclasses import replace
from pathlib import Path
import tempfile
import time
import json
import sys

import yaml
import unittest

from aiohttp import web

from glidephase_streamtester.budget import BudgetStop, WorkloadBudget
from glidephase_streamtester.config import load_config, parse_config, TestConfig
from glidephase_streamtester.engine import run
from glidephase_streamtester.policy import TargetResolver

BASE = {"test":{"duration":2,"request_timeout":0.5,"statistics_interval":0.1},
        "server":{"url":"http://127.0.0.1:8765"},
        "groups":[{"id":"g","clients":1,"paths":["/media"],"media_bitrate_bps":1000000,
                   "startup_buffer_seconds":0.01,"max_buffer_seconds":2,
                   "max_session_bytes":4096,"range_bytes":4096}]}


class StrictConfigTests(unittest.TestCase):
    def test_duplicate_and_unsafe_yaml(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"config.yaml"
            for data in ("test: {duration: 1, duration: 2}\n",
                         "test: &t {duration: 1}\nserver: *t\n",
                         "test: " + "[" * 40 + "0" + "]" * 40,
                         "!!python/object/apply:os.system ['echo prohibited']"):
                path.write_text(data)
                with self.subTest(data=data[:40]), self.assertRaises((ValueError, __import__("yaml").YAMLError)):
                    load_config(path)

    def test_ambiguous_origins_rejected(self):
        for origin in ("http://127.0.0.1?", "http://127.0.0.1#",
                       "http://[::1]evil", "http://127.0.0.1:0",
                       "http://127.0.0.1:", "http://127.0.0.1\\abc",
                       "http://user@127.0.0.1", "http://%6cocalhost"):
            config = copy.deepcopy(BASE)
            config["server"]["url"] = origin
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                parse_config(config)

    def test_budget_validation(self):
        for key, value in (("max_requests",0),("request_burst",False),
                           ("request_rate_per_second",float("inf")),
                           ("max_inflight_read_bytes",1023),("max_payload_bytes",0),
                           ("max_failures",0),("failure_backoff_initial",60)):
            config=copy.deepcopy(BASE); config["test"][key]=value
            with self.subTest(key=key), self.assertRaises(ValueError):
                parse_config(config)

    def test_group_ceiling(self):
        config=copy.deepcopy(BASE)
        config["groups"]=[{**config["groups"][0], "id":str(i)} for i in range(129)]
        with self.assertRaises(ValueError):
            parse_config(config)


class PolicyAndBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_execution_boundary_rejects_remote(self):
        config=copy.deepcopy(BASE); config["server"]["url"]="http://example.invalid"
        with self.assertRaisesRegex(ValueError,"allow_remote"):
            await run(parse_config(config))

    async def test_dataclass_input_is_revalidated(self):
        config=parse_config(BASE)
        bad=replace(config, groups=(replace(config.groups[0], paths=("//remote",)),))
        with self.assertRaises(ValueError):
            await run(bad)

    async def test_dns_resolution_must_stay_loopback(self):
        class Stub:
            async def resolve(self,*args):
                return [{"host":"127.0.0.1"},{"host":"192.0.2.1"}]
            async def close(self): pass
        with self.assertRaises(OSError):
            await TargetResolver(False,Stub()).resolve("localhost")
        self.assertEqual(len(await TargetResolver(True,Stub()).resolve("localhost")),2)

    async def test_byte_reservation_releases_on_short_read(self):
        budget=WorkloadBudget(replace(TestConfig(),max_payload_bytes=8192,max_inflight_read_bytes=1024))
        a=await budget.reserve_read(4096)
        self.assertEqual(a,1024)
        task=asyncio.create_task(budget.reserve_read(1024))
        await asyncio.sleep(0)
        self.assertFalse(task.done())
        budget.release_read(a,512)
        b=await task
        budget.release_read(b,64)
        self.assertEqual(budget.bytes_received,576)
        self.assertEqual(budget.bytes_reserved,0)
        self.assertEqual(budget.peak_reserved,1024)

    async def test_admission_rate_and_request_cap(self):
        budget=WorkloadBudget(replace(TestConfig(),max_requests=3,
                                      request_burst=1,request_rate_per_second=20))
        start=time.monotonic()
        await asyncio.gather(*(budget.admit_request() for _ in range(3)))
        self.assertGreaterEqual(time.monotonic()-start,0.09)
        self.assertEqual(budget.requests,3)
        with self.assertRaises(BudgetStop):
            await budget.admit_request()


class HttpSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hits=0
        app=web.Application()
        app.router.add_get("/media",self.media)
        app.router.add_get("/valid",self.valid_chunked)
        app.router.add_get("/excess",self.excess)
        app.router.add_get("/number",self.number)
        app.router.add_get("/failure",self.failure)
        app.router.add_get("/duplicate",self.duplicate)
        self.runner=web.AppRunner(app,shutdown_timeout=.1)
        await self.runner.setup()
        site=web.TCPSite(self.runner,"127.0.0.1",0)
        await site.start()
        self.port=self.runner.addresses[0][1]

    async def asyncTearDown(self):
        await self.runner.cleanup()

    async def media(self, request):
        self.hits+=1
        return web.Response(body=b"x"*4096)

    async def chunked(self, request, size):
        self.hits+=1
        response=web.StreamResponse(status=206,headers={"Content-Range":"bytes 0-4095/4096"})
        await response.prepare(request)
        await response.write(b"x"*size)
        await response.write_eof()
        return response

    async def excess(self,request):
        return await self.chunked(request,8192)
    async def valid_chunked(self,request):
        return await self.chunked(request,4096)
    async def number(self,request):
        self.hits+=1
        return web.Response(status=206,body=b"x",
                            headers={"Content-Range":"bytes 0-0/"+"9"*5000})
    async def duplicate(self,request):
        self.hits+=1
        return web.Response(status=206,body=b"x"*4096,headers=[
            ("Content-Range","bytes 0-4095/4096"),("Content-Range","bytes 0-4095/4096")])
    async def failure(self,request):
        self.hits+=1
        return web.Response(status=503)

    async def scenario(self,path,test=None,**group):
        cfg=copy.deepcopy(BASE)
        cfg["server"]["url"]=f"http://127.0.0.1:{self.port}"
        cfg["groups"][0].update({"paths":[path],**group})
        cfg["test"].update(test or {})
        return await run(parse_config(cfg))

    async def test_overlong_chunked_range_fails_at_exact_session_limit(self):
        result=await self.scenario("/excess",mode="range")
        g=result["groups"]["g"]
        self.assertEqual(g["sessions_failed"],1)
        self.assertEqual(g["sessions_completed"],0)
        self.assertEqual(g["errors"],{"response_length_mismatch":1})
        self.assertEqual(g["bytes_received"],4096)
        self.assertEqual(g["validation_bytes"],1)
        self.assertEqual(result["workload_budget"]["application_bytes_read"],4097)

    async def test_valid_chunked_range_completes(self):
        r=await self.scenario("/valid",mode="range")
        self.assertEqual(r["groups"]["g"]["sessions_completed"],1)
        self.assertEqual(r["workload_budget"]["application_bytes_read"],4096)

    async def test_malformed_large_integer_is_isolated(self):
        r=await self.scenario("/number",mode="range",clients=2)
        self.assertEqual(r["groups"]["g"]["sessions_failed"],2)
        self.assertEqual(r["groups"]["g"]["errors"],{"invalid_content_range":2})

    async def test_duplicate_range_header_is_rejected(self):
        r=await self.scenario("/duplicate",mode="range")
        self.assertEqual(r["groups"]["g"]["errors"],{"duplicate_content_range":1})

    async def test_shared_request_limit(self):
        r=await self.scenario("/media",test={"max_requests":2},clients=4)
        self.assertEqual(self.hits,2)
        self.assertEqual(r["workload_budget"]["requests_admitted"],2)
        self.assertEqual(r["groups"]["g"]["sessions_completed"],2)
        self.assertEqual(r["groups"]["g"]["sessions_budget_limited"],2)

    async def test_request_limit_is_shared_across_groups(self):
        cfg=copy.deepcopy(BASE)
        cfg["server"]["url"]=f"http://127.0.0.1:{self.port}"
        cfg["test"]["max_requests"]=3
        cfg["groups"]=[{**cfg["groups"][0],"id":name,"clients":2} for name in ("a","b")]
        r=await run(parse_config(cfg))
        self.assertEqual(self.hits,3)
        self.assertEqual(sum(x["sessions_completed"] for x in r["groups"].values()),3)
        self.assertEqual(sum(x["sessions_budget_limited"] for x in r["groups"].values()),1)

    async def test_cli_budget_limited_exit(self):
        cfg=copy.deepcopy(BASE)
        cfg["server"]["url"]=f"http://127.0.0.1:{self.port}"
        cfg["test"]["max_requests"]=1
        cfg["groups"][0]["clients"]=2
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"scenario.yaml"
            path.write_text(yaml.safe_dump(cfg),encoding="utf-8")
            process=await asyncio.create_subprocess_exec(sys.executable,"-m",
                "glidephase_streamtester.cli",str(path),stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE)
            stdout,stderr=await asyncio.wait_for(process.communicate(),8)
            self.assertEqual(stderr,b"")
            self.assertEqual(process.returncode,3)
            self.assertEqual(json.loads(stdout.splitlines()[-1])["groups"]["g"]["sessions_budget_limited"],1)

    async def test_shared_read_limit_under_concurrency(self):
        r=await self.scenario("/media",test={"max_payload_bytes":8192,"max_inflight_read_bytes":1024},clients=4)
        self.assertEqual(r["workload_budget"]["application_bytes_read"],8192)
        self.assertLessEqual(r["workload_budget"]["peak_inflight_read_bytes"],1024)
        self.assertGreater(r["groups"]["g"]["sessions_budget_limited"],0)
        self.assertLessEqual(r["total_payload_bytes"],8192)
        self.assertIn("payload_limit",r["workload_budget"]["stop_reasons"])

    async def test_failure_threshold_and_backoff(self):
        start=time.monotonic()
        r=await self.scenario("/failure",test={"max_failures":2,"failure_backoff_initial":0.05,
            "failure_backoff_max":0.1},iterations=0,session_delay=0)
        self.assertEqual(self.hits,2)
        self.assertEqual(r["groups"]["g"]["sessions_failed"],2)
        self.assertGreaterEqual(time.monotonic()-start,0.04)
        self.assertIn("failure_limit",r["workload_budget"]["stop_reasons"])
        self.assertEqual(r["groups"]["g"]["sessions_budget_limited"],1)


if __name__ == "__main__":
    unittest.main()
