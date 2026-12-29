# Cloud Numerics documentation preview

The proof of concept renders the existing `WritingSamples/CloudNumerics/README.md`
and its adjacent images as a Material for MkDocs documentation page. The sample
remains the single source of truth. A build hook formats GitHub note callouts
without changing the source article.

From the repository root, using Python 3.12:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r docs-build/cloud-numerics/requirements.txt
mkdocs serve -f docs-build/cloud-numerics/mkdocs.yml
```

Open the local URL printed by MkDocs. The desktop layout includes portfolio
navigation on the left and a section outline on the right. For a production
build and automated checks:

```sh
mkdocs build --strict -f docs-build/cloud-numerics/mkdocs.yml
python docs-build/cloud-numerics/verify.py docs-build/cloud-numerics/site
```

The existing portfolio workflow stages the generated page at
`WritingSamples/CloudNumerics/` in the Pages artifact, preserving all existing
portfolio URLs. The proof-of-concept branch produces a downloadable preview
artifact but does not deploy to the live GitHub Pages site. On main, the
existing production deployment remains the only Pages deployment path.

A downloaded preview artifact can be extracted and served with
`python3 -m http.server 8000` from its directory; visit
`http://localhost:8000/` to use the outline and search.
