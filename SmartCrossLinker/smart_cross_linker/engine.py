"""TF-IDF, latent semantic indexing and optional pretrained neural retrieval."""
import re
import warnings
import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.preprocessing import normalize
from .corpus import Topic, canonical_route, existing_targets
from .embeddings import OllamaEmbedder
from .diagnostics import emit, timer, elapsed

TOKENS=re.compile(r"(?u)\w[\w.+#:/-]*")


def tokenize(text):
    """Retain technical identifiers and decompose them for partial lexical matches."""
    result=[]
    for token in TOKENS.findall(text):
        token=token.strip("./:-")
        camel=re.sub(r"([a-z0-9])([A-Z])",r"\1 \2",token)
        parts=[token.lower()]
        pieces=re.split(r"[^\w]+|_+",camel.lower())
        for p in pieces:
            if p and p!=parts[0]: parts.append(p)
        for p in parts:
            if len(p)>1 and p not in ENGLISH_STOP_WORDS and not p.isdecimal(): result.append(p)
    return result


def suggest(topics, *, mode="hybrid", top_k=5, min_score=.20, lsi_dimensions=64,
            semantic_weight=.4, include_existing=False, embedder=None,
            max_features=50000, logger=None):
    """Rank exact eligible neighbors; scores are similarities, not probabilities."""
    if mode not in ("tfidf","lsi","hybrid","ollama"):
        raise ValueError("Unknown retrieval mode")
    if (isinstance(top_k,bool) or not isinstance(top_k,int) or top_k<1 or
        not 0<=min_score<=1 or not 0<=semantic_weight<=1 or
        not isinstance(lsi_dimensions,int) or lsi_dimensions<1 or max_features<1):
        raise ValueError("Invalid ranking parameters")
    topics=list(topics)
    keys=[canonical_route(t.route) for t in topics]
    if len(set(keys))!=len(keys): raise ValueError("Duplicate routes")
    result={"schema_version":1,"method":mode,"effective_method":mode,
            "config":{"top_k":top_k,"min_score":min_score,"lsi_dimensions":lsi_dimensions,
                      "semantic_weight":semantic_weight,"include_existing":include_existing,
                      "max_features":max_features},"pages":{},"warnings":[]}
    if not topics:
        emit(logger,"WARNING","SCL-3003")
        return result
    texts=[t.text for t in topics]
    vec=TfidfVectorizer(tokenizer=tokenize,token_pattern=None,lowercase=False,
        ngram_range=(1,2),sublinear_tf=True,max_features=max_features)
    vector_start=timer(logger,"DEBUG")
    if vector_start is not None: emit(logger,"DEBUG","SCL-1200",documents=len(topics))
    try:
        X=vec.fit_transform(texts)
        names=vec.get_feature_names_out()
    except ValueError as e:
        if "empty vocabulary" not in str(e): raise
        from scipy.sparse import csr_matrix
        X=csr_matrix((len(topics),0),dtype=float); names=np.asarray([])
        result["warnings"].append("Empty lexical vocabulary")
        emit(logger,"WARNING","SCL-3001")
    if vector_start is not None:
        emit(logger,"DEBUG","SCL-1201",documents=len(topics),features=int(X.shape[1]),nonzero=int(X.nnz),elapsed_ms=elapsed(vector_start))
    Z=None
    if mode in ("lsi","hybrid"):
        # Avoid underdetermined tiny-corpus LSI and disclose fallback.
        rank=min(lsi_dimensions, X.shape[0]-1,X.shape[1]-1)
        if rank>=2 and X.nnz:
            lsi_start=timer(logger,"DEBUG")
            if lsi_start is not None: emit(logger,"DEBUG","SCL-1300",dimensions=rank)
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore",message="invalid value encountered in divide",category=RuntimeWarning)
                svd=TruncatedSVD(n_components=rank,random_state=42)
                raw=svd.fit_transform(X)
            if np.isfinite(raw).all():
                Z=normalize(raw)
                result["config"]["actual_lsi_dimensions"]=rank
                if lsi_start is not None: emit(logger,"DEBUG","SCL-1301",dimensions=rank,elapsed_ms=elapsed(lsi_start))
        if Z is None:
            result["effective_method"]="tfidf"
            result["warnings"].append("Insufficient corpus dimensions for LSI; using TF-IDF")
            emit(logger,"WARNING","SCL-3002")
    elif mode=="ollama":
        backend=embedder if embedder is not None else OllamaEmbedder(logger=logger)
        embed_start=timer(logger,"DEBUG")
        if embed_start is not None: emit(logger,"DEBUG","SCL-1400",documents=len(topics))
        raw=np.asarray(backend.encode(texts),dtype=float)
        if raw.ndim!=2 or raw.shape[0]!=len(topics) or raw.shape[1]<1 or not np.isfinite(raw).all() or np.any(np.linalg.norm(raw,axis=1)==0):
            raise ValueError("Invalid document embedding matrix")
        Z=normalize(raw)
        result["config"]["embedding_model"]=getattr(backend,"model","custom")
        if embed_start is not None: emit(logger,"DEBUG","SCL-1401",documents=len(topics),dimensions=int(Z.shape[1]),elapsed_ms=elapsed(embed_start))
    scoring_start=timer(logger,"DEBUG")
    if scoring_start is not None: emit(logger,"DEBUG","SCL-1500",pages=len(topics))
    routes={t.source:t.route for t in topics}
    for i,t in enumerate(topics):
        # One row at a time: no quadratic similarity matrix stored.
        lex=np.clip((X @ X[i].T).toarray().ravel(),0,1)
        sem=np.clip(Z @ Z[i],0,1) if Z is not None else None
        if sem is None: scores=lex
        elif mode=="lsi": scores=sem
        else: scores=(1-semantic_weight)*lex+semantic_weight*sem
        blocked=existing_targets(t,routes) if not include_existing else set()
        candidates=[j for j,u in enumerate(topics) if i!=j and keys[j] not in blocked
                    and (t.version,t.locale)==(u.version,u.locale)
                    and scores[j]>0 and scores[j]>=min_score]
        candidates.sort(key=lambda j:(-scores[j],keys[j]))
        links=[]
        for j in candidates[:top_k]:
            u=topics[j]
            shared=X[i].multiply(X[j])
            top=sorted(zip(shared.indices,shared.data),key=lambda item:(-item[1],names[item[0]]))[:5]
            links.append({"url":u.route,"title":u.title,"score":round(float(scores[j]),6),
                          "lexical_score":round(float(lex[j]),6),
                          "semantic_score":round(float(sem[j]),6) if sem is not None else None,
                          "shared_terms":[str(names[k]) for k,_ in top]})
        result["pages"][keys[i]]={"source":t.source,"url":t.route,"title":t.title,
                             "version":t.version,"locale":t.locale,"related":links}
    if scoring_start is not None: emit(logger,"DEBUG","SCL-1501",pages=len(topics),elapsed_ms=elapsed(scoring_start))
    return result
