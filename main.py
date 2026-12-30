
import os
import re
import html
import json
import time
import hashlib
import logging
import sqlite3
import requests
import feedparser

from datetime import datetime, timezone, timedelta
from urllib.parse import quote_plus


# =====================================================
# 1. SETTINGS
# =====================================================

APP_NAME = "کافی‌نت هوشمند ادراپانا"

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHANNEL = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()

RUBIKA_TOKEN = os.getenv("RUBIKA_BOT_TOKEN", "").strip()
RUBIKA_CHANNEL = os.getenv("RUBIKA_CHANNEL_ID", "").strip()

DB_PATH = "data/news.db"

IRAN_TZ = timezone(timedelta(hours=3, minutes=30))

MAX_NEWS_AGE_HOURS = 72
MAX_ITEMS_PER_FEED = 25
MAX_POSTS_PER_RUN = 2
MAX_POSTS_PER_DAY = 6
MAX_MESSAGE_LENGTH = 3500

TELEGRAM_LINK = "https://t.me/rasadirann"
RUBIKA_LINK = "https://rubika.ir/AdrapanaToday"

REQUEST_TIMEOUT = 30

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 AdrapanaNewsEngine/2.0"
})


# =====================================================
# 2. LOGGING
# =====================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

log = logging.getLogger(APP_NAME)


# =====================================================
# 3. NEWS CATEGORIES
# =====================================================

TOPICS = {
    "یارانه و کالابرگ": {
        "query": "یارانه نقدی OR کالابرگ الکترونیکی OR دهک بندی OR حمایت معیشتی",
        "words": [
            "یارانه", "کالابرگ", "دهک", "حمایت معیشتی",
            "مستمری مددجویان"
        ]
    },

    "مالیات": {
        "query": "سازمان امور مالیاتی OR سامانه مودیان OR اظهارنامه مالیاتی OR مالیات اصناف",
        "words": [
            "مالیات", "مودیان", "مؤدیان", "اظهارنامه",
            "ارزش افزوده", "کارتخوان مالیاتی"
        ]
    },

    "خودرو و ثبت نام": {
        "query": "ثبت نام ایران خودرو OR فروش سایپا OR پیش فروش خودرو OR فروش خودرو",
        "words": [
            "ایران خودرو", "ایران‌خودرو", "سایپا",
            "ثبت نام خودرو", "ثبت‌نام خودرو",
            "پیش فروش خودرو", "پیش‌فروش خودرو",
            "فروش فوری", "طرح فروش خودرو", "قرعه کشی خودرو"
        ]
    },

    "مدارس و آموزش": {
        "query": "آموزش و پرورش OR ثبت نام مدارس OR امتحانات مدارس OR سنجش دانش آموزان",
        "words": [
            "آموزش و پرورش", "مدارس", "امتحانات",
            "ثبت نام مدارس", "ثبت‌نام مدارس",
            "سنجش نوآموزان", "هدایت تحصیلی"
        ]
    },

    "وام و تسهیلات": {
        "query": "وام ازدواج OR وام فرزندآوری OR وام مسکن OR تسهیلات بانکی",
        "words": [
            "وام", "تسهیلات", "فرزندآوری",
            "ازدواج", "وام مسکن", "وام اشتغال"
        ]
    },

    "بیمه و تامین اجتماعی": {
        "query": "تامین اجتماعی OR بیمه سلامت OR بیمه بیکاری OR بازنشستگان",
        "words": [
            "تامین اجتماعی", "تأمین اجتماعی",
            "بیمه", "بازنشستگان", "مستمری",
            "بیمه بیکاری", "سوابق بیمه"
        ]
    },

    "کارت سوخت و بنزین": {
        "query": "کارت سوخت OR سهمیه بنزین OR نرخ بنزین OR شرکت ملی پخش",
        "words": [
            "کارت سوخت", "سهمیه بنزین", "بنزین",
            "نرخ سوخت", "شرکت ملی پخش"
        ]
    },

    "دانشگاه و کنکور": {
        "query": "سازمان سنجش OR کنکور OR ثبت نام دانشگاه OR نتایج آزمون",
        "words": [
            "کنکور", "سنجش", "دانشگاه",
            "انتخاب رشته", "آزمون سراسری",
            "کارشناسی ارشد", "دکتری", "نتایج آزمون"
        ]
    },

    "بورس و بازار سرمایه": {
        "query": "بورس تهران OR شاخص بورس OR عرضه اولیه OR سامانه کدال",
        "words": [
            "بورس", "شاخص کل", "عرضه اولیه",
            "کدال", "سهام عدالت", "بازار سرمایه"
        ]
    },

    "استخدام و فرصت شغلی": {
        "query": "آزمون استخدامی OR آگهی استخدام OR جذب نیرو OR استخدام دستگاه های اجرایی",
        "words": [
            "استخدام", "جذب نیرو", "آزمون استخدامی",
            "فرصت شغلی", "دعوت به همکاری"
        ]
    },

    "ارز دیجیتال": {
        "query": "بیت کوین OR اتریوم OR تتر OR رمزارز OR ارز دیجیتال",
        "words": [
            "ارز دیجیتال", "رمزارز", "بیت کوین",
            "بیت‌کوین", "اتریوم", "تتر"
        ]
    },

    "سربازی و نظام وظیفه": {
        "query": "نظام وظیفه OR معافیت سربازی OR کسری خدمت OR امریه سربازی",
        "words": [
            "سربازی", "نظام وظیفه", "معافیت",
            "کسری خدمت", "امریه", "مشمولان"
        ]
    },

    "ثبت نام و خدمات اینترنتی": {
        "query": "ثبت نام اینترنتی OR سامانه خدمات دولت OR فراخوان ثبت نام OR مهلت ثبت نام",
        "words": [
            "ثبت نام", "ثبت‌نام", "سامانه",
            "فراخوان", "مهلت ثبت نام",
            "خدمات دولت", "درگاه ملی مجوزها"
        ]
    }
}


