# Algorithm and design decisions

## Architectural drivers

- **Framework independence:** Python owns semantic retrieval, not Gatsby rendering. JSON is the boundary.
- **Offline-first and predictable:** default path fits classical statistical models locally, with deterministic SVD seed and stable route tie-breaks.
- **Link integrity:** the candidate pool consists of real published routes. No inferred or hallucinated URL, no self-links, and no cross-version or cross-locale links. Draft/noindex/opt-out files are excluded. Source Markdown remains intact.
- **Relevance and explainability:** technical vocabulary matters, but related pages may use different terms. Return lexical and semantic components and important shared words to make ranking inspectable.
- **Practical deployment:** runs once per build (or manually/in CI); Gatsby consumes static link metadata. Optional local Ollama uses the same boundary.
- **Maintainability:** versioned JSON, pure ranking API, small Gatsby adapter, configuration flags and tests.
- **Production diagnostics:** the standalone GlidePhaseLogger is injected per run; logging uses approved aggregate events, preserves the JSON contract and avoids work in the per-topic/per-neighbor scoring loop. FATAL_ONLY supports deployments with no logging storage. See [logging integration](logging.md).

## Term-document representation

For term t in document d, TF-IDF is a term frequency times inverse document frequency:

    tfidf(t,d) = (1 + ln(count(t,d))) * (ln((1 + n)/(1 + df(t))) + 1)

For nonzero counts. n is the number of indexed documents and df(t) the number containing t. Feature vectors are L2-normalized, so their dot product is cosine similarity. The tokenizer retains technical tokens and decomposes punctuation and camelCase forms; it uses English stopwords and generates unigrams and adjacent bigrams. The vocabulary is capped at 50,000 features. The implementation uses scikit-learn; its TF-IDF IDF smoothing and sublinear TF options correspond to the formula above.

## Latent semantic indexing (LSI)

Let X be the sparse normalized document-by-feature matrix. Approximate it using truncated singular value decomposition:

    X ≈ U_k Σ_k V_kᵀ
    Z = X V_k ≈ U_k Σ_k

Normalize each row of Z and take the dot products between document vectors. In a suitable corpus this can reveal relationships through corpus-level co-occurrence even if two documents do not share every important term. It is not a language model and cannot infer relationships absent from the indexed evidence. The effective latent rank is limited to min(configured rank, number of documents - 1, vocabulary size - 1); fewer than two dimensions triggers a disclosed lexical fallback. Small corpora may retain nearly their original rank, so LSI benefits depend on dataset size, rank tuning and subject distribution. Choosing a smaller rank can improve latent abstraction or merge distinct topics too aggressively.

## Dense neural embeddings (optional)

The Ollama provider submits extracted content to an embedding model rather than generating natural-language responses. It uses overlapping character chunks to limit input span, averages normalized chunk vectors and normalizes the per-document vector. Cosine similarity is calculated over those vectors. This is particularly useful when related pages use different wording. Mean pooling can dilute a small but relevant subsection in a long page; passage-level retrieval is a potential next step. Model behavior and suitable score thresholds vary. Neural mode combines lexical and neural similarities by default, so configured semantic weighting can preserve technical exactness.

## Pipeline and ranking

1. Read and validate the published source list and route metadata.
2. Extract titles, descriptions, tags, heading/body content and existing static links.
3. Fit the TF-IDF vectorizer, optionally derive LSI or obtain embedding vectors.
4. For each source, calculate one row of lexical and optional semantic similarities. Clip each component to [0,1]. For hybrid mode, blend with configurable weights.
5. Filter self, already linked targets, nonmatching locale/version, and scores below the cutoff (zero always excluded). Sort by descending score, then by normalized route for equal scores. Retain K.
6. Store target URL, title, scores, and shared lexical terms. Serialize atomically.
7. Gatsby attaches each page's JSON-derived link list during page creation.

Example: source "Configure SSH public key authentication" may recommend "Troubleshoot SSH connections" or "SFTP file transfer" without a developer manually maintaining topic-to-topic metadata. The sample report also recommends database recovery from the backup page and vice versa.

## Scope, effort and limitations

The extractor is a conservative regex-based approximation, not a Gatsby-compatible MDX AST. It does not evaluate JSX, shortcodes or generated transclusions. It can miss existing dynamic links or discard meaningful content such as indented prose; extend it with your source parser or pre-extract normalized content for complex sites. A fully localized corpus may require language-specific tokenization/stopwords. The title weighting, English stopword set, rank and threshold are starter defaults rather than learned relevance settings.

The exact search calculates all possible similarities in rows: O(N²) pair comparisons, with row-level score storage O(N), not a full NxN similarity matrix. Sparse lexical and dense latent/embedding matrices still use memory. Every CLI run rebuilds the index; changes to the corpus affect IDF and SVD, not only the changed pages. There is no persistent model cache, online query service, approximate nearest-neighbor index, or GPU acceleration in the classical mode. The optional embedding model can run on supported Ollama CPU/GPU hardware. Do not assume an RTX 5090 is required for such a build.

Future work: test precision@K and recall@K against editorial judgments; implement a parsed AST and passage/heading anchors; support per-version corpora, configurable tokenization and title/body fields; cache embeddings by content hash, model and preprocessing version; use approximate nearest-neighbor search for very large sites; add a CI review report for new and removed suggestions. First pilot the baseline on the actual site and inspect false positives before tuning thresholds or adding complexity.
