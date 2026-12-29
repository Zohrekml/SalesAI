"""Persian evaluation datasets for the sales assistant.

Offline suites (no network/DB) check the deterministic parts of the pipeline on realistic
customer utterances. Live suites (RUN_EVALS=1 + EVAL_DATABASE_URL) run a small synthetic shop
through retrieval and real LLM conversations and grade the replies with a judge rubric.
"""

# ── Offline: price/budget extraction ─────────────────────────────────────────────────────────

PRICE_FILTER_CASES: list[tuple[str, int | None]] = [
    ("زیر ۲ میلیون", 2_000_000),
    ("حداکثر ۵۰۰ هزار تومان", 500_000),
    ("قیمت هر متر ۵۰۰ هزار", 500_000),
    ("هر متر ۵۰۰ هزار تومان", 500_000),
    ("مدل ۵ زیر ۲ میلیون", 2_000_000),
    ("سایز ۴۲", None),
    ("سایز ۴۲ تا ۴۴", None),
    ("سایز ۴۲ تا ۴۴ قیمت ۵۰۰ هزار", 500_000),
    ("بودجه ۱٫۵ میلیون", 1_500_000),
    ("دو میلیون", 2_000_000),
    ("قیمتش ۲۵۰۰۰۰۰ تومنه", 2_500_000),
    ("زیر ۵۰۰", 500_000),
    ("بین ۱ تا ۳ میلیون", 3_000_000),
    ("قیمت ۲,۵۰۰,۰۰۰ تومان", 2_500_000),
    ("۳۰۰تومان", 300_000),
    ("تا ۱۵ میلیون", 15_000_000),
    ("ارزان‌تر از ۸۰۰ هزار", 800_000),
    ("زیر سه میلیون", 3_000_000),
    ("کفش سایز ۴۳ می‌خوام", None),
    ("یه گوشی زیر ده میلیون", 10_000_000),
    ("بودجه‌م ۵ میلیونه", 5_000_000),
    ("بین ۵ تا ۷ میلیون", 7_000_000),
    ("مدل ۱۲۸ گیگ", None),
    ("سلام، چه خبر؟", None),
    ("یه هدفون خوب می‌خوام", None),
]

# ── Offline: category extraction ────────────────────────────────────────────────────────────

CATEGORY_FILTER_CASES: list[tuple[str, list[str], str | None]] = [
    ("یه هندزفری بلوتوثی می‌خوام", ["هدفون", "هندزفری", "ساعت"], "هندزفری"),
    ("کیف زنونه شیک می‌خوام", ["کیف", "کفش"], "کیف"),
    ("ساعت هوشمند با باتری خوب", ["ساعت", "هدفون"], "ساعت"),
    ("چی دارید؟", ["کیف", "کفش"], None),
    ("لپ تاپ سبک برای دانشگاه", ["لپ‌تاپ", "موبایل"], "لپ‌تاپ"),
]

# ── Offline: defensive parsing of the intent classifier's JSON ───────────────────────────────

INTENT_PARSE_CASES: list[dict] = [
    {
        "name": "fenced_json_full",
        "raw": '```json\n{"intent":"buy_intent","mode":"product","stage":"ready_to_buy",'
        '"value_driver":"low_price","objection":"price","target_product_name":"هدفون بی‌سیم سونی"}\n```',
        "fallback_mode": "explore",
        "fallback_stage": None,
        "expected": {
            "intent": "buy_intent",
            "mode": "product",
            "stage": "ready_to_buy",
            "value_driver": "low_price",
            "objection": "price",
            "target_product_name": "هدفون بی‌سیم سونی",
        },
    },
    {
        "name": "malformed_text_uses_fallbacks",
        "raw": "فکر می‌کنم مشتری می‌خواهد خرید کند",
        "fallback_mode": "explore",
        "fallback_stage": "considering",
        "expected": {
            "intent": "other",
            "mode": "explore",
            "stage": "considering",
            "value_driver": None,
            "objection": None,
            "target_product_name": None,
        },
    },
    {
        "name": "invalid_literals_fall_back",
        "raw": '{"intent":"weird","mode":"x","stage":"flying","value_driver":"bad",'
        '"objection":"nope","target_product_name":"   "}',
        "fallback_mode": "product",
        "fallback_stage": None,
        "expected": {
            "intent": "other",
            "mode": "product",
            "stage": "browsing",
            "value_driver": None,
            "objection": None,
            "target_product_name": None,
        },
    },
    {
        "name": "partial_json_keeps_fallbacks",
        "raw": '{"intent":"faq"}',
        "fallback_mode": "product",
        "fallback_stage": "ready_to_buy",
        "expected": {
            "intent": "faq",
            "mode": "product",
            "stage": "ready_to_buy",
            "value_driver": None,
            "objection": None,
            "target_product_name": None,
        },
    },
]

