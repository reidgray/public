"""GP-001: startup protection and exact cross-language catalog parity."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from smart_cross_linker import create_logger
from smart_cross_linker.cli import main

ROOT=Path(__file__).resolve().parents[1]
SECRET="AUDIT_SYNTHETIC_PRIVATE_IMPORT_TOKEN"


class ReleaseRemediationTests(unittest.TestCase):
    def test_bootstrap_dependency_failure_is_sanitized(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"yaml.py").write_text(f"raise ImportError({SECRET!r})")
            env=dict(os.environ,PYTHONPATH=os.pathsep.join([d,str(ROOT),os.environ.get("PYTHONPATH","")]))
            child=subprocess.run([sys.executable,"-m","smart_cross_linker","--content",d,
                                  "--output",str(p/"report.json"),"--log-profile","FATAL_ONLY"],
                                 env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(child.returncode,2)
            self.assertIn("SCL-5006",child.stderr)
            self.assertNotIn(SECRET,child.stderr)
            self.assertNotIn("Traceback",child.stderr)
            self.assertFalse((p/"report.json").exists())

    def test_gatsby_allowlist_matches_trusted_python_catalog(self):
        projection=json.loads((ROOT/"gatsby/diagnostic-catalog.json").read_text())
        self.assertEqual(projection,create_logger().diagnostic_schema())

    def test_conflicting_persistence_cli_fails_safely(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(io.StringIO()) as err:
            status=main(["--content",str(ROOT/"examples/content"),"--output",str(Path(d)/"report.json"),
                         "--log-profile","PRODUCTION","--log-destination","STDERR"])
            self.assertEqual(status,2)
            self.assertIn("SCL-5001",err.getvalue())
            self.assertFalse((Path(d)/"report.json").exists())


if __name__=="__main__":
    unittest.main()
