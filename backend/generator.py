"""Groq-powered generation: category suggestions and product catalogs.

Uses JSON-structured responses for reliable parsing. Falls back to local
template generation when Groq is unavailable (no key / API error), so the app
still works offline for demos.
"""

import json
import os
import random

from groq import Groq

GROQ_MODEL = "llama-3.3-70b-versatile"

_FALLBACK_CATEGORIES = [
    "Electronics", "Kitchen", "Home", "Fitness", "Beauty",
    "Pet Supplies", "Automotive", "Outdoor", "Baby", "Office",
]

_SUPPLIERS = [
    "ShenzhenTech Co.", "GlobalSource Ltd.", "YiwuTrade Hub", "PrimeGoods Mfg.",
    "EastGate Imports", "NovaSupply Group", "DragonMart Wholesale", "ApexParts Inc.",
]


def _client():
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return None
    return Groq(api_key=api_key)


# --------------------------------------------------------------------------- #
# Category suggestions
# --------------------------------------------------------------------------- #
def suggest_categories(n=10):
    """Return ~n dropshipping product categories (AI-suggested, else fallback)."""
    client = _client()
    if client is None:
        return _FALLBACK_CATEGORIES[:n]

    try:
        completion = client.chat.completions.create(
            model=GROQ_MODEL,
            temperature=1.0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": "You suggest trending e-commerce product categories "
                    "for dropshippers. Return only JSON.",
                },
                {
                    "role": "user",
                    "content": (
                        f"Suggest {n} diverse, specific, trending product categories "
                        "suitable for dropshipping (e.g. 'Smart Home Gadgets', "
                        "'Pet Grooming', 'Car Accessories'). "
                        'Return JSON: {"categories": ["...", "..."]}'
                    ),
                },
            ],
        )
        data = json.loads(completion.choices[0].message.content)
        cats = [str(c).strip() for c in data.get("categories", []) if str(c).strip()]
        # De-dup while preserving order.
        seen, out = set(), []
        for c in cats:
            if c.lower() not in seen:
                seen.add(c.lower())
                out.append(c)
        return out[:n] if out else _FALLBACK_CATEGORIES[:n]
    except Exception:
        return _FALLBACK_CATEGORIES[:n]


# --------------------------------------------------------------------------- #
# Product generation
# --------------------------------------------------------------------------- #
def _valid_product(p, category):
    """Coerce/validate one product dict; return a clean dict or None."""
    try:
        name = str(p["name"]).strip()
        description = str(p.get("description", "")).strip()
        if not name or not description:
            return None
        price = round(float(p["price"]), 2)
        margin = int(float(p["margin_percent"]))
        shipping = int(float(p["shipping_days"]))
        stock = int(float(p["stock"]))
        if price <= 0:
            return None
        return {
            "name": name,
            "category": str(p.get("category") or category).strip(),
            "price": price,
            "supplier": str(p.get("supplier") or random.choice(_SUPPLIERS)).strip(),
            "shipping_days": max(1, min(shipping, 60)),
            "margin_percent": max(1, min(margin, 95)),
            "stock": max(0, stock),
            "description": description,
        }
    except (KeyError, ValueError, TypeError):
        return None


def _generate_via_groq(client, categories, count_per_category):
    all_products = []
    for category in categories:
        completion = client.chat.completions.create(
            model=GROQ_MODEL,
            temperature=1.0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": "You generate realistic dummy e-commerce products for a "
                    "dropshipping sourcing demo. Return only JSON. Vary the products "
                    "each time; invent distinct, believable names.",
                },
                {
                    "role": "user",
                    "content": (
                        f"Generate {count_per_category} distinct products in the "
                        f'category "{category}". For each provide: name, category, '
                        "price (USD wholesale, 2-80), supplier (a plausible company), "
                        "shipping_days (3-30), margin_percent (15-70), stock (0-5000), "
                        "description (one concise sentence). "
                        'Return JSON: {"products": [{"name": "...", "category": "...", '
                        '"price": 0, "supplier": "...", "shipping_days": 0, '
                        '"margin_percent": 0, "stock": 0, "description": "..."}]}'
                    ),
                },
            ],
        )
        data = json.loads(completion.choices[0].message.content)
        for raw in data.get("products", []):
            clean = _valid_product(raw, category)
            if clean:
                all_products.append(clean)
    return all_products


def _generate_fallback(categories, count_per_category):
    """Offline template generation (used when Groq is unavailable)."""
    rng = random.Random()
    adjectives = ["Pro", "Max", "Ultra", "Mini", "Smart", "Premium", "Eco", "Deluxe"]
    nouns = ["Kit", "Set", "Device", "Tool", "Gadget", "Organizer", "Accessory", "Bundle"]
    out = []
    for category in categories:
        for _ in range(count_per_category):
            name = f"{rng.choice(adjectives)} {category} {rng.choice(nouns)} " \
                   f"{rng.randint(100, 999)}"
            out.append({
                "name": name,
                "category": category,
                "price": round(rng.uniform(3, 60), 2),
                "supplier": rng.choice(_SUPPLIERS),
                "shipping_days": rng.randint(5, 25),
                "margin_percent": rng.randint(20, 65),
                "stock": rng.randint(0, 5000),
                "description": f"A popular {category.lower()} product for dropshippers.",
            })
    return out


def generate_products(categories, count_per_category=5):
    """Generate fresh products for the given categories.

    Returns (products, used_fallback). Products are NOT yet embedded/persisted.
    """
    categories = [c for c in categories if c and c.strip()]
    if not categories:
        return [], False

    client = _client()
    if client is not None:
        try:
            products = _generate_via_groq(client, categories, count_per_category)
            if products:
                return products, False
        except Exception:
            pass  # fall through to offline generation

    return _generate_fallback(categories, count_per_category), True
