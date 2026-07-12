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

**An AI assistant that helps online sellers find profitable products to sell — and answers questions about them accurately.**

FlipFinder generates a catalog of products with an AI, remembers them, and then lets you *chat* with an assistant that recommends the best ones based on price, profit margin, and shipping speed. It's built to feel like a real product-sourcing tool for dropshippers.

> 🧑‍💻 **New here?** Read the *"In Plain English"* section below.
> 👩‍🔧 **Developer?** Jump to *"How It Works"* and *"Getting Started"*.
> 🤖 **AI code editor?** See [`AGENTS.md`](./AGENTS.md) for a full technical map.

---

## 📖 In Plain English (non-technical)

### The problem
People who run online stores (especially **dropshippers**) spend hours hunting for products that are:
- **cheap to buy**, so there's room for profit,
- **high margin**, so each sale earns well,
- **fast to ship**, so customers stay happy.

They juggle spreadsheets and guesswork. It's slow and easy to get numbers wrong.

### What FlipFinder does
FlipFinder turns that hunt into two simple steps:

1. **Build a product catalog** — Click a button and an AI suggests trending product
   categories (e.g. *"Wireless Earbuds", "Gaming Chairs"*). You pick the ones you
   like, and the AI instantly creates realistic products in those categories — each
   with a price, supplier, profit margin, shipping time, and stock.
2. **Ask the assistant** — Go to the chat and ask things like *"What's the cheapest
   high-margin product?"* or *"Show me products under $20 that ship fast."* The
   assistant answers using **only** your catalog, recommends products with reasons,
   and shows the exact numbers.

### Why it's trustworthy
Chatbots are famously bad at math. FlipFinder fixes that: whenever you ask about
prices, margins, "cheapest", "highest", "under $X", etc., the **exact answer is
calculated by the program itself** (not guessed by the AI). So the numbers are always
correct. It even shows you a *"Why this answer?"* panel proving where the answer came
from.

### Who it's for
Dropshippers and online sellers exploring product ideas — and, as a portfolio piece,
a clean demonstration of a modern **RAG (Retrieval-Augmented Generation) AI app**.

---

## ✨ Features

**Products page**
- 🤖 AI-suggested product categories you can multi-select
- ⚡ Fresh, AI-generated products every time (different on each run)
- ➕ Catalog **accumulates** — keep adding to grow the assistant's knowledge
- 🧹 One-click **Clear Catalog**

**Chat page**
- 💬 **Streaming answers** (text appears live, like ChatGPT)
- 🧠 **Remembers context** — ask a follow-up like *"tell me more about it"* and it knows
- 🧮 **Accurate calculations** for price/margin/shipping questions
- 🛍️ **Product cards** shown alongside answers
- 💡 **Suggested questions** built from your actual catalog
- 🔍 **"Why this answer?"** panel showing the data behind each reply
- 📝 Nicely formatted (bold, lists, tables)

**App-wide**
- 🌗 Light / dark mode
- 🎨 Clean, modern, responsive UI
- 📦 Runs as a single container — easy to deploy

---

## 🖱️ How to Use It

1. Open the app → you land on **Products**.
2. Click **✨ Suggest Categories** → tap a few category chips.
3. Click **Generate Products** → watch the catalog fill up.
4. Go to **Chat** → tap a suggested question or type your own.
5. Read the answer, the product cards, and (optionally) the *Why this answer?* panel.

*(You can keep generating more products anytime — they all add to what the chatbot knows.)*

---

## 🧠 How It Works (the technical bit, explained simply)

FlipFinder is a **RAG** app. RAG means: instead of relying on what the AI "remembers",
we **retrieve** the most relevant facts from our own data and hand them to the AI to
answer from. Here's the journey of one chat question:

```
You ask ─▶ 1. Turn the question into a vector (numbers) using a local model
           2. Find the most similar products in the catalog (vector search)
           3. If it's a "cheapest / highest / under $X" question,
              compute the EXACT numbers in Python
           4. Send { relevant products + exact facts } to Groq (the LLM)
           5. Stream the answer back, with product cards + a "why" panel
```

Key ideas:
- **Embeddings** — every product is converted into a 384-number "fingerprint" by a
  free, local model (`all-MiniLM-L6-v2`). Similar meanings → similar fingerprints.
- **Vector search** — your question is fingerprinted the same way; we return the
  closest products. No keyword matching needed.
- **Calculation layer** — for any question involving numbers, the app does the math
  itself and tells the LLM *"use these exact figures, don't recalculate."* That's why
  answers are reliable.
- **Grounding** — the AI is instructed to answer **only** from the provided products.
  If nothing fits, it says so.
- **Conversation memory** — the server stores nothing, but the app sends the recent
  turns with each question, so follow-ups like *"tell me more about it"* work. For a
  pronoun follow-up it keeps the previous products in focus instead of re-searching.

### How it remembers the conversation

It feels like ChatGPT for follow-ups, but **nothing is stored on the server** — the
memory lives in your browser. Here's the actual mechanism:

```
Turn 1: "tell me about StormChaser Jacket"
        → browser saves the question, the answer, and the product(s) shown

Turn 2: "tell me more about it"
        → browser SENDS ALONG with the question:
             • history        = the last few turns (Q + A text)
             • prior_products = names of products shown in the last answer
        → backend:
             1. passes those recent turns to the LLM  → it understands "it"
             2. sees it's a pronoun follow-up ("it")  → reuses prior_products
                as the focus instead of searching for the word "it"
        → answer stays on StormChaser, same card, exact numbers
```

