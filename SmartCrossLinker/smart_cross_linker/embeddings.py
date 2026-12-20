"""Optional local Ollama provider. No dependency on hosted model services."""
import ipaddress
import json
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
import numpy as np
from sklearn.preprocessing import normalize
from .diagnostics import enabled, emit


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Embedding endpoint redirects are disabled")


def chunks(text, size=1600, overlap=160):
    """Split into bounded overlapping character spans; no silent truncation."""
    if not 0<=overlap<size: raise ValueError("Invalid chunk size")
    if not text.strip(): return [""]
    spans=[]; start=0
    while start<len(text):
        end=min(len(text),start+size)
        if end<len(text):
            boundary=text.rfind(" ",start+size//2,end)
            if boundary>start+overlap: end=boundary
        spans.append(text[start:end].strip())
        if end==len(text): break
        start=end-overlap
    return spans


class OllamaEmbedder:
    def __init__(self,model="nomic-embed-text",base_url="http://127.0.0.1:11434",
                 timeout=120,batch_size=16,allow_remote=False,*,logger=None):
        u=urlsplit(base_url)
        if (u.scheme not in ("http","https") or not u.hostname or u.username or u.password
                or u.path not in ("","/") or u.query or u.fragment):
            raise ValueError("Ollama URL must be an HTTP(S) origin")
        try: local=ipaddress.ip_address(u.hostname).is_loopback
        except ValueError: local=u.hostname.lower()=="localhost"
        if not local and not allow_remote:
            raise ValueError("Non-loopback Ollama requires explicit allow_remote")
        if not model or not 1<=batch_size<=128 or timeout<=0:
            raise ValueError("Invalid embedding configuration")
        self.model,self.endpoint=model,base_url.rstrip("/")+"/api/embed"
        self.timeout,self.batch_size=timeout,batch_size
        self._logger=logger
        # Do not let proxy environment variables or redirects leak local source text.
        self._opener=build_opener(ProxyHandler({}),_NoRedirect())

    def _embed(self, texts):
        req=Request(self.endpoint,data=json.dumps({"model":self.model,"input":texts,
                    "truncate":False}).encode(),headers={"Content-Type":"application/json"},
                    method="POST")
        try:
            with self._opener.open(req,timeout=self.timeout) as response:
                payload=json.load(response)
            vectors=np.asarray(payload["embeddings"],dtype=float)
        except Exception as exc:
            raise RuntimeError(f"Ollama embedding request failed: {exc}") from exc
        if vectors.ndim!=2 or vectors.shape[0]!=len(texts) or vectors.shape[1]<1 or not np.isfinite(vectors).all():
            raise ValueError("Invalid embedding response shape or values")
        if np.any(np.linalg.norm(vectors,axis=1)==0):
            raise ValueError("Invalid zero-length embedding")
        return normalize(vectors)

    def encode(self,texts):
        spans=[chunks(t) for t in texts]
        flat=[s for group in spans for s in group]
        if enabled(self._logger,"DEBUG"):
            emit(self._logger,"DEBUG","SCL-1402",chunks=len(flat),batches=(len(flat)+self.batch_size-1)//self.batch_size)
        batches=[self._embed(flat[i:i+self.batch_size]) for i in range(0,len(flat),self.batch_size)]
        vec=np.concatenate(batches,axis=0)
        means=[]; start=0
        for group in spans:
            means.append(vec[start:start+len(group)].mean(axis=0)); start+=len(group)
        result=np.asarray(means)
        if np.any(np.linalg.norm(result,axis=1)==0): raise ValueError("Zero document embedding")
        return normalize(result)
