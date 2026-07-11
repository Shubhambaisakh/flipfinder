"""Retrieval-augmented answering with calculation-accurate aggregates.

For "cheapest / most expensive / best margin / under $X / how many" style
questions, exact figures are computed in Python over the full catalog and injected
into the prompt as COMPUTED FACTS — the LLM is told to use them verbatim rather
than doing arithmetic itself. Semantic top-k retrieval handles open-ended
"recommend me something" questions.
"""

import os
import re
from collections import Counter

from groq import Groq

from embeddings import embed_one
from store import get_store

GROQ_MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = (
    "You are a product sourcing assistant for dropshippers. "
    "Answer ONLY using the product data provided below. "
    "When the user asks about the cheapest, most expensive, highest margin, fastest "
    "shipping, averages, counts, or price thresholds, use the exact numbers in the "
    "COMPUTED FACTS section verbatim — do NOT recalculate them yourself. "
    "Recommend products with clear reasoning based on price, margin, and shipping. "
    "Be concise and practical. If nothing relevant is available, say so."
)

_AGG_PATTERNS = [
    "cheap", "cheapest", "affordable", "budget", "lowest price", "least expensive",
    "expensive", "priciest", "highest price", "most expensive",
    "margin", "profit", "profitable",
    "fastest", "quickest", "slowest", "shipping time", "delivery",
    "stock", "average", "avg", "mean",
    "how many", "count", "number of",
    "under", "below", "less than", "over", "above", "more than", "at least",
    "cheaper than", "within", "max ", "maximum", "minimum",
]


def _has_aggregate_intent(query):
    q = query.lower()
    return any(pat in q for pat in _AGG_PATTERNS)


def _fmt(p):
    return (f"{p['name']} (${p['price']}, {p['category']}, {p['margin_percent']}% "
            f"margin, ships {p['shipping_days']}d)")


def compute_facts(query, products):
    """Return (facts_text, referenced_names) computed exactly over all products."""
    if not products:
        return "", []

    q = query.lower()
    lines, names = [], []

    def add(p):
        if p["name"] not in names:
            names.append(p["name"])

    cheapest = min(products, key=lambda p: p["price"])
    priciest = max(products, key=lambda p: p["price"])
    best_margin = max(products, key=lambda p: p["margin_percent"])
    worst_margin = min(products, key=lambda p: p["margin_percent"])
    fastest = min(products, key=lambda p: p["shipping_days"])
    slowest = max(products, key=lambda p: p["shipping_days"])
    most_stock = max(products, key=lambda p: p["stock"])

    prices = [p["price"] for p in products]
    margins = [p["margin_percent"] for p in products]
    ships = [p["shipping_days"] for p in products]

    lines.append(f"Total products in catalog: {len(products)}.")
    lines.append(f"Price range: ${min(prices):.2f}–${max(prices):.2f} "
                 f"(avg ${sum(prices)/len(prices):.2f}).")
    lines.append(f"Margin range: {min(margins)}%–{max(margins)}% "
                 f"(avg {sum(margins)/len(margins):.0f}%).")
    lines.append(f"Shipping range: {min(ships)}–{max(ships)} days "
                 f"(avg {sum(ships)/len(ships):.0f}).")
    lines.append(f"Cheapest: {_fmt(cheapest)}.")
    lines.append(f"Most expensive: {_fmt(priciest)}.")
    lines.append(f"Highest margin: {_fmt(best_margin)}.")
    lines.append(f"Lowest margin: {_fmt(worst_margin)}.")
    lines.append(f"Fastest shipping: {_fmt(fastest)}.")
    lines.append(f"Slowest shipping: {_fmt(slowest)}.")
    lines.append(f"Most stock: {most_stock['name']} ({most_stock['stock']} units).")
    for p in (cheapest, priciest, best_margin, fastest):
        add(p)

    # Price-threshold filters, e.g. "under $20", "over 15".
    nums = re.findall(r"\$?\s*(\d+(?:\.\d+)?)", q)
    if nums:
        threshold = float(nums[0])
        if any(w in q for w in ["under", "below", "less than", "cheaper than",
                                "within", "max", "budget"]):
            matched = sorted([p for p in products if p["price"] <= threshold],
                             key=lambda p: p["price"])
            lst = ", ".join(f"{p['name']} (${p['price']})" for p in matched[:10])
            lines.append(f"Products at or under ${threshold:.0f} "
                         f"({len(matched)} total): {lst or 'none'}.")
            for p in matched[:5]:
                add(p)
        elif any(w in q for w in ["over", "above", "more than", "at least"]):
            matched = sorted([p for p in products if p["price"] >= threshold],
                             key=lambda p: -p["price"])
            lst = ", ".join(f"{p['name']} (${p['price']})" for p in matched[:10])
            lines.append(f"Products at or over ${threshold:.0f} "
                         f"({len(matched)} total): {lst or 'none'}.")
            for p in matched[:5]:
                add(p)

    return "\n".join(lines), names


