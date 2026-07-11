# FlipFinder Chat v2 — Design

Date: 2026-07-11

Level-up of the chat experience: streaming responses, catalog-computed suggested
prompt chips, product cards + markdown in replies, and a "Why this answer" RAG
transparency panel. No images. Still stateless (no conversation history).

## Features

1. Suggested prompt chips (computed from catalog)
2. Streaming responses (Groq `stream=True` over SSE)
3. Product cards in replies
4. Markdown rendering (`react-markdown`)
5. "Why this answer" transparency panel

## Backend

### `POST /api/chat/stream` — Server-Sent Events

`StreamingResponse(media_type="text/event-stream")`. Retrieval + aggregate
computation run before the LLM call, so metadata is sent first:

```
event: meta   data: { products, sources, facts, retrieved, aggregate }
event: token  data: "<text chunk>"          (repeated)
event: done   data: {}
```

- `products`: up to 5 referenced product dicts (semantic matches + fact-referenced),
  for cards.
- `sources`: product names (kept for compatibility).
- `facts`: the exact computed-facts text (empty string when no aggregate intent).
- `retrieved`: names of the semantic top-k matches.
- `aggregate`: bool — whether aggregate intent was detected.

Flow:
1. Empty query → `meta` (empty) + one `token` "Please enter a question." + `done`.
2. Empty catalog → `meta` (empty) + `token` "Please generate the product catalog
   first." + `done`.
3. Otherwise: embed → retrieve → compute facts → emit `meta` → stream Groq tokens
   as `token` events → `done`.
4. No `GROQ_API_KEY` / Groq error → emit `meta` + the deterministic fallback answer
   as a single `token` + `done` (never a 500).

### `GET /api/chat/suggestions`

Returns `{ suggestions: [str, ...] }` (~4–6), computed in Python from `store.all()`:
- "What's the cheapest product?"
- "Which product has the highest profit margin?"
- "Best {topCategory} under ${roundedMedianPrice}?"
- "What ships fastest with over 50% margin?"
- "Show products under ${roundedPrice}."
Empty catalog → `{ suggestions: [] }`.

### `rag.py` refactor

- Extract `build_context(query)` → returns a dict:
  `{ matches, products, facts_text, aggregate, context_blocks, sources }`.
  Shared by both the existing `answer()` (non-streaming, keeps working for tests)
  and the new streaming path.
- `stream_answer(query)` → generator yielding `("meta", {...})` then
  `("token", "chunk")` items; falls back to a single token on no-key/error.
- Groq streaming: `client.chat.completions.create(..., stream=True)`, iterate
  `chunk.choices[0].delta.content`.

### `main.py`

- Add `/api/chat/stream` (SSE) and `/api/chat/suggestions`.
- SSE formatting helper: `f"event: {ev}\ndata: {json.dumps(payload)}\n\n"`.

## Frontend

### `Chat.jsx`

- **Streaming:** replace `fetch().json()` with a streamed fetch; read
  `response.body.getReader()`, parse SSE events, append `token` chunks to the live
  assistant message, attach `meta` (products, facts, retrieved, aggregate) to it.
  A blinking caret shows while streaming.
- **Suggested chips:** fetch `/api/chat/suggestions` on mount and after focus;
  render as chips above the input (only when non-empty). Tap → sends immediately.
- **Product cards:** render `meta.products` as compact cards under the answer
  (name · category · price · margin · shipping), replacing plain source tags.
- **Markdown:** render assistant text with `react-markdown` and a small styled
  component map (`p, ul, ol, li, strong, em, code`). Safe (no raw HTML).
- **Why panel:** collapsible `<details>` under each assistant message showing
  retrieved products, computed facts (if `aggregate`), and a grounding line.

### Dependencies

- Add `react-markdown` to `frontend/package.json`.

## Error handling

- Stream endpoint never returns non-200 mid-answer; all error states are delivered
  as a `meta` + `token` + `done` sequence so the UI degrades gracefully.
- Network failure on the frontend → append an error assistant message.

## Testing / verification

- `smoke_test.py`: add a check that `build_context()` returns products + facts for an
  aggregate query, and that `/api/chat/suggestions` logic yields grounded strings.
- Live: SSE stream emits `meta` then tokens then `done`; suggestions reflect the
  catalog; cards + why-panel populate; markdown renders; graceful path with no key.
