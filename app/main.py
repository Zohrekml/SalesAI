import html
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api import (
    auth,
    conversations,
    faqs,
    platform,
    playground,
    products,
    public,
    reports,
    shop,
    uploads,
    usage,
    widget,
)
from app.config import settings
from app.core.checkout import verify_checkout
from app.core.origins import is_origin_allowed
from app.db.base import SessionLocal, get_session
from app.db.models import (
    ChannelIdentity,
    ChannelType,
    Conversation,
    Event,
    EventType,
    Product,
    Shop,
    ShopChannel,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Sales Assistant")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(auth.router)
app.include_router(shop.router)
app.include_router(products.router)
app.include_router(faqs.router)
app.include_router(reports.router)
app.include_router(usage.router)
app.include_router(uploads.router)
app.include_router(conversations.router)
app.include_router(playground.router)
app.include_router(widget.router)
app.include_router(platform.router)
app.include_router(public.router)


def _widget_shop_origins(slug: str) -> list[str] | None:
    with SessionLocal() as session:
        shop = session.scalar(select(Shop).where(Shop.slug == slug))
        if shop is None:
            return None
        channel = session.scalar(
            select(ShopChannel).where(
                ShopChannel.shop_id == shop.id, ShopChannel.channel == ChannelType.web
            )
        )
        if channel is None or not channel.is_active:
            return []
        return list(channel.allowed_origins or [])


@app.middleware("http")
async def widget_origin_guard(request: Request, call_next):
    """Allows the widget API only from the embed page itself or from origins the shop owner
    explicitly listed. Preflights from unknown origins get no CORS headers."""
    if not request.url.path.startswith("/api/widget/"):
        return await call_next(request)

    origin = request.headers.get("origin")
    allowed = True
    if origin:
        # Use scope["path"] (already percent-decoded once by the server) and no extra unquote,
        # so the middleware resolves the same shop slug as the router does.
        parts = request.scope.get("path", "").split("/")
        slug = parts[3] if len(parts) > 3 else ""
        origins = await run_in_threadpool(_widget_shop_origins, slug)
        allowed = origins is not None and is_origin_allowed(
            origin, settings.public_base_url, origins
        )
        if not allowed and request.method != "OPTIONS":
            return JSONResponse(
                {"detail": "این دامنه اجازهٔ استفاده از ویجت را ندارد."},
                status_code=403,
            )

    response = Response(status_code=204) if request.method == "OPTIONS" else await call_next(request)

    if origin and allowed:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Visitor-Token"
        response.headers["Vary"] = "Origin"
    return response


def _embed_message_page(message: str, status_code: int) -> HTMLResponse:
    """Small friendly page for iframes when the widget is unavailable (instead of raw JSON)."""
    body = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body {{ font-family: Tahoma, "Segoe UI", sans-serif; background: #f8fafc; color: #111827;
         display: flex; align-items: center; justify-content: center; height: 100vh;
         margin: 0; padding: 24px; text-align: center; }}
</style>
</head>
<body><p>{html.escape(message)}</p></body>
</html>"""
    return HTMLResponse(body, status_code=status_code)


@app.get("/embed/{shop_slug}", include_in_schema=False)
def embed_page(shop_slug: str, db: Session = Depends(get_session)):
    shop = db.scalar(select(Shop).where(Shop.slug == shop_slug))
    if shop is None:
        return _embed_message_page("فروشگاه پیدا نشد.", 404)

    channel = db.scalar(
        select(ShopChannel).where(
            ShopChannel.shop_id == shop.id, ShopChannel.channel == ChannelType.web
        )
    )
    if channel is not None and not channel.is_active:
        return _embed_message_page("ویجت این فروشگاه غیرفعال است.", 403)

    origins = list(channel.allowed_origins or []) if channel else []
    # Deny-by-default: until the owner registers explicit origins, only the embed page's own
    # origin may frame it. This keeps the allowlist UI truthful instead of silently allowing
    # every website to embed the widget (which would also spend the shop's quota).
    frame_ancestors = "'self' " + " ".join(origins) if origins else "'self'"
    return FileResponse(
        STATIC_DIR / "widget.html",
        headers={
            "Content-Security-Policy": f"frame-ancestors {frame_ancestors}",
            "Cache-Control": "no-store",
        },
    )


@app.get("/widget.js", include_in_schema=False)
def widget_loader():
    return FileResponse(
        STATIC_DIR / "widget.js",
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=300"},
    )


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


@app.get("/r/p/{product_id}", include_in_schema=False)
def redirect_product_checkout(
    product_id: int,
    c: int | None = None,
    t: str | None = None,
    db: Session = Depends(get_session),
):
    """Checkout link for products rendered as cards (e.g. the website widget). The event is
    created on click — not when the card is shown — so merely displaying suggestions does not
    inflate the shop's reports. Recording a click requires the signed token minted together
    with the product card (`t`), so third parties cannot fabricate purchase clicks for
    arbitrary product/conversation ids; without a valid token the visitor is still redirected
    to the product's public purchase URL."""
    product = db.get(Product, product_id)
    purchase_url = (product.purchase_url or "").strip() if product is not None else ""
    if product is None or not purchase_url.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=404, detail="لینک نامعتبر است")

    conversation = db.get(Conversation, c) if c is not None else None
    if (
        conversation is not None
        and conversation.shop_id == product.shop_id
        and verify_checkout(product.id, conversation.id, t, settings.jwt_secret_key)
    ):
        channel = "web"
        if conversation.channel_identity_id is not None:
            identity_channel = db.scalar(
                select(ChannelIdentity.channel).where(
                    ChannelIdentity.id == conversation.channel_identity_id
                )
            )
            if identity_channel is not None:
                channel = getattr(identity_channel, "value", str(identity_channel))
        db.add(
            Event(
                shop_id=product.shop_id,
                conversation_id=conversation.id,
                type=EventType.purchase_click,
                metadata_={
                    "product_id": product.id,
                    "clicked": True,
                    "clicked_at": datetime.now(timezone.utc).isoformat(),
                    "channel": channel,
                },
                redirect_url=purchase_url,
            )
        )
        db.commit()

    return RedirectResponse(url=purchase_url, status_code=302)
