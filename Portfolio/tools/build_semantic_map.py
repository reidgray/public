"""Rebuild the small portfolio graph from the actual SmartCrossLinker example corpus."""
import json
import re
import sys
from pathlib import Path

import numpy as np
from sklearn.decomposition import PCA, TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "SmartCrossLinker"), str(root / "GlidePhaseLogger")]
from smart_cross_linker.corpus import load_topics, canonical_route  # noqa: E402
from smart_cross_linker.engine import suggest, tokenize  # noqa: E402

source = root / "SmartCrossLinker/examples"
report = json.loads((source / "crosslinks.json").read_text())
cfg = report["config"]
topics, _ = load_topics(source / "content")
ids = [canonical_route(t.route) for t in topics]
assert set(ids) == set(report["pages"])
actual = suggest(topics, mode="hybrid", top_k=cfg["top_k"], min_score=cfg["min_score"],
                 lsi_dimensions=cfg["lsi_dimensions"], semantic_weight=cfg["semantic_weight"],
                 include_existing=cfg["include_existing"], max_features=cfg["max_features"])
for key in ids:
    # Fail rather than silently plotting a different ranking run.
    assert actual["pages"][key]["related"] == report["pages"][key]["related"], key

X = TfidfVectorizer(tokenizer=tokenize, token_pattern=None, lowercase=False,
                    ngram_range=(1, 2), sublinear_tf=True, max_features=cfg["max_features"]).fit_transform([t.text for t in topics])
Z = normalize(TruncatedSVD(n_components=cfg["actual_lsi_dimensions"], random_state=42).fit_transform(X))
lex = np.clip((X @ X.T).toarray(), 0, 1)
sem = np.clip(Z @ Z.T, 0, 1)
scores = (1-cfg["semantic_weight"])*lex + cfg["semantic_weight"]*sem
pca = PCA(n_components=2)
P = pca.fit_transform(Z)
# Orient axes consistently; PCA signs are mathematically arbitrary.
if P[ids.index("/docs/v1/database-backup"), 0] < 0: P[:, 0] *= -1
if P[ids.index("/de/docs/v1/ssh"), 1] < 0: P[:, 1] *= -1

# Hotspots = connected components at >=.90 LSI cosine; labels are human-readable.
threshold = .90
groups = []
remaining = set(range(len(ids)))
while remaining:
    comp = {min(remaining)}
    while True:
        grown = comp | {j for i in comp for j in remaining if sem[i, j] >= threshold}
        if grown == comp: break
        comp = grown
    remaining -= comp
    groups.append(comp)

D = "/docs/v1/"
specs = {
    frozenset([D+"database-backup", D+"recovery"]): ("Database recovery", "#a78bfa"),
    frozenset([D+"reverse-proxy", D+"sftp", "/docs/v2/sftp"]): ("File transfer", "#53d9e5"),
    frozenset([D+"ssh-keys", D+"ssh-troubleshooting", "/de/docs/v1/ssh"]): ("SSH authentication", "#f9c66d"),
    frozenset([D+"tls-certificates"]): ("TLS", "#a4b8ce"),
}
# Small screen-space offsets only separate closely projected markers/labels.
# Unshifted PC coordinates remain in every node record.
style = {
    D+"database-backup": ("DB backup", -32, -5, -6, 21, "middle"),
    D+"recovery": ("SQL recovery", 32, 5, 6, 21, "middle"),
    D+"reverse-proxy": ("SSH proxy", -19, -8, -12, -11, "end"),
    D+"sftp": ("SFTP v1", -8, -1, -4, 23, "middle"),
    "/docs/v2/sftp": ("SFTP v2", 42, 7, 4, 23, "middle"),
    "/de/docs/v1/ssh": ("SSH keys · DE", 26, -7, 12, -6, "start"),
    D+"ssh-keys": ("SSH keys", -28, 4, -9, -12, "end"),
    D+"ssh-troubleshooting": ("Troubleshooting", 15, 20, 12, 6, "start"),
    D+"tls-certificates": ("TLS certificates", 0, 0, 0, 24, "middle"),
}
map_nodes, hotspots = [], []
cluster_by_node = {}
for comp in groups:
    keys = frozenset(ids[i] for i in comp)
    if keys not in specs:
        raise ValueError(f"Example corpus changed; review hotspot labels and marker offsets: {keys}")
    name, color = specs[keys]
    for i in sorted(comp):
        key = ids[i]
        short, dx, dy, lx, ly, anchor = style[key]
        px, py = P[i]
        # Between display axes only: no units, no claim that 2-D distance equals full cosine.
        x, y = 100+(px+.6)/1.8*590+dx, 58+(.9-py)/1.8*268+dy
        map_nodes.append(dict(id=key, title=topics[i].title, short=short, group=name, color=color,
                              pc=[round(float(px),6),round(float(py),6)], x=round(x,1), y=round(y,1),
                              lx=lx, ly=ly, anchor=anchor))
        cluster_by_node[key] = name
    ms = [n for n in map_nodes if n["group"] == name]
    cx, cy = np.mean([n["x"] for n in ms]), np.mean([n["y"] for n in ms])
    label_y = (min(n["y"] for n in ms)-38 if name in ("SSH authentication","Database recovery") else
               max(n["y"] for n in ms)+47 if name=="File transfer" else cy-29)
    hotspots.append(dict(name=name,color=color,x=round(cx,1),y=round(cy,1),
                         rx=round(max(abs(n["x"]-cx) for n in ms)+54,1),
                         ry=round(max(abs(n["y"]-cy) for n in ms)+44,1),
                         labelY=round(float(label_y),1)))

connections = {}
for a, page in report["pages"].items():
    for rel in page["related"]:
        b = canonical_route(rel["url"])
        key = tuple(sorted([a,b]))
        connections[key] = dict(a=key[0], b=key[1], score=rel["score"],
                                kind="within" if cluster_by_node[a]==cluster_by_node[b] else "bridge")
# Ineligible scope neighbors, recomputed from the same vectors; not published links.
for i,a in enumerate(ids):
    for j,b in enumerate(ids[:i]):
        if (topics[i].version,topics[i].locale)!=(topics[j].version,topics[j].locale) and scores[i,j]>=cfg["min_score"]:
            key=tuple(sorted([a,b]))
            assert key not in connections
            connections[key]=dict(a=key[0],b=key[1],kind="scope",score=round(float(scores[i,j]),6))

graph=dict(nodes=map_nodes, hotspots=hotspots, edges=list(connections.values()), lsiDimensions=cfg["actual_lsi_dimensions"],
           clusterThreshold=threshold, explainedVariance=round(float(pca.explained_variance_ratio_.sum()),4))

html=root/"Portfolio/index.html"
text=html.read_text()
match=re.search(r'(<script id="project-data" type="application/json">)(.*?)(</script>)',text,re.S)
data=json.loads(match[2])
assert data["cross"]==report["pages"], "Saved demo report differs from source report"
data["crossGraph"]=graph
html.write_text(text[:match.start(2)]+json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("</script","<\\/script")+text[match.end(2):])
print(f"Verified original rankings; {len(map_nodes)} topics, {len(hotspots)} neighborhoods, "
      f"{sum(e['kind']=='bridge' for e in connections.values())} recommended semantic bridges, "
      f"{sum(e['kind']=='scope' for e in connections.values())} scope-ineligible affinities.")
