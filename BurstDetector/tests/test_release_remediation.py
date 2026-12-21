"""GP-005: preserve nonzero exit statuses and protect example startup."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from burst_detector._example_cli import run_example

ROOT=Path(__file__).resolve().parents[1]
SECRET="AUDIT_SYNTHETIC_PRIVATE_IMPORT_TOKEN"


class ReleaseRemediationTests(unittest.TestCase):
    def test_program_return_status_propagates(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(run_example(lambda **kw:7,["--log-profile","FATAL_ONLY"]),7)
            self.assertEqual(run_example(lambda **kw:SECRET,["--log-profile","FATAL_ONLY"]),2)
        self.assertIn("GP-5004",err.getvalue())
        self.assertNotIn(SECRET,err.getvalue())

    def test_startup_dependency_failure_sanitized(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/"numpy.py").write_text(f"raise ImportError({SECRET!r})")
            env=dict(os.environ,PYTHONPATH=os.pathsep.join([d,str(ROOT),os.environ.get("PYTHONPATH","")]))
            child=subprocess.run([sys.executable,"-m","examples.demo","--log-profile","FATAL_ONLY"],
                                 cwd=d,env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(child.returncode,2)
            self.assertIn("BD-5003",child.stderr)
            self.assertNotIn(SECRET,child.stderr)
            self.assertNotIn("Traceback",child.stderr)


if __name__=="__main__":
    unittest.main()
