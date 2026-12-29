import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.embeddings import embed_text
from app.api.deps import get_current_shop
from app.core.excel import build_template_xlsx, read_rows
from app.core.plans import effective_plan
from app.db.base import get_session
from app.db.models import Product, Shop

router = APIRouter(prefix="/api/products", tags=["products"])

PRODUCT_COLUMN_ALIASES = {
    "title": ["نام محصول", "title"],
    "price": ["قیمت", "price"],
    "purchase_url": ["لینک محصول", "purchase_url"],
    "image_url": ["لینک تصویر", "image_url"],
    "description": ["توضیحات", "description"],
    "tags": ["برچسب‌ها", "برچسب ها", "tags"],
}


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", title).strip("-").lower()
    suffix = uuid.uuid4().hex[:6]
    return f"{slug}-{suffix}" if slug else suffix


def _is_http_url(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))


def _validate_urls(payload: "ProductIn") -> None:
    """Products are public redirect targets via /r/p/{id} and /r/{event_id}; only plain
    http(s) links are accepted so a product cannot become a `javascript:`/protocol-relative
    open redirect."""
    for field_name in ("purchase_url", "image_url"):
        value = (getattr(payload, field_name) or "").strip()
        if value and not _is_http_url(value):
            raise HTTPException(
                status_code=422,
                detail=f"آدرس «{field_name}» باید با http:// یا https:// شروع شود",
            )


class ProductIn(BaseModel):
    slug: str | None = None
    title: str
    category: str = "سایر"
    description: str = ""
    price: float
    purchase_url: str = ""
    stock: int = 1
    image_url: str | None = None
    attributes: dict[str, str] = {}
    tags: list[str] = []


class ProductOut(ProductIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class ProductBulkResult(BaseModel):
    created: int
    skipped: int


def _product_count(db: Session, shop_id: int) -> int:
    return (
        db.scalar(select(func.count()).select_from(Product).where(Product.shop_id == shop_id))
        or 0
    )


def _product_capacity_error(plan) -> HTTPException:
    return HTTPException(
        status_code=403,
        detail=(
            f"سقف تعداد محصولات پلن «{plan.label}» ({plan.max_products} محصول) پر شده است؛ "
            "برای افزودن محصول بیشتر، پلن را ارتقا دهید."
        ),
    )


@router.get("/template")
def download_template():
    content = build_template_xlsx(
        ["نام محصول", "قیمت", "لینک محصول", "لینک تصویر", "توضیحات", "برچسب‌ها"],
        ["نمونه محصول", "150000", "https://example.com/product", "", "توضیح کوتاه محصول", "جدید, پرفروش"],
    )
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=product-template.xlsx"},
    )


@router.post("/bulk", response_model=ProductBulkResult)
async def bulk_upload(
    file: UploadFile, shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)
):
    content = await file.read()
    rows = read_rows(content, PRODUCT_COLUMN_ALIASES)

    plan = effective_plan(db, shop)
    remaining = (
        max(plan.max_products - _product_count(db, shop.id), 0) if plan.max_products else None
    )
    created = 0
    skipped = 0
    for row in rows:
        title = row.get("title", "").strip()
        price_text = row.get("price", "").strip()
        if not title or not price_text or (remaining is not None and remaining <= 0):
            skipped += 1
            continue
        try:
            price = float(price_text)
        except ValueError:
            skipped += 1
            continue

        purchase_url = row.get("purchase_url", "").strip()
        image_url = row.get("image_url", "").strip()
        if (purchase_url and not _is_http_url(purchase_url)) or (
            image_url and not _is_http_url(image_url)
        ):
            skipped += 1
            continue

        description = row.get("description", "")
        tags = [t.strip() for t in row.get("tags", "").split(",") if t.strip()]
        embedding = embed_text(f"{title}\n{description}")
        db.add(
            Product(
                shop_id=shop.id,
                slug=slugify(title),
                title=title,
                description=description,
                price=price,
                purchase_url=purchase_url,
                image_url=image_url or None,
                tags=tags,
                embedding=embedding,
            )
        )
        created += 1
        if remaining is not None:
            remaining -= 1
    db.commit()
    return ProductBulkResult(created=created, skipped=skipped)


@router.get("", response_model=list[ProductOut])
def list_products(shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)):
    return db.scalars(select(Product).where(Product.shop_id == shop.id)).all()


@router.post("", response_model=ProductOut, status_code=201)
def create_product(
    payload: ProductIn,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    _validate_urls(payload)
    plan = effective_plan(db, shop)
    if plan.max_products and _product_count(db, shop.id) + 1 > plan.max_products:
        raise _product_capacity_error(plan)
    embedding = embed_text(f"{payload.title}\n{payload.description}")
    data = payload.model_dump()
    data["slug"] = data["slug"] or slugify(payload.title)
    product = Product(shop_id=shop.id, embedding=embedding, **data)
    db.add(product)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="این اسلاگ قبلاً برای محصول دیگری استفاده شده است"
        ) from None
    db.refresh(product)
    return product


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    payload: ProductIn,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    product = db.get(Product, product_id)
    if product is None or product.shop_id != shop.id:
        raise HTTPException(status_code=404, detail="محصول یافت نشد")

    _validate_urls(payload)
    data = payload.model_dump()
    data["slug"] = data["slug"] or product.slug
    for field, value in data.items():
        setattr(product, field, value)
    product.embedding = embed_text(f"{payload.title}\n{payload.description}")

    db.add(product)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="این اسلاگ قبلاً برای محصول دیگری استفاده شده است"
        ) from None
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=204)
def delete_product(
    product_id: int,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    product = db.get(Product, product_id)
    if product is None or product.shop_id != shop.id:
        raise HTTPException(status_code=404, detail="محصول یافت نشد")
    db.delete(product)
    db.commit()
