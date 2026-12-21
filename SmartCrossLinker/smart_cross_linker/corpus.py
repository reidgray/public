"""Load published Markdown/MDX topics and preserve canonical Gatsby route identity."""
from dataclasses import dataclass
import json
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit
import yaml
from .diagnostics import enabled, emit

FRONT = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(\s*(?:<([^>]+)>|([^\s)]+))")
REF = re.compile(r"^ {0,3}\[([^\]\n]+)\]:\s*(?:<([^>]+)>|([^\s]+))",re.M)
HREF = re.compile(r"(?i)\b(?:href|to)\s*=\s*['\"]([^'\"]+)['\"]")


@dataclass(frozen=True)
class Topic:
    source: str
    route: str
    title: str
    text: str
    version: str
    locale: str
    destinations: tuple[str, ...]


def canonical_route(route: str) -> str:
    """Normalize only trailing slash; reject ambiguous, unsafe or external routes."""
    if not isinstance(route,str) or not route.startswith("/") or route.startswith("//"):
        raise ValueError(f"Expected an internal absolute path, got {route!r}")
    u=urlsplit(route)
    if u.scheme or u.netloc or u.query or u.fragment or not u.path or u.path!=route:
        raise ValueError(f"Invalid published route: {route!r}")
    decoded=unquote(route)
    if ("\\" in decoded or "//" in decoded or any(c.isspace() or ord(c)<32 for c in decoded)
        or any(s in (".","..") for s in decoded.split("/"))
        or any(c in decoded for c in ("?","#","<",">",'"',"'"))):
        raise ValueError(f"Invalid published route: {route!r}")
    return route.rstrip("/") or "/"


def _frontmatter(raw):
    if not raw.startswith("---\n") and not raw.startswith("---\r\n"):
        return {},raw
    match=FRONT.match(raw)
    if not match:
        raise ValueError("Unclosed YAML front matter")
    meta=yaml.safe_load(match.group(1)) or {}
    if not isinstance(meta,dict):
        raise ValueError("Front matter must be a mapping")
    return meta, raw[match.end():]


def _without_fences(body):
    out=[]; marker=None
    for line in body.splitlines():
        m=FENCE.match(line)
        if marker:
            if m and m.group(1)[0]==marker[0] and len(m.group(1))>=len(marker) and not line[m.end():].strip():
                marker=None
            continue
        if m:
            marker=m.group(1); continue
        if line.startswith(("    ","\t")):  # indented code omitted
            continue
        out.append(line)
    return "\n".join(out)


def _text_and_links(body):
    text=re.sub(r"<!--.*?-->","",_without_fences(body),flags=re.S)
    links=[a or b for a,b in LINK.findall(text)]
    links.extend(a or b for _,a,b in REF.findall(text))
    links.extend(HREF.findall(text))
    text=REF.sub("",text)
    # Keep link labels, not link destinations; omit image markup and MDX tags/imports.
    text=re.sub(r"!\[[^\]]*\]\([^\n)]*\)"," ",text)
    text=re.sub(r"\[([^\]]+)\]\([^\n)]*\)",r"\1",text)
    text=re.sub(r"\[([^\]]+)\]\[[^\]]*\]",r"\1",text)
    text=re.sub(r"(?m)^\s*(?:import|export)\s+.*$","",text)
    text=re.sub(r"</?[A-Za-z][^>]*>"," ",text)
    text=re.sub(r"https?://[^\s<>]+"," ",text)
    return " ".join(text.split()),tuple(links)


def _metadata_string(meta,key,default=""):
    value=meta.get(key,default)
    if value is None: return default
    if not isinstance(value,(str,int,float)) or isinstance(value,bool):
        raise ValueError(f"{key} must be a scalar")
    return str(value).strip()


def load_topics(content_dir: Path, manifest: Path|None=None, *, logger=None):
    """Manifest, if supplied, is the authoritative set of published files and URLs."""
    root=Path(content_dir).resolve()
    if not root.is_dir(): raise ValueError(f"Not a directory: {root}")
    files={p.relative_to(root).as_posix():p for p in sorted(root.rglob("*"))
           if p.is_file() and p.suffix.lower() in (".md",".mdx")
           and not any(part.startswith(".") for part in p.relative_to(root).parts)}
    if enabled(logger,"DEBUG"):
        emit(logger,"DEBUG","SCL-1100",files=len(files),manifest=manifest is not None)
    routes=None
    if manifest is not None:
        def no_duplicates(pairs):
            d={}
            for k,v in pairs:
                if k in d: raise ValueError(f"Duplicate manifest key: {k}")
                d[k]=v
            return d
        routes=json.loads(Path(manifest).read_text(encoding="utf-8"),object_pairs_hook=no_duplicates)
        if not isinstance(routes,dict): raise ValueError("Manifest must be a source-path to URL object")
        unknown=set(routes)-set(files)
        if unknown: raise ValueError(f"Unknown manifest sources: {sorted(unknown)}")
    topics=[]; seen=set(); skipped=[]
    for source,p in files.items():
        if routes is not None and source not in routes:
            skipped.append({"source":source,"reason":"not in published route manifest"}); continue
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError(f"Refusing symlink or file outside content root: {source}")
        try:
            meta,body=_frontmatter(p.read_text(encoding="utf-8"))
            for key in ("draft","noindex","crosslink"):
                if key in meta and not isinstance(meta[key],bool):
                    raise ValueError(f"{key} must be a YAML Boolean")
            if meta.get("draft") or meta.get("noindex") or meta.get("crosslink") is False:
                skipped.append({"source":source,"reason":"excluded by front matter"}); continue
            route=routes[source] if routes is not None else meta.get("slug")
            key=canonical_route(route)
            if key in seen: raise ValueError(f"Duplicate published route: {route}")
            seen.add(key)
            clean,links=_text_and_links(body)
            heading=re.search(r"(?m)^#\s+(.+?)\s*$",_without_fences(body))
            title=_metadata_string(meta,"title", heading.group(1) if heading else p.stem)
            if not title: raise ValueError("Empty title")
            desc=_metadata_string(meta,"description")
            tags=meta.get("tags",[]) or []
            if isinstance(tags,str): tags=[tags]
            if not isinstance(tags,list) or not all(isinstance(t,str) for t in tags):
                raise ValueError("tags must be a string or list of strings")
            text=" ".join([title,title,title,desc," ".join(tags),clean])
            topics.append(Topic(source,route,title,text,_metadata_string(meta,"version"),
                                _metadata_string(meta,"locale"),links))
        except (ValueError,yaml.YAMLError) as exc:
            raise ValueError(f"{source}: {exc}") from exc
    return topics,skipped


def existing_targets(topic: Topic, route_by_source: dict[str,str]):
    """Resolve static Markdown file links and page URLs; dynamic MDX links are not evaluated."""
    found=set()
    for dest in topic.destinations:
        try: u=urlsplit(dest)
        except ValueError: continue
        if u.scheme or u.netloc or not u.path: continue
        path=unquote(u.path)
        if path.lower().endswith((".md",".mdx")):
            rel=posixpath.normpath(posixpath.join(posixpath.dirname(topic.source),path))
            if rel in route_by_source:
                found.add(canonical_route(route_by_source[rel]))
                continue
        if not path.startswith("/"):
            base=topic.route if topic.route.endswith("/") else posixpath.dirname(topic.route)+"/"
            path=posixpath.normpath(posixpath.join(base,path))
        try: found.add(canonical_route(path))
        except ValueError: pass
    return found
