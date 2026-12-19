"""Framework-independent GlidePhase documentation similarity search."""
from .corpus import Topic, load_topics
from .engine import suggest
from .embeddings import OllamaEmbedder
from .diagnostics import create_logger
__version__ = "0.2.0"
__all__ = ["Topic","load_topics","suggest","OllamaEmbedder","create_logger"]
