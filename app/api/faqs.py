from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.embeddings import embed_text
from app.api.deps import get_current_shop
from app.core.excel import build_template_xlsx, read_rows
from app.core.plans import effective_plan
from app.db.base import get_session
from app.db.models import Faq, Shop

router = APIRouter(prefix="/api/faqs", tags=["faqs"])

FAQ_COLUMN_ALIASES = {
    "question": ["سوال", "question"],
    "answer": ["پاسخ", "جواب", "answer"],
}


class FaqIn(BaseModel):
    question: str
    answer: str


class FaqOut(FaqIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class FaqBulkResult(BaseModel):
    created: int
    skipped: int


@router.get("/template")
def download_template():
    content = build_template_xlsx(
        ["سوال", "پاسخ"],
        ["ساعت کاری شما چیست؟", "شنبه تا چهارشنبه از ۹ تا ۱۸"],
    )
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=faq-template.xlsx"},
    )


def _faq_count(db: Session, shop_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Faq).where(Faq.shop_id == shop_id)) or 0


def _ensure_faq_capacity(shop: Shop, db: Session, adding: int = 1) -> None:
    plan = effective_plan(db, shop)
    if plan.max_faqs and _faq_count(db, shop.id) + adding > plan.max_faqs:
        raise HTTPException(
            status_code=403,
            detail=(
                f"سقف تعداد سوالات متداول پلن «{plan.label}» ({plan.max_faqs} سوال) پر شده است؛ "
                "برای افزودن بیشتر، پلن را ارتقا دهید."
            ),
        )


@router.post("/bulk", response_model=FaqBulkResult)
async def bulk_upload(
    file: UploadFile, shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)
):
    content = await file.read()
    rows = read_rows(content, FAQ_COLUMN_ALIASES)

    plan = effective_plan(db, shop)
    remaining = (
        max(plan.max_faqs - _faq_count(db, shop.id), 0) if plan.max_faqs else None
    )
    created = 0
    skipped = 0
    for row in rows:
        question = row.get("question", "").strip()
        answer = row.get("answer", "").strip()
        if not question or not answer or (remaining is not None and remaining <= 0):
            skipped += 1
            continue
        embedding = embed_text(f"{question}\n{answer}")
        db.add(Faq(shop_id=shop.id, question=question, answer=answer, embedding=embedding))
        created += 1
        if remaining is not None:
            remaining -= 1
    db.commit()
    return FaqBulkResult(created=created, skipped=skipped)


@router.get("", response_model=list[FaqOut])
def list_faqs(shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)):
    return db.scalars(select(Faq).where(Faq.shop_id == shop.id)).all()


@router.post("", response_model=FaqOut, status_code=201)
def create_faq(
    payload: FaqIn, shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)
):
    _ensure_faq_capacity(shop, db)
    embedding = embed_text(f"{payload.question}\n{payload.answer}")
    faq = Faq(shop_id=shop.id, embedding=embedding, **payload.model_dump())
    db.add(faq)
    db.commit()
    db.refresh(faq)
    return faq


@router.patch("/{faq_id}", response_model=FaqOut)
def update_faq(
    faq_id: int,
    payload: FaqIn,
    shop: Shop = Depends(get_current_shop),
    db: Session = Depends(get_session),
):
    faq = db.get(Faq, faq_id)
    if faq is None or faq.shop_id != shop.id:
        raise HTTPException(status_code=404, detail="سوال یافت نشد")

    faq.question = payload.question
    faq.answer = payload.answer
    faq.embedding = embed_text(f"{payload.question}\n{payload.answer}")

    db.add(faq)
    db.commit()
    db.refresh(faq)
    return faq


@router.delete("/{faq_id}", status_code=204)
def delete_faq(
    faq_id: int, shop: Shop = Depends(get_current_shop), db: Session = Depends(get_session)
):
    faq = db.get(Faq, faq_id)
    if faq is None or faq.shop_id != shop.id:
        raise HTTPException(status_code=404, detail="سوال یافت نشد")
    db.delete(faq)
    db.commit()
