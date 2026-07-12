"""FlipFinder API — AI category suggestions, product generation, RAG chat.

Storage backend (SQLite or Postgres+pgvector) is chosen at startup from env.
Serves the built React frontend for single-container deployment (HF Spaces / Railway).
"""

import json
import os
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Load GROQ_API_KEY / DATABASE_URL from backend/.env if present.
load_dotenv()

import embeddings
import generator
import rag
from store import get_store

app = FastAPI(title="FlipFinder API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class Turn(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    query: str
    history: Optional[List[Turn]] = None        # recent turns (client-held, no DB)
    prior_products: Optional[List[str]] = None  # product names shown in the last reply


class GenerateRequest(BaseModel):
    categories: list[str]
    count_per_category: int = 5


@app.post("/api/suggest-categories")
def api_suggest_categories():
    return {"categories": generator.suggest_categories(10)}


@app.post("/api/generate-products")
def api_generate_products(req: GenerateRequest):
    categories = [c.strip() for c in (req.categories or []) if c and c.strip()]
    if not categories:
        return {"products": [], "new_count": 0, "total": get_store().count(),
                "message": "Select at least one category first."}

    count = max(1, min(req.count_per_category, 10))
    products, used_fallback = generator.generate_products(categories, count)

    if not products:
        return {"products": [], "new_count": 0, "total": get_store().count(),
                "message": "Generation returned no products. Try again."}

    # Embed and persist (accumulate into the knowledge base).
    texts = [embeddings.product_text(p) for p in products]
    vectors = embeddings.embed(texts)
    for p, v in zip(products, vectors):
        p["embedding"] = v

    store = get_store()
    store.upsert(products)
    total = store.count()

    # Strip embeddings from the API response.
    clean = [{k: v for k, v in p.items() if k != "embedding"} for p in products]
    note = " (offline fallback — set GROQ_API_KEY for AI generation)" if used_fallback else ""
    return {
        "products": clean,
        "new_count": len(clean),
        "total": total,
        "message": f"Catalog embedded — {len(clean)} new, {total} indexed{note}",
    }


@app.get("/api/products")
def api_products():
    store = get_store()
    return {"products": store.all(), "total": store.count()}


@app.delete("/api/products")
def api_clear_products():
    deleted = get_store().clear()
    return {"message": f"Catalog cleared — {deleted} products removed", "deleted": deleted}


def _history(req):
    return [t.model_dump() for t in (req.history or [])]


@app.post("/api/chat")
def api_chat(req: ChatRequest):
    query = (req.query or "").strip()
    if not query:
        return {"answer": "Please enter a question.", "sources": []}
    answer, sources = rag.answer(query, history=_history(req),
                                 prior_names=req.prior_products)
    return {"answer": answer, "sources": sources}


@app.get("/api/chat/suggestions")
def api_chat_suggestions():
    return {"suggestions": rag.suggest_prompts()}


def _sse(event, payload):
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


@app.post("/api/chat/stream")
def api_chat_stream(req: ChatRequest):
    query = req.query or ""
    history = _history(req)
    prior_names = req.prior_products

    def event_stream():
        for kind, payload in rag.stream_answer(query, history=history,
                                               prior_names=prior_names):
            yield _sse(kind, payload)
        yield _sse("done", {})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/health")
def health():
    store = get_store()
    return {"status": "ok", "backend": store.backend, "total": store.count()}


# --- Serve the built frontend (single-container deployment) ---------------
_FRONTEND_DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")

if os.path.isdir(_FRONTEND_DIST):
    app.mount(
        "/assets",
        StaticFiles(directory=os.path.join(_FRONTEND_DIST, "assets")),
        name="assets",
    )

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        file_path = os.path.join(_FRONTEND_DIST, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(_FRONTEND_DIST, "index.html"))
