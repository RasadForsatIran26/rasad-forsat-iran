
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

MAX_ITEMS_PER_SOURCE = 15
MAX_SUMMARY_LENGTH = 700

BLOCK_WORDS = [
    "انتخابات", "حزب سیاسی", "جناح سیاسی", "مذاکرات سیاسی",
    "سیاست خارجی", "درگیری سیاسی", "رقابت سیاسی",
    "جنگ", "حمله نظامی", "ترور", "کودتا",
    "پرونده قضایی", "قتل", "سرقت", "نزاع",
    "انفجار", "حادثه مرگبار"
]

CATEGORIES = {
    "تعطیلی و اطلاعیه‌ها": [
        "تعطیلی مدارس", "تعطیلی مدرسه", "تعطیلی دانشگاه",
        "تعطیلی ادارات", "تعطیلی بانک", "مدارس تعطیل",
        "دانشگاه تعطیل", "غیرحضوری", "غیر حضوری",
        "آموزش مجازی", "کلاس مجازی", "کلاس‌ها مجازی",
        "تعطیل اعلام شد", "تعطیل خواهند بود",
        "فعالیت مدارس", "تعطیلی فردا", "تعطیلی امروز",
        "تعطیلی سراسری", "تعطیلی استان", "تعطیلی شهرستان",
        "تغییر ساعت کاری", "دورکاری ادارات"
    ],

    "ورزش": [
        "فوتبال", "والیبال", "بسکتبال", "کشتی",
        "تیم ملی", "لیگ برتر", "فدراسیون",
        "مسابقه", "قهرمانی", "ورزشکار", "المپیک",
        "جام جهانی", "نتیجه بازی", "فوتسال",
        "تنیس", "ورزش", "پیروزی", "شکست",
        "مساوی", "نتیجه دیدار", "نتایج مسابقات",
        "بازی امروز", "دیدار امروز", "گلزنی",
        "صعود کرد", "حذف شد", "قهرمان شد"
    ],

    "بازار و سرمایه": [
        "دلار", "ارز", "یورو", "طلا", "سکه", "بورس",
        "شاخص بورس", "نفت", "بیت کوین", "رمزارز",
        "قیمت تتر", "بازار سرمایه", "نرخ ارز",
        "قیمت طلا", "قیمت سکه", "قیمت دلار",
        "قیمت ارز", "بازار مالی"
    ],

    "استخدام و شغل": [
        "استخدام", "جذب نیرو", "آزمون استخدامی",
        "فرصت شغلی", "ثبت نام آزمون", "شرایط استخدام",
        "استخدامی", "نیروی انسانی", "مهلت ثبت نام",
        "آگهی استخدام", "جذب کارمند", "دعوت به همکاری"
    ],

    "خودرو و ثبت نام": [
        "خودرو", "خودروساز", "فروش خودرو", "پیش فروش",
        "فروش فوری", "قرعه کشی خودرو", "ثبت نام خودرو",
        "سامانه یکپارچه", "تحویل خودرو", "قیمت کارخانه",
        "قیمت خودرو", "طرح فروش", "سود مشارکت",
        "عرضه خودرو", "فروش محصولات"
    ],

    "وام و تسهیلات": [
        "وام", "تسهیلات", "وام ازدواج",
        "وام مسکن", "وام فرزندآوری",
        "ثبت نام وام", "شرایط دریافت وام",
        "وام اشتغال", "وام ضروری",
        "وام بانکی", "تسهیلات بانکی"
    ],

    "فرصت‌های اقتصادی": [
        "مزایده", "مناقصه", "سرمایه گذاری",
        "فرصت سرمایه گذاری", "عرضه اولیه",
        "تسهیلات کسب و کار", "کارآفرینی"
    ]
}

SOURCE_CATEGORY_MAP = {
    "ورزش": "ورزش",
    "استخدام": "استخدام و شغل",
    "خودرو": "خودرو و ثبت نام",
    "بازار و سرمایه": "بازار و سرمایه",
    "بازار و اقتصاد": "بازار و سرمایه",
    "اقتصاد": "بازار و سرمایه",
    "اخبار محلی و تعطیلی‌ها": "تعطیلی و اطلاعیه‌ها",
    "تعطیلی": "تعطیلی و اطلاعیه‌ها",
    "وام و تسهیلات": "وام و تسهیلات"
}

ACTION_WORDS = [
    "ثبت نام", "ثبت‌نام", "سامانه", "درخواست",
    "نام نویسی", "نام‌نویسی", "مشاهده شرایط",
    "شرایط استخدام", "ورود به سامانه", "خرید خودرو",
    "دریافت وام", "فرم ثبت نام", "فرم ثبت‌نام"
]


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()



