
import os
import re
import json
import time
import html
import hashlib
import sqlite3
import logging
import requests
import feedparser

from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher


# =====================================================
# 1. SETTINGS
# =====================================================

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHANNEL = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()

RUBIKA_TOKEN = os.getenv("RUBIKA_BOT_TOKEN", "").strip()
RUBIKA_CHANNEL = os.getenv("RUBIKA_CHANNEL_ID", "").strip()

POLL_SECONDS = int(os.getenv("POLL_SECONDS", "300"))
DB_PATH = os.getenv("DATABASE_PATH", "rasad.db")

PUBLISH_ENABLED = os.getenv("PUBLISH_ENABLED", "false").lower() == "true"
TEST_ON_START = os.getenv("TEST_ON_START", "false").lower() == "true"

MAX_ITEMS_PER_SOURCE = 20
MAX_POSTS_PER_CYCLE = 2
MAX_POSTS_PER_DAY = 6
MAX_SUMMARY_LENGTH = 900
MAX_MESSAGE_LENGTH = 3500

MAX_NEWS_AGE_HOURS = 72

TELEGRAM_LINK = "https://t.me/rasadirann"
RUBIKA_LINK = "https://rubika.ir/AdrapanaToday"

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "AdrapanaNewsBot/1.0"
})


# =====================================================
# 2. LOGGING
# =====================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

log = logging.getLogger("AdrapanaNews")


# =====================================================
# 3. FILTERS
# =====================================================

BLOCK_WORDS = [
    "انتخابات",
    "حزب سیاسی",
    "جناح سیاسی",
    "مذاکرات سیاسی",
    "سیاست خارجی",
    "جنگ",
    "حمله نظامی",
    "ترور",
    "کودتا",
    "قتل",
    "سرقت",
    "نزاع",
    "انفجار",
    "حادثه مرگبار",
    "تصادف",
    "قاچاق مواد مخدر",
    "مواد مخدر",
    "مشروبات الکلی",
    "بازداشت",
    "دستگیر شد",
    "دستگیری",
    "کشف مواد",
    "درگیری مسلحانه",
    "آتش سوزی",
    "آتش‌سوزی",
    "غرق شد",
    "جان باخت",
    "فوت کرد",
    "کشته شد",
    "مجروح شد",
    "مصدوم شد"
]


CATEGORY_WORDS = {
    "خودرو و ثبت نام": [
        "ایران خودرو",
        "ایران‌خودرو",
        "سایپا",
        "بهمن موتور",
        "کرمان موتور",
        "مدیران خودرو",
        "فروش فوری خودرو",
        "پیش فروش خودرو",
        "پیش‌فروش خودرو",
        "ثبت نام خودرو",
        "ثبت‌نام خودرو",
        "قرعه کشی خودرو",
        "قرعه‌کشی خودرو",
        "طرح فروش خودرو"
    ],

    "مزایده و مناقصه": [
        "مزایده",
        "مناقصه",
        "ستاد ایران",
        "سامانه تدارکات الکترونیکی دولت"
    ],

    "استخدام و فرصت شغلی": [
        "استخدام",
        "جذب نیرو",
        "آزمون استخدامی",
        "فرصت شغلی",
        "آگهی استخدام",
        "دعوت به همکاری",
        "جذب کارمند"
    ],

    "وام و تسهیلات": [
        "وام ازدواج",
        "وام فرزندآوری",
        "وام مسکن",
        "وام اشتغال",
        "وام ضروری",
        "تسهیلات بانکی",
        "ثبت نام وام",
        "ثبت‌نام وام",
        "شرایط دریافت وام"
    ],

    "یارانه و کالابرگ": [
        "یارانه",
        "کالابرگ",
        "دهک بندی",
        "دهک‌بندی",
        "اعتراض دهک",
        "مستمری مددجویان",
        "کمیته امداد",
        "سازمان بهزیستی"
    ],

    "مالیات": [
        "مالیات",
        "اظهارنامه مالیاتی",
        "سامانه مودیان",
        "سامانه مؤدیان",
        "ارزش افزوده",
        "مالیات حقوق",
        "پرونده مالیاتی",
        "کارتخوان مالیاتی"
    ],

    "بیمه و تامین اجتماعی": [
        "تامین اجتماعی",
        "تأمین اجتماعی",
        "بیمه بیکاری",
        "سوابق بیمه",
        "بازنشستگی",
        "حق بیمه",
        "دفترچه بیمه",
        "بیمه سلامت"
    ],

    "مدارس و دانشگاه": [
        "ثبت نام مدارس",
        "ثبت‌نام مدارس",
        "ثبت نام دانشگاه",
        "ثبت‌نام دانشگاه",
        "آزمون سراسری",
        "کنکور",
        "آزمون دکتری",
        "آزمون کارشناسی ارشد",
        "سنجش",
        "هدایت تحصیلی",
        "پیش ثبت نام مدرسه",
        "پیش‌ثبت‌نام مدرسه"
    ],

    "تعطیلی و اطلاعیه ها": [
        "تعطیلی مدارس",
        "تعطیلی دانشگاه",
        "تعطیلی ادارات",
        "تعطیلی بانک",
        "غیرحضوری شدن مدارس",
        "مدارس غیرحضوری",
        "تغییر ساعت کاری ادارات",
        "دورکاری ادارات"
    ],

    "بازار و سرمایه": [
        "قیمت دلار",
        "نرخ دلار",
        "قیمت ارز",
        "نرخ ارز",
        "قیمت یورو",
        "قیمت طلا",
        "قیمت سکه",
        "نرخ سکه",
        "شاخص بورس",
        "بورس تهران",
        "عرضه اولیه",
        "قیمت بیت کوین",
        "قیمت بیت‌کوین",
        "قیمت تتر"
    ],

    "ورزش": [
        "نتیجه بازی",
        "نتیجه دیدار",
        "جدول لیگ برتر",
        "جدول رده بندی",
        "جدول رده‌بندی",
        "برنامه مسابقات",
        "برنامه بازی ها",
        "برنامه بازی‌ها",
        "انتقال رسمی بازیکن",
        "قرارداد رسمی بازیکن",
        "تیم ملی ایران"
    ]
}


