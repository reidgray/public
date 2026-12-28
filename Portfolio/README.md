# Engineering portfolio demonstrations

The standalone [index.html](./index.html) is the browser-only demonstration layer for the top-level README. It makes no network requests, stores no user data, and can run directly from the downloaded file. Outbound links lead to public original project documentation. No external script, font, library, API key, local server or dependency is required.

## Review

On GitHub, open the file and use **Download raw file** (or download the branch ZIP), then open the HTML in a local browser. The main-branch Pages workflow stages only this HTML file plus the existing writing sample tree. Review branches do not deploy. After an approved merge, the workflow publishes it at the existing site under `/public/Portfolio/`.

## Source and limitations

| Demo | Source | Behavior |
|---|---|---|
| SmartCrossLinker | [Saved hybrid report](../SmartCrossLinker/examples/crosslinks.json) | Explore a precomputed semantic map and saved ranks; no browser-side recomputation. |
| BurstDetector | [Statistical observations](../BurstDetector/examples/output/statistical_observations.csv), [summary](../BurstDetector/examples/output/summary.json) | Reclassify the 280 saved holdout observations using the fixed prior forecast plus k times the prior residual SD. At k=5, the default 42 detected samples match the saved run. This does not rerun adaptation or retrain the model; results are synthetic. |
| StreamTester | [Three-profile screen](stream-profile-screen.md), [Phase 5 benchmark results](../GlidePhaseStreamTester/docs/phase5-benchmark-results.md) | Explore concurrent clients versus total measured payload throughput, alongside maximum startup latency, nominal demand and playback screening for three workloads at nine sampled concurrency tiers, including a historical Akamai-informed three-rate mix with seeded staggered heavy-client starts. The separate earlier benchmark retains its two-run throughput ranges and strict pass counts. No traffic is generated. |
| ContextHelpResolver | [Pure URL resolver](../ContextHelpResolver/src/index.js), [manifest](../ContextHelpResolver/examples/demo/topics.json), [sample help](../ContextHelpResolver/examples/demo/help/network.html) | The copied pure resolver maps fields to topics with a demo-only origin; the inline display omits independent help window handling. |
| GlidePhaseLogger | [Captured synthetic log record](logger-sample.log), [configuration and profile defaults](../GlidePhaseLogger/README.md) | Annotated actual file record; nested inclusive severity sets and illustrative profile filtering. The browser does not run Python or write logs. |

The root README's SmartCrossLinker thumbnail is a separate corpus-derived terminology association visual (49 sections from the main chapters of Sebastian Raschka's *Build a Large Language Model (From Scratch)*; 16-dimensional LSI, cosine similarity of weighted term vectors). The graph layout is illustrative, and similarity is evidence of contextual affinity, not verified synonymy. The high-contrast compact thumbnail shows eight selected terms; clicking it opens the full 16-term map. Both graphics use the measured term scores and illustrative layouts. Only these PNGs are included; the licensed guide, extracted text, and private corpus explorer are not in this repository. The other project thumbnails show synthetic observations, measured client throughput and startup/playback results, or the captured synthetic log record and documented profile defaults. The Vividon writing thumbnail is the first page rendered from the [archival user guide](../WritingSamples/VividonLoadTester/Vividon-Swamper-User-Guide.pdf); the other writing previews reuse existing source images. No original documentation images were modified.

The demo embeds a snapshot of the checked-in datasets in its `project-data` JSON script and embeds the pure resolver functions (through `createHelpResolver`, before `defaultSelector`). When the upstream projects change, review these snapshots and the associated chart assets before updating; the displayed evidence is not dynamically fetched or refreshed.

### SmartCrossLinker semantic map

The graph generator uses the original corpus loader, tokenizer and retrieval configuration to reproduce the checked-in recommendation lists before drawing the map. The displayed axes are the first two principal components of the normalized four-dimensional LSI vectors (a visualization projection, not the original full similarity space). Hotspots are connected components at an LSI cosine threshold of 0.90; the component names are human-readable labels. Slight marker offsets separate near-coincident points while their original projected coordinates are preserved in the embedded graph data.

- Solid lines are saved within-hotspot recommendations.
- Dotted lines are saved recommendations bridging different hotspots.
- Gray dashed lines are recomputed hybrid affinities at or above the report threshold but excluded by its version/locale policy. They are **not** generated recommendations.
- Isolated neighborhoods remain unconnected if the evidence does not support a link.

The page's node selection updates the saved rank list; the scope-affinity toggle only changes visualization, never eligibility. To regenerate the projection after reviewing the source corpus, install the SmartCrossLinker and GlidePhaseLogger dependencies and run from the repository root:

```sh
python Portfolio/tools/build_semantic_map.py
python Portfolio/tools/render_project_cards.py
node Portfolio/tests/verify.cjs
```

Regeneration verifies exact saved recommendation lists and fails if hotspot membership changes, so new cluster labels or marker offsets can be reviewed explicitly before publishing.

## Deployment boundary

The existing Pages workflow remains restricted to `main`. It stages a copy of the writing sample tree and this single HTML file, retains the existing Mule 4 sample URL, and does not publish implementation source, benchmark artifacts or test data files separately. Do not enable Pages for this review branch.

## Verification and asset generation

From the repository root:

```sh
node Portfolio/tests/verify.cjs
```

This dependency-free Node test exercises the actual inline JavaScript with a small DOM stub; it checks all five demos, including the ten earlier benchmark combinations, 27 workload-profile combinations, and four logger profiles. It is not a substitute for a real-browser layout or accessibility test.

The example-corpus SmartCrossLinker graphic and the other engineering project thumbnails can be regenerated from the embedded snapshot with Python, NumPy and Matplotlib. The separate corpus-derived README graphics are approved static images and are intentionally not regenerated from the licensed guide in this repo:

```sh
python Portfolio/tools/render_project_cards.py
```

The logger anatomy graphic is a captured, synthetic record from GlidePhaseLogger 0.3.1, not a production log. It was generated by creating a logger named `Index` with the trusted event `IDX-500: Index failed.` in the PRODUCTION profile, explicitly selecting FILE output, and calling `critical("IDX-500")` once. The record contains a UTC timestamp, severity, application name, event ID, message, and sequence. The nested sets show inclusive **severity** thresholds (not emitted event volumes or detail levels): DEVELOPMENT includes DEBUG and higher, STANDARD includes INFO and higher, PRODUCTION and FATAL_ONLY include CRITICAL only. FATAL_ONLY uses stderr rather than disk; severity and detail are independent and normal profile defaults can be overridden.

Regenerate the logger thumbnail using the checked-in sample and Inkscape:

```sh
python Portfolio/tools/render_logger_card.py
```

The top-level project grid uses equal-width, top-aligned HTML table cells and 400-pixel image widths. BurstDetector's light and dark PNGs render identical saved observations, flags and threshold values; the README selects the image with GitHub's theme-aware picture element. The dark image is also the fallback and full-resolution click target. The other three project visuals use a high-contrast dark palette.

The Vividon cover can be reproduced with Poppler's `pdftoppm`:

```sh
pdftoppm -f 1 -l 1 -scale-to 800 -png -singlefile WritingSamples/VividonLoadTester/Vividon-Swamper-User-Guide.pdf Portfolio/assets/vividon-cover
```

The initial data snapshot and source files correspond to main commit `914611cb4ec0909858af2443681ab9e29553b43d`.
