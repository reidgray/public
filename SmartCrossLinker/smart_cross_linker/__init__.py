"""Framework-independent GlidePhase documentation similarity search."""
from importlib import import_module

__version__ = "0.2.1"
__all__ = ["Topic", "load_topics", "suggest", "OllamaEmbedder", "create_logger"]
_EXPORTS = {
    "Topic": ".corpus", "load_topics": ".corpus", "suggest": ".engine",
    "OllamaEmbedder": ".embeddings", "create_logger": ".diagnostics",
}


def __getattr__(name):
    # Keep package startup stdlib-only so the CLI can protect dependency imports.
    if name not in _EXPORTS:
        raise AttributeError(name)
    value = getattr(import_module(_EXPORTS[name], __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