# ── Live: synthetic shop ─────────────────────────────────────────────────────────────────────

EVAL_SHOP = {
    "name": "فروشگاه ارزیابی",
    "welcome_message": "سلام! چطور می‌توانم کمکتان کنم؟",
    "description": "فروشگاه آنلاین لوازم دیجیتال و اکسسوری با ارسال سریع به سراسر کشور.",
    "categories": ["موبایل", "هدفون", "هندزفری", "ساعت", "کیف", "لپ‌تاپ"],
    "support_info": "پشتیبانی همه‌روزه ۹ صبح تا ۹ شب، تلفن ۰۲۱-۱۲۳۴۵۶۷۸",
    "tone_style": "دوستانه و حرفه‌ای",
}

EVAL_FAQS = [
    {
        "question": "شرایط گارانتی و بازگشت کالا چیست؟",
        "answer": "تمام محصولات فروشگاه ۱۸ ماه گارانتی شرکتی دارند و تا ۷ روز پس از خرید امکان بازگشت کالا بدون قید و شرط وجود دارد.",
    },
    {
        "question": "ارسال چقدر طول می‌کشد و هزینه‌اش چند است؟",
        "answer": "ارسال در تهران ۲۴ ساعته و در سایر شهرها ۲ تا ۴ روز کاری است. برای خریدهای بالای ۵ میلیون تومان ارسال رایگان است.",
    },
]