OFFICIAL_ORGANIZATIONS = [
    "وزارت",
    "سازمان",
    "اداره کل",
    "بانک",
    "شهرداری",
    "دانشگاه",
    "آموزش و پرورش",
    "وزارت بهداشت",
    "وزارت علوم",
    "تامین اجتماعی",
    "تأمین اجتماعی",
    "سازمان سنجش",
    "کمیته امداد",
    "بهزیستی",
    "استانداری",
    "دستگاه اجرایی"
]


SENSITIVE_CATEGORIES = [
    "استخدام و فرصت شغلی",
    "خودرو و ثبت نام",
    "وام و تسهیلات",
    "یارانه و کالابرگ",
    "تعطیلی و اطلاعیه ها",
    "مزایده و مناقصه"
]


# =====================================================
# 4. TEXT UTILITIES
# =====================================================

def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def normalize_text(value):
    value = (value or "").lower()
    value = value.replace("ي", "ی")
    value = value.replace("ك", "ک")
    value = value.replace("‌", " ")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def contains_any(text, words):
    text = normalize_text(text)
    return any(normalize_text(word) in text for word in words)


def fingerprint(source_url, link, title):
    raw = normalize_text(source_url + link + title)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def similar_titles(first, second):
    first = normalize_text(first)
    second = normalize_text(second)

    if not first or not second:
        return False

    return SequenceMatcher(None, first, second).ratio() >= 0.88


# =====================================================
# 5. DATE UTILITIES
# =====================================================

def get_published_date(entry):
    parsed = (
        entry.get("published_parsed")
        or entry.get("updated_parsed")
    )

    if parsed:
        try:
            return datetime(*parsed[:6], tzinfo=timezone.utc)
        except Exception:
            pass

    return None


def is_recent(entry):
    published = get_published_date(entry)

    if published is None:
        return False

    age = datetime.now(timezone.utc) - published

    return timedelta(0) <= age <= timedelta(
        hours=MAX_NEWS_AGE_HOURS
    )


def format_date(entry):
    published = get_published_date(entry)

    if not published:
        return "تاریخ انتشار در منبع مشخص نشده"

    return published.strftime("%Y-%m-%d %H:%M UTC")


# =====================================================
# 6. QUALITY CHECKS
# =====================================================

def is_complete_job_post(text):
    text = normalize_text(text)

    has_organization = contains_any(
        text, OFFICIAL_ORGANIZATIONS
    )

    has_location = bool(re.search(
        r"(استان|شهرستان|شهر)\s+[\u0600-\u06FF]+|سراسر کشور|تمام کشور",
        text
    ))

    has_deadline = contains_any(
        text,
        [
            "مهلت ثبت",
            "آخرین مهلت",
            "تا تاریخ",
            "تا روز",
            "تا پایان",
            "مهلت ارسال",
            "پایان مهلت"
        ]
    )

    has_application = contains_any(
        text,
        [
            "ارسال رزومه",
            "ارسال درخواست",
            "ثبت نام در سامانه",
            "ثبت‌نام در سامانه",
            "مراجعه به سایت",
            "شماره تماس",
            "فرم استخدام",
            "لینک ثبت نام",
            "لینک ثبت‌نام",
            "سامانه جذب"
        ]
    )

    return (
        has_organization
        and has_location
        and has_deadline
        and has_application
    )


