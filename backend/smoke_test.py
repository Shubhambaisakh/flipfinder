"""Smoke test for FlipFinder v2 (SQLite backend, no Groq key needed).

Exercises: embedding dim, store round-trip + accumulate + dedup, semantic search,
aggregate-fact correctness, and intent detection.

Run from backend/:  python smoke_test.py
"""
import os
import tempfile

# Force the SQLite backend at a temp path (no DATABASE_URL).
os.environ.pop("DATABASE_URL", None)
_tmp = tempfile.mkdtemp()
os.environ["SQLITE_PATH"] = os.path.join(_tmp, "test.db")

import embeddings
import rag
from store import SqliteStore

store = SqliteStore(os.environ["SQLITE_PATH"])

# --- embeddings ---
vec = embeddings.embed_one("wireless bluetooth earbuds")
assert len(vec) == embeddings.EMBED_DIM, f"bad dim {len(vec)}"
print(f"embedding dim OK ({len(vec)})")

# --- build a small catalog with known numbers ---
raw = [
    {"name": "Cheap Cable", "category": "Electronics", "price": 2.50, "supplier": "A",
     "shipping_days": 7, "margin_percent": 30, "stock": 100,
     "description": "A basic charging cable."},
    {"name": "Premium Drone", "category": "Electronics", "price": 75.00, "supplier": "B",
     "shipping_days": 20, "margin_percent": 65, "stock": 5,
     "description": "High-end camera drone."},
    {"name": "Yoga Mat", "category": "Fitness", "price": 12.00, "supplier": "C",
     "shipping_days": 3, "margin_percent": 45, "stock": 300,
     "description": "Non-slip exercise yoga mat."},
]
texts = [embeddings.product_text(p) for p in raw]
for p, v in zip(raw, embeddings.embed(texts)):
    p["embedding"] = v
store.upsert(raw)
assert store.count() == 3, f"expected 3, got {store.count()}"
print("store round-trip OK (3 products)")

# --- accumulate + dedup: re-upsert one, add one new ---
store.upsert([raw[0], {**raw[0], "name": "New Widget", "price": 9.0}])
assert store.count() == 4, f"dedup failed, got {store.count()}"
print("accumulate + dedup OK (4 products)")

# --- semantic search ---
hits = store.search(embeddings.embed_one("exercise mat for the gym"), k=1)
assert hits and hits[0]["name"] == "Yoga Mat", f"bad search hit: {hits}"
print("semantic search OK ->", hits[0]["name"])

# --- aggregate correctness ---
products = store.all()
facts, names = rag.compute_facts("what is the cheapest product?", products)
assert "Cheap Cable" in facts and "$2.50" in facts, facts
print("aggregate 'cheapest' OK -> Cheap Cable @ $2.50")

facts2, _ = rag.compute_facts("show products under $10", products)
assert "Cheap Cable" in facts2 and "New Widget" in facts2, facts2
assert "Premium Drone" not in facts2.split("under")[-1], "threshold leaked expensive item"
print("aggregate 'under $10' OK")

# --- intent detection ---
assert rag._has_aggregate_intent("what's the highest margin item?")
assert not rag._has_aggregate_intent("recommend a good gift")
print("intent detection OK")

# --- build_context (shared retrieval + aggregate context) ---
ctx = rag.build_context("what is the cheapest product?")
assert ctx is not None and ctx["aggregate"] and ctx["referenced"], ctx
assert "Cheap Cable" in ctx["facts_text"], ctx["facts_text"]
assert ctx["context_blocks"], "no prompt context built"
print("build_context OK (aggregate detected, facts + referenced products)")

# --- conversation memory: follow-up carries forward prior products ---
fu = rag.build_context("tell me more about it", prior_names=["Yoga Mat"])
assert fu and fu["followup"], fu
assert [p["name"] for p in fu["referenced"]] == ["Yoga Mat"], fu["referenced"]
print("follow-up carry-forward OK -> Yoga Mat (1 card, not re-searched)")

fu2 = rag.build_context("which of those is cheapest?",
                        prior_names=["Premium Drone", "Yoga Mat"])
assert fu2 and fu2["followup"] and fu2["referenced"][0]["name"] == "Yoga Mat", fu2
print("aggregate follow-up OK -> cheapest of those = Yoga Mat")

# --- stream_answer yields meta then token(s), even without a Groq key ---
os.environ.pop("GROQ_API_KEY", None)
events = list(rag.stream_answer("cheapest product?"))
kinds = [k for k, _ in events]
assert kinds[0] == "meta" and "token" in kinds, kinds
assert events[0][1]["aggregate"] is True
print("stream_answer OK (meta first, then token fallback)")

# --- suggested prompts grounded in catalog ---
sugg = rag.suggest_prompts()
assert sugg and any("cheapest" in s.lower() for s in sugg), sugg
print(f"suggest_prompts OK -> {len(sugg)} prompts")

print("ALL SMOKE TESTS PASSED")
