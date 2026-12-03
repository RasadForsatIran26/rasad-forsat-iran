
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

MAX_ITEMS_PER_SOURCE = 3
MAX_SUMMARY_LENGTH = 500

KEYWORDS = {
    "استخدام": ["استخدام", "جذب نیرو", "آزمون استخدامی", "فرصت شغلی"],
    "خودرو": ["فروش خودرو", "قرعه کشی خودرو", "پیش فروش خودرو"],
    "مزایده": ["مزایده", "حراج"],
    "وام": ["وام", "تسهیلات", "اعتبار"],
    "بازار": ["طلا", "دلار", "بیت کوین", "بورس", "ارز", "نفت", "سهام"],
    "سرمایه گذاری": ["سرمایه گذاری", "کارآفرینی", "فرصت اقتصادی"]
}


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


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


def classify(text):
    text = text.lower()
    for category, words in KEYWORDS.items():
        if any(word.lower() in text for word in words):
            return category
    return "اخبار عمومی"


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
            print("پیام با موفقیت به تلگرام ارسال شد.")
            return True

        print("خطای تلگرام:", result)
        return False

    except Exception as error:
        print("خطا در ارسال تلگرام:", error)
        return False


def send_test_message():
    message = (
        "✅ پیام آزمایشی رصد فرصت ایران\n\n"
        "اتصال ربات به کانال با موفقیت بررسی شد.\n"
        "انتشار خودکار خبرها همچنان غیرفعال است."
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
                print("خطا در دریافت:", source["name"])
                continue

            entries = feed.entries[:MAX_ITEMS_PER_SOURCE]

            for entry in reversed(entries):
                title = clean_text(entry.get("title", "بدون عنوان"))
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

                category = classify(title + " " + summary)

                if PUBLISH_ENABLED:
                    message = (
                        f"📰 {title}\n\n"
                        f"📌 دسته‌بندی: {category}\n"
                        f"🏢 منبع: {source['name']}\n\n"
                        f"{summary[:MAX_SUMMARY_LENGTH]}\n\n"
                        f"🔗 لینک خبر:\n{link}"
                    )

                    if not send_to_telegram(message):
                        continue

                conn.execute(
                    """INSERT INTO items
                    (id, title, link, category, published)
                    VALUES (?, ?, ?, ?, ?)""",
                    (
                        fingerprint,
                        title,
                        link,
                        category,
                        datetime.now(timezone.utc).isoformat()
                    )
                )
                conn.commit()

                print(f"[{category}] {title}")

        except Exception as error:
            print("خطا در منبع", source.get("name"), ":", error)

    conn.close()


if __name__ == "__main__":
    print("سامانه رصد فرصت ایران آغاز شد.")
    print("وضعیت انتشار خبرها:", "فعال" if PUBLISH_ENABLED else "غیرفعال")

    if TEST_TELEGRAM_ON_START:
        print("در حال ارسال پیام آزمایشی...")
        send_test_message()

    while True:
        try:
            poll_once()
        except Exception as error:
            print("خطای برنامه:", error)

        time.sleep(POLL_SECONDS)
