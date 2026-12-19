"""Command-line entry point; atomic JSON output, no content rewriting."""
import argparse
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
from .corpus import load_topics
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


def main(argv=None):
    p=argparse.ArgumentParser(description="GlidePhase SmartCrossLinker")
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
    a=p.parse_args(argv)
    try:
        if a.manifest and a.manifest.resolve()==a.output.resolve():
            raise ValueError("Output must not overwrite the route manifest")
        topics,skipped=load_topics(a.content,a.manifest)
        embedder=(OllamaEmbedder(a.ollama_model,a.ollama_url,allow_remote=a.allow_remote_ollama)
                  if a.mode=="ollama" else None)
        report=suggest(topics,mode=a.mode,top_k=a.top_k,min_score=a.min_score,
                       lsi_dimensions=a.lsi_dimensions,semantic_weight=a.semantic_weight,
                       include_existing=a.include_existing,embedder=embedder)
        report["skipped"]=skipped
        write_json(a.output,report)
        print(f"{len(topics)} topics, {sum(len(p['related']) for p in report['pages'].values())} suggestions; {len(skipped)} skipped; {report['effective_method']}; wrote {a.output}")
        for warning in report["warnings"]: print(f"Warning: {warning}",file=sys.stderr)
        return 0
    except (ValueError,OSError,RuntimeError) as exc:
        print(f"SmartCrossLinker: {exc}",file=sys.stderr)
        return 2
