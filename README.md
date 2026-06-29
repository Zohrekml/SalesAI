# AI Sales Assistant — Telegram Bot

A multi-tenant Telegram sales assistant. Each shop gets its own catalog, FAQs, and tone of voice, and talks to customers in one of two modes:

- **Consultation** (`?start=<shop_slug>`): asks about the customer's needs/budget and recommends a matching product.
- **Sales** (`?start=<shop_slug>__<product_slug>`): pitches one specific product, handles objections, and hands out a tracked purchase link.

Shop owners self-register and manage their catalog, FAQs, and bot personality through a Next.js admin panel; the bot itself is a single Telegram application shared by every shop, routed by the `/start` payload.

## Architecture

- **Telegram bot** (`python-telegram-bot`) — entry point for customers (`app/bot/`).
- **FastAPI backend** (`app/main.py`, `app/api/`) — admin auth, shop/product/FAQ CRUD, Excel import, image uploads, and the `/r/{event_id}` purchase-click redirect/tracker.
- **LangGraph orchestrator** (`app/orchestrator/`) — a graph that classifies intent each turn and fans out into parallel retrieval branches (vector search, SQL filters, shop-info lookup) before generating a reply. See `langgraph.json` / `scripts/visualize_graph.py` to render the graph.
- **Postgres + pgvector** — durable storage for shops, products, FAQs, conversations, messages, and events; embeddings power semantic product/FAQ search.
- **Redis** — short-lived cache for per-shop prompt config (`ShopConfigCache`) and per-conversation agent state (`RedisStateStore`), invalidated on admin edits; Postgres remains the source of truth.
- **Admin panel** (`admin-panel/`, Next.js) — shop owner dashboard: products, FAQs, business info/personality, Excel bulk upload, conversation reports.
- **Arvan S3-compatible storage** — product/shop image uploads (`app/core/storage.py`).

## Project structure

```
app/
  ai/            # LLM client, prompts, embeddings, deterministic "tool" functions
  api/           # FastAPI routers: auth, shop, products, faqs, uploads, reports, conversations
  bot/           # Telegram handlers and client
  core/          # catalog/search, conversation flow, Redis client, caches, storage, security
  db/            # SQLAlchemy models and session setup
  orchestrator/  # LangGraph state machine (intent analysis, retrieval fan-out, reply generation)
  seed/          # sample shop/product/FAQ seed data
alembic/         # database migrations
admin-panel/     # Next.js dashboard for shop owners
scripts/         # run_bot.py, create_shop.py, visualize_graph.py
```

## Prerequisites
- Docker Desktop
- Python 3.11+
- Node.js 20+ (for the admin panel)
- An OpenAI API key
- A bot token from @BotFather

## Setup & run

### 1. Backend + bot

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env          # fill in OPENAI_API_KEY and TELEGRAM_BOT_TOKEN at least

docker-compose up -d            # starts Postgres (with pgvector) and Redis
alembic upgrade head            # create tables

python -m app.seed.seed_data    # optional: sample shop + products, prints test links

python scripts\run_bot.py       # runs the bot (long polling)
```

To enable the admin API and the tracked purchase-link redirect (`/r/{event_id}`), run in a separate terminal:

```bash
uvicorn app.main:app --reload
```

Need a shop without going through the seed script? Use:

```bash
python scripts\create_shop.py --slug my-shop --name "My Shop" --email owner@example.com --password "Sample@12345"
```

### 2. Admin panel

```bash
cd admin-panel
npm install
copy .env.local.example .env.local   # set BACKEND_URL to your FastAPI URL (default http://localhost:8000)
npm run dev
```

Open `http://localhost:3000`, register a new shop (or log in with one created above), and manage products/FAQs/settings.

### 3. Inspect the orchestrator graph (optional)

```bash
python scripts\visualize_graph.py    # writes scripts/graph.png
```

## Environment variables

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | LLM + embeddings provider |
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `DATABASE_URL` | Postgres connection string |
| `REDIS_URL` | Redis connection string |
| `PUBLIC_BASE_URL` | Base URL used to build tracked purchase links (`/r/{event_id}`) |
| `CHAT_MODEL` / `EMBEDDING_MODEL` | OpenAI model names |
| `JWT_SECRET_KEY` | Signs admin-panel auth tokens — set a long random value |
| `ARVAN_*` | Arvan Cloud S3-compatible storage for image uploads |
| `LANGSMITH_API_KEY` | Optional, for LangSmith tracing of the orchestrator |

## Trying it out
1. Open the links printed by the seed script (or your own shop's link) with your bot's username on Telegram.
2. In consultation mode, describe a need/budget over a few messages and check that the bot recommends a relevant product.
3. In sales mode, raise a price objection (e.g. "it's too expensive") and check the bot's response.
4. Click the purchase link the bot sends — it should redirect to the real product URL via `/r/{event_id}`.
5. Inspect the `messages` and `events` tables in Postgres to confirm conversation history and events (`product_view`, `faq_asked`, `purchase_click`, ...) are being recorded.

## Notes
- A single Telegram bot serves every shop; the `/start` payload determines which shop (and optionally product) the conversation is for.
- Shop owners can self-register via the admin panel (`POST /api/auth/register`) instead of editing seed data — `app/seed/seed_data.py` and `scripts/create_shop.py` remain useful for local testing/demo data.
