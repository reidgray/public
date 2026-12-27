# Reid F. Gray

**Principal content engineer: developer documentation, distributed computing, and AI/ML**

I document complex systems for the developers who build on them, and I build tools that make documentation easier to find and use. My background spans network protocols, search engines, parallel computing, and machine learning platforms.

[LinkedIn](https://www.linkedin.com/in/about-reid-gray/) | [GlidePhase Networks](https://www.glidephase.com/)

## Start here

| If you have a few minutes for... | Read | What it shows |
| --- | --- | --- |
| A documentation tool | [SmartCrossLinker](./SmartCrossLinker/) | Related-topic links for docs-as-code sites, using classical information retrieval and optional neural embeddings. See the [design notes](./SmartCrossLinker/docs/design.md) for the tradeoffs. |
| A developer guide | [MOVEit Transfer Connector for Mule 4](https://reidgray.github.io/public/WritingSamples/MuleSoftConnector/) | An integration guide that goes from a first flow to file transfer, access tokens, and user management. |

## Writing samples

| Sample | Audience | Covers |
| --- | --- | --- |
| [MOVEit Transfer Connector for Mule 4](https://reidgray.github.io/public/WritingSamples/MuleSoftConnector/) ([source](./WritingSamples/MuleSoftConnector/)) | Integration developers | Quick start, flow configuration, streaming, OAuth 2.0 tokens, and worked examples. Originally written at Ipswitch. |
| [Microsoft Codename "Cloud Numerics"](./WritingSamples/CloudNumerics/) | C# developers, data scientists, and quantitative analysts | Architecture, setup, local development, and deployment of distributed numerical applications to Windows Azure. Originally published on the Microsoft TechNet Wiki. |
| [Vividon Load Tester — User Guide](./WritingSamples/VividonLoadTester/) | Systems engineers, performance testers, and administrators | Load generation, distributed streaming infrastructure, test configuration, networking, and performance analysis. Originally written at Vividon. |

These samples are archival. They describe the products as they were at the time, not as they are today.

## Documentation tools

| Project | What it does | Technologies |
| --- | --- | --- |
| [SmartCrossLinker](./SmartCrossLinker/) | Finds related topics across a documentation set and adds links to them at build time. | Python, TF-IDF, LSI, Ollama, Gatsby |
| [ContextHelpResolver](./ContextHelpResolver/) | Connects help links and form fields in a web application to the right documentation topic. | JavaScript, Gatsby |

## Other engineering projects

| Project | What it does | Technologies |
| --- | --- | --- |
| [BurstDetector](./BurstDetector/) | Detects bursts in time-series data and groups them into events. | Python, NumPy, pandas |
| [GlidePhaseLogger](./GlidePhaseLogger/) | Provides secure, bounded logging for Python applications, including a mode that writes nothing to disk. | Python standard library |
| [GlidePhaseStreamTester](./GlidePhaseStreamTester/) | Playback-aware HTTP/HTTPS load testing, repeatable performance benchmarks, and an [executable operational cookbook](./GlidePhaseStreamTester/docs/cookbook/). | Python, aiohttp, asyncio, YAML |

SmartCrossLinker and BurstDetector use GlidePhaseLogger. Before you deploy either one, read the [operations guide](./GlidePhaseLogger/OPERATIONS.md).

Earlier work, kept for reference: [KeyWordHash](./KeyWordHash/) (C), [FileHandling](./Utilities/FileHandling/) (C), and [MATLAB utilities](./Utilities/MATLAB/).

## Background

- **Machine learning platforms:** founding team member, Azure Machine Learning Studio.
- **Parallel computing:** Interactive Supercomputing, which ran Python and MATLAB interactively on clusters and supercomputers.
- **Search:** API writer and solutions engineer for Engineering Village.
- **Systems and networking:** documentation for ATM and Frame Relay protocol stacks and high-performance streaming media servers.
- **Education:** BS in Information Technology; BA in English (writing) and Philosophy; graduate certificate in Security Studies; certificate in Linux Administration.
