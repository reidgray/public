# Cloud Numerics static HTML

The article source is `WritingSamples/CloudNumerics/CloudNumerics.md`; `README.md` is the
portfolio landing page. Original images are in
`images/`. Generate the adjacent `index.html` locally from the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r docs-build/cloud-numerics-static/requirements.txt
python docs-build/cloud-numerics-static/render.py
```

The script validates heading anchors, image paths, ordered step counts, and note/code counts before writing.
Commit the regenerated HTML with any source changes. The existing GitHub Pages
workflow publishes the static HTML and original images as-is; no rendering tool or
external dependency is needed by the site or its publisher.