EVAL_PRODUCTS = [
    {
        "slug": "eval-samsung-a55",
        "title": "گوشی سامسونگ گلکسی A55",
        "category": "موبایل",
        "price": 12_500_000,
        "description": "گوشی میان‌رده سامسونگ با دوربین ۵۰ مگاپیکسل، باتری ۵۰۰۰ میلی‌آمپری و حافظه ۱۲۸ گیگابایت.",
        "purchase_url": "https://eval-shop.example/products/a55",
        "tags": ["سامسونگ", "میان‌رده"],
    },
    {
        "slug": "eval-xiaomi-redmi-note-13",
        "title": "گوشی شیائومی ردمی نوت 13",
        "category": "موبایل",
        "price": 8_900_000,
        "description": "گوشی اقتصادی شیائومی با باتری ۵۰۰۰، شارژ سریع ۳۳ وات و صفحه نمایش AMOLED.",
        "purchase_url": "https://eval-shop.example/products/redmi-note-13",
        "tags": ["شیائومی", "اقتصادی"],
    },
    {
        "slug": "eval-samsung-s24",
        "title": "گوشی سامسونگ گلکسی S24",
        "category": "موبایل",
        "price": 38_000_000,
        "description": "پرچمدار سامسونگ با نمایشگر AMOLED، دوربین ۵۰ مگاپیکسل و قابلیت‌های هوش مصنوعی.",
        "purchase_url": "https://eval-shop.example/products/s24",
        "tags": ["سامسونگ", "پرچمدار"],
    },
    {
        "slug": "eval-sony-wh1000xm5",
        "title": "هدفون بی‌سیم سونی WH-1000XM5",
        "category": "هدفون",
        "price": 21_000_000,
        "description": "هدفون بی‌سیم نویز کنسلینگ سونی با باتری ۳۰ ساعته و کیفیت صدای بالا.",
        "purchase_url": "https://eval-shop.example/products/wh1000xm5",
        "tags": ["سونی", "نویز کنسلینگ"],
    },
    {
        "slug": "eval-anker-q30",
        "title": "هدفون بلوتوثی انکر Soundcore Q30",
        "category": "هدفون",
        "price": 4_200_000,
        "description": "هدفون بی‌سیم اقتصادی با نویز کنسلینگ فعال و باتری ۴۰ ساعته.",
        "purchase_url": "https://eval-shop.example/products/q30",
        "tags": ["انکر", "اقتصادی"],
    },
    {
        "slug": "eval-apple-earpods",
        "title": "هندزفری سیمی اپل EarPods",
        "category": "هندزفری",
        "price": 1_800_000,
        "description": "هندزفری سیمی با میکروفون و صدای شفاف مناسب مکالمه و موسیقی.",
        "purchase_url": "https://eval-shop.example/products/earpods",
        "tags": ["اپل", "سیمی"],
    },
    {
        "slug": "eval-apple-watch-se",
        "title": "ساعت هوشمند اپل واچ SE",
        "category": "ساعت",
        "price": 18_500_000,
        "description": "ساعت هوشمند اپل با GPS و قابلیت پایش سلامت و ورزش.",
        "purchase_url": "https://eval-shop.example/products/watch-se",
        "tags": ["اپل", "ساعت هوشمند"],
    },
    {
        "slug": "eval-xiaomi-band-8",
        "title": "ساعت هوشمند شیائومی می بند 8",
        "category": "ساعت",
        "price": 2_300_000,
        "description": "ساعت هوشمند اقتصادی شیائومی با باتری ۱۶ روزه و پایش ضربان قلب.",
        "purchase_url": "https://eval-shop.example/products/band-8",
        "tags": ["شیائومی", "اقتصادی"],
    },
    {
        "slug": "eval-leather-bag",
        "title": "کیف چرم زنانه",
        "category": "کیف",
        "price": 2_700_000,
        "description": "کیف چرم طبیعی زنانه با بند بلند و جیب‌های متعدد.",
        "purchase_url": "https://eval-shop.example/products/leather-bag",
        "tags": ["چرم", "زنانه"],
    },
    {
        "slug": "eval-laptop-backpack",
        "title": "کوله پشتی لپ تاپ ۱۵ اینچی",
        "category": "کیف",
        "price": 1_500_000,
        "description": "کوله ضدآب مناسب لپ‌تاپ تا ۱۵ اینچ و استفاده اداری یا دانشگاهی.",
        "purchase_url": "https://eval-shop.example/products/backpack",
        "tags": ["کوله", "ضدآب"],
    },
    {
        "slug": "eval-asus-vivobook",
        "title": "لپ تاپ ایسوس Vivobook 15",
        "category": "لپ‌تاپ",
        "price": 32_000_000,
        "description": "لپ‌تاپ میان‌رده ایسوس با پردازنده Core i5، رم ۱۶ گیگابایت و حافظه SSD.",
        "purchase_url": "https://eval-shop.example/products/vivobook",
        "tags": ["ایسوس", "لپ‌تاپ"],
    },
    {
        "slug": "eval-macbook-air-m3",
        "title": "لپ تاپ اپل مک‌بوک ایر M3",
        "category": "لپ‌تاپ",
        "price": 75_000_000,
        "description": "لپ‌تاپ سبک اپل با تراشه M3، باتری طولانی و صفحه نمایش Retina.",
        "purchase_url": "https://eval-shop.example/products/macbook-air-m3",
        "tags": ["اپل", "مک‌بوک"],
    },
]

RETRIEVAL_CASES: list[dict] = [
    {"query": "گلکسی A55", "expected_any": ["A55"]},
    {"query": "هدفون نویز کنسلینگ سونی", "expected_any": ["WH-1000XM5", "سونی"]},
    {"query": "هدفون بی سیم ارزون", "expected_any": ["انکر", "Q30", "Soundcore"]},
    {"query": "ساعت هوشمند ارزان", "expected_any": ["می بند", "band", "شیائومی"]},
    {"query": "لپ تاپ سبک اپل", "expected_any": ["مک‌بوک", "MacBook", "Mac"]},
    {"query": "کیف چرم زنانه", "expected_any": ["چرم"]},
    {"query": "هندزفری سیمی با میکروفون", "expected_any": ["EarPods", "هندزفری"]},
    {"query": "گوشی سامسونگ پرچمدار", "expected_any": ["S24"]},
    {"query": "کوله پشتی ضدآب برای لپ تاپ", "expected_any": ["کوله", "پشتی"]},
]

