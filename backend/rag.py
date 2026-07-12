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
    "The conversation so far is provided for context: if the user refers to earlier "
    "products (\"it\", \"that one\", \"those\"), use the earlier turns and the "
    "\"PRODUCTS IN FOCUS\" section to understand what they mean. "
    "Be concise and practical. If nothing relevant is available, say so."
)

# Words/phrases that signal a follow-up referring to earlier products.
_PRONOUNS = {"it", "its", "that", "this", "those", "these", "them", "they",
             "one", "ones"}
_FOLLOWUP_PHRASES = ["tell me more", "more about", "what about", "how about",
                     "of those", "of these", "of them", "compare them"]


def _is_followup(query):
    q = query.lower().strip()
    words = re.findall(r"[a-z']+", q)
    has_pronoun = any(w in _PRONOUNS for w in words)
    has_phrase = any(p in q for p in _FOLLOWUP_PHRASES)
    return len(words) <= 8 and (has_pronoun or has_phrase)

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
    lines = []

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

    # Price-threshold filters, e.g. "under $20", "over 15".
    nums = re.findall(r"\$?\s*(\d+(?:\.\d+)?)", q)
    under = any(w in q for w in ["under", "below", "less than", "cheaper than",
                                 "within", "max", "budget"])
    over = any(w in q for w in ["over", "above", "more than", "at least"])
    subset = products
    if nums and (under or over):
        threshold = float(nums[0])
        if under:
            subset = sorted([p for p in products if p["price"] <= threshold],
                            key=lambda p: p["price"])
            lst = ", ".join(f"{p['name']} (${p['price']})" for p in subset[:10])
            lines.append(f"Products at or under ${threshold:.0f} "
                         f"({len(subset)} total): {lst or 'none'}.")
        else:
            subset = sorted([p for p in products if p["price"] >= threshold],
                            key=lambda p: -p["price"])
            lst = ", ".join(f"{p['name']} (${p['price']})" for p in subset[:10])
            lines.append(f"Products at or over ${threshold:.0f} "
                         f"({len(subset)} total): {lst or 'none'}.")

    # Ordered list of products most relevant to THIS aggregate — used for cards.
    if any(w in q for w in ["cheap", "cheapest", "affordable", "budget",
                            "lowest price", "least expensive"]):
        ranked = sorted(subset, key=lambda p: p["price"])
    elif any(w in q for w in ["expensive", "priciest", "highest price", "most expensive"]):
        ranked = sorted(subset, key=lambda p: -p["price"])
    elif "lowest margin" in q or "worst margin" in q:
        ranked = sorted(subset, key=lambda p: p["margin_percent"])
    elif any(w in q for w in ["margin", "profit", "profitable"]):
        ranked = sorted(subset, key=lambda p: -p["margin_percent"])
    elif any(w in q for w in ["fastest", "quickest"]):
        ranked = sorted(subset, key=lambda p: p["shipping_days"])
    elif any(w in q for w in ["slowest", "longest"]):
        ranked = sorted(subset, key=lambda p: -p["shipping_days"])
    elif "stock" in q:
        ranked = sorted(subset, key=lambda p: -p["stock"])
    elif subset is not products:
        ranked = subset  # pure price-threshold query, already sorted
    else:
        # generic aggregate (average / count / …) → the key extremes, de-duped
        ranked, seen = [], set()
        for p in (cheapest, priciest, best_margin, fastest):
            if p["name"] not in seen:
                seen.add(p["name"])
                ranked.append(p)

    return "\n".join(lines), ranked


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


def _relevant_matches(matches, max_cards=3):
    """Filter semantic matches to only the clearly-relevant ones (for cards).

    A specific-product question has one dominant match, so we keep the top hit and
    only add others whose similarity is close to it. This avoids showing 5 unrelated
    cards for a "tell me about X" style question.
    """
    if not matches:
        return []
    top = matches[0].get("score", 0.0)
    out = [matches[0]]
    for p in matches[1:]:
        s = p.get("score", 0.0)
        if s >= top - 0.12 and s >= 0.30 and len(out) < max_cards:
            out.append(p)
    return out


def _strip_scores(products):
    return [{k: v for k, v in p.items() if k != "score"} for p in products]


