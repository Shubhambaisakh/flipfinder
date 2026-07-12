# FlipFinder — AI Agent Guide

> Drop-in context for AI code editors (Cursor, Windsurf, Copilot, Claude Code, etc.).
> Read this before making changes. It describes the architecture, every file, the
> data flow, API contracts, conventions, and gotchas.

## 1. What this is

**FlipFinder** is a RAG (Retrieval-Augmented Generation) product-sourcing chatbot for
dropshippers. Two pages:

1. **Products** — AI suggests trending categories → user multi-selects → Groq
   generates fresh dummy products (JSON) → each is embedded locally and stored.
   Products **accumulate** across generations (the growing catalog is the chatbot's
   knowledge base). A "Clear Catalog" button wipes it.
2. **Chat** — a streaming sourcing assistant. Answers are grounded ONLY in the
   embedded catalog. Aggregate questions (cheapest, highest margin, "under $X",
   averages, counts) are answered with figures computed **exactly in Python**, not by
   the LLM. Replies show product cards, markdown, catalog-computed suggestion chips,
   and a "Why this answer?" panel exposing the retrieved context.

It's a portfolio/resume project: keep it simple, self-contained, and deployable as a
single container (Hugging Face Spaces friendly). The **server is stateless** (it
stores no conversation), but the **client sends recent turns** with each request so
follow-ups like *"tell me more about it"* work (see §9).

## 2. Tech stack

| Layer | Choice |
| ----- | ------ |
| Frontend | React 18 + Vite 6 + Tailwind CSS 3 (+ react-router-dom, react-markdown, remark-gfm) |
| Backend | FastAPI + uvicorn (Python) |
| LLM | Groq API, model `llama-3.3-70b-versatile` (category ideas, product generation, chat) |
| Embeddings | `sentence-transformers` / `all-MiniLM-L6-v2` — local, free, 384-dim, L2-normalized |
| Storage | **SQLite (default, zero-config)** or **Postgres + pgvector** (when `DATABASE_URL` is set) |
| Deploy | Single Docker container (HF Spaces / Railway); `docker-compose` for local Postgres |

## 3. Repository layout

```
.
├── AGENTS.md                 # this file
├── README.md                 # human setup/deploy guide (has HF Spaces YAML frontmatter)
├── start.sh                  # dev launcher: boots backend + frontend, Ctrl+C stops both
├── Dockerfile                # 2-stage: build React → serve from FastAPI (port 7860 for HF)
├── docker-compose.yml        # Postgres (pgvector) + backend for local full-stack
├── .dockerignore / .gitignore
├── backend/
│   ├── main.py               # FastAPI app: routes, CORS, SSE, static frontend serving
│   ├── store.py              # Storage abstraction: SqliteStore + PgVectorStore + get_store()
│   ├── embeddings.py         # sentence-transformers wrapper (lazy-loaded)
│   ├── generator.py          # Groq: suggest_categories() + generate_products() (+offline fallback)
│   ├── rag.py                # retrieval + aggregate math + answer()/stream_answer()/suggest_prompts()
│   ├── smoke_test.py         # no-key SQLite test of the whole pipeline
│   ├── requirements.txt
│   ├── .env.example          # copy to .env, add GROQ_API_KEY
│   └── .env                  # (gitignored) real secrets
├── frontend/
│   ├── index.html            # has no-flash theme script + favicon link
│   ├── vite.config.js        # dev server proxies /api → http://localhost:8000
│   ├── tailwind.config.js    # darkMode:'class', maxWidth.app (shared container width)
│   ├── postcss.config.js
│   ├── public/favicon.svg    # gradient magnifier logo mark
│   └── src/
│       ├── main.jsx          # router: /products, /chat (default → /products)
│       ├── App.jsx           # nav shell, theme toggle (light/dark), Logo component
│       ├── index.css         # Tailwind layers + theme-aware body/scrollbar styles
│       └── pages/
│           ├── Products.jsx  # suggest categories → multi-select → generate → clear
│           └── Chat.jsx      # SSE streaming chat, chips, product cards, markdown, why-panel
└── docs/superpowers/specs/   # design specs (historical record)
```

## 4. Backend — file by file

### `store.py` — persistence abstraction (the key design piece)
- One informal `Store` interface, two implementations, chosen at startup by env:
  - **`SqliteStore`** (default) — SQLite file; embeddings stored as JSON text; vector
    search done in-process with numpy (dot product == cosine, since normalized).
    DB path: `SQLITE_PATH` env, else `/data/flipfinder.db` if `/data` exists (HF
    persistent storage), else `./flipfinder.db`.
  - **`PgVectorStore`** — Postgres + pgvector; `vector(384)` column, `<=>` cosine
    search. Used when `DATABASE_URL` is set (`postgres://` is normalized to
    `postgresql://`).
- Both expose: `init()`, `upsert(products)`, `all()`, `count()`, `search(vec, k)`,
  `clear()`, and a `.backend` string ("sqlite" / "pgvector").
