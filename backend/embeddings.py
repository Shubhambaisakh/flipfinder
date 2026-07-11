"""Local embedding model wrapper (sentence-transformers, all-MiniLM-L6-v2).

Lazy-loaded so the app starts fast and only pays the model-load cost on first use.
Produces 384-dim L2-normalized vectors (so dot product == cosine similarity).
"""

from sentence_transformers import SentenceTransformer

EMBED_MODEL = "all-MiniLM-L6-v2"
EMBED_DIM = 384

_model = None


def _get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBED_MODEL)
    return _model


def embed(texts):
    """Embed a list of strings -> list of 384-float lists (normalized)."""
    vectors = _get_model().encode(list(texts), normalize_embeddings=True)
    return [v.tolist() for v in vectors]


def embed_one(text):
    """Embed a single string -> one 384-float list (normalized)."""
    return embed([text])[0]


def product_text(p):
    """Canonical text used to embed a product."""
    return f"{p['name']} {p['category']} {p['description']} {p['supplier']}"