def _named_product(query, matches):
    """Return the top match if its name clearly appears in the query, else None.

    Lets a specific-product question win over the aggregate branch even when it
    contains an aggregate word (e.g. "is the StormChaser jacket high margin?").
    Uses whole-word matching so "cheapest" doesn't falsely match a "Cheap ..." name.
    """
    if not matches:
        return None
    top = matches[0]
    q = query.lower()
    tokens = re.findall(r"[a-z0-9]{4,}", top["name"].lower())
    if not tokens:
        return None
    hits = sum(1 for t in tokens if re.search(r"\b" + re.escape(t) + r"\b", q))
    return top if hits >= max(1, (len(tokens) + 1) // 2) else None


def build_context(query, top_k=5, prior_names=None):
    """Gather retrieval + aggregate context for a query (backend-agnostic).

    Returns a dict, or None when the catalog is empty. Shared by the non-streaming
    answer() and the streaming path so both ground identically.

    Card selection: aggregate questions ("cheapest", "under $20") show the ranked
    set of matching products; specific/recommendation questions show only the
    clearly-relevant semantic matches (usually one). For a follow-up that refers to
    earlier products ("it", "those"), the previously-shown products are carried
    forward instead of re-searching on the pronoun.
    """
    store = get_store()
    products = store.all()
    if not products:
        return None

    by_name = {p["name"]: p for p in products}
    prior = [by_name[n] for n in (prior_names or []) if n in by_name]
    followup = bool(prior) and _is_followup(query)

    aggregate = _has_aggregate_intent(query)
    facts_text = ""

    if followup:
        # Carry forward the earlier products as the focus of this turn.
        scope = prior
        if aggregate:
            facts_text, ranked = compute_facts(query, scope)
            referenced = ranked[:5] or scope[:5]
        else:
            referenced = scope[:5]
        matches = scope
        blocks = []
        table = _catalog_table(products)
        if table:
            blocks.append("FULL CATALOG:\n" + table)
        blocks.append("PRODUCTS IN FOCUS (what the user is asking about):\n" +
                      "\n".join(f"- {_fmt(p)}: {p['description']}" for p in scope))
    else:
        matches = store.search(embed_one(query), k=top_k)
        # A clearly-named single product overrides the aggregate branch.
        if aggregate and _named_product(query, matches) is not None:
            aggregate = False
        if aggregate:
            facts_text, ranked = compute_facts(query, products)
            referenced = ranked[:5] or _relevant_matches(matches)
        else:
            referenced = _relevant_matches(matches)
        blocks = []
        table = _catalog_table(products)
        if table:
            blocks.append("FULL CATALOG:\n" + table)
        else:
            blocks.append("RELEVANT PRODUCTS:\n" +
                          "\n".join(f"- {_fmt(p)}: {p['description']}" for p in matches))

    if facts_text:
        blocks.append("COMPUTED FACTS (use these exact numbers):\n" + facts_text)

    referenced = _strip_scores(referenced)
    return {
        "products": products,
        "matches": matches,
        "referenced": referenced,
        "facts_text": facts_text,
        "aggregate": aggregate,
        "followup": followup,
        "sources": [p["name"] for p in referenced],
        "context_blocks": blocks,
    }


def _history_messages(history, limit=6, max_chars=600):
    """Convert recent client-sent turns into Groq messages (bounded)."""
    msgs = []
    for turn in (history or [])[-limit:]:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        content = (turn.get("content") or "").strip()[:max_chars]
        if content:
            msgs.append({"role": role, "content": content})
    return msgs


def _messages(ctx, query, history=None):
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        *_history_messages(history),
        {"role": "user",
         "content": "\n\n".join(ctx["context_blocks"]) + f"\n\nQuestion: {query}"},
    ]


def answer(query, top_k=5, history=None, prior_names=None):
    """Return (answer_text, sources) for a query, grounded in the catalog."""
    ctx = build_context(query, top_k, prior_names=prior_names)
    if ctx is None:
        return "Please generate the product catalog first.", []

    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return _fallback_answer(query, ctx["matches"], ctx["facts_text"]), ctx["sources"]

    try:
        client = Groq(api_key=api_key)
        completion = client.chat.completions.create(
            model=GROQ_MODEL, temperature=0.3, messages=_messages(ctx, query, history),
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


def stream_answer(query, top_k=5, history=None, prior_names=None):
    """Yield ('meta', dict) then one or more ('token', str) items. Never raises."""
    q = (query or "").strip()
    if not q:
        yield ("meta", _EMPTY_META)
        yield ("token", "Please enter a question.")
        return

    ctx = build_context(q, top_k, prior_names=prior_names)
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
            model=GROQ_MODEL, temperature=0.3, stream=True,
            messages=_messages(ctx, q, history),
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
