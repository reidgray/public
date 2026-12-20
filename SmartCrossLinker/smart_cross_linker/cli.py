"""Command-line entry point; protected diagnostics and atomic JSON output."""
from glidephase_logger import ApplicationBoundary, LoggerConfiguration
from glidephase_logger.config import SafeArgumentParser, add_logging_arguments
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


def _parser():
    p=SafeArgumentParser(prog="smart-cross-linker",description="GlidePhase SmartCrossLinker")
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
    add_logging_arguments(p.add_argument_group("GlidePhaseLogger diagnostics"))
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
        config=LoggerConfiguration.from_namespace(a)
        logger=config.create(create_logger)
    except SystemExit as exc:
        # argparse help uses a successful, integer exit.
        return 0 if type(exc.code) is int and exc.code==0 else _configuration_failure()
    except Exception:
        return _configuration_failure()
    return ApplicationBoundary(logger, timestamp=config.timestamp).run(_execute,a,logger)
