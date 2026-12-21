# GlidePhase Networks — Engineering Portfolio

A collection of software projects, reference implementations, and engineering utilities by Reid F. Gray, spanning information retrieval, time-series analysis, developer enablement, and systems programming.

## Projects

| Project | Description | Technologies |
| --- | --- | --- |
| [SmartCrossLinker](./SmartCrossLinker/) | Semantic cross-linking for documentation pipelines using classical information retrieval and optional neural embeddings. | Python, TF-IDF, LSI, Ollama, Gatsby |
| [BurstDetector](./BurstDetector/) | Adaptive time-series burst detection and event aggregation for complex event processing. | Python, NumPy, pandas |
| [GlidePhaseLogger](./GlidePhaseLogger/) | Reusable production-oriented logging with severity and detail controls, bounded file rotation, recovery and diskless fatal-only mode. | Python standard library |
| [ContextHelpResolver](./ContextHelpResolver/) | Framework-independent contextual help resolution and integration for web applications. | JavaScript, Gatsby |
| [KeyWordHash](./KeyWordHash/) | Historical demonstration of hash-table indexing and collision resolution. | C |
| [FileHandling](./Utilities/FileHandling/) | Historical file-tail utility using a doubly linked FIFO queue. | C |
| [MATLAB Utilities](./Utilities/MATLAB/) | File-system and project-discovery utilities for numerical computing toolchains. | MATLAB |

Individual project directories contain implementation details, usage instructions, and applicable design notes, tests, and licensing information. Historical implementations are retained for reference; see their project documentation for limitations.

SmartCrossLinker and BurstDetector integrate GlidePhaseLogger. See the shared [production deployment controls and operational responsibilities](./GlidePhaseLogger/OPERATIONS.md) before deployment.

**Reid F. Gray** | [GlidePhase Networks](https://www.glidephase.com/)
