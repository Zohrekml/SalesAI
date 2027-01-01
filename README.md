# AI Sales Assistant — Telegram Bot + Website Widget

A multi-tenant sales assistant. Each shop gets its own catalog, FAQs, tone of voice, and plan, and talks to customers on **Telegram** and through an embeddable **website chat widget** in one of two modes:

- **Consultation** (`?start=<shop_slug>`): asks about the customer's needs/budget and recommends a matching product.
- **Sales** (`?start=<shop_slug>__<product_slug>`): pitches one specific product, handles objections, and hands out a tracked purchase link.

Shop owners self-register and manage their catalog, FAQs, bot personality, and website widget through a Next.js admin panel. A public landing page and pricing page with a lead-capture form sit in front of it, and a separate platform-admin panel lets the operator manage shops, plans/prices, leads and subscriptions. A single Telegram bot and a shared channel-neutral `ChatService` serve every shop; the `/start` payload (Telegram) or shop slug (widget) routes each conversation.

## Architecture

- **Channel-neutral chat core** (`app/core/chat.py`) — resolves visitor identities (`EndUser` + per-shop `ChannelIdentity`), opens conversations, runs turns through the orchestrator, and enforces plan quotas (`app/core/quota.py`, `app/core/plans.py`) with token accounting (`app/ai/usage.py`).
- **Telegram bot** (`python-telegram-bot`) — entry point for Telegram customers (`app/bot/`).
- **Bale bot (Iranian messenger)** (`app/bot/bale.py`, `scripts/run_bale_bot.py`) — Bale's Bot API is based on Telegram's (`https://tapi.bale.ai/bot<token>/METHOD`), so a small httpx client long-polls `getUpdates` and feeds updates into the same shared handlers through lightweight python-telegram-bot-compatible shims; only the channel differs (`ChannelType.bale`, selected with a context variable so Telegram keeps its default). The same shop deep-link code works on Bale: `https://ble.ir/<bale_bot_username>?start=<telegram_code>`. Create a bot with `@botfather` inside Bale, set `BALE_BOT_TOKEN` (and optionally `BALE_BOT_USERNAME`), then run `python scripts\run_bale_bot.py`. Both messengers can run side by side, and conversations/usage from Bale are stored with channel `bale` (shown as «بله» in the panels).
- **Website widget** — `GET /embed/{shop_slug}` (embeddable chat page), `/widget.js` (loader snippet), and `/api/widget/{shop_slug}/session`, `/message`, `/stream` (SSE progressive replies), `/new` (fresh conversation for the header "new chat" button) and `/config` (public appearance for the launcher). `widget.js` renders a Shadow-DOM launcher bubble (sparkle icon, per-shop color and bottom-left/right position from `ShopChannel.config`, overridable with `data-color`/`data-position`) that lazily opens an iframe panel; the embed page shows the shop name/logo, quick-reply chips from `starter_messages`, product cards, an expand toggle and a close button that message the host page. Appearance (`widget_color`, `widget_position`) is edited in the panel's **ویجت سایت** tab via `PUT /api/shop/channels/web`. The embed page is denied from being framed until the owner adds allowed origins (`ShopChannel.allowed_origins`, CSP `frame-ancestors`). Visitor identity is a signed, shop-bound token returned by `/session` and sent back in `X-Visitor-Token` (cookie fallback), so embedded chat keeps working even where third-party cookies are blocked.
- **FastAPI backend** (`app/main.py`, `app/api/`) — admin auth, shop/product/FAQ CRUD, Excel import, image uploads, web-channel config (`/api/shop/channels/web`), usage reporting (`/api/usage`), and purchase-click redirects (`/r/{event_id}` for Telegram links, `/r/p/{product_id}` for widget product cards; widget clicks are only recorded with a signed checkout token).
- **LangGraph orchestrator** (`app/orchestrator/`) — classifies intent each turn and fans out into parallel retrieval branches (vector search, SQL filters, shop-info lookup) before generating a reply. See `langgraph.json` / `scripts/visualize_graph.py`.
- **Postgres + pgvector** — durable storage: shops, products, FAQs, end users, channel identities, shop channels, conversations, messages, events, and usage records.
- **Redis** — per-minute, per-shop rate limit and admission counters; short-lived cache for per-shop prompt config (`ShopConfigCache`) and per-conversation agent state (`RedisStateStore`, keyed `state:{shop_id}:{conversation_id}`). Redis failures fail open for quota/state so a cache outage cannot take chat down; Postgres remains the source of truth.
- **LLM resilience & cost control** (`app/ai/llm.py`, `app/ai/breaker.py`, `app/ai/pricing.py`) — each completion walks a provider chain (primary → optional fallback via `LLM_FALLBACK_BASE_URL`), with per-request timeout, `LLM_MAX_TOKENS` reply ceiling, and a shared half-open circuit breaker (auth/quota/rate-limit/timeout/5xx trip it; bad-request 4xx do not). Every turn's tokens (chat + estimated embeddings) are converted to Toman and stored on `usage_records.cost_toman`; a conversation is rolled into a fresh one on the same identity/mode/product after `MAX_TURNS_PER_CONVERSATION` turns or `MAX_COST_PER_CONVERSATION_TOMAN`.
- **Streaming answers (SSE)** — `app/ai/streaming.py` installs a context-local delta sink for the duration of a turn; the generation nodes' `complete()` calls then stream tokens through the same failover/timeout/breaker chain and push each delta to the sink, while internal calls (intent classification, conversation summarization) pass `allow_stream=False` so their raw output is never shown. `POST /api/widget/{shop_slug}/stream` and `POST /api/playground/stream` emit `event: delta` chunks followed by one `event: done` (same payload as `/message`) or `event: error`. Failover only happens before the first token (switching mid-stream would duplicate text); when a provider does not report usage on a stream, token usage is estimated so metering still works. The widget UI and the admin playground render replies progressively; the non-streaming `/message` endpoints remain available (and are used by the Telegram bot).
- **Long-conversation memory** — the orchestrator keeps a running summary in `Conversation.state`/Redis. Once more than `SUMMARY_TRIGGER_MESSAGES` messages are not yet summarized, all but the newest `SUMMARY_KEEP_RECENT` are folded into the summary with one LLM call (`allow_stream=False`, metered like any other call); the summary is injected as a leading system message on later turns. Failed summarization keeps the previous summary and never fails the customer's turn.
- **Admin panel** (`admin-panel/`, Next.js) — public landing page (`/`) and pricing/lead page (`/pricing`); the shop-owner dashboard (`/dashboard`) with usage/quota/cost card and subscription end date, products, FAQs, business info/personality, Excel bulk upload, "ویجت سایت" settings tab, an **آزمایشگاه (Playground)** page for owners to message their own assistant and inspect the extracted state/filters/products/cost of each turn (excluded from customer reports, still counted against quota), and conversation reports (Telegram + website visitors). `/platform` is a separate platform-admin panel (own login/cookie) for shops, plans, leads and manual subscription activation/cancellation.
- **Onboarding wizard** (`/onboarding`, `components/onboarding/OnboardingWizard.tsx`) — after registering, a new shop is sent to a 4-step wizard: business info (name/description/categories/support → `PATCH /api/shop`), channels (Telegram deep link + website widget snippet), first products/FAQs (reuses the product/FAQ dialogs and respects plan caps), and a summary that completes onboarding (`POST /api/shop/onboarding/complete`). The dashboard redirects incomplete shops back to the wizard; owners can skip and finish later, and revisit the wizard from the sidebar. `shops.onboarding_completed_at` records completion.
- **Telegram deep links** — because Telegram only allows `A-Z a-z 0-9 _ -` in `?start=` parameters, every shop gets a random 10-char hex `telegram_code` (generated at registration or lazily at `GET /api/shop/channels/telegram`) and the wizard shows `https://t.me/<bot_username>?start=<code>`. `resolve_start_payload` accepts either the code or the legacy slug (`code__product_slug` also works for sales links). The bot username comes from `TELEGRAM_BOT_USERNAME` when set, otherwise one `getMe` call cached in Redis. When `BALE_BOT_USERNAME` is set, the same channel endpoint also returns `bale_bot_username` and `bale_start_link` (`https://ble.ir/<username>?start=<code>`), and the onboarding wizard shows a Bale card next to the Telegram card.
- **Plans, subscriptions & leads** (`app/api/public.py`, `app/api/platform.py`, `app/core/plans.py`) — sellable plans are stored in the `plans` table (monthly price, 3/12-month discounts, turns/rate limits, product/FAQ caps) and exposed publicly via `GET /api/public/plans`. Pricing-page requests are stored as leads (`POST /api/public/leads`, per-IP rate limited, optional Telegram notification) and followed up in the platform panel. A subscription copies every plan limit at activation time (`subscriptions`), so later plan edits don't change what a shop already bought; `effective_plan()` resolves the active subscription first, then falls back to free for shops that ever had a subscription (expired/cancelled), else the legacy `shops.plan` column. Product/FAQ creation and bulk uploads enforce the effective plan's `max_products`/`max_faqs` (`0` = unlimited).
- **Arvan S3-compatible storage** — product/shop image uploads (`app/core/storage.py`).

