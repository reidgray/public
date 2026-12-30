# Reid F. Gray

**Principal content engineer · Developer documentation · AI/ML and distributed computing**

I document complex systems for developers, build tools that make technical information easier to find and use, and help bring technology to market.

[**Interactive engineering demos**](https://reidgray.github.io/public/Portfolio/) · [**Writing portfolio**](#writing-samples) · [**Engineering projects**](#engineering-projects) · [LinkedIn](https://www.linkedin.com/in/about-reid-gray/) · [GlidePhase Networks](https://www.glidephase.com/)

| Machine learning & search | Distributed systems | Developer enablement |
| :--- | :--- | :--- |
| Founding team member, Azure Machine Learning Studio; information retrieval and search | Parallel computing, high-performance streaming, and networking | Developer guides, docs-as-code automation, and context-sensitive help |

**Short on time?** Explore a project below or open the [standalone demo HTML](./Portfolio/index.html) (download the raw file and open it in a browser). The live demo link above tracks the published main branch and becomes available when this portfolio is deployed.

## Engineering projects

<table width="100%">
  <tr>
    <th width="50%" align="left">Documentation automation</th>
    <th width="50%" align="left">Predictive analytics</th>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="./Portfolio/assets/smartcrosslinker-lsi-clusters.png?raw=true"><img src="./Portfolio/assets/smartcrosslinker-lsi-thumbnail.png" width="400" alt="Find Paths Through Content with Machine Learning: two corpus-derived LSI neighborhoods with candidate terminology relationships and dotted cosine-affinity bridges (click for full resolution)"></a><br>
      <strong><a href="./SmartCrossLinker/">SmartCrossLinker</a></strong><br>
      Finds and ranks related topics for docs-as-code sites. Visual: 49 guide sections, 16-dimensional LSI, terminology affinities (not verified synonyms).<br>
      Python · TF-IDF · LSI · optional Ollama · Gatsby<br>
      <a href="./SmartCrossLinker/docs/design.md">Architecture &amp; Tradeoffs</a> · <a href="https://reidgray.github.io/public/Portfolio/#search">Explore example semantic map</a>
    </td>
    <td width="50%" valign="top">
      <a href="./Portfolio/assets/burst-detector-dark.png?raw=true">
        <picture>
          <source media="(prefers-color-scheme: dark)" srcset="./Portfolio/assets/burst-detector-dark.png">
          <source media="(prefers-color-scheme: light)" srcset="./Portfolio/assets/burst-detector.png">
          <img src="./Portfolio/assets/burst-detector-dark.png" width="400" alt="Detect Peak Traffic Activity: synthetic holdout observations, threshold and flagged samples (click for full resolution)">
        </picture>
      </a><br>
      <strong><a href="./BurstDetector/">BurstDetector</a></strong><br>
      Detects unusual bursts in time-series data and aggregates events.<br>
      Python · NumPy · pandas<br>
      <a href="./BurstDetector/README.md#architecture-and-tradeoffs">Architecture &amp; Tradeoffs</a> · <a href="./BurstDetector/docs/VALIDATION.md">Validation</a> · <a href="https://reidgray.github.io/public/Portfolio/#bursts">Adjust threshold</a>
    </td>
  </tr>
  <tr>
    <th width="50%" align="left">Performance engineering</th>
    <th width="50%" align="left">Observability &amp; reliability</th>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="./Portfolio/assets/stream-workload-profiles.png?raw=true"><img src="./Portfolio/assets/stream-workload-profiles.png" width="400" alt="Concurrent Clients, Different Bitrates: virtual clients versus total measured client payload throughput for light, mixed and heavy workloads, marked by the 500 ms startup and playback screen (click for full resolution)"></a><br>
      <strong><a href="./GlidePhaseStreamTester/">GlidePhaseStreamTester</a></strong><br>
      Playback-aware HTTP/S load generation and repeatable benchmarks. Visual: measured throughput versus concurrent clients, with a historical Akamai-informed three-rate mix and a 500 ms startup target.<br>
      Python · aiohttp · asyncio · YAML<br>
      <a href="./GlidePhaseStreamTester/README.md#architecture-and-tradeoffs">Architecture &amp; Tradeoffs</a> · <a href="./Portfolio/stream-profile-screen.md">Workload-profile screen</a> · <a href="./GlidePhaseStreamTester/docs/phase5-benchmark-results.md">Prior benchmark</a> · <a href="./GlidePhaseStreamTester/docs/cookbook/">16-scenario cookbook</a> · <a href="https://reidgray.github.io/public/Portfolio/#stream">Explore benchmark</a>
    </td>
    <td width="50%" valign="top">
      <a href="./Portfolio/assets/logger-anatomy.png?raw=true"><img src="./Portfolio/assets/logger-anatomy.png" width="400" alt="Log Record Detail and Severity Controls: single sample log file record with timestamp, severity and message callouts, plus nested severity sets for development, standard and production (click for full resolution)"></a><br>
      <strong><a href="./GlidePhaseLogger/">GlidePhaseLogger</a></strong><br>
      Secure, bounded, extensible application diagnostics, including diskless fatal-only operation.<br>
      Python standard library<br>
      <a href="./GlidePhaseLogger/README.md#architecture-and-tradeoffs">Architecture &amp; Tradeoffs</a> · <a href="./GlidePhaseLogger/OPERATIONS.md">Operations guide</a> · <a href="./Portfolio/logger-sample.log">Sample record</a> · <a href="https://reidgray.github.io/public/Portfolio/#logging">Compare profiles</a>
    </td>
  </tr>
</table>

**[ContextHelpResolver](./ContextHelpResolver/)** — JavaScript/Gatsby component that connects application fields and Help links to the right documentation topic. [Architecture](./ContextHelpResolver/ARCHITECTURE.md) · [Try the field-to-topic demo](https://reidgray.github.io/public/Portfolio/#help)

### Engineering evidence

| 228,464 | 26.10 GB | 33 |
| :---: | :---: | :---: |
| Completed HTTP requests | Application payload | Measured HTTP workloads |

StreamTester synthetic same-host benchmark: zero failed requests, failed sessions or primary report drops across the 33 retained workloads. **16/33 passed the complete timing and headroom screen.** These measured results characterize the test environment; they do not establish production capacity. [Methodology and measured results](./GlidePhaseStreamTester/docs/phase5-benchmark-results.md).

The BurstDetector preview uses saved synthetic holdout results, not production data. SmartCrossLinker and BurstDetector integrate [GlidePhaseLogger](./GlidePhaseLogger/); review its [operations guide](./GlidePhaseLogger/OPERATIONS.md) before deployment.

## Writing samples

| Enterprise integration | Cloud HPC | High-performance networking |
| :---: | :---: | :---: |
| [<img src="./WritingSamples/MuleSoftConnector/social-preview.png" width="235" alt="MOVEit Transfer Connector guide social preview">](https://reidgray.github.io/public/WritingSamples/MuleSoftConnector/) | [<img src="./WritingSamples/CloudNumerics/images/numerics-azure.jpg" width="235" alt="Original Microsoft Cloud Numerics illustration for Azure">](https://reidgray.github.io/public/WritingSamples/CloudNumerics/) | [<img src="./Portfolio/assets/vividon-cover.png" width="150" alt="Cover page from the original Vividon Swamper user guide">](./WritingSamples/VividonLoadTester/Vividon-Swamper-User-Guide.pdf) |
| **[MOVEit Transfer Connector for Mule 4](https://reidgray.github.io/public/WritingSamples/MuleSoftConnector/)**<br>Developer integration guide<br>Flow configuration, streaming, OAuth 2.0 and worked examples.<br>[Source](./WritingSamples/MuleSoftConnector/) | **[Microsoft Codename "Cloud Numerics"](https://reidgray.github.io/public/WritingSamples/CloudNumerics/)**<br>Developer guide<br>C#, distributed numerical applications and Windows Azure deployment.<br>[Source](./WritingSamples/CloudNumerics/) | **[Vividon Load Tester — User Guide](./WritingSamples/VividonLoadTester/)**<br>Engineering and operations guide<br>Load generation, distributed streaming infrastructure and performance analysis.<br>[Open PDF](./WritingSamples/VividonLoadTester/Vividon-Swamper-User-Guide.pdf) |

These are archival examples originally authored at Ipswitch, Microsoft and Vividon, respectively. They describe the products as they were at the time. [Browse the complete writing portfolio](./WritingSamples/).

## More about my work

<details>
<summary><strong>Professional background and education</strong></summary>

- **Machine learning platforms:** founding team member, Azure Machine Learning Studio.
- **Parallel computing:** Interactive Supercomputing, which ran Python and MATLAB interactively on clusters and supercomputers.
- **Search:** API writer and solutions engineer for Engineering Village.
- **Systems and networking:** documentation for ATM and Frame Relay protocol stacks and high-performance streaming media servers.
- **Education:** BS in Information Technology; BA in English (writing) and Philosophy; graduate certificate in Security Studies; certificate in Linux Administration.

</details>

<details>
<summary><strong>Earlier engineering work and utilities</strong></summary>

- [KeyWordHash](./KeyWordHash/) — C
- [FileHandling](./Utilities/FileHandling/) — C
- [MATLAB utilities](./Utilities/MATLAB/)

Kept for reference.

</details>

<details>
<summary><strong>Demo data and preview instructions</strong></summary>

The [interactive demonstration page](./Portfolio/index.html) is one self-contained HTML file. During branch review, download its raw contents and open the file in a browser; it needs neither a local server nor a backend. On the published GitHub Pages site, use the live links above.

- SmartCrossLinker: the README graphic shows a corpus experiment on 49 sections of a technical guide (16-dimensional LSI term vectors, with layout distances illustrative); the interactive demo uses the checked-in example corpus and hybrid ranking output, not live embedding inference.
- BurstDetector: saved synthetic holdout forecasts with adjustable reclassification, not adaptive model retraining.
- StreamTester: saved measured three-profile startup/playback and previous delivery-mode loopback benchmarks, not live network load generation.
- ContextHelpResolver: the project's pure URL resolver and example mapping, displayed inline.
- GlidePhaseLogger: a captured synthetic one-line file record and illustrative filtering based on documented default profiles, not a live Python logger.

[Data provenance and maintenance notes](./Portfolio/README.md)

</details>
