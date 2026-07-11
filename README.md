---
title: FlipFinder
emoji: 🔎
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# 🔎 FlipFinder

A RAG-based product sourcing chatbot for dropshippers. Get AI-suggested product
categories, generate fresh dummy catalogs on demand, and ask a chatbot for grounded
sourcing recommendations — with **calculation-accurate** answers for pricing and
margin questions.

- **Frontend:** React + Vite + Tailwind CSS
- **Backend:** FastAPI
- **LLM:** Groq (`llama-3.3-70b-versatile`) — category suggestions, product
  generation (JSON), and chat
- **Embeddings:** `sentence-transformers` / `all-MiniLM-L6-v2` (local, free, 384-dim)
- **Storage:** SQLite (default, zero-config) **or** Postgres + pgvector (via
  `DATABASE_URL`)

## Prerequisites

Install these before you start:

| Tool | Version | Why | Check |
| ---- | ------- | --- | ----- |
| **Python** | 3.10+ | Runs the FastAPI backend | `python3 --version` |
| **Node.js** (with npm) | 18+ | Builds/runs the React frontend | `node --version` |
| **Groq API key** | – | Powers category ideas, product generation, and chat. Free at [console.groq.com](https://console.groq.com) | – |
| **Docker** *(optional)* | any recent | Only needed for the Postgres/pgvector setup or container deploy | `docker --version` |

> No database to install — the app uses a local SQLite file by default. Docker/Postgres is optional.

## Quick start (SQLite, no Docker)

**Easiest — one command** (macOS/Linux): from the project root run

```bash
./start.sh
```

It checks prerequisites, sets up the backend venv + installs deps on first run,
installs frontend deps, then starts **both** servers. Press **Ctrl+C** to stop both.
Add your Groq key first (`cp backend/.env.example backend/.env` and edit it).

<details>
<summary>Or run the two servers manually</summary>

Run the backend and frontend in **two terminals**.

**1. Backend**

```bash
cd backend
python3 -m venv .venv          # create a virtual environment
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Add your Groq key (either export it, or create backend/.env with this line)
echo "GROQ_API_KEY=gsk_your_key_here" > .env

uvicorn main:app --reload --port 8000
```

*(The first run downloads the embedding model, ~90 MB, then it's cached.)*

**2. Frontend** (new terminal)

```bash
cd frontend
npm install
npm run dev
```

**3. Open** → http://localhost:5173
Go to **Products → Suggest Categories → pick some → Generate Products**, then head to **Chat** and ask away.

</details>

Once running, open http://localhost:5173 → **Products → Suggest Categories → pick some
→ Generate Products**, then head to **Chat** and ask away.

## How it works

1. **Products page**
   - **Suggest Categories** → Groq returns ~10 trending sourcing categories.
   - Multi-select the ones you want → **Generate Products** → Groq generates fresh,
     varied products as JSON (~5 per category, *different every run*).
   - Each product is embedded locally and **upserted** into the store. Products
     **accumulate** across generations — the growing catalog is the chatbot's
     knowledge base. **Clear Catalog** wipes it.
2. **Chat page** — each query is independent (no history). The backend:
   - Runs semantic top-5 retrieval for open-ended questions.
   - Detects **aggregate intent** (cheapest, most expensive, best margin, fastest
     shipping, "under $X", counts, averages) and computes the **exact** figures in
     Python over the full catalog, injecting them into the prompt so the LLM never
     does the arithmetic itself.
   - Returns a grounded answer plus the product names used as sources.

## Project structure

```
backend/
  main.py         FastAPI routes + static frontend serving
  store.py        Storage abstraction: SqliteStore + PgVectorStore (+ factory)
  embeddings.py   sentence-transformers wrapper (all-MiniLM-L6-v2)
  generator.py    Groq category suggestions + product generation (+ offline fallback)
  rag.py          retrieval + aggregate computation + Groq chat
frontend/         React + Vite + Tailwind (Products + Chat pages)
Dockerfile        Builds React, serves it + API from FastAPI (single container)
docker-compose.yml  Postgres (pgvector) + backend for local dev
```

## Environment variables

| Variable       | Required | Description                                                        |
| -------------- | -------- | ----------------------------------------------------------------- |
| `GROQ_API_KEY` | yes\*    | Groq API key. Without it, generation/chat fall back to offline mode. |
| `DATABASE_URL` | no       | Postgres URL → uses pgvector. If unset, uses local SQLite.        |
| `SQLITE_PATH`  | no       | Override the SQLite file path (defaults to `/data` if present).   |

\* Not strictly required to boot — the app degrades gracefully — but needed for the
real AI experience. Get one at https://console.groq.com.

> The quickest local setup (SQLite, no Docker) is in **[Quick start](#quick-start-sqlite-no-docker)** above.

## Run locally — full stack (Postgres + pgvector via Docker)

```bash
GROQ_API_KEY=gsk_your_key_here docker compose up --build
# open http://localhost:8000
```

This brings up Postgres (with pgvector) and the backend serving the built frontend.
Data persists in the `pgdata` volume.

## Deploy to Hugging Face Spaces

1. Create a new **Space** → SDK: **Docker**.
2. Push this repo to the Space (the YAML frontmatter at the top of this README sets
   `sdk: docker` and `app_port: 7860`).
3. In **Settings → Variables and secrets**, add secret `GROQ_API_KEY`.
4. The Space builds the `Dockerfile` and serves the app on port 7860.

By default it uses the **SQLite backend** — no external database needed. On the free
tier storage is ephemeral (regenerate the catalog after a restart). For durable
storage, add a `DATABASE_URL` secret pointing at a free managed Postgres with
pgvector (Neon or Supabase).

## Deploy to Railway

Deploy the repo (uses the `Dockerfile`), add a Postgres plugin, and set
`DATABASE_URL` + `GROQ_API_KEY`. The container respects `$PORT`.

## API

| Method | Endpoint                   | Body                                            | Returns                              |
| ------ | -------------------------- | ----------------------------------------------- | ------------------------------------ |
| POST   | `/api/suggest-categories`  | –                                               | `{ categories }`                     |
| POST   | `/api/generate-products`   | `{ categories: [str], count_per_category=5 }`   | `{ products, new_count, total, message }` |
| GET    | `/api/products`            | –                                               | `{ products, total }`                |
| DELETE | `/api/products`            | –                                               | `{ message, deleted }`               |
| POST   | `/api/chat`                | `{ query }`                                     | `{ answer, sources }`                |
| POST   | `/api/chat/stream`         | `{ query }`                                     | SSE: `meta` → `token`… → `done`      |
| GET    | `/api/chat/suggestions`    | –                                               | `{ suggestions }` (catalog-computed) |
| GET    | `/api/health`              | –                                               | `{ status, backend, total }`         |

If `/api/chat` is called before any products exist, it returns a friendly
*"Please generate the product catalog first."*

## Tests

```bash
cd backend && source .venv/bin/activate && python smoke_test.py
```

Covers embedding dimensions, store round-trip + accumulate + dedup, semantic search,
and aggregate-calculation correctness (all against the SQLite backend; no key needed).