def is_complete_job_post(text):
    text = text.lower()

    # وجود محل مشخص استخدام
    locations = [
        "تهران", "مشهد", "اصفهان", "شیراز", "تبریز",
        "کرج", "قم", "اهواز", "رشت", "کرمانشاه",
        "ارومیه", "یزد", "زنجان", "قزوین", "همدان",
        "سنندج", "گرگان", "ساری", "بندرعباس", "بوشهر",
        "خرم آباد", "ایلام", "اردبیل", "بیرجند",
        "زاهدان", "سمنان", "شهرکرد", "یاسوج",
        "نوشهر", "کاشان", "دزفول", "آبادان",
        "استان تهران", "استان خراسان", "استان اصفهان",
        "استان فارس", "استان آذربایجان"
    ]

    has_location = any(city in text for city in locations)

    # وجود مهلت یا تاریخ پایان
    deadline_patterns = [
        r"مهلت.{0,30}(ثبت.?نام|ارسال|درخواست|رزومه)",
        r"آخرین مهلت",
        r"تا تاریخ",
        r"تا روز",
        r"تا پایان",
        r"مهلت ارسال",
        r"مهلت ثبت"
    ]

    has_deadline = any(
        re.search(pattern, text)
        for pattern in deadline_patterns
    )

    # وجود روش اقدام
    application_patterns = [
        "ارسال رزومه",
        "ارسال درخواست",
        "ثبت نام در سامانه",
        "ثبت‌نام در سامانه",
        "مراجعه به سایت",
        "مراجعه حضوری",
        "تماس با شماره",
        "شماره تماس",
        "آدرس ایمیل",
        "پست الکترونیکی",
        "فرم استخدام",
        "لینک ثبت نام",
        "لینک ثبت‌نام",
        "درخواست استخدام"
    ]

    has_application_method = any(
        phrase in text for phrase in application_patterns
    )

    return has_location and has_deadline and has_application_method


def classify(title, summary="", source_category=""):
    text = (title + " " + summary).lower()

    if any(word in text for word in BLOCK_WORDS):
        return None

    category_found = None

    for category, words in CATEGORIES.items():
        if any(word.lower() in text for word in words):
            category_found = category
            break

    if category_found is None:
        source_category = source_category.strip()

        for source_name, category in SOURCE_CATEGORY_MAP.items():
            if source_name in source_category:
                category_found = category
                break

    if category_found == "استخدام و شغل":
        if not is_complete_job_post(text):
            print("[حذف آگهی استخدام ناقص]", title)
            return None

    return category_found

def extract_action_link(entry):
    possible_fields = []

    for field in ("content", "summary_detail", "description"):
        value = entry.get(field)

        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    possible_fields.append(item.get("value", ""))

        elif isinstance(value, dict):
            possible_fields.append(value.get("value", ""))

        elif isinstance(value, str):
            possible_fields.append(value)

    for content in possible_fields:
        links = re.findall(
            r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
            content,
            flags=re.IGNORECASE | re.DOTALL
        )

        for url, anchor_text in links:
            anchor_text = clean_text(anchor_text)

            if (
                url.startswith("https://")
                and any(word in anchor_text for word in ACTION_WORDS)
            ):
                return url

    return ""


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

            if not feed.entries:
                print("منبع بدون خبر یا غیرقابل دسترس:", source["name"])
                continue

            if getattr(feed, "bozo", False):
                print("هشدار در دریافت منبع:", source["name"])

            entries = feed.entries[:MAX_ITEMS_PER_SOURCE]

            for entry in reversed(entries):
                title = clean_text(entry.get("title", ""))
                link = entry.get("link", "").strip()

                summary = clean_text(
                    entry.get("summary", "") or
                    entry.get("description", "")
                )

                if not title or not link:
                    continue
from datetime import datetime, timezone, timedelta
                
fingerprint = hashlib.sha256(
    (source["url"] + link + title).encode("utf-8")
).hexdigest()

exists = conn.execute(
    "SELECT 1 FROM items WHERE id = ?",
    (fingerprint,)
).fetchone()

if exists:
    print("[خبر تکراری - همان منبع]", title)
    continue

normalized_title = re.sub(
    r"[^\w\s]", "", title.lower()
)
normalized_title = re.sub(r"\s+", " ", normalized_title).strip()

cutoff = (
    datetime.now(timezone.utc) - timedelta(days=3)
).isoformat()

recent_items = conn.execute(
    "SELECT title FROM items WHERE published >= ?",
    (cutoff,)
).fetchall()

duplicate = False

for old_item in recent_items:
    old_title = re.sub(
        r"[^\w\s]", "", (old_item[0] or "").lower()
    )
    old_title = re.sub(r"\s+", " ", old_title).strip()

    if normalized_title == old_title:
        duplicate = True
        break

if duplicate:
    print("[خبر تکراری - منابع مختلف]", title)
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
                    action_link = extract_action_link(entry)

                    message = (
                        f"📌 {category}\n\n"
                        f"📰 {title}\n\n"
                        f"{summary[:MAX_SUMMARY_LENGTH]}\n\n"
                    )

                    if action_link:
                        message += (
                            f"🔗 لینک اقدام و ثبت‌نام:\n"
                            f"{action_link}\n\n"
                        )

                    message += (
                        f"📢 کانال رصد فرصت ایران:\n"
                        f"https://t.me/rasadirann"
                    )

                    if not send_to_telegram(message):
                        continue

                else:
                    print("انتشار غیرفعال است؛ خبر ثبت نشد.")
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
