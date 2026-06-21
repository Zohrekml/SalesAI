# دستیار فروش هوشمند تلگرام — MVP

بات تلگرام چندفروشگاهی (multi-tenant) که با RAG روی محصولات و سوالات متداول هر فروشگاه، در دو حالت با مشتری گفتگو می‌کند:

- **حالت مشاوره** (`?start=<shop_slug>`): نیاز و بودجه مشتری را می‌پرسد و محصول مناسب پیشنهاد می‌دهد.
- **حالت فروش** (`?start=<shop_slug>__<product_slug>`): معرفی متقاعدکننده یک محصول خاص، پاسخ به اعتراضات و ارائه لینک خرید ردیابی‌شده.

## پیش‌نیاز
- Docker Desktop
- Python 3.11+
- یک API Key از OpenAI
- یک Bot Token از @BotFather

## نصب و اجرا

```bash
cd sales-assistant-bot
python -m venv .venv
.venv\Scripts\activate          # ویندوز / PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env          # سپس OPENAI_API_KEY و TELEGRAM_BOT_TOKEN را داخلش پر کنید

docker-compose up -d            # بالا آوردن Postgres (با افزونه pgvector)
alembic upgrade head            # ساخت جدول‌ها

python -m app.seed.seed_data    # ساخت فروشگاه و محصولات نمونه + چاپ لینک‌های تست

python scripts\run_bot.py       # اجرای بات (long polling)
```

اگر می‌خواهید لینک خرید ردیابی‌شده (`/r/{event_id}`) هم در دسترس باشد، در یک ترمینال جدا اجرا کنید:

```bash
uvicorn app.main:app --reload
```

## تست
1. لینک‌های چاپ‌شده توسط seed script را با نام کاربری بات خودتان در تلگرام باز کنید.
2. در حالت مشاوره چند پیام درباره نیاز/بودجه بفرستید و ببینید بات محصول مناسب پیشنهاد می‌دهد.
3. در حالت فروش یک اعتراض قیمتی مثل «قیمتش بالاست» بفرستید و پاسخ بات را بررسی کنید.
4. وقتی بات لینک خرید می‌دهد، رویش کلیک کنید؛ باید به آدرس واقعی محصول ریدایرکت شوید.
5. با psql یا هر کلاینت Postgres، جدول‌های `messages` و `events` را بررسی کنید تا تاریخچه گفتگو و رویدادها (`product_view`, `faq_asked`, `purchase_click`) ثبت شده باشند.

## نکات
- فعلاً پنل مدیریت گرافیکی (Next.js) ساخته نشده؛ مدیریت فروشگاه/محصول/FAQ از طریق ویرایش `app/seed/seed_data.py` و اجرای دوباره seed انجام می‌شود.
- برای افزودن فروشگاه دوم، یک رکورد `Shop` با `slug` جدید و محصولات/FAQهای مرتبط اضافه کنید؛ همان یک بات تلگرام، بر اساس payload لینک، فروشگاه را تشخیص می‌دهد.