def _catalog_table(products, limit=60):
    """Compact full-catalog table for small catalogs (helps grounding)."""
    if len(products) > limit:
        return ""
    rows = [f"- {_fmt(p)}: {p['description']}" for p in products]
    return "\n".join(rows)


def _fallback_answer(query, matches, facts_text):
    """Deterministic answer when Groq is unavailable (no key / error)."""
    parts = []
    if facts_text:
        parts.append(facts_text)
    if matches:
        parts.append("Relevant products:\n" +
                     "\n".join(f"- {_fmt(p)}: {p['description']}" for p in matches))
    if not parts:
        return "I don't have a suitable product for that request yet."
    return ("(AI answer unavailable — showing computed data.)\n\n" +
            "\n\n".join(parts))


def build_context(query, top_k=5):
    """Gather retrieval + aggregate context for a query (backend-agnostic).

    Returns a dict, or None when the catalog is empty. Shared by the non-streaming
    answer() and the streaming path so both ground identically.
    """
    store = get_store()
    products = store.all()
    if not products:
        return None

    matches = store.search(embed_one(query), k=top_k)

    facts_text, fact_names = "", []
    aggregate = _has_aggregate_intent(query)
    if aggregate:
        facts_text, fact_names = compute_facts(query, products)

    # Referenced products (for cards): semantic matches first, then any product
    # named in the computed facts that isn't already included.
    referenced = list(matches)
    seen = {p["name"] for p in matches}
    by_name = {p["name"]: p for p in products}
    for n in fact_names:
        if n not in seen and n in by_name:
            referenced.append(by_name[n])
            seen.add(n)
    referenced = referenced[:5]

    blocks = []
    table = _catalog_table(products)
    if table:
        blocks.append("FULL CATALOG:\n" + table)
    else:
        blocks.append("RELEVANT PRODUCTS:\n" +
                      "\n".join(f"- {_fmt(p)}: {p['description']}" for p in matches))
    if facts_text:
        blocks.append("COMPUTED FACTS (use these exact numbers):\n" + facts_text)

    return {
        "products": products,
        "matches": matches,
        "referenced": referenced,
        "facts_text": facts_text,
        "aggregate": aggregate,
        "sources": [p["name"] for p in referenced],
        "context_blocks": blocks,
    }


def _messages(ctx, query):
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",
         "content": "\n\n".join(ctx["context_blocks"]) + f"\n\nQuestion: {query}"},
    ]


def answer(query, top_k=5):
    """Return (answer_text, sources) for a query, grounded in the catalog."""
    ctx = build_context(query, top_k)
    if ctx is None:
        return "Please generate the product catalog first.", []

    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return _fallback_answer(query, ctx["matches"], ctx["facts_text"]), ctx["sources"]

    try:
        client = Groq(api_key=api_key)
        completion = client.chat.completions.create(
            model=GROQ_MODEL, temperature=0.3, messages=_messages(ctx, query),
        )
        return completion.choices[0].message.content, ctx["sources"]
    except Exception as exc:
        return f"Something went wrong contacting the AI: {exc}", ctx["sources"]


def _meta_payload(ctx):
    return {
        "products": ctx["referenced"],
        "sources": ctx["sources"],
        "facts": ctx["facts_text"],
        "retrieved": [p["name"] for p in ctx["matches"]],
        "aggregate": ctx["aggregate"],
    }


_EMPTY_META = {"products": [], "sources": [], "facts": "", "retrieved": [], "aggregate": False}


def stream_answer(query, top_k=5):
    """Yield ('meta', dict) then one or more ('token', str) items. Never raises."""
    q = (query or "").strip()
    if not q:
        yield ("meta", _EMPTY_META)
        yield ("token", "Please enter a question.")
        return

    ctx = build_context(q, top_k)
    if ctx is None:
        yield ("meta", _EMPTY_META)
        yield ("token", "Please generate the product catalog first.")
        return

    yield ("meta", _meta_payload(ctx))

    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        yield ("token", _fallback_answer(q, ctx["matches"], ctx["facts_text"]))
        return

    try:
        client = Groq(api_key=api_key)
        stream = client.chat.completions.create(
            model=GROQ_MODEL, temperature=0.3, stream=True, messages=_messages(ctx, q),
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield ("token", delta)
    except Exception as exc:
        yield ("token", f"\n\n_(streaming error: {exc})_")


def suggest_prompts(limit=6):
    """Build grounded example questions from the current catalog."""
    products = get_store().all()
    if not products:
        return []

    prices = sorted(p["price"] for p in products)
    median = prices[len(prices) // 2]
    round_price = max(5, int(round(median / 5) * 5))
    top_cat = Counter(p["category"] for p in products).most_common(1)[0][0]

    suggestions = [
        "What's the cheapest product?",
        "Which product has the highest profit margin?",
        f"Best {top_cat} product under ${round_price}?",
        "What ships fastest with over 50% margin?",
        f"Show products under ${round_price}.",
    ]
    return suggestions[:limit]