# =====================================================
# 4. TEXT UTILITIES
# =====================================================

def clean_text(value):
    value = re.sub(r"<[^>]*>", " ", value or "")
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

    for word in words:
        if normalize_text(word) in text:
            return True

    return False


def make_id(link, title):
    raw = normalize_text(link + title)
    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


# =====================================================
# 5. DATE UTILITIES
# =====================================================

def published_date(entry):
    parsed = (
        entry.get("published_parsed")
        or entry.get("updated_parsed")
    )

    if not parsed:
        return None

    try:
        return datetime(*parsed[:6], tzinfo=timezone.utc)
    except Exception:
        return None


def is_recent(entry):
    date = published_date(entry)

    if not date:
        return False

    age = datetime.now(timezone.utc) - date

    return (
        timedelta(0)
        <= age
        <= timedelta(hours=MAX_NEWS_AGE_HOURS)
    )


def iran_date(entry):
    date = published_date(entry)

    if not date:
        return "نامشخص"

    return date.astimezone(IRAN_TZ).strftime(
        "%Y/%m/%d - %H:%M"
    )


# =====================================================
# 6. CLASSIFICATION
# =====================================================

def classify(title, summary):
    text = normalize_text(title + " " + summary)

    for category, settings in TOPICS.items():
        if contains_any(text, settings["words"]):
            return category

    return None


# =====================================================
# 7. DATABASE
# =====================================================

def connect_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    conn = sqlite3.connect(DB_PATH, timeout=30)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS adrapana_items (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            summary TEXT,
            link TEXT NOT NULL,
            source TEXT,
            category TEXT,
            published TEXT,
            created_at TEXT NOT NULL,
            telegram_sent INTEGER DEFAULT 0,
            rubika_sent INTEGER DEFAULT 0
        )
    """)

    conn.commit()

    return conn


def save_item(conn, item):
    try:
        conn.execute("""
            INSERT OR IGNORE INTO adrapana_items (
                id, title, summary, link, source,
                category, published, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item["id"],
            item["title"],
            item["summary"],
            item["link"],
            item["source"],
            item["category"],
            item["published"],
            datetime.now(IRAN_TZ).isoformat()
        ))

        conn.commit()

    except sqlite3.Error as error:
        log.error("خطای ذخیره خبر: %s", error)


