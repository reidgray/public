# Research and authorship

1. **Gray, Reid** (PM/specification author supplied in this project). *Modules.BurstDetector*, first draft May 6, 2013, last change June 22, 2013. Original document also credits Samuel Weiss (Dev) and Ilya Matiach (Test). The original functional specification is included under reference/ with permission stated by Reid Gray. See sections 1.4, 1.7, 1.9–1.11, and 2–4.
2. **Augustine, Eriq; Cushing, Cailin; Dekhtyar, Alex; McEntee, Kevin; Paterson, Kimberly; and Tognetti, Matt** (2012). *Outage Detection via Real-time Social Stream Analysis: Leveraging the Power of Online Complaints*. WWW '12 Companion, pp. 13–22. DOI: [10.1145/2187980.2187983](https://doi.org/10.1145/2187980.2187983). Section 4.2.3 (Trend Predictor) and section 4.2.4 (Trend Monitor), printed p.17, provide the smoothing equations and original predicate. The study detects streaming service outages from abnormal social-media activity, not demand-based caching. This project generalizes the time-series module and adds an adaptive statistical mode. The conference PDF is not included in the archive; use the DOI or the original supplied copy.

The provided paper contains research results for the full SPOONS system. This package does not reproduce that system, its tweet collection/classification, its weekly Model Predictor, or the original data. The generated example is synthetic and independently implemented.

Python implementation and associated tests/documentation were produced with AI assistance from the provided functional specification and design decisions in consultation with Reid Gray. No original Netflix or Microsoft source code was used.

The MIT license applies to the new project materials, not the original 2013 specification or the cited research. Inclusion of the specification does not grant downstream recipients rights to redistribute it.
