"""CLI and library integration tests using synthetic secrets only."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings

from smart_cross_linker import create_logger, load_topics, suggest, OllamaEmbedder
from smart_cross_linker.cli import main
from smart_cross_linker.corpus import Topic
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
SECRET="SYNTHETIC_SECRET_76d45"


class IntegrationTests(unittest.TestCase):
    def capture(self, args):
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            status=main(args)
        return status,out.getvalue(),err.getvalue()

    def base(self, directory, *extra):
        return ["--content",str(ROOT/"examples/content"),"--output",str(Path(directory)/"report.json"),
                "--mode","hybrid","--lsi-dimensions","4","--top-k","3",*extra]

    def test_profiles_preserve_report_bytes_and_default_streams(self):
        with tempfile.TemporaryDirectory() as d:
            baseline=None
            for profile in ("STANDARD","DEVELOPMENT","PRODUCTION","FATAL_ONLY"):
                with self.subTest(profile=profile):
                    log_dir=Path(d)/profile
                    status,out,err=self.capture(self.base(d,"--log-profile",profile,"--log-dir",str(log_dir)))
                    self.assertEqual(status,0)
                    self.assertEqual(out,"")
                    report=(Path(d)/"report.json").read_bytes()
                    if baseline is None: baseline=report
                    self.assertEqual(report,baseline)
                    if profile in ("STANDARD","FATAL_ONLY"):
                        self.assertFalse(log_dir.exists())
                    else:
                        self.assertTrue(log_dir.exists())
                    if profile=="DEVELOPMENT":
                        self.assertIn("SCL-1201",err)
                        self.assertIn("SCL-1301",err)
                        self.assertIn("SCL-1501",err)
                    if profile in ("PRODUCTION","FATAL_ONLY"):
                        self.assertEqual(err,"")

    def test_off_and_explicit_stdout(self):
        with tempfile.TemporaryDirectory() as d:
            log_dir=Path(d)/"logs"
            status,out,err=self.capture(self.base(d,"--log-level","OFF","--log-dir",str(log_dir)))
            self.assertEqual((status,out,err),(0,"",""))
            self.assertFalse(log_dir.exists())
            status,out,err=self.capture(self.base(d,"--log-destination","STDOUT","--log-detail","MINIMAL"))
            self.assertEqual(status,0)
            self.assertIn("SCL-1006",out)
            self.assertEqual(err,"")
            self.assertNotIn("suggestions=",out)

    def test_fatal_no_disk_and_no_raw_error(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); content=p/SECRET; content.mkdir()
            (content/"bad.md").write_text("---\nslug: "+SECRET+"\n---\n"+SECRET)
            out=p/"report.json";out.write_text("prior-report")
            log_dir=p/"no-storage"
            status,stdout,stderr=self.capture(["--content",str(content),"--output",str(out),
                 "--log-profile","FATAL_ONLY","--log-dir",str(log_dir)])
            self.assertEqual(status,2)
            self.assertEqual(stdout,"")
            self.assertIn("SCL-5002",stderr)
            self.assertIn("CRITICAL",stderr)
            self.assertNotIn(SECRET,stderr)
            self.assertNotIn("Traceback",stderr)
            self.assertFalse(log_dir.exists())
            self.assertEqual(out.read_text(),"prior-report")

    def test_development_log_files_exclude_source_and_exception_values(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); docs=p/SECRET;docs.mkdir()
            # One valid source then one invalid route; filenames and text untrusted.
            (docs/(SECRET+".md")).write_text("---\nslug: /valid/\ntitle: "+SECRET+"\n---\n"+SECRET)
            (docs/"bad.md").write_text("---\nslug: "+SECRET+"\n---\n"+SECRET)
            logs=p/"logs"
            status,out,err=self.capture(["--content",str(docs),"--output",str(p/"report.json"),
                 "--log-profile","DEVELOPMENT","--log-dir",str(logs),"--log-max-lines","2",
                 "--log-timestamp","2026-12-19T12:00:00+00:00"])
            self.assertEqual(status,2)
            files=list(logs.glob("*.log"))
            self.assertGreaterEqual(len(files),2)
            self.assertTrue(all("20261219T120000Z" in f.name for f in files))
            self.assertTrue(all(len(f.read_text().splitlines())<=2 for f in files))
            text=out+err+"".join(f.read_text() for f in files)
            self.assertNotIn(SECRET,text)
            self.assertNotIn("Traceback",text)
            self.assertIn("SCL-5002",text)

    def test_invalid_argv_and_conflicting_profile_are_sanitized(self):
        with tempfile.TemporaryDirectory() as d:
            logs=Path(d)/"logs"
            for extra in (["--mode",SECRET],["--log-profile","FATAL_ONLY","--log-destination","FILE"],
                          ["--log-timestamp",SECRET],["--"+SECRET]):
                with self.subTest(extra=extra):
                    status,out,err=self.capture(self.base(d,"--log-dir",str(logs),*extra))
                    self.assertEqual(status,2)
                    self.assertEqual(out,"")
                    self.assertNotIn(SECRET,err)
                    self.assertIn("SCL-5001",err)
                    self.assertFalse(logs.exists())
            self.assertEqual(self.capture(["--help"])[0],0)

    def test_dependency_warning_and_embedding_exception_sanitized(self):
        with tempfile.TemporaryDirectory() as d:
            def fake(*args,**kwargs):
                warnings.warn(SECRET,UserWarning)
                raise RuntimeError(SECRET)
            with patch("smart_cross_linker.cli.suggest",side_effect=fake):
                status,out,err=self.capture(self.base(d,"--log-profile","STANDARD","--log-detail","VERBOSE"))
            self.assertEqual(status,2)
            self.assertIn("SCL-3004",err)
            self.assertIn("SCL-5003",err)
            self.assertNotIn(SECRET,err)
            self.assertNotIn("Traceback",err)
            self.assertFalse((Path(d)/"report.json").exists())

    def test_serialization_failure_keeps_previous_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);report=p/"report.json";report.write_text("previous")
            with patch("smart_cross_linker.cli.os.replace",side_effect=OSError(SECRET)):
                status,out,err=self.capture(self.base(d,"--log-profile","FATAL_ONLY"))
            self.assertEqual(status,2)
            self.assertIn("SCL-5004",err)
            self.assertNotIn(SECRET,err)
            self.assertEqual(report.read_text(),"previous")
            self.assertFalse(list(p.glob(".cross-links-*")))

    def test_injected_library_logger_preserves_rankings_and_fallback(self):
        out=io.StringIO()
        with contextlib.redirect_stderr(out), create_logger(level="DEBUG",detail="VERBOSE",destination="STDERR") as logger:
            docs,skipped=load_topics(ROOT/"examples/content",logger=logger)
            for mode in ("tfidf","lsi","hybrid"):
                expected=suggest(docs,mode=mode,lsi_dimensions=4)
                self.assertEqual(suggest(docs,mode=mode,lsi_dimensions=4,logger=logger),expected)
            tiny=[Topic("a.md","/a","a","ssh key","1","en",()),
                  Topic("b.md","/b","b","ssh key","1","en",())]
            fallback=suggest(tiny,mode="lsi",logger=logger)
            self.assertEqual(fallback["effective_method"],"tfidf")
        self.assertIn("SCL-1100",out.getvalue())
        self.assertIn("SCL-3002",out.getvalue())

    def test_mocked_neural_mode_keeps_raw_model_and_text_out_of_logs(self):
        topics=[Topic("a.md","/a","a",SECRET+" key","1","en",()),
                Topic("b.md","/b","b","ssh key","1","en",())]
        err=io.StringIO()
        with contextlib.redirect_stderr(err), create_logger(level="DEBUG",destination="STDERR") as logger:
            backend=OllamaEmbedder(model=SECRET,logger=logger)
            with patch.object(backend,"_embed",side_effect=lambda texts:np.tile([1.,0.],(len(texts),1))):
                baseline=suggest(topics,mode="ollama",embedder=backend)
                with_logging=suggest(topics,mode="ollama",embedder=backend,logger=logger)
            self.assertEqual(baseline,with_logging)
            self.assertEqual(with_logging["config"]["embedding_model"],SECRET)
        self.assertIn("SCL-1402",err.getvalue())
        self.assertIn("SCL-1401",err.getvalue())
        self.assertNotIn(SECRET,err.getvalue())


if __name__=="__main__":
    unittest.main()
