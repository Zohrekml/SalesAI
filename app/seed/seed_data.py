import sys

from sqlalchemy import select

from app.ai.embeddings import embed_text
from app.core.security import hash_password
from app.db.base import SessionLocal
from app.db.models import Faq, Product, Shop

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

SHOP_SLUG = "sample-shop"
OWNER_EMAIL = "owner@example.com"
OWNER_PASSWORD = "Sample@12345"

PRODUCTS = [
    {
        "slug": "earbuds-wireless",
        "title": "ایرپاد بی‌سیم XPods",
        "category": "لوازم صوتی",
        "description": "ایرپاد بی‌سیم با کیفیت صدای بالا، حذف نویز فعال و باتری ۲۴ ساعته. مناسب برای استفاده روزمره و ورزش.",
        "price": 1_250_000,
        "purchase_url": "https://sample-shop.example.com/products/earbuds-wireless",
        "stock": 12,
        "image_url": "https://picsum.photos/seed/earbuds-wireless/640/480",
        "attributes": {"رنگ": "سفید", "جنس": "پلاستیک و سیلیکون", "کشور سازنده": "چین"},
    },
    {
        "slug": "powerbank-20000",
        "title": "پاوربانک ۲۰۰۰۰ میلی‌آمپر",
        "category": "شارژ و باتری",
        "description": "پاوربانک با ظرفیت ۲۰۰۰۰ میلی‌آمپرساعت، شارژ سریع ۲۲.۵ وات، دو پورت خروجی برای شارژ همزمان دو دستگاه.",
        "price": 950_000,
        "purchase_url": "https://sample-shop.example.com/products/powerbank-20000",
        "stock": 20,
        "image_url": "https://picsum.photos/seed/powerbank-20000/640/480",
        "attributes": {"رنگ": "سیاه", "جنس": "آلومینیوم", "کشور سازنده": "چین"},
    },
    {
        "slug": "bluetooth-speaker",
        "title": "اسپیکر بلوتوثی قابل حمل",
        "category": "لوازم صوتی",
        "description": "اسپیکر بلوتوثی ضدآب با صدای استریو قوی، باتری ۱۲ ساعته، مناسب برای پیک‌نیک و مسافرت.",
        "price": 1_650_000,
        "purchase_url": "https://sample-shop.example.com/products/bluetooth-speaker",
        "stock": 0,
        "image_url": "https://picsum.photos/seed/bluetooth-speaker/640/480",
        "attributes": {"رنگ": "آبی", "جنس": "پلاستیک ضدآب", "کشور سازنده": "ویتنام"},
    },
    {
        "slug": "smart-watch",
        "title": "ساعت هوشمند FitTrack",
        "category": "پوشیدنی",
        "description": "ساعت هوشمند با سنجش ضربان قلب، اکسیژن خون، ردیابی ورزش و اعلان پیام‌ها، باتری ۷ روزه.",
        "price": 2_400_000,
        "purchase_url": "https://sample-shop.example.com/products/smart-watch",
        "stock": 5,
        "image_url": "https://picsum.photos/seed/smart-watch/640/480",
        "attributes": {"رنگ": "خاکستری", "اندازه": "۴۴ میلی‌متر", "کشور سازنده": "چین"},
    },
    {
        "slug": "fast-charge-cable",
        "title": "کابل شارژ سریع تایپ-سی",
        "category": "شارژ و باتری",
        "description": "کابل شارژ سریع ۶۵ وات، طول ۱.۵ متر، بدنه مقاوم در برابر پارگی و خم شدن.",
        "price": 180_000,
        "purchase_url": "https://sample-shop.example.com/products/fast-charge-cable",
        "stock": 50,
        "image_url": "https://picsum.photos/seed/fast-charge-cable/640/480",
        "attributes": {"رنگ": "سفید", "اندازه": "۱.۵ متر", "کشور سازنده": "چین"},
    },
]

FAQS = [
    {
        "question": "ارسال چقدر طول می‌کشد؟",
        "answer": "ارسال به سراسر کشور بین ۲ تا ۴ روز کاری زمان می‌برد.",
    },
    {
        "question": "گارانتی محصولات چطور است؟",
        "answer": "تمام محصولات ۱۲ ماه گارانتی اصالت و سلامت کالا دارند.",
    },
    {
        "question": "آیا امکان مرجوع کردن کالا وجود دارد؟",
        "answer": "تا ۷ روز پس از خرید، در صورت سلامت بسته‌بندی، امکان مرجوعی کالا وجود دارد.",
    },
]


def _print_credentials() -> None:
    print("اطلاعات ورود به پنل مدیریت:")
    print(f"  ایمیل: {OWNER_EMAIL}")
    print(f"  رمز عبور: {OWNER_PASSWORD}\n")


def seed() -> None:
    session = SessionLocal()
    try:
        shop = session.scalar(select(Shop).where(Shop.slug == SHOP_SLUG))
        if shop:
            if not shop.owner_email:
                shop.owner_email = OWNER_EMAIL
                shop.hashed_password = hash_password(OWNER_PASSWORD)
                session.add(shop)
                session.commit()
                print(f"فروشگاه نمونه «{SHOP_SLUG}» از قبل وجود داشت؛ اطلاعات ورود برایش ساخته شد.\n")
                _print_credentials()
            else:
                print(f"فروشگاه نمونه با شناسه «{SHOP_SLUG}» از قبل وجود دارد؛ از seed صرف‌نظر شد.")
            return

        shop = Shop(
            slug=SHOP_SLUG,
            name="فروشگاه نمونه",
            tone_style="دوستانه و حرفه‌ای",
            owner_email=OWNER_EMAIL,
            hashed_password=hash_password(OWNER_PASSWORD),
        )
        session.add(shop)
        session.flush()

        for p in PRODUCTS:
            embedding = embed_text(f"{p['title']}\n{p['description']}")
            session.add(
                Product(
                    shop_id=shop.id,
                    slug=p["slug"],
                    title=p["title"],
                    category=p["category"],
                    description=p["description"],
                    price=p["price"],
                    purchase_url=p["purchase_url"],
                    stock=p["stock"],
                    image_url=p["image_url"],
                    attributes=p["attributes"],
                    embedding=embedding,
                )
            )

        for f in FAQS:
            embedding = embed_text(f"{f['question']}\n{f['answer']}")
            session.add(Faq(shop_id=shop.id, question=f["question"], answer=f["answer"], embedding=embedding))

        session.commit()

        print("داده‌های نمونه با موفقیت ساخته شدند.\n")
        _print_credentials()
        print("لینک‌های تست (به‌جای <bot_username> نام کاربری بات خودتان را بگذارید):\n")
        print(f"  مشاوره عمومی فروشگاه: https://t.me/<bot_username>?start={SHOP_SLUG}")
        for p in PRODUCTS:
            print(f"  حالت فروش محصول «{p['title']}»: https://t.me/<bot_username>?start={SHOP_SLUG}__{p['slug']}")
    finally:
        session.close()


if __name__ == "__main__":
    seed()