## Project structure

```
app/
  ai/            # LLM client, prompts, embeddings, deterministic "tool" functions, usage meter
  api/           # FastAPI routers: auth, shop, products, faqs, uploads, reports, usage, widget, conversations, public, platform
  bot/           # Shared bot handlers (/start, /newchat, /history, /usage, catalog callbacks), Telegram client and Bale adapter
  core/          # chat service, quota/plans/subscriptions, origins/visitor/checkout signing, catalog/search, caches, storage, security
  db/            # SQLAlchemy models and session setup
  orchestrator/  # LangGraph state machine (intent analysis, retrieval fan-out, reply generation)
  seed/          # sample shop/product/FAQ seed data
  static/        # widget.html and widget.js
alembic/         # database migrations (0001–0013)
admin-panel/     # Next.js public site + shop-owner dashboard + platform-admin panel
scripts/         # run_bot.py, run_bale_bot.py, create_shop.py, create_platform_admin.py, visualize_graph.py
tests/           # unit tests + integration tests (Postgres/Redis) + evals/ (Persian quality eval harness)
```

## Prerequisites
- Docker Desktop
- Python 3.11+ (CI uses 3.12)
- Node.js 20+ (for the admin panel)
- An OpenAI API key
- A bot token from @BotFather

## Setup & run