- `upsert` dedups by **product name** (unique constraint + ON CONFLICT UPDATE).
- `all()`/`search()` return plain product dicts **without** the embedding.
- `get_store()` returns a cached singleton. **Aggregates are NOT computed here** — they
  are computed in Python over `store.all()` in `rag.py`, so both backends share logic.

### `embeddings.py`
- Lazy-loads `all-MiniLM-L6-v2` on first use. `embed(texts)`, `embed_one(text)` →
  384-float normalized vectors. `product_text(p)` = the canonical string embedded:
  `"{name} {category} {description} {supplier}"`.

### `generator.py` — Groq generation (JSON) with offline fallback
- `suggest_categories(n=10)` → list of trending category strings. Groq with
  `response_format={"type":"json_object"}`, temperature 1.0. Falls back to a static
  list if no key / error.
- `generate_products(categories, count_per_category=5)` → `(products, used_fallback)`.
  Calls Groq once per category, validates/coerces each product via `_valid_product`
  (clamps price/margin/shipping/stock, drops malformed rows). If Groq is unavailable,
  `_generate_fallback` builds templated products offline. Products are NOT embedded or
  persisted here — `main.py` does that.
- Product schema: `name, category, price, supplier, shipping_days, margin_percent,
  stock, description`.

### `rag.py` — retrieval + calculation-accurate answering
- `_has_aggregate_intent(query)` — keyword match for cheapest/expensive/margin/
  shipping/stock/average/count/under/over/etc.
- `compute_facts(query, products)` → `(facts_text, referenced_names)`. Computes exact
  min/max/avg for price, margin, shipping; extremes (cheapest, priciest, best/worst
  margin, fastest/slowest, most stock); and price-threshold filters ("under $X" /
  "over $X"). This is the **anti-hallucination** layer for numbers.
- `build_context(query, top_k=5)` → dict `{products, matches, referenced, facts_text,
  aggregate, sources, context_blocks}` or `None` if catalog empty. Shared by both
  answer paths. `referenced` = semantic matches + fact-referenced products (≤5), used
  for chat cards. `context_blocks` = the prompt (full catalog table if ≤60 products,
  else the top matches, + COMPUTED FACTS block).
- `answer(query)` → `(text, sources)` — non-streaming (used by `/api/chat` + tests).
- `stream_answer(query)` → generator yielding `("meta", {...})` then `("token", str)`
  items; used by the SSE endpoint. Never raises — no key / Groq error yields a
  deterministic fallback answer.
- `suggest_prompts()` → ~5 example questions computed from the live catalog (top
  category, median price rounded).
- System prompt tells the model: answer ONLY from provided data; for
  max/min/cheapest/average questions, use the COMPUTED FACTS numbers verbatim.

### `main.py` — FastAPI app
- CORS open (`*`). `load_dotenv()` at import for `GROQ_API_KEY` / `DATABASE_URL`.
- Serves the built frontend from `../frontend/dist` when present (SPA fallback to
  `index.html`), so one process hosts API + UI.
- Endpoints — see §6.

## 5. Frontend — file by file

- **`main.jsx`** — React Router. Routes: `/products`, `/chat`; `/` redirects to
  `/products`. All wrapped in `<App/>` layout.
- **`App.jsx`** — sticky frosted navbar, gradient wordmark + inline SVG `Logo`,
  segmented nav pills, and a **light/dark theme toggle** (`useTheme`: toggles `dark`
  class on `<html>`, persists to `localStorage`). Shared container width via
  `max-w-app` (defined in tailwind config) so navbar/products/chat align.
- **`index.html`** — inline **no-flash theme script** (applies saved/system theme
  before paint) + `<link rel="icon" href="/favicon.svg">`.
- **`Products.jsx`** — loads existing catalog on mount (`GET /api/products`). Flow:
  Suggest Categories → multi-select chips → Generate (`count_per_category:5`) → refresh
  grid → Clear Catalog. Product cards show price/margin/shipping/stock/supplier.
- **`Chat.jsx`** — SSE streaming client:
  - Fetches `GET /api/chat/suggestions` on mount; renders chips in a scrollable row
    **above the input**.
  - `ask(query)` POSTs to `/api/chat/stream`, reads `response.body.getReader()`, splits
    the stream on `\n\n`, parses SSE `event:`/`data:` lines. `meta` event → attach
    products/facts/retrieved/aggregate to the streaming message; `token` events →
    append text (data is a JSON-encoded string chunk).
  - Renders assistant text with `react-markdown` + `remark-gfm` (styled component
    map, no raw HTML). Shows product cards (from `meta.products`) and a collapsible
    **WhyPanel** (retrieved products + computed facts). Typing dots + blinking caret
    while streaming.

## 6. API reference

Base: same origin. In dev, Vite proxies `/api/*` → `http://localhost:8000`.