def is_valid_car_news(text):
    has_brand = contains_any(
        text,
        [
            "ایران خودرو",
            "ایران‌خودرو",
            "سایپا",
            "بهمن موتور",
            "کرمان موتور",
            "مدیران خودرو"
        ]
    )

    has_sales = contains_any(
        text,
        [
            "فروش فوری",
            "پیش فروش",
            "پیش‌فروش",
            "ثبت نام",
            "ثبت‌نام",
            "طرح فروش",
            "قرعه کشی",
            "قرعه‌کشی",
            "فروش اقساطی"
        ]
    )

    return has_brand and has_sales


def is_valid_auction(text):
    return (
        contains_any(text, ["مزایده", "مناقصه"])
        and contains_any(text, OFFICIAL_ORGANIZATIONS)
    )


def is_confirmed_closure(text):
    text = normalize_text(text)

    has_confirmation = contains_any(
        text,
        [
            "تعطیل اعلام شد",
            "تعطیل خواهند بود",
            "تعطیلی اعلام شد",
            "غیرحضوری اعلام شد",
            "فعالیت حضوری لغو شد",
            "با تصمیم استانداری",
            "طبق اعلام استانداری",
            "استانداری اعلام کرد",
            "آموزش و پرورش اعلام کرد"
        ]
    )

    has_location = bool(re.search(
        r"(استان|شهرستان|شهر)\s+[\u0600-\u06FF]+|سراسر کشور|تمام کشور",
        text
    ))

    has_date = contains_any(
        text,
        [
            "امروز",
            "فردا",
            "شنبه",
            "یکشنبه",
            "دوشنبه",
            "سه شنبه",
            "چهارشنبه",
            "پنجشنبه",
            "جمعه"
        ]
    ) or bool(re.search(
        r"\d{1,2}\s+(آذر|دی|بهمن|اسفند|فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان)",
        text
    ))

    return has_confirmation and has_location and has_date


def classify(title, summary):
    text = normalize_text(title + " " + summary)

    if not text:
        return None

    if contains_any(text, BLOCK_WORDS):
        return None

    for category, words in CATEGORY_WORDS.items():

        if not contains_any(text, words):
            continue

        if category == "استخدام و فرصت شغلی":
            if not is_complete_job_post(text):
                return None

        if category == "خودرو و ثبت نام":
            if not is_valid_car_news(text):
                return None

        if category == "مزایده و مناقصه":
            if not is_valid_auction(text):
                return None

        if category == "تعطیلی و اطلاعیه ها":
            if not is_confirmed_closure(text):
                return None

        return category

    return None


# =====================================================
# 7. DATABASE
# =====================================================