### 1. Backend + bot

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

copy .env.example .env          # fill in the values (see Environment variables)
# Generate a unique JWT secret (required; the app refuses to start with an empty/placeholder value):
python -c "import secrets; print(secrets.token_urlsafe(48))"

docker-compose up -d            # starts Postgres (with pgvector) and Redis
alembic upgrade head            # applies migrations 0001–0013

python -m app.seed.seed_data    # optional: sample shop + products, prints test links
python scripts\create_platform_admin.py --username admin --password "YourStrongPass123"  # platform panel login
python scripts\run_bot.py       # runs the Telegram bot (long polling)
python scripts\run_bale_bot.py  # optional: runs the Bale bot (needs BALE_BOT_TOKEN from @botfather in Bale)
```

Run the HTTP API in a separate terminal (use the port from `PUBLIC_BASE_URL`; the default is 8000):

```powershell
uvicorn app.main:app --reload --port 8000
```

Need a shop without going through the seed script? Use:

```powershell
python scripts\create_shop.py --slug my-shop --name "My Shop" --email owner@example.com --password "Sample@12345"
```

> Upgrading an existing database? Migrations `0008`–`0010` deduplicate product slugs, add channel identities and backfill existing Telegram conversations, and add usage records + shop plans (`free` by default). Migration `0011` adds `usage_records.cost_toman` / `embedding_tokens` and `channel_identities.active_conversation_id` (existing rows default to zero cost; no backfill needed). Migration `0012` adds `platform_admins`, `plans` (seeded with free/standard/pro), `subscriptions` and `leads`; existing shops keep working on their legacy `shops.plan` until they get a subscription. Migration `0013` adds `shops.telegram_code` (unique ASCII deep-link code; existing shops get one backfilled) and `shops.onboarding_completed_at` (existing shops are backfilled as already onboarded so they are not forced through the wizard; newly registered shops start incomplete). `alembic/env.py` reads the app settings, so `JWT_SECRET_KEY` must be set before running migrations. On deploy the Redis state key changes from `state:{shop}:{telegram_user_id}` to `state:{shop}:{conversation_id}`; old keys expire via their 24h TTL and the orchestrator rehydrates from `Conversation.state`.

### 2. Admin panel

```powershell
cd admin-panel
npm install
copy .env.local.example .env.local   # set BACKEND_URL to your FastAPI URL (default http://localhost:8000)
npm run dev
```

Open `http://localhost:3000` for the public landing page, `http://localhost:3000/pricing` for plans and the purchase/consultation request form, and `http://localhost:3000/register` to create a shop (or log in with one created above). After registration the owner is taken to the `/onboarding` wizard (business info → Telegram link & widget snippet → first products/FAQs → finish). The owner panel lives at `/dashboard` and manages products/FAQs/settings — including the **ویجت سایت** tab for the website widget. The platform-admin panel is at `http://localhost:3000/platform/login` (create an account with `scripts\create_platform_admin.py`); it is served by the same Next.js app and proxies `/api/platform/*` with a separate httpOnly `platform_session` cookie (12h), so shop tokens and platform tokens are not interchangeable.

