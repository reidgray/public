"""SmartCrossLinker-owned event catalog; never register document-derived values."""
from time import perf_counter
from glidephase_logger import Event, Metric, GlidePhaseLogger

def count(name):
    return Metric(name, "int", 0, 10**15)


ELAPSED = Metric("elapsed_ms", "int", 0, 10**12)

EVENTS = {
    "SCL-1000": Event("Cross-linking run started."),
    "SCL-1001": Event("Corpus extraction started."),
    "SCL-1002": Event("Corpus extraction completed.", (count("topics"), count("skipped"), ELAPSED)),
    "SCL-1003": Event("Ranking started."),
    "SCL-1004": Event("Ranking completed.", (count("pages"), ELAPSED)),
    "SCL-1005": Event("Report serialization started."),
    "SCL-1006": Event("Report written.", (count("pages"), count("suggestions"), count("skipped"), ELAPSED)),
    "SCL-1007": Event("Cross-linking run completed.", (ELAPSED,)),
    "SCL-1100": Event("Corpus candidates discovered.", (count("files"), Metric("manifest", "bool", 0, 1))),
    "SCL-1200": Event("TF-IDF vectorization started.", (count("documents"),)),
    "SCL-1201": Event("TF-IDF vectorization completed.", (count("documents"), count("features"), count("nonzero"), ELAPSED)),
    "SCL-1300": Event("LSI decomposition started.", (count("dimensions"),)),
    "SCL-1301": Event("LSI decomposition completed.", (count("dimensions"), ELAPSED)),
    "SCL-1400": Event("Neural embedding generation started.", (count("documents"),)),
    "SCL-1401": Event("Neural embedding generation completed.", (count("documents"), count("dimensions"), ELAPSED)),
    "SCL-1402": Event("Embedding input batches prepared.", (count("chunks"), count("batches"))),
    "SCL-1500": Event("Similarity scoring started.", (count("pages"),)),
    "SCL-1501": Event("Similarity scoring completed.", (count("pages"), ELAPSED)),
    "SCL-3001": Event("Empty lexical vocabulary."),
    "SCL-3002": Event("Insufficient corpus dimensions for LSI; using TF-IDF."),
    "SCL-3003": Event("No eligible topics were found."),
    "SCL-3004": Event("Dependency warnings suppressed for confidentiality.", (count("warnings"),)),
    "SCL-5001": Event("Invalid command-line options or logging configuration. Use --help."),
    "SCL-5002": Event("Corpus extraction failed."),
    "SCL-5003": Event("Similarity ranking failed."),
    "SCL-5004": Event("Report serialization failed."),
    "SCL-5005": Event("Input/output validation failed."),
}


def create_logger(**options):
    """Return a session-scoped shared logger with the trusted application catalog."""
    return GlidePhaseLogger("SmartCrossLinker", events=EVENTS, **options)


def enabled(logger, level):
    return logger is not None and logger.is_enabled(level)


def emit(logger, level, event, **measurements):
    if logger is not None:
        logger.log(level, event, **measurements)


def timer(logger, level):
    return perf_counter() if enabled(logger, level) else None


def elapsed(start):
    return min(10**12, max(0, int((perf_counter() - start) * 1000))) if start is not None else 0
