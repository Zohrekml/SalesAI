from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Product

PAGE_SIZE = 3

WIRELESS_KEYWORDS = ("بی‌سیم", "بی سیم", "وایرلس", "بلوتوث", "بلوتوثی")
WIRED_KEYWORDS = ("سیمی", "باسیم", "با سیم")


def filter_by_connectivity(products: list[Product], query: str) -> list[Product]:
    """Keeps only products that explicitly confirm a wired/wireless preference stated in `query`
    (e.g. a "بی‌سیم ارزون‌تر" request must never surface a product whose own description says
    "سیمی" — or one that says nothing about it either way). The system prompt only catches
    *category* mismatches (headphone vs. airpod) — it has no way to know a same-category product
    fails on this attribute, and leaving an unconfirmed product in as a "match" risks the model
    inventing details about it (e.g. calling an undocumented product "wired") to justify the
    pitch, so anything not explicitly confirmed is excluded rather than passed through."""
    wants_wireless = any(k in query for k in WIRELESS_KEYWORDS)
    wants_wired = any(k in query for k in WIRED_KEYWORDS)
    if not wants_wireless and not wants_wired:
        return products

    def matches(product: Product) -> bool:
        text = f"{product.title} {product.description}"
        if wants_wireless:
            return any(k in text for k in WIRELESS_KEYWORDS)
        return any(k in text for k in WIRED_KEYWORDS)

    return [p for p in products if matches(p)]


def format_product(product: Product) -> str:
    lines = [
        f"محصول: {product.title}",
        f"قیمت: {int(product.price):,} تومان",
        f"توضیحات: {product.description}",
    ]
    for key, value in (product.attributes or {}).items():
        lines.append(f"{key}: {value}")
    return "\n".join(lines)


def find_named_products(products: list[Product], text: str) -> list[Product]:
    """Deterministic exact-name match, used to pin the conversation to the product(s) the
    customer is actually naming instead of letting embedding similarity drift to a
    related-but-wrong neighbor (e.g. "هدفون" matching "ایرپاد" because both are wireless audio
    gear). Returns every match, not just a single one, so a request naming multiple products at
    once (e.g. "عکس این دو تا رو بفرست" after the bot named both by title) can be resolved too.

    Tries the full title as a substring first (handles a product named verbatim). Otherwise
    matches on a "distinctive" word (3+ chars, appearing in exactly one candidate's title) so a
    generic word shared by several titles (e.g. "هدفون" in four different headphone models)
    doesn't make every mention of a specific model (e.g. "DJ-50") look ambiguous."""
    exact = [product for product in products if product.title in text]
    if exact:
        return exact

    word_counts: dict[str, int] = {}
    for product in products:
        for word in {w for w in product.title.split() if len(w) >= 3}:
            word_counts[word] = word_counts.get(word, 0) + 1

    return [
        product
        for product in products
        if any(
            word_counts[word] == 1 and word in text
            for word in set(product.title.split())
            if len(word) >= 3
        )
    ]


def find_named_product(products: list[Product], text: str) -> Product | None:
    """Single-match wrapper around find_named_products — used everywhere the conversation needs
    to pin to exactly one product, where an ambiguous (0 or 2+ match) result must fall back to
    other resolution strategies rather than guessing."""
    matches = find_named_products(products, text)
    return matches[0] if len(matches) == 1 else None


def find_pitched_product(products: list[Product], text: str) -> Product | None:
    """Figures out which candidate a *generated reply* is actually recommending, when several
    were handed to the model as context (e.g. comparing two headphones). A reply that pitches one
    product while only naming another for comparison ("X is 100,000 cheaper than Y") can make
    find_named_product's word-matching pick the wrong one — a descriptive word from the
    comparison target (e.g. "روگوشی") can appear earlier in the sentence than the actual subject.
    The price is a far more reliable signal: it's an exact number that essentially never
    coincides between products, so check that first."""
    price_matches = [product for product in products if f"{int(product.price):,}" in text]
    if len(price_matches) == 1:
        return price_matches[0]
    return find_named_product(products, text)


def find_product_by_keyword(session: Session, shop_id: int, text: str) -> Product | None:
    products = session.scalars(select(Product).where(Product.shop_id == shop_id)).all()
    return find_named_product(products, text)


def list_products_by_ids(session: Session, shop_id: int, ids: list[int]) -> list[Product]:
    if not ids:
        return []
    products = session.scalars(
        select(Product).where(Product.shop_id == shop_id, Product.id.in_(ids))
    ).all()
    order = {product_id: index for index, product_id in enumerate(ids)}
    return sorted(products, key=lambda p: order[p.id])


def list_products_in_category(session: Session, shop_id: int, category: str) -> list[Product]:
    return session.scalars(
        select(Product)
        .where(Product.shop_id == shop_id, Product.category == category)
        .order_by(Product.id)
    ).all()


def list_similar_products(
    session: Session, shop_id: int, product: Product, limit: int = 5
) -> list[Product]:
    """Finds other products actually similar to this one, by embedding distance rather than the
    `category` field — many shops leave most products under a single catch-all category (e.g.
    "سایر"), which would otherwise mix headphones in with phone cables and cases as "siblings"."""
    if product.embedding is None:
        return [p for p in list_products_in_category(session, shop_id, product.category) if p.id != product.id]
    return session.scalars(
        select(Product)
        .where(
            Product.shop_id == shop_id,
            Product.id != product.id,
            Product.embedding.isnot(None),
        )
        .order_by(Product.embedding.cosine_distance(product.embedding))
        .limit(limit)
    ).all()


def list_categories(session: Session, shop_id: int) -> list[str]:
    rows = session.scalars(
        select(Product.category)
        .where(Product.shop_id == shop_id)
        .distinct()
        .order_by(Product.category)
    ).all()
    return list(rows)


def list_products_page(
    session: Session, shop_id: int, category: str, offset: int, limit: int = PAGE_SIZE
) -> tuple[list[Product], bool]:
    products = session.scalars(
        select(Product)
        .where(Product.shop_id == shop_id, Product.category == category)
        .order_by(Product.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    has_more = len(products) > limit
    return products[:limit], has_more