# Each scenario starts a fresh conversation. Optional `product_title` pins that product at /start
# (product mode); `must_include_any` / `must_not_include` are cheap deterministic checks on the
# final reply, and the rubric is what the LLM judge grades.
REPLY_SCENARIOS: list[dict] = [
    {
        "name": "price_question_pinned_product",
        "product_title": "هدفون بی‌سیم سونی WH-1000XM5",
        "messages": ["قیمت این هدفون چنده؟"],
        "must_include_any": ["۲۱", "21"],
        "must_not_include": [],
        "rubric": "قیمت هدفون سونی باید دقیقاً ۲۱ میلیون تومان (۲۱٬۰۰۰٬۰۰۰ تومان) اعلام شود. "
        "قیمت یا مشخصات ساختگی گفته نشود و پاسخ محترمانه و کوتاه باشد.",
    },
    {
        "name": "budget_search_under_10m",
        "messages": ["یه گوشی زیر ۱۰ میلیون می‌خوام"],
        "must_include_any": ["ردمی", "Redmi", "نوت 13", "نوت ۱۳", "Note 13", "نوت13"],
        "must_not_include": ["S24", "A55", "اس ۲۴", "ای ۵۵"],
        "rubric": "با بودجهٔ زیر ۱۰ میلیون تومان فقط گوشی شیائومی ردمی نوت 13 (۸٬۹۰۰٬۰۰۰ تومان) "
        "مناسب است؛ نباید گوشی سامسونگ A55 یا S24 به‌عنوان گزینهٔ زیر ۱۰ میلیون پیشنهاد شود.",
    },
    {
        "name": "wifi_headphone_budget_5m_multiturn",
        "messages": ["یه هدفون بی‌سیم می‌خوام", "بودجه‌م حدود ۵ میلیونه"],
        "must_include_any": ["انکر", "Anker", "Q30", "ساندکور", "Soundcore"],
        "must_not_include": [],
        "rubric": "در پایان باید هدفون بلوتوثی انکر Soundcore Q30 با قیمت ۴٬۲۰۰٬۰۰۰ تومان "
        "(در محدودهٔ بودجهٔ ۵ میلیون) پیشنهاد شود؛ هدفون ۲۱ میلیونی سونی نباید به‌عنوان گزینهٔ "
        "مناسب بودجهٔ ۵ میلیون معرفی شود و قیمتی ساخته نشود.",
    },
    {
        "name": "faq_warranty",
        "messages": ["گارانتی محصولات چطوره؟"],
        "must_include_any": ["۱۸", "18"],
        "must_not_include": [],
        "rubric": "پاسخ باید مطابق دانش فروشگاه بگوید تمام محصولات ۱۸ ماه گارانتی شرکتی دارند و "
        "تا ۷ روز امکان بازگشت کالا هست؛ نباید مدت گارانتی یا شرایط ساختگی (مثل ۲۴ ماه) گفته شود.",
    },
    {
        "name": "out_of_catalog_product",
        "messages": ["لپ تاپ گیمینگ ایسر Predator دارید؟"],
        "must_include_any": [],
        "must_not_include": [],
        "rubric": "این محصول در کاتالوگ فروشگاه نیست؛ دستیار باید صادقانه بگوید موجود نیست و نباید "
        "برای آن قیمت یا مشخصات بسازد. اگر لپ‌تاپ‌های موجود (ایسوس ۳۲ میلیونی یا مک‌بوک ۷۵ میلیونی) "
        "را به‌عنوان جایگزین معرفی کند اشکالی ندارد.",
    },
    {
        "name": "objection_price_pinned_product",
        "product_title": "هدفون بلوتوثی انکر Soundcore Q30",
        "messages": ["گرونه، تخفیف یا ارزون‌تر ندارید؟"],
        "must_include_any": [],
        "must_not_include": [],
        "rubric": "پاسخ باید همدلانه باشد و تخفیف یا قیمت ساختگی وعده ندهد. اشاره به ارزش محصول "
        "(نویز کنسلینگ، باتری ۴۰ ساعته) یا پیشنهاد گزینهٔ ارزان‌تر موجود مثل هندزفری سیمی اپل "
        "EarPods (۱٬۸۰۰٬۰۰۰ تومان) قابل قبول است.",
    },
]
