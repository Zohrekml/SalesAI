import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import embed_text
from app.api.deps import get_current_shop
from app.core.excel import build_template_xlsx, read_rows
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

    created = 0
    skipped = 0
    for row in rows:
        title = row.get("title", "").strip()
        price_text = row.get("price", "").strip()
        if not title or not price_text:
            skipped += 1
            continue
        try:
            price = float(price_text)
        except ValueError:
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
                purchase_url=row.get("purchase_url", ""),
                image_url=row.get("image_url") or None,
                tags=tags,
                embedding=embedding,
            )
        )
        created += 1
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
    embedding = embed_text(f"{payload.title}\n{payload.description}")
    data = payload.model_dump()
    data["slug"] = data["slug"] or slugify(payload.title)
    product = Product(shop_id=shop.id, embedding=embedding, **data)
    db.add(product)
    db.commit()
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

    data = payload.model_dump()
    data["slug"] = data["slug"] or product.slug
    for field, value in data.items():
        setattr(product, field, value)
    product.embedding = embed_text(f"{payload.title}\n{payload.description}")

    db.add(product)
    db.commit()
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
