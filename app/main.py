from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import auth, conversations, faqs, products, reports, shop, uploads
from app.db.base import SessionLocal
from app.db.models import Event

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Sales Assistant")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(auth.router)
app.include_router(shop.router)
app.include_router(products.router)
app.include_router(faqs.router)
app.include_router(reports.router)
app.include_router(uploads.router)
app.include_router(conversations.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/r/{event_id}")
def redirect_purchase_click(event_id: int):
    session = SessionLocal()
    try:
        event = session.get(Event, event_id)
        if event is None or not event.redirect_url:
            raise HTTPException(status_code=404, detail="لینک نامعتبر است")

        metadata = dict(event.metadata_ or {})
        metadata["clicked"] = True
        metadata["clicked_at"] = datetime.now(timezone.utc).isoformat()
        event.metadata_ = metadata
        session.add(event)
        session.commit()

        return RedirectResponse(url=event.redirect_url, status_code=302)
    finally:
        session.close()
