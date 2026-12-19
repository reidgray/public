"""Framework-independent GlidePhase documentation similarity search."""
from .corpus import Topic, load_topics
from .engine import suggest
from .embeddings import OllamaEmbedder
__version__ = "0.1.0"
__all__ = ["Topic","load_topics","suggest","OllamaEmbedder"]
