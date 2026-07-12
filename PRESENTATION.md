# 🔎 FlipFinder — Presentation Guide

A speaker-friendly walkthrough for demoing or presenting FlipFinder. Use the
sections as slides or talking points. Each has a **one-line hook** and **what to say**.

---

## 1. The Hook (30 seconds)

> **"FlipFinder is an AI product-sourcing assistant that recommends profitable products
> to sell — and, unlike a normal chatbot, it never gets the numbers wrong."**

It's a full-stack **RAG (Retrieval-Augmented Generation)** app: an AI builds a product
catalog, and a chat assistant answers questions grounded in that catalog with
**guaranteed-accurate** pricing and margin math.

---

## 2. The Problem

Online sellers and **dropshippers** waste hours hunting for products that are:
- cheap to buy (room for profit),
- high margin (each sale earns well),
- fast to ship (happy customers).

Today that's spreadsheets, tabs, and guesswork — slow, and easy to get numbers wrong.

**And if they used a normal AI chatbot?** It would *hallucinate* prices and do math
badly. Not good enough for money decisions.

---

## 3. The Solution

FlipFinder makes it two clicks and a question:

1. **Build a catalog** — AI suggests trending categories → you pick a few → AI
   generates realistic products (price, supplier, margin, shipping, stock).
2. **Ask the assistant** — *"Cheapest high-margin product?"*, *"Show items under $20
   that ship fast."* It recommends products **with reasons** and **exact numbers**.

The differentiator: **calculation accuracy** — number questions are computed in code,
not guessed by the AI.

---

## 4. Live Demo Script (~2 minutes)

Follow this exact path for a smooth demo:

1. **Products page** → click **✨ Suggest Categories**.
   > *"The AI proposes trending sourcing categories."*
2. Select 2–3 chips → click **Generate Products**.
   > *"It generates fresh, realistic products and embeds them into the knowledge base — different every time."*
3. Point out the cards (price, margin, shipping).
4. **Chat page** → tap the suggested chip **"What's the cheapest product?"**
   > *"Watch it stream the answer live — and notice the exact price."*
5. Ask **"Which products are under $20 with high margin?"**
   > *"It filters and recommends — with product cards attached."*
6. Expand **"Why this answer?"**
   > *"This proves it's grounded: here are the retrieved products and the exact figures the app computed. No hallucinated numbers."*
7. Toggle **dark mode** to show the polish.

**Backup talking point if offline / no key:** the app degrades gracefully and still
computes/serves data — nothing crashes.

---

## 5. How It Works (architecture)

```
┌─────────────┐     ┌──────────────────────────────────────────────┐
│  React UI   │────▶│  FastAPI backend                             │
│ (Vite/TW)   │◀────│                                              │
└─────────────┘ SSE │  1. Embed the question (local model)         │
                    │  2. Vector search the catalog                │
                    │  3. Compute exact facts in Python            │
                    │  4. Send products + facts to Groq (LLM)      │
                    │  5. Stream the answer back                   │
                    └──────────────────────────────────────────────┘
                              │                     │
                        ┌─────▼─────┐        ┌──────▼──────┐
                        │ Embeddings│        │  Groq LLM   │
                        │ (local,   │        │ llama-3.3   │
                        │  free)    │        │  70b        │
                        └─────┬─────┘        └─────────────┘
                        ┌─────▼──────────────────────┐
                        │ Storage: SQLite  ⇄  pgvector│
                        └────────────────────────────┘
```

**The RAG loop in one line:** *retrieve the most relevant products + compute the exact
numbers → give both to the LLM → it answers grounded in real data.*

---

## 6. Tech Stack (at a glance)

| Layer | Choice | Why |
| ----- | ------ | --- |
| Frontend | React + Vite + Tailwind | Fast, modern, responsive |
| Backend | FastAPI | Async, clean, great for streaming |
| LLM | Groq (`llama-3.3-70b`) | Very fast inference |
| Embeddings | sentence-transformers (local) | Free, private, no API cost |
| Storage | SQLite / Postgres + pgvector | Zero-config locally, scalable in prod |
| Deploy | Docker (single container) | One-click Hugging Face / Railway |

---

## 7. What Makes It Stand Out (key talking points)

- **🧮 Calculation accuracy** — the headline. LLMs are unreliable at arithmetic; this
  app detects number questions and computes exact answers in Python, then tells the
  LLM to use them verbatim. *This is the engineering story to lead with.*
- **⚡ Real streaming** — Server-Sent Events; the answer types out live, and product
  cards appear instantly because retrieval happens before the LLM call.
- **🧠 Conversation memory** — follow-ups like *"tell me more about it"* work, yet the
  server stays stateless (the browser sends recent turns). No database, still ChatGPT-like.
- **🔍 Transparency** — the "Why this answer?" panel exposes the retrieved context,
  proving the RAG actually works (great for building trust / for reviewers).
- **🔌 Pluggable storage** — one interface, two backends (SQLite ↔ pgvector) chosen by
  an env var. Demonstrates clean abstraction and production-thinking.
- **🧩 Graceful degradation** — no API key? It still runs with offline fallbacks.
- **📦 One-container deploy** — self-contained; embeddings run locally, so the only
  external dependency is one LLM call.

---

## 8. Engineering Decisions (for technical audiences)

- **Why compute facts in Python, not prompt the LLM to "be careful"?**
  Prompting doesn't guarantee correctness. Deterministic computation does. We hand the
  LLM the truth and constrain it to use it.
- **Why a storage abstraction?** Keeps the demo zero-config (SQLite) while staying
  deployable at scale (pgvector) — no code change, just an env var.
- **Why send metadata before the tokens?** Retrieval finishes before generation, so
  cards + the "why" panel render immediately while text streams — better perceived
  speed.
- **Why keep the server stateless but still support memory?** The browser sends the
  recent turns with each request, so follow-ups ("tell me more about it") work without
  any server-side session store or database — simpler to deploy, still conversational.
  For pronoun follow-ups it carries the previous products forward instead of
  re-searching, which also keeps the exact-calculation feature correct across turns.

---

## 9. Possible Extensions (shows product thinking)

- Refine chips ("cheaper", "higher margin") for guided exploration
- Profit calculator (set a sell price → get per-unit profit / break-even)
- Product images and richer descriptions
- Real supplier data via an external API instead of AI-generated dummy data
- Saved shortlists / export to CSV

---

## 10. Anticipated Q&A

**"Is the product data real?"**
No — it's AI-generated dummy data for the demo. The architecture would work identically
with a real supplier feed.

**"How does it avoid making up prices?"**
Number questions are answered by the program's own calculations over the full catalog;
the LLM is told to use those exact figures.

**"Does it store my conversations?"**
The server stores nothing — it's stateless. The recent turns are sent from the browser
only to give follow-up questions context ("tell me more about it"), and are never
persisted server-side.

**"What does it cost to run?"**
Embeddings and storage are free/local. The only paid piece is the Groq LLM calls, and
the app still functions in a limited mode without a key.

**"Can it scale?"**
Yes — switch storage to Postgres + pgvector with one environment variable; the app is
already containerized for cloud deploy.

---

*See [`README.md`](./README.md) for setup and [`AGENTS.md`](./AGENTS.md) for the full
technical reference.*