def get_pending(conn):
    return conn.execute("""
        SELECT id, title, summary, link, source,
               category, published,
               telegram_sent, rubika_sent
        FROM adrapana_items
        WHERE telegram_sent = 0 OR rubika_sent = 0
        ORDER BY published DESC
        LIMIT 50
    """).fetchall()


def already_completed_today(conn):
    today = datetime.now(IRAN_TZ).date().isoformat()

    result = conn.execute("""
        SELECT COUNT(*)
        FROM adrapana_items
        WHERE created_at LIKE ?
        AND telegram_sent = 1
        AND rubika_sent = 1
    """, (today + "%",)).fetchone()

    return result[0] if result else 0


# =====================================================
# 8. GOOGLE NEWS RSS
# =====================================================

def make_feed_url(query):
    search_query = f"({query}) when:3d"

    return (
        "https://news.google.com/rss/search?q="
        + quote_plus(search_query)
        + "&hl=fa&gl=IR&ceid=IR:fa"
    )


def fetch_feed(url):
    response = SESSION.get(
        url,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    return feedparser.parse(response.content)


def collect_news():
    candidates = []

    for category, settings in TOPICS.items():

        try:
            url = make_feed_url(settings["query"])

            log.info("بررسی دسته: %s", category)

            feed = fetch_feed(url)

            for entry in feed.entries[:MAX_ITEMS_PER_FEED]:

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

                detected_category = classify(title, summary)

                if not detected_category:
                    continue

                source_info = entry.get("source", {})
                source_name = clean_text(
                    source_info.get("title", "")
                ) or "Google News"

                candidates.append({
                    "id": make_id(link, title),
                    "title": title,
                    "summary": summary[:900],
                    "link": link,
                    "source": source_name,
                    "category": detected_category,
                    "published": published_date(entry).isoformat()
                })

        except requests.RequestException as error:
            log.error(
                "خطای دریافت خبر در دسته %s: %s",
                category,
                error
            )

        except Exception:
            log.exception(
                "خطای غیرمنتظره در دسته %s",
                category
            )

        time.sleep(1)

    unique = {}

    for item in candidates:
        unique[item["id"]] = item

    result = list(unique.values())

    result.sort(
        key=lambda item: item["published"],
        reverse=True
    )

    log.info("تعداد خبرهای جدید جمع‌آوری‌شده: %s", len(result))

    return result


# =====================================================
# 9. MESSAGE BUILDER
# =====================================================

def build_message(item):
    summary = item["summary"]

    if not summary:
        summary = "برای مشاهده جزئیات و متن کامل، خبر اصلی را دنبال کنید."

    message = (
        "🟦 کافی‌نت هوشمند ادراپانا\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"📌 دسته‌بندی: {item['category']}\n\n"
        f"📰 {item['title']}\n\n"
        f"{summary}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"📅 تاریخ انتشار: {item['date']}\n"
        f"🗞 منبع: {item['source']}\n\n"
        "🔗 متن کامل خبر:\n"
        f"{item['link']}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "📢 کانال‌های ادراپانا:\n"
        f"تلگرام: {TELEGRAM_LINK}\n"
        f"روبیکا: {RUBIKA_LINK}\n"
    )

    return message[:MAX_MESSAGE_LENGTH]


# =====================================================
# 10. TELEGRAM SENDER
# =====================================================

def send_telegram(message):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHANNEL:
        log.error("اطلاعات تلگرام ناقص است.")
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
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        result = response.json()

        if result.get("ok") is True:
            log.info("ارسال تلگرام موفق بود.")
            return True

        log.error("پاسخ ناموفق تلگرام: %s", result)
        return False

    except ValueError:
        log.error("پاسخ تلگرام JSON معتبر نیست.")
        return False

    except requests.RequestException as error:
        log.error("خطای ارتباط تلگرام: %s", error)
        return False

    except Exception:
        log.exception("خطای ناشناخته تلگرام")
        return False


# =====================================================
# 11. RUBIKA SENDER
# =====================================================

def send_rubika(message):
    if not RUBIKA_TOKEN or not RUBIKA_CHANNEL:
        log.error("اطلاعات روبیکا ناقص است.")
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
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        try:
            result = response.json()
        except ValueError:
            log.error(
                "پاسخ روبیکا JSON معتبر نیست: %s",
                response.text[:300]
            )
            return False

        status = str(result.get("status", "")).upper()

        if status == "OK":
            log.info("ارسال روبیکا موفق بود.")
            return True

        log.error("پاسخ ناموفق روبیکا: %s", result)
        return False

    except requests.RequestException as error:
        log.error("خطای ارتباط روبیکا: %s", error)
        return False

    except Exception:
        log.exception("خطای ناشناخته روبیکا")
        return False


# =====================================================
# 12. PUBLISH NEWS
# =====================================================

def publish_item(conn, row):
    (
        item_id,
        title,
        summary,
        link,
        source,
        category,
        published,
        telegram_sent,
        rubika_sent
    ) = row

    item = {
        "title": title,
        "summary": summary or "",
        "link": link,
        "source": source or "نامشخص",
        "category": category,
        "date": "نامشخص"
    }

    try:
        date = datetime.fromisoformat(published)

        item["date"] = date.astimezone(IRAN_TZ).strftime(
            "%Y/%m/%d - %H:%M"
        )
    except Exception:
        pass

    message = build_message(item)

    if not telegram_sent:
        if send_telegram(message):
            conn.execute("""
                UPDATE adrapana_items
                SET telegram_sent = 1
                WHERE id = ?
            """, (item_id,))
            conn.commit()

    if not rubika_sent:
        if send_rubika(message):
            conn.execute("""
                UPDATE adrapana_items
                SET rubika_sent = 1
                WHERE id = ?
            """, (item_id,))
            conn.commit()


# =====================================================
# 13. MAIN PROCESS
# =====================================================

def main():
    log.info("شروع اجرای %s", APP_NAME)

    missing = []

    if not TELEGRAM_TOKEN:
        missing.append("TELEGRAM_BOT_TOKEN")

    if not TELEGRAM_CHANNEL:
        missing.append("TELEGRAM_CHANNEL_ID")

    if not RUBIKA_TOKEN:
        missing.append("RUBIKA_BOT_TOKEN")

    if not RUBIKA_CHANNEL:
        missing.append("RUBIKA_CHANNEL_ID")

    if missing:
        log.error(
            "تنظیمات زیر ثبت نشده‌اند: %s",
            ", ".join(missing)
        )
        return

    conn = connect_db()

    try:
        # ابتدا خبرهای قبلی که هنوز در یکی از کانال‌ها
        # ارسال نشده‌اند، بررسی می‌شوند.

        candidates = collect_news()

        for item in candidates:
            save_item(conn, item)

        sent_today = already_completed_today(conn)

        pending = get_pending(conn)

        published_count = 0

        for row in pending:

            if published_count >= MAX_POSTS_PER_RUN:
                break

            if sent_today >= MAX_POSTS_PER_DAY:
                log.info("سقف انتشار روزانه تکمیل شده است.")
                break

            publish_item(conn, row)

            status = conn.execute("""
                SELECT telegram_sent, rubika_sent
                FROM adrapana_items
                WHERE id = ?
            """, (row[0],)).fetchone()

            if status and status[0] and status[1]:
                published_count += 1
                sent_today += 1

        log.info(
            "پایان اجرا | انتشار کامل این نوبت: %s",
            published_count
        )

    except Exception:
        log.exception("خطای اصلی در اجرای برنامه")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