| Method | Path | Body | Response |
| ------ | ---- | ---- | -------- |
| POST | `/api/suggest-categories` | – | `{ categories: string[] }` |
| POST | `/api/generate-products` | `{ categories: string[], count_per_category?: number=5 }` | `{ products, new_count, total, message }` |
| GET | `/api/products` | – | `{ products, total }` |
| DELETE | `/api/products` | – | `{ message, deleted }` |
| POST | `/api/chat` | `{ query, history?, prior_products? }` | `{ answer, sources }` (non-streaming) |
| POST | `/api/chat/stream` | `{ query, history?, prior_products? }` | **SSE**: `event: meta` → `event: token`… → `event: done` |
| GET | `/api/chat/suggestions` | – | `{ suggestions: string[] }` |
| GET | `/api/health` | – | `{ status, backend, total }` |

**SSE `meta` payload**: `{ products: Product[], sources: string[], facts: string,
retrieved: string[], aggregate: boolean }`. **`token` data**: a JSON-encoded string
chunk. Empty catalog / no key are delivered as `meta` + `token` (never a 500).

**Product shape**: `{ id, name, category, price, supplier, shipping_days,
margin_percent, stock, description }`.

## 7. Environment variables

| Var | Required | Meaning |
| --- | -------- | ------- |
| `GROQ_API_KEY` | for AI features | Groq key. Without it, generation + chat degrade to offline/fallback (app still boots). |
| `DATABASE_URL` | no | Postgres URL → use pgvector. Unset → SQLite. |
| `SQLITE_PATH` | no | Override SQLite file location. |
| `PORT` | no | Server port. Dockerfile defaults to 7860 (HF); compose sets 8000. |

Secrets live in `backend/.env` (gitignored). Template: `backend/.env.example`.

## 8. Run / test / deploy

- **One command dev:** `./start.sh` (checks prereqs, sets up venv + npm deps on first
  run, frees stale ports, starts both, Ctrl+C stops both).
- **Manual dev:** backend `cd backend && python3 -m venv .venv && source .venv/bin/activate
  && pip install -r requirements.txt && uvicorn main:app --reload --port 8000`;
  frontend `cd frontend && npm install && npm run dev` → http://localhost:5173.
- **Tests:** `cd backend && source .venv/bin/activate && python smoke_test.py`
  (SQLite, no key needed — covers embedding dim, store round-trip/dedup, search,
  aggregate correctness, `build_context`, `stream_answer`, `suggest_prompts`).
- **Docker full stack:** `GROQ_API_KEY=... docker compose up --build` → :8000.
- **HF Spaces:** Docker SDK Space; builds the `Dockerfile` (port 7860, set via README
  YAML `app_port`); add `GROQ_API_KEY` secret. Uses SQLite by default (ephemeral on
  free tier). For durable storage, set `DATABASE_URL` to Neon/Supabase (pgvector).

## 9. Conventions & gotchas (READ before editing)

- **Calculation accuracy:** never let the LLM do catalog arithmetic. Extend
  `compute_facts()` for new aggregate questions and inject exact numbers.
- **Both storage backends must stay in sync** — if you add a column or method, update
  `SqliteStore` AND `PgVectorStore`, and keep `all()`/`search()` returning embedding-free
  dicts. Test with SQLite (no daemon needed).
- **Tailwind config changes require a Vite restart** — HMR picks up `.jsx`/`.css`
  edits but not `tailwind.config.js`. Restart `npm run dev` after config edits.
- **Stale dev servers cause confusing bugs** (500s, old CSS). `start.sh` frees ports
  8000/5173 on launch; if hand-running, `pkill -f uvicorn; pkill -f vite` first.
- **Self-contained only** — no external fonts/CDNs (offline + HF-safe). Embeddings run
  locally; only Groq is an external call, and the app degrades gracefully without it.
- **Conversation memory is client-held** — the server stores nothing; `Chat.jsx`
  sends the last ~6 turns (`history`) and the previous reply's product names
  (`prior_products`) with each request. `rag._is_followup()` detects pronoun
  follow-ups ("it", "those") and carries `prior_products` forward as the retrieval
  focus instead of re-searching on the pronoun. `rag._messages()` prepends the
  history turns so the LLM answer is context-aware. Keep it stateless server-side
  (no DB session store) — that's the design.
- **Python 3.9 target** — do NOT use `X | None` union syntax or other 3.10+ typing;
  use `typing.Optional[...]` / `List[...]`. The dev machine runs Python 3.9.
- **SSE format** is hand-written in `main.py` (`event:`/`data:` + blank line). The
  frontend parser in `Chat.jsx` splits on `\n\n`; keep them consistent.
- **Product dedup is by `name`** — regeneration upserts, so identical names update in
  place rather than duplicating.

## 10. Common tasks (pointers)

- Add a chat aggregate (e.g. "best value") → `rag.compute_facts` + `_AGG_PATTERNS`.
- Add a product field → migrate both stores in `store.py`, update `generator._valid_product`,
  the product shape in cards (`Products.jsx`, `Chat.jsx`), and `_row_to_product`.
- Change brand/theme → `App.jsx` (Logo + wordmark), `public/favicon.svg`, tailwind colors.
- New endpoint → add to `main.py`; keep logic in `rag.py`/`generator.py`/`store.py`.