def connect_db():
    conn = sqlite3.connect(DB_PATH)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            title TEXT,
            link TEXT,
            source TEXT,
            category TEXT,
            published TEXT,
            created_at TEXT,
            telegram_sent INTEGER DEFAULT 0,
            rubika_sent INTEGER DEFAULT 0
        )
    """)

    conn.commit()

    return conn


def already_seen(conn, item_id):
    result = conn.execute(
        "SELECT id FROM items WHERE id = ?",
        (item_id,)
    ).fetchone()

    return result is not None


def duplicate_title(conn, title):
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=3)
    ).isoformat()

    rows = conn.execute(
        """
        SELECT title FROM items
        WHERE created_at >= ?
        """,
        (cutoff,)
    ).fetchall()

    return any(
        similar_titles(title, row[0] or "")
        for row in rows
    )


def daily_count(conn):
    today = datetime.now(timezone.utc).date().isoformat()

    row = conn.execute(
        """
        SELECT COUNT(*) FROM items
        WHERE created_at LIKE ?
        AND (telegram_sent = 1 OR rubika_sent = 1)
        """,
        (today + "%",)
    ).fetchone()

    return row[0] if row else 0


# =====================================================
# 8. SOURCE MANAGEMENT
# =====================================================

def load_sources():
    with open("sources.json", "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("ساختار sources.json باید یک فهرست باشد.")

    return data


# =====================================================
# 9. MESSAGE BUILDER
# =====================================================

def build_message(item):
    summary = item["summary"][:MAX_SUMMARY_LENGTH]

    message = (
        "🟦 کافی‌نت هوشمند ادراپانا\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"📌 {item['category']}\n\n"
        f"📰 {item['title']}\n\n"
        f"{summary}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"📅 تاریخ انتشار منبع: {item['date']}\n"
        f"🗞 منبع خبر: {item['source']}\n\n"
        "🔗 مشاهده خبر اصلی:\n"
        f"{item['link']}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "📢 عضویت در کانال‌های ادراپانا:\n\n"
        f"تلگرام: {TELEGRAM_LINK}\n"
        f"روبیکا: {RUBIKA_LINK}\n"
    )

    return message[:MAX_MESSAGE_LENGTH]


# =====================================================
# 10. TELEGRAM
# =====================================================

def send_telegram(message):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHANNEL:
        log.error("تنظیمات تلگرام ناقص است.")
        return False

    url = (
        f"https://api.telegram.org/bot"
        f"{TELEGRAM_TOKEN}/sendMessage"
    )

    try:
        response = SESSION.post(
            url,
            json={
                "chat_id": TELEGRAM_CHANNEL,
                "text": message,
                "disable_web_page_preview": True
            },
            timeout=25
        )

        response.raise_for_status()
        result = response.json()

        if result.get("ok"):
            log.info("ارسال تلگرام موفق بود.")
            return True

        log.error("خطای تلگرام: %s", result)
        return False

    except Exception as error:
        log.error("خطای ارتباط تلگرام: %s", error)
        return False


# =====================================================
# 11. RUBIKA
# =====================================================

def send_rubika(message):
    if not RUBIKA_TOKEN or not RUBIKA_CHANNEL:
        log.error("تنظیمات روبیکا ناقص است.")
        return False

    url = (
        f"https://botapi.rubika.ir/v3/"
        f"{RUBIKA_TOKEN}/sendMessage"
    )

    try:
        response = SESSION.post(
            url,
            json={
                "chat_id": RUBIKA_CHANNEL,
                "text": message
            },
            timeout=25
        )

        response.raise_for_status()
        result = response.json()

        status = str(result.get("status", "")).upper()

        if (
            status in ("OK", "SUCCESS")
            or result.get("ok") is True
        ):
            log.info("ارسال روبیکا موفق بود.")
            return True

        log.error("خطای روبیکا: %s", result)
        return False

    except Exception as error:
        log.error("خطای ارتباط روبیکا: %s", error)
        return False


# =====================================================
# 12. SEND TO BOTH CHANNELS
# =====================================================

def publish_item(conn, item_id, message):
    row = conn.execute(
        """
        SELECT telegram_sent, rubika_sent
        FROM items WHERE id = ?
        """,
        (item_id,)
    ).fetchone()

    if not row:
        return False

    telegram_sent, rubika_sent = row

    # هر دو کانال باید تنظیم شده باشند.
    if not all([
        TELEGRAM_TOKEN,
        TELEGRAM_CHANNEL,
        RUBIKA_TOKEN,
        RUBIKA_CHANNEL
    ]):
        log.error(
            "برای انتشار هم‌زمان، تنظیمات هر دو کانال لازم است."
        )
        return False

    if not telegram_sent:
        if send_telegram(message):
            conn.execute(
                "UPDATE items SET telegram_sent = 1 WHERE id = ?",
                (item_id,)
            )
            conn.commit()

    if not rubika_sent:
        if send_rubika(message):
            conn.execute(
                "UPDATE items SET rubika_sent = 1 WHERE id = ?",
                (item_id,)
            )
            conn.commit()

    result = conn.execute(
        """
        SELECT telegram_sent, rubika_sent
        FROM items WHERE id = ?
        """,
        (item_id,)
    ).fetchone()

    return bool(result and result[0] and result[1])


# =====================================================
# 13. COLLECT NEWS
# =====================================================

def collect_news():
    sources = load_sources()
    candidates = []

    for source in sources:

        if not source.get("enabled", False):
            continue

        source_name = source.get("name", "منبع نامشخص")
        source_url = source.get("url", "").strip()

        if not source_url:
            continue

        try:
            log.info("بررسی منبع: %s", source_name)

            feed = feedparser.parse(source_url)

            if getattr(feed, "bozo", False):
                log.warning("هشدار در دریافت منبع: %s", source_name)

            entries = feed.entries[:MAX_ITEMS_PER_SOURCE]

            for entry in entries:

                title = clean_text(entry.get("title", ""))
                link = entry.get("link", "").strip()

                summary = clean_text(
                    entry.get("summary", "")
                    or entry.get("description", "")
                )

                if not title or not link:
                    continue

                if not link.startswith(("https://", "http://")):
                    continue

                if not is_recent(entry):
                    continue

                category = classify(title, summary)

                if not category:
                    continue

                if len(summary) < 40:
                    log.info("خلاصه ناکافی: %s", title)
                    continue

                candidates.append({
                    "id": fingerprint(source_url, link, title),
                    "title": title,
                    "link": link,
                    "summary": summary,
                    "source": source_name,
                    "category": category,
                    "date": format_date(entry),
                    "published": get_published_date(entry)
                })

        except Exception as error:
            log.error(
                "خطا در منبع %s: %s",
                source_name,
                error
            )

    return candidates


# =====================================================
# 14. PROCESS NEWS
# =====================================================

def poll_once():
    conn = connect_db()

    try:
        candidates = collect_news()

        # خبرهای قدیمی‌تر ابتدا بررسی می‌شوند.
        candidates.sort(
            key=lambda item: item["published"] or datetime.min.replace(
                tzinfo=timezone.utc
            )
        )

        published_count = 0

        for item in candidates:

            if published_count >= MAX_POSTS_PER_CYCLE:
                break

            if daily_count(conn) >= MAX_POSTS_PER_DAY:
                log.info("سقف انتشار روزانه تکمیل شده است.")
                break

            if already_seen(conn, item["id"]):
                continue

            if duplicate_title(conn, item["title"]):
                log.info(
                    "خبر تکراری از منبع دیگر حذف شد: %s",
                    item["title"]
                )
                continue

            log.info(
                "خبر مناسب شناسایی شد: [%s] %s",
                item["category"],
                item["title"]
            )

            if not PUBLISH_ENABLED:
                log.info("حالت آزمایشی: انتشار غیرفعال است.")
                continue

            now = datetime.now(timezone.utc).isoformat()

            conn.execute(
                """
                INSERT INTO items (
                    id,
                    title,
                    link,
                    source,
                    category,
                    published,
                    created_at,
                    telegram_sent,
                    rubika_sent
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0)
                """,
                (
                    item["id"],
                    item["title"],
                    item["link"],
                    item["source"],
                    item["category"],
                    item["date"],
                    now
                )
            )

            conn.commit()

            message = build_message(item)

            if publish_item(conn, item["id"], message):
                published_count += 1
                log.info("انتشار کامل در هر دو کانال انجام شد.")

            else:
                log.warning(
                    "ارسال کامل نشد؛ وضعیت برای تلاش بعدی ذخیره شد."
                )

        # تلاش مجدد برای کانالی که ارسال قبلی به آن ناموفق بوده
        pending = conn.execute(
            """
            SELECT id, title, link, source, category, published
            FROM items
            WHERE telegram_sent = 0 OR rubika_sent = 0
            ORDER BY created_at ASC
            LIMIT 3
            """
        ).fetchall()

        for row in pending:
            item_id, title, link, source, category, published = row

            item = {
                "title": title,
                "link": link,
                "source": source,
                "category": category,
                "date": published,
                "summary": "برای مشاهده جزئیات و شرایط، خبر اصلی را بررسی کنید."
            }

            publish_item(
                conn,
                item_id,
                build_message(item)
            )

    except Exception as error:
        log.exception("خطا در چرخه بررسی اخبار: %s", error)

    finally:
        conn.close()


# =====================================================
# 15. TEST MESSAGE
# =====================================================

def send_test_message():
    message = (
        "🟦 کافی‌نت هوشمند ادراپانا\n\n"
        "✅ پیام آزمایشی ربات\n\n"
        "ارتباط ربات با کانال‌ها در حال بررسی است.\n\n"
        f"تلگرام: {TELEGRAM_LINK}\n"
        f"روبیکا: {RUBIKA_LINK}"
    )

    if not all([
        TELEGRAM_TOKEN,
        TELEGRAM_CHANNEL,
        RUBIKA_TOKEN,
        RUBIKA_CHANNEL
    ]):
        log.error("تنظیمات هر دو کانال کامل نیست.")
        return

    send_telegram(message)
    send_rubika(message)


# =====================================================
# 16. START
# =====================================================

if __name__ == "__main__":

    log.info("سامانه کافی‌نت هوشمند ادراپانا شروع شد.")

    log.info(
        "وضعیت انتشار خودکار: %s",
        "فعال" if PUBLISH_ENABLED else "غیرفعال"
    )

    if TEST_ON_START:
        send_test_message()

    while True:
        try:
            poll_once()

        except Exception as error:
            log.exception("خطای اصلی برنامه: %s", error)

        time.sleep(POLL_SECONDS)
