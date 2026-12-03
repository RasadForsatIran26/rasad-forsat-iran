
import os
import re
import json
import time
import html
import hashlib
import sqlite3
import requests
import feedparser

from datetime import datetime, timezone

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()

POLL_SECONDS = int(os.getenv("POLL_SECONDS", "300"))
DB_PATH = os.getenv("DATABASE_PATH", "rasad.db")

PUBLISH_ENABLED = os.getenv("PUBLISH_ENABLED", "false").lower() == "true"
TEST_TELEGRAM_ON_START = os.getenv("TEST_TELEGRAM_ON_START", "false").lower() == "true"

MAX_ITEMS_PER_SOURCE = 5
MAX_SUMMARY_LENGTH = 500

# موضوعات نامرتبط و سیاسی که باید حذف شوند
BLOCK_WORDS = [
    "انتخابات", "حزب سیاسی", "جناح سیاسی", "مذاکرات سیاسی",
    "سیاست خارجی", "درگیری سیاسی", "رقابت سیاسی",
    "جنگ", "حمله نظامی", "ترور", "کودتا",
    "پرونده قضایی", "قتل", "سرقت", "نزاع",
    "انفجار", "حادثه مرگبار"
]

CATEGORIES = {
    "بازار و سرمایه": [
        "دلار", "ارز", "یورو", "طلا", "سکه", "بورس",
        "شاخص بورس", "نفت", "بیت کوین", "رمزارز",
        "قیمت تتر", "بازار سرمایه", "نرخ ارز",
        "قیمت طلا", "قیمت سکه", "قیمت دلار"
    ],

    "استخدام و شغل": [
        "استخدام", "جذب نیرو", "آزمون استخدامی",
        "فرصت شغلی", "ثبت نام آزمون", "شرایط استخدام",
        "استخدامی", "نیروی انسانی", "مهلت ثبت نام"
    ],

    "خودرو و ثبت نام": [
        "خودرو", "خودروساز", "فروش خودرو", "پیش فروش",
        "فروش فوری", "قرعه کشی خودرو", "ثبت نام خودرو",
        "سامانه یکپارچه", "تحویل خودرو", "قیمت کارخانه",
        "قیمت خودرو", "طرح فروش", "سود مشارکت"
    ],

    "ورزش": [
        "فوتبال", "والیبال", "بسکتبال", "کشتی",
        "تیم ملی", "لیگ برتر", "فدراسیون",
        "مسابقه", "قهرمانی", "ورزشکار", "المپیک",
        "جام جهانی", "نتیجه بازی", "فوتسال",
        "تنیس", "ورزش"
    ],

    "تعطیلی و اطلاعیه‌ها": [
        "تعطیلی مدارس", "تعطیلی دانشگاه",
        "تعطیلی ادارات", "تعطیلی بانک",
        "مدارس تعطیل", "دانشگاه تعطیل",
        "غیرحضوری شدن مدارس", "آموزش غیرحضوری",
        "تعطیلی فردا", "تعطیلی سراسری",
        "تعطیلی در استان", "تعطیلی در شهرستان",
        "تغییر ساعت کاری", "دورکاری ادارات"
    ],

    "وام و تسهیلات": [
        "وام", "تسهیلات", "وام ازدواج",
        "وام مسکن", "وام فرزندآوری",
        "ثبت نام وام", "شرایط دریافت وام",
        "وام اشتغال", "وام ضروری"
    ],

    "فرصت‌های اقتصادی": [
        "مزایده", "مناقصه", "سرمایه گذاری",
        "فرصت سرمایه گذاری", "عرضه اولیه",
        "تسهیلات کسب و کار", "کارآفرینی"
    ]
}


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def classify(title, summary="", source_category=""):
    text = (title + " " + summary).lower()

    # حذف خبرهای سیاسی و حوادث نامرتبط
    if any(word in text for word in BLOCK_WORDS):
        return None

    # فقط موضوعات مورد تأیید پذیرفته شوند
    for category, words in CATEGORIES.items():
        if any(word.lower() in text for word in words):
            return category

    return None


def connect_db():
    conn = sqlite3.connect(DB_PATH)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            title TEXT,
            link TEXT,
            category TEXT,
            published TEXT
        )
    """)

    conn.commit()
    return conn


def load_sources():
    with open("sources.json", encoding="utf-8") as file:
        return json.load(file)


def send_to_telegram(message):
    if not TOKEN or not CHANNEL_ID:
        print("خطا: تنظیمات تلگرام کامل نیست.")
        return False

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    try:
        response = requests.post(
            url,
            json={
                "chat_id": CHANNEL_ID,
                "text": message,
                "disable_web_page_preview": True
            },
            timeout=20
        )

        response.raise_for_status()
        result = response.json()

        if result.get("ok"):
            print("پیام با موفقیت ارسال شد.")
            return True

        print("خطای تلگرام:", result)
        return False

    except Exception as error:
        print("خطا در ارسال تلگرام:", error)
        return False


def send_test_message():
    message = (
        "پیام آزمایشی رصد فرصت ایران\n\n"
        "اتصال ربات با موفقیت بررسی شد."
    )
    return send_to_telegram(message)


def poll_once():
    conn = connect_db()

    try:
        sources = load_sources()
    except Exception as error:
        print("خطا در خواندن منابع:", error)
        conn.close()
        return

    for source in sources:
        if not source.get("enabled"):
            continue

        try:
            feed = feedparser.parse(source["url"])

            if getattr(feed, "bozo", False) and not feed.entries:
                print("خطا در دریافت منبع:", source["name"])
                continue

            entries = feed.entries[:MAX_ITEMS_PER_SOURCE]

            for entry in reversed(entries):
                title = clean_text(entry.get("title", ""))
                link = entry.get("link", "").strip()
                summary = clean_text(entry.get("summary", ""))

                if not title or not link:
                    continue

                fingerprint = hashlib.sha256(
                    (source["url"] + link + title).encode("utf-8")
                ).hexdigest()

                exists = conn.execute(
                    "SELECT 1 FROM items WHERE id = ?",
                    (fingerprint,)
                ).fetchone()

                if exists:
                    continue

                category = classify(
                    title,
                    summary,
                    source.get("category", "")
                )

                if category is None:
                    print("[حذف خبر نامرتبط]", title)
                    continue

                print(f"[خبر مناسب - {category}] {title}")

                if PUBLISH_ENABLED:
                    message = (
                        f"📌 {category}\n\n"
                        f"📰 {title}\n\n"
                        f"{summary[:MAX_SUMMARY_LENGTH]}\n\n"
                        f"🏢 منبع: {source['name']}\n\n"
                        f"🔗 لینک خبر:\n{link}"
                    )

                    if not send_to_telegram(message):
                        continue

                conn.execute(
                    """
                    INSERT INTO items
                    (id, title, link, category, published)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        fingerprint,
                        title,
                        link,
                        category,
                        datetime.now(timezone.utc).isoformat()
                    )
                )

                conn.commit()

        except Exception as error:
            print("خطا در منبع", source.get("name"), ":", error)

    conn.close()


if __name__ == "__main__":
    print("سامانه رصد فرصت ایران آغاز شد.")
    print("انتشار خودکار:", "فعال" if PUBLISH_ENABLED else "غیرفعال")

    if TEST_TELEGRAM_ON_START:
        print("ارسال پیام آزمایشی...")
        send_test_message()

    while True:
        try:
            poll_once()
        except Exception as error:
            print("خطای برنامه:", error)

        time.sleep(POLL_SECONDS)
                
