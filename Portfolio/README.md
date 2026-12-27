# Engineering portfolio demonstrations

The standalone [index.html](./index.html) is the browser-only demonstration layer for the top-level README. It makes no network requests, stores no user data, and can run directly from the downloaded file. Outbound links lead to public original project documentation. No external script, font, library, API key, local server or dependency is required.

## Review

On GitHub, open the file and use **Download raw file** (or download the branch ZIP), then open the HTML in a local browser. The main-branch Pages workflow stages only this HTML file plus the existing writing sample tree. Review branches do not deploy. After an approved merge, the workflow publishes it at the existing site under `/public/Portfolio/`.

## Source and limitations

| Demo | Source | Behavior |
|---|---|---|
| SmartCrossLinker | [Saved hybrid report](../SmartCrossLinker/examples/crosslinks.json) | Browse saved ranks and shared terms; no recomputation. |
| BurstDetector | [Statistical observations](../BurstDetector/examples/output/statistical_observations.csv), [summary](../BurstDetector/examples/output/summary.json) | Reclassify the 280 saved holdout observations using the fixed prior forecast plus k times the prior residual SD. At k=5, the default 42 detected samples match the saved run. This does not rerun adaptation or retrain the model; results are synthetic. |
| StreamTester | [Phase 5 benchmark results](../GlidePhaseStreamTester/docs/phase5-benchmark-results.md) | Two-run ranges and strict pass counts for five measured concurrency levels. Charts show the midpoint of each reported range. No traffic is generated. |
| ContextHelpResolver | [Pure URL resolver](../ContextHelpResolver/src/index.js), [manifest](../ContextHelpResolver/examples/demo/topics.json), [sample help](../ContextHelpResolver/examples/demo/help/network.html) | The copied pure resolver maps fields to topics with a demo-only origin; the inline display omits independent help window handling. |
| GlidePhaseLogger | [Configuration and profile defaults](../GlidePhaseLogger/README.md) | Illustrative events filtered using documented defaults; no Python or actual file output. |

The root README's four project thumbnails are visualizations of these same ranked results, synthetic observations, measured throughput or documented profile defaults. The Vividon writing thumbnail is the first page rendered from the [archival user guide](../WritingSamples/VividonLoadTester/Vividon-Swamper-User-Guide.pdf); the other writing previews reuse existing source images. No original documentation images were modified.

The demo embeds a snapshot of the checked-in datasets in its `project-data` JSON script and embeds the pure resolver functions (through `createHelpResolver`, before `defaultSelector`). When the upstream projects change, review these snapshots and the associated chart assets before updating; the displayed evidence is not dynamically fetched or refreshed.

## Deployment boundary

The existing Pages workflow remains restricted to `main`. It stages a copy of the writing sample tree and this single HTML file, retains the existing Mule 4 sample URL, and does not publish implementation source, benchmark artifacts or test data files separately. Do not enable Pages for this review branch.

## Verification and asset generation

From the repository root:

```sh
node Portfolio/tests/verify.cjs
```

This dependency-free Node test exercises the actual inline JavaScript with a small DOM stub; it checks all five demos, including all ten benchmark combinations. It is not a substitute for a real-browser layout or accessibility test.

The project thumbnails can be regenerated from the embedded snapshot with Python, NumPy and Matplotlib:

```sh
python Portfolio/tools/render_project_cards.py
```

The Vividon cover can be reproduced with Poppler's `pdftoppm`:

```sh
pdftoppm -f 1 -l 1 -scale-to 800 -png -singlefile WritingSamples/VividonLoadTester/Vividon-Swamper-User-Guide.pdf Portfolio/assets/vividon-cover
```

The initial data snapshot and source files correspond to main commit `914611cb4ec0909858af2443681ab9e29553b43d`.