### 3. Inspect the orchestrator graph (optional)

```powershell
python scripts\visualize_graph.py    # writes scripts/graph.png
```

## Website widget

1. In the admin panel, open **تنظیمات → ویجت سایت**, keep the widget enabled, and add the site origin(s) that may embed it (e.g. `https://shop.example.com`, no path/query). Until at least one origin is saved, `/embed/{shop_slug}` can only be opened directly (preview) and cannot be framed by other sites. In the same tab pick the **widget color** (default terracotta `#c05a2e`, presets or any `#RRGGBB`) and **position** (bottom-right by default, or bottom-left).
2. Copy the snippet shown in the panel and paste it before `</body>` (or load it with `next/script` etc.):
   ```html
   <script src="https://your-api-host/widget.js" data-shop="your-shop-slug"></script>
   ```
   Optional per-install overrides: `data-color="#1f4e5a"` and `data-position="left"` (otherwise the shop's saved appearance applies).
3. The launcher (bottom corner bubble, Sparkle icon) fetches `GET /api/widget/{shop_slug}/config` (only from allowed origins; unknown origins get `403` and the launcher keeps defaults) and opens an iframe pointing at `/embed/{shop_slug}` on first click. The panel has a header with the shop logo/name and online status, a **new chat** button (`POST /api/widget/{shop_slug}/new`), an expand toggle, a close button (mobile shows the panel full-screen), greeting text, quick-reply chips from the shop's `starter_messages`, streamed replies and product cards. Requests from unknown browser origins to the widget API are rejected (CORS + origin guard).
4. The iframe posts `salesassistant:close` / `salesassistant:expand` messages to the host page; `widget.js` also exposes `window.SalesAssistant.open()`, `.close()` and `.toggle()`.
5. Product cards rendered for widget visitors link to `/r/p/{product_id}?c={conversation_id}&t={token}`; clicking records a `purchase_click` event and redirects to the product's `purchase_url` (only `http(s)` URLs are accepted).
6. For local testing on another dev server, add that origin (e.g. `http://localhost:3001`) to the shop's allowed origins and restart nothing — the next launcher request picks up the new appearance.

## Plans & usage limits

Limits are enforced per shop before any LLM call (`app/core/quota.py`). Only customer turns (`UsageRecord.kind == "turn"`) count against the message quota; welcome messages are recorded for token accounting but do not consume it. `turn` rows are written as an atomic reservation before the LLM call and finalized with the reply (deleted if the turn fails), so concurrent requests cannot exceed the plan.

| Plan | Monthly turns | Daily turns | Turns per minute (per shop, Redis) | Max products | Max FAQs |
|---|---|---|---|---|---|
| `free` | 500 | 50 | 8 | 100 | 20 |
| `standard` | 5,000 | 500 | 20 | 1,000 | 100 |
| `pro` | 30,000 | 2,000 | 60 | 5,000 | 300 |

- Default prices (Toman/month): free 0, standard 990,000 (10% off 3 months, 25% off 12), pro 2,990,000 (15% off 3 months, 30% off 12). Plans and prices are editable in the platform panel — the pricing page reads them live from `GET /api/public/plans`.
- To sell a plan, the platform admin opens **فروشگاه‌ها → فعال‌سازی اشتراک**, picks the plan/months/price (and optional note) after receiving payment; activation cancels any previous active subscription and starts a new window from today (30-day months). Limits are copied onto the subscription row at activation, so editing a plan later never changes an existing subscription. Cancelling (or expiry) returns the shop to the free plan. Creating/updating products and FAQs (single or Excel bulk) beyond the effective plan caps returns `403`.
- `GET /api/usage` returns the shop's effective plan, `subscription_ends_at`, month totals (turns + prompt/completion tokens + `cost_toman`), today's turns, remaining turns, per-channel turn counts, and a 14-day series; the admin dashboard shows it in the «مصرف و سهمیه» card.
- **Playground:** `/api/playground/session`, `/api/playground/message`, `/api/playground/stream` (SSE) and `/api/playground/reset` (behind shop auth) let an owner chat with their own assistant from the «آزمایشگاه» page. Playground turns skip the per-minute rate limit (still billed against the shop's daily/monthly quota and cost) and are hidden from customer conversations/reports. Each turn response includes the persisted state (`mode`, `stage`, `intent`, `explore_filters`, `last_suggested_product_ids`), suggested products, tokens and Toman cost.
- **Telegram bot commands:** `/start <shop_slug>[__<product_slug>]`, `/newchat` (fresh conversation), `/history` (pick an earlier conversation to resume via inline buttons), `/usage` (plan, today/month usage and model cost). Resuming sets `ChannelIdentity.active_conversation_id`, which the widget/session and Telegram lookups follow.
- Quota and rate-limit windows use UTC (the DB engine pins the session timezone to UTC).

## Environment variables

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | LLM + embeddings provider |
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_BOT_USERNAME` | Optional @BotFather username without `@` (e.g. `SalesiAssistantBot`), used to build Telegram deep links (`https://t.me/<username>?start=<telegram_code>`) on the onboarding page without a network call. When empty, the API calls Telegram `getMe` once (via `TELEGRAM_PROXY` if set) and caches the username in Redis for an hour |
| `TELEGRAM_PROXY` | Optional HTTP/SOCKS proxy for the bot when `api.telegram.org` is not directly reachable (e.g. `http://127.0.0.1:7890`); SOCKS5 URLs also need `pip install "httpx[socks]"` |
| `BALE_BOT_TOKEN` / `BALE_BOT_USERNAME` | Bale (Iranian messenger) bot token from `@botfather` in Bale and its public username without `@`. Leave the token empty to keep Bale disabled; the username builds `https://ble.ir/<username>?start=<telegram_code>` links on the onboarding page (Bale's Bot API lives at `https://tapi.bale.ai/bot<token>/METHOD` and is Telegram-compatible) |
| `PLATFORM_ADMIN_TELEGRAM_CHAT_ID` | Optional Telegram chat id notified whenever a new lead is submitted from the pricing page (uses the same bot token/proxy; leave empty to disable) |
| `DATABASE_URL` | Postgres connection string |
| `REDIS_URL` | Redis connection string |
| `PUBLIC_BASE_URL` | Public base URL of this API; used for embed links, widget checkout links, and tracked purchase links (`/r/{event_id}`). Must be `https://` in production so widget cookies are `Secure; SameSite=None` |
| `CHAT_MODEL` / `EMBEDDING_MODEL` | OpenAI model names (with Alibaba Model Studio pay-as-you-go: e.g. a DeepSeek chat model + `text-embedding-v4`) |
| `EMBEDDING_DIMENSIONS` | Vector width sent as `dimensions` to the embeddings API (default `1536`, matching the pgvector columns; `0` omits the parameter). `scripts/probe_provider.py` checks whether the configured provider supports chat + 1536-dim embeddings |
| `JWT_SECRET_KEY` | **Required.** Random secret of at least 32 characters (no placeholder/example values); signs admin-panel auth tokens and (via a derived key) visitor/checkout tokens |
| `MAX_MESSAGE_CHARS` | Max customer message length (default `1500`) |
| `MESSAGE_COOLDOWN_SECONDS` | Minimum seconds between two messages from the same visitor (default `2.0`) |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_TOKENS` | Per-request LLM timeout (default `20`s) and reply token ceiling (default `500`); bounds the maximum cost of a single turn |
| `LLM_FALLBACK_BASE_URL` / `LLM_FALLBACK_API_KEY` / `LLM_FALLBACK_MODEL` | Optional second OpenAI-compatible provider that takes over when the primary fails or its circuit breaker is open |
| `BREAKER_FAILURE_THRESHOLD` / `BREAKER_RESET_SECONDS` | Circuit breaker: consecutive provider faults before opening (default `3`) and the open window before a half-open trial (default `30`s) |
| `USD_TOMAN_RATE` / `LLM_INPUT_PRICE_USD_PER_MTOK` / `LLM_OUTPUT_PRICE_USD_PER_MTOK` / `LLM_FALLBACK_*_PRICE_USD_PER_MTOK` / `EMBEDDING_PRICE_USD_PER_MTOK` | Price table used to convert each turn's tokens (chat + estimated embeddings) to Toman; set the fallback prices when a fallback provider is enabled |
| `MAX_TURNS_PER_CONVERSATION` / `MAX_COST_PER_CONVERSATION_TOMAN` | Roll the customer into a fresh conversation (same identity/mode/product) once the current one reaches this many turns (default `20`) or this much recorded model cost (default `3000` Toman) |
| `SUMMARY_TRIGGER_MESSAGES` / `SUMMARY_KEEP_RECENT` / `SUMMARY_MAX_TOKENS` | Conversation summarization: when more than this many messages are unsummarized (default `20`), fold all but the newest `SUMMARY_KEEP_RECENT` (default `6`) into the running summary; the summary call is capped at `SUMMARY_MAX_TOKENS` (default `300`) |
| `ARVAN_*` | Arvan Cloud S3-compatible storage for image uploads |
| `LANGSMITH_API_KEY` | Optional, for LangSmith tracing of the orchestrator |

## Running tests

Unit tests need no services:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Integration tests run against real Postgres (pgvector) and Redis, refuse any database whose name is not `test` / `*_test` / `*-test`, and fail loudly (no silent skips) when `RUN_INTEGRATION=1` but the DB URL or services are missing:

```powershell
docker-compose up -d
$env:RUN_INTEGRATION = "1"
$env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/sales_assistant_test"
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_integration*.py" -v
```

(The suite always uses Redis DB 15 for isolation.) CI (`.github/workflows/ci.yml`) runs unit tests, the Postgres+Redis integration tests, and admin panel typecheck/lint/build.

### Evaluation harness (answer/retrieval quality)

`tests/evals/` complements the tests above by measuring quality on Persian cases (see `tests/evals/README.md`):

```powershell
# Offline deterministic evals (free, no network/DB): price/category extraction + intent parsing
.venv\Scripts\python.exe tests\evals\run_evals.py

# Live evals (costs real LLM/embedding calls; dedicated database required)
$env:RUN_EVALS = "1"
$env:EVAL_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/sales_assistant_eval_test"
.venv\Scripts\python.exe tests\evals\run_evals.py --live
```

The live tier builds a small `eval-shop` fixture (12 products, 2 FAQs), runs 9 retrieval queries (hit@1/hit@3/MRR) and 6 real multi-turn reply scenarios graded by deterministic checks plus an LLM judge. Reports go to `reports/evals/` (gitignored). The offline suite also runs inside the normal unit test suite; the live tier never runs in CI.

## Trying it out
1. Open the links printed by the seed script (or your own shop's link) with your bot's username on Telegram.
2. In consultation mode, describe a need/budget over a few messages and check that the bot recommends a relevant product.
3. In sales mode, raise a price objection (e.g. "it's too expensive") and check the bot's response.
4. Click the purchase link the bot sends — it should redirect to the real product URL via `/r/{event_id}`.
5. Add your site origin in **ویجت سایت**, open `http://localhost:3000`-style preview or embed the snippet on a test page, chat with the widget, and click a product card.
6. Inspect the `messages`, `events`, and `usage_records` tables in Postgres (or the admin dashboard) to confirm history, events (`product_view`, `faq_asked`, `purchase_click`, ...), and usage are recorded.

## Notes
- A single Telegram bot serves every shop; the `/start` payload determines which shop (and optionally product) the conversation is for.
- Shop owners can self-register via the admin panel (`POST /api/auth/register`) instead of editing seed data — `app/seed/seed_data.py` and `scripts/create_shop.py` remain useful for local testing/demo data.
- Product `purchase_url`/`image_url` values must be `http://` or `https://` URLs; duplicate product slugs per shop are rejected with `409`.
