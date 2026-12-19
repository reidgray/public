"""Command-line entry point; protected diagnostics and atomic JSON output."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
import warnings
from .corpus import load_topics
from .diagnostics import create_logger, enabled, emit, elapsed, timer
from .embeddings import OllamaEmbedder
from .engine import suggest


def write_json(path,payload):
    path=Path(path)
    if path.suffix.lower()!=".json": raise ValueError("Output must be a .json file")
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,
                                         prefix=".cross-links-",delete=False) as f:
            tmp=f.name
            json.dump(payload,f,indent=2,ensure_ascii=False,allow_nan=False)
            f.write("\n")
        os.replace(tmp,path)
    finally:
        if tmp and os.path.exists(tmp): os.unlink(tmp)


class _UsageError(ValueError):
    pass


class _SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse would normally print untrusted arguments, paths and values.
        raise _UsageError("Invalid command-line options")


def _parser():
    p=_SafeArgumentParser(prog="smart-cross-linker",description="GlidePhase SmartCrossLinker")
    p.add_argument("--content",required=True,type=Path)
    p.add_argument("--manifest",type=Path,help="JSON source-file to published route mapping")
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--mode",choices=["tfidf","lsi","hybrid","ollama"],default="hybrid")
    p.add_argument("--top-k",type=int,default=5)
    p.add_argument("--min-score",type=float,default=.20)
    p.add_argument("--lsi-dimensions",type=int,default=64)
    p.add_argument("--semantic-weight",type=float,default=.4)
    p.add_argument("--include-existing",action="store_true")
    p.add_argument("--ollama-model",default="nomic-embed-text")
    p.add_argument("--ollama-url",default="http://127.0.0.1:11434")
    p.add_argument("--allow-remote-ollama",action="store_true")
    log=p.add_argument_group("GlidePhaseLogger diagnostics")
    log.add_argument("--log-profile",type=str.upper,choices=["DEVELOPMENT","STANDARD","PRODUCTION","FATAL_ONLY"],default="STANDARD")
    log.add_argument("--log-level",type=str.upper,choices=["DEBUG","INFO","WARNING","ERROR","CRITICAL","OFF"])
    log.add_argument("--log-detail",type=str.upper,choices=["MINIMAL","STANDARD","VERBOSE"])
    log.add_argument("--log-destination",type=str.upper,choices=["STDOUT","STDERR","FILE","BOTH"])
    log.add_argument("--log-console",type=str.upper,choices=["STDOUT","STDERR"],default="STDERR",
                     help="Console stream when destination is BOTH")
    log.add_argument("--log-dir",type=Path,default=Path("logs"))
    log.add_argument("--log-max-lines",type=int,default=10000)
    log.add_argument("--log-max-files",type=int,default=10)
    log.add_argument("--log-max-bytes",type=int,default=10*1024*1024)
    log.add_argument("--log-recovery-max-records",type=int,default=128)
    log.add_argument("--log-recovery-max-bytes",type=int,default=1024*1024)
    log.add_argument("--log-durability",type=str.upper,choices=["FLUSH","SYNC"])
    log.add_argument("--log-require-critical-persistence",action=argparse.BooleanOptionalAction,default=None)
    log.add_argument("--log-timestamp",type=datetime.fromisoformat,
                     help="Optional timezone-aware ISO 8601 session timestamp")
    return p


def _execute(a, logger):
    run_start=timer(logger,"INFO")
    emit(logger,"INFO","SCL-1000")
    phase="SCL-5005"
    warning_count=0

    def count_warning(*args, **kwargs):
        # Never forward third-party warning messages or filesystem/source lines.
        nonlocal warning_count
        warning_count+=1

    try:
        # Scope warning handling to this application execution, not library API calls.
        with warnings.catch_warnings():
            warnings.showwarning=count_warning
            if a.manifest and a.manifest.resolve()==a.output.resolve():
                raise ValueError("Output must not overwrite the route manifest")
            phase="SCL-5002"
            start=timer(logger,"INFO")
            emit(logger,"INFO","SCL-1001")
            topics,skipped=load_topics(a.content,a.manifest,logger=logger)
            if start is not None:
                emit(logger,"INFO","SCL-1002",topics=len(topics),skipped=len(skipped),elapsed_ms=elapsed(start))
            phase="SCL-5003"
            start=timer(logger,"INFO")
            emit(logger,"INFO","SCL-1003")
            embedder=(OllamaEmbedder(a.ollama_model,a.ollama_url,allow_remote=a.allow_remote_ollama,logger=logger)
                      if a.mode=="ollama" else None)
            report=suggest(topics,mode=a.mode,top_k=a.top_k,min_score=a.min_score,
                           lsi_dimensions=a.lsi_dimensions,semantic_weight=a.semantic_weight,
                           include_existing=a.include_existing,embedder=embedder,logger=logger)
            if start is not None:
                emit(logger,"INFO","SCL-1004",pages=len(report["pages"]),elapsed_ms=elapsed(start))
            report["skipped"]=skipped
            phase="SCL-5004"
            start=timer(logger,"INFO")
            emit(logger,"INFO","SCL-1005")
            write_json(a.output,report)
            if start is not None:
                emit(logger,"INFO","SCL-1006",pages=len(report["pages"]),
                     suggestions=sum(len(page["related"]) for page in report["pages"].values()),
                     skipped=len(skipped),elapsed_ms=elapsed(start))
    except Exception as exc:
        # A failed pipeline stage is fatal. The outer run boundary emits a
        # separate fixed nonzero-status event and protects unforeseen failures.
        logger.fatal(phase,exc=exc)
        return 2
    finally:
        if warning_count and enabled(logger,"WARNING"):
            emit(logger,"WARNING","SCL-3004",warnings=warning_count)
    if run_start is not None:
        emit(logger,"INFO","SCL-1007",elapsed_ms=elapsed(run_start))
    return 0


def _configuration_failure():
    # The requested configuration could not be trusted; use no disk output.
    with create_logger(profile="FATAL_ONLY") as logger:
        logger.fatal("SCL-5001")
    return 2


def main(argv=None):
    try:
        a=_parser().parse_args(argv)
        logger=create_logger(profile=a.log_profile,level=a.log_level,detail=a.log_detail,
             destination=a.log_destination,console=a.log_console,log_dir=a.log_dir,
             max_lines=a.log_max_lines,max_files=a.log_max_files,max_bytes=a.log_max_bytes,
             recovery_max_records=a.log_recovery_max_records,recovery_max_bytes=a.log_recovery_max_bytes,
             durability=a.log_durability,require_critical_persistence=a.log_require_critical_persistence)
        if a.log_timestamp is not None:
            logger.open(a.log_timestamp)
    except SystemExit as exc:
        # argparse help uses a successful, integer exit.
        return 0 if type(exc.code) is int and exc.code==0 else _configuration_failure()
    except Exception:
        return _configuration_failure()
    return logger.run(_execute,a,logger)
