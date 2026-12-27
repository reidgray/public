# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Fast regression tests for the original executable operational cookbook."""
import copy
import json
from pathlib import Path
from urllib.parse import urlsplit
import sys
import tempfile
import unittest

from glidephase_streamtester.config import load_config

ROOT=Path(__file__).resolve().parents[1]
SCENARIOS=ROOT/"examples/scenarios"
sys.path.insert(0,str(SCENARIOS))
from compare_runs import compare, read_final


def sample(startup=10):
    return {"type":"final","acceptance":{"verdict":"pass","criteria":{"min_completed_sessions":1}},
            "groups":{"media":{"sessions_completed":3,"requests_completed":3,"bytes_received":1572864,
                               "playback_started":3,"latency":{"startup":{"max_ms":startup}}}}}


class CookbookTests(unittest.TestCase):
    def test_complete_yaml_files(self):
        files=sorted(SCENARIOS.glob("*.yaml"))
        self.assertEqual(len(files),23)
        for path in files:
            with self.subTest(config=path.name):
                if path.stem=="13-client-limit":
                    with self.assertRaises(ValueError):
                        load_config(path)
                else:
                    cfg=load_config(path)
                    self.assertEqual(urlsplit(cfg.origin).hostname,"127.0.0.1")
                    self.assertLessEqual(sum(g.clients for g in cfg.groups),64)

    def test_recipe_index_complete(self):
        recipes=list((ROOT/"docs/cookbook").glob("[0-9][0-9]-*.md"))
        self.assertEqual(len(recipes),16)
        for path in recipes:
            for section in ("## Objective","## Prerequisites","## Runnable configuration","## Execute",
                            "## Acceptance criteria and expected results","## Interpret the evidence",
                            "## Operational considerations"):
                self.assertIn(section,path.read_text())

    def test_comparison_pass_and_regression(self):
        self.assertEqual(compare(sample(),sample(210),200)["verdict"],"pass")
        self.assertEqual(compare(sample(),sample(211),200)["verdict"],"regression")

    def test_comparison_rejects_incompatible_evidence(self):
        b=sample()
        for field,value in (("requests_completed",4),("sessions_completed",0),("playback_started",2)):
            c=copy.deepcopy(b)
            c["groups"]["media"][field]=value
            with self.assertRaises(ValueError):
                compare(b,c,200)
        for value in (None,float("nan"),float("inf"),-1):
            with self.assertRaises(ValueError):
                compare(b,sample(value),200)
        with self.assertRaises(ValueError):
            compare(b,b,float("nan"))
        c=copy.deepcopy(b)
        c["acceptance"]["verdict"]="fail"
        with self.assertRaises(ValueError):
            compare(b,c,200)

    def test_final_contract(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.jsonl"
            for items in ([],[{"type":"periodic"}],[sample(),sample()],[sample(),{"type":"periodic"}]):
                p.write_text("\n".join(json.dumps(item) for item in items))
                with self.assertRaises(ValueError):
                    read_final(p)
            p.write_text(json.dumps({"type":"periodic"})+"\n"+json.dumps(sample())+"\n")
            self.assertEqual(read_final(p),sample())


if __name__=="__main__":
    unittest.main()