In short:
1. The **browser keeps the chat on screen** — that *is* the memory.
2. Each new message quietly includes the **last ~6 turns** and the **products from
   the previous answer**.
3. The backend **prepends those turns** to what it sends the LLM (so pronouns like
   *"it"*/*"those"* resolve), and for short pronoun follow-ups it **carries the
   previous products forward** rather than re-searching on the pronoun (which would
   match nothing useful).
4. The server saves none of it — every request is self-contained, so there's no
   database or session to manage.

The relevant code: `frontend/src/pages/Chat.jsx` (sends `history` + `prior_products`)
and `backend/rag.py` (`_is_followup()`, `_messages()`, and the follow-up branch in
`build_context()`).

---

## 🏗️ Tech Stack

| Layer | Technology |
| ----- | ---------- |
| Frontend | React + Vite + Tailwind CSS |
| Backend | FastAPI (Python) |
| AI model (LLM) | Groq — `llama-3.3-70b-versatile` |
| Embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`) — local & free |
| Storage | SQLite by default, or Postgres + pgvector |
| Packaging | Docker (single container), `docker-compose` for Postgres |

---

## 📂 Project Structure

```
backend/
  main.py         FastAPI app — API routes, streaming, serves the frontend
  store.py        Saves products + embeddings (SQLite or Postgres/pgvector)
  embeddings.py   Turns text into vectors (the local AI model)
  generator.py    Asks Groq for categories & products (with offline fallback)
  rag.py          Search + exact calculations + talks to the LLM
  smoke_test.py   Quick self-test (no API key needed)
frontend/
  src/App.jsx           Navbar, theme toggle, logo
  src/pages/Products.jsx  Category picker + product generator
  src/pages/Chat.jsx      Streaming chat, cards, suggestions, "why" panel
Dockerfile          Builds everything into one deployable image
docker-compose.yml  Local Postgres + backend
start.sh            One command to run the whole app in dev
AGENTS.md           Full technical guide for AI code editors
```

---

## ⚙️ Prerequisites

| Tool | Version | Check it |
| ---- | ------- | -------- |
| **Python** | 3.10+ | `python3 --version` |
| **Node.js** (with npm) | 18+ | `node --version` |
| **Groq API key** | free | [console.groq.com](https://console.groq.com) |
| **Docker** *(optional)* | recent | only for the Postgres/container route |

> No database to install — SQLite works out of the box.

---

## 🚀 Getting Started

### Easiest — one command (macOS/Linux)

```bash
# 1. add your Groq key
cp backend/.env.example backend/.env      # then edit the file and paste your key

# 2. run everything
./start.sh
```

`start.sh` checks your tools, installs dependencies on first run, starts the backend
**and** frontend, and stops both with **Ctrl+C**. Then open **http://localhost:5173**.

<details>
<summary>Or run the two parts manually (two terminals)</summary>

**Backend**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
echo "GROQ_API_KEY=your_key_here" > .env
uvicorn main:app --reload --port 8000
```

**Frontend**
```bash
cd frontend
npm install
npm run dev                          # http://localhost:5173
```
</details>

---

## 🐳 Run with Docker / Deploy

**Local full stack (with Postgres + pgvector):**
```bash
GROQ_API_KEY=your_key_here docker compose up --build
# open http://localhost:8000
```

**Deploy to Hugging Face Spaces (free):**
1. Create a new **Space** → SDK: **Docker**.
2. Push this repo to the Space (the YAML at the top of this file configures it).
3. In **Settings → Variables and secrets**, add `GROQ_API_KEY`.
4. It builds and runs automatically. Uses SQLite by default (no database needed).

*For permanent storage on Hugging Face, set a `DATABASE_URL` secret pointing at a free
managed Postgres (Neon or Supabase, which support pgvector).*

---

## 🔌 API Reference

| Method | Endpoint | Purpose |
| ------ | -------- | ------- |
| POST | `/api/suggest-categories` | AI category ideas |
| POST | `/api/generate-products` | Generate + save products |
| GET | `/api/products` | List the whole catalog |
| DELETE | `/api/products` | Clear the catalog |
| POST | `/api/chat` | Ask a question (single response) |
| POST | `/api/chat/stream` | Ask a question (live streaming) |
| GET | `/api/chat/suggestions` | Suggested questions from the catalog |
| GET | `/api/health` | Status + product count |

---

## 🧪 Tests

```bash
cd backend && source .venv/bin/activate && python smoke_test.py
```

Runs offline (no API key) and checks the full pipeline: embeddings, saving/retrieving
products, search, and — importantly — that the **calculations are correct**.

---

## 🔐 Environment Variables

| Variable | Required | Description |
| -------- | -------- | ----------- |
| `GROQ_API_KEY` | for AI features | Your Groq key. Without it the app still runs in a limited offline mode. |
| `DATABASE_URL` | no | Use Postgres + pgvector instead of SQLite. |
| `SQLITE_PATH` | no | Custom location for the SQLite file. |

Secrets go in `backend/.env` (never committed — see `backend/.env.example`).

---

## 📝 Design Notes

- **Accurate by design:** number questions are computed in code, not by the LLM.
- **Accumulating catalog:** products build up so the assistant "knows" more over time.
- **Stateless server, client-held memory:** the server keeps no session state, yet
  follow-up questions work because the browser sends the recent turns with each
  request — conversational, but nothing to store or scale.
- **Self-contained:** embeddings run locally; the only external call is to Groq, and
  the app degrades gracefully if the key is missing.

---

*Built as a demonstration of a modern, production-shaped RAG application.*
