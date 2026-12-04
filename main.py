import os
import re
import json
import time
import html
import hashlib
import sqlite3
import requests
import feedparser

from datetime import datetime, timezone, timedelta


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
    "قتل", "سرقت", "نزاع", "انفجار",
    "حادثه مرگبار", "تصادف", "سوانح رانندگی",
    "قاچاق مواد مخدر", "مواد مخدر", "مشروبات الکلی",
    "بازداشت", "دستگیر شد", "دستگیری", "کشف مواد",
    "کشف حجاب", "درگیری مسلحانه", "آتش سوزی",
    "آتش‌سوزی", "غرق شد", "جان باخت", "فوت کرد",
    "کشته شد", "مجروح شد", "مصدوم شد"
]


CATEGORIES = {
    "خودرو و ثبت نام": [
        "فروش فوری ایران خودرو",
        "فروش فوری ایران‌خودرو",
        "پیش فروش ایران خودرو",
        "پیش‌فروش ایران خودرو",
        "ثبت نام ایران خودرو",
        "ثبت‌نام ایران خودرو",
        "طرح فروش ایران خودرو",
        "قرعه کشی ایران خودرو",
        "قرعه‌کشی ایران خودرو",
        "فروش فوری سایپا",
        "پیش فروش سایپا",
        "پیش‌فروش سایپا",
        "ثبت نام سایپا",
        "ثبت‌نام سایپا",
        "طرح فروش سایپا",
        "قرعه کشی سایپا",
        "قرعه‌کشی سایپا",
        "فروش فوری بهمن موتور",
        "پیش فروش بهمن موتور",
        "پیش‌فروش بهمن موتور",
        "ثبت نام بهمن موتور",
        "ثبت‌نام بهمن موتور",
        "طرح فروش بهمن موتور",
        "فروش محصولات ایران خودرو",
        "فروش محصولات سایپا",
        "فروش محصولات بهمن موتور",
        "آغاز ثبت نام خودرو",
        "آغاز ثبت‌نام خودرو",
        "مهلت ثبت نام خودرو",
        "مهلت ثبت‌نام خودرو",
        "تمدید ثبت نام خودرو",
        "تمدید ثبت‌نام خودرو",
        "سامانه فروش ایران خودرو",
        "سامانه فروش سایپا",
        "سامانه فروش بهمن موتور"
    ],

    "مزایده و مناقصه": [
        "مزایده رسمی",
        "آگهی مزایده",
        "برگزاری مزایده",
        "مزایده خودرو",
        "مزایده خودروهای",
        "مزایده املاک",
        "مزایده ملک",
        "مزایده ماشین آلات",
        "مزایده ماشین‌آلات",
        "مزایده تجهیزات",
        "مزایده اموال",
        "مزایده دولتی",
        "مزایده دستگاه‌های اجرایی",
        "سامانه تدارکات الکترونیکی دولت",
        "ستاد ایران",
        "setadiran.ir",
        "مناقصه رسمی",
        "آگهی مناقصه"
    ],

    "استخدام و شغل": [
        "استخدام",
        "جذب نیرو",
        "آزمون استخدامی",
        "فرصت شغلی",
        "شرایط استخدام",
        "آگهی استخدام",
        "جذب کارمند",
        "دعوت به همکاری",
        "استخدام نیروی انسانی",
        "ثبت نام آزمون استخدامی",
        "ثبت‌نام آزمون استخدامی",
        "آزمون جذب نیرو"
    ],

    "تعطیلی و اطلاعیه‌ها": [
        "تعطیلی مدارس",
        "تعطیلی مدرسه",
        "تعطیلی دانشگاه‌ها",
        "تعطیلی دانشگاه",
        "تعطیلی ادارات",
        "تعطیلی بانک‌ها",
        "تعطیلی بانک",
        "مدارس تعطیل اعلام شد",
        "مدارس فردا تعطیل هستند",
        "مدارس امروز تعطیل هستند",
        "دانشگاه تعطیل اعلام شد",
        "ادارات تعطیل اعلام شد",
        "بانک‌ها تعطیل اعلام شد",
        "تعطیلی فردا",
        "تعطیلی امروز",
        "تعطیلی سراسری",
        "تعطیلی استان",
        "تعطیلی شهرستان",
        "تعطیلی در شهر",
        "غیرحضوری شدن مدارس",
        "مدارس غیرحضوری",
        "فعالیت مدارس به صورت غیرحضوری",
        "آموزش مجازی مدارس",
        "تعطیلی به علت آلودگی هوا",
        "تعطیلی به علت برودت هوا",
        "تعطیلی به علت سرما",
        "تعطیلی به علت گرما",
        "تغییر ساعت کاری ادارات",
        "دورکاری ادارات"
    ],

    "ورزش": [
        "انتقال رسمی بازیکن",
        "رسماً به تیم پیوست",
        "قرارداد رسمی بازیکن",
        "تمدید قرارداد بازیکن",
        "نتیجه نهایی",
        "نتایج نهایی",
        "نتیجه بازی",
        "نتیجه دیدار",
        "با نتیجه",
        "به برتری رسید",
        "مساوی شد",
        "شکست داد",
        "جدول رده بندی",
        "جدول رده‌بندی",
        "رده بندی لیگ برتر",
        "رده‌بندی لیگ برتر",
        "جدول لیگ برتر",
        "برنامه مسابقات",
        "برنامه بازی ها",
        "برنامه بازی‌ها",
        "زمان برگزاری مسابقه",
        "ساعت برگزاری مسابقه",
        "ساعت بازی",
        "تاریخ برگزاری دیدار",
        "هفته لیگ برتر",
        "تیم ملی ایران",
        "تیم ملی فوتبال ایران",
        "بازی تیم ملی",
        "مسابقات تیم ملی",
        "جام ملت های آسیا",
        "جام ملت‌های آسیا",
        "انتخابی جام جهانی"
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
        "قیمت طلای ۱۸ عیار",
        "قیمت طلای ۱۸عیار",
        "بازار طلا",
        "بازار ارز",
        "بازار سکه",
        "شاخص بورس",
        "بورس تهران",
        "بازار سرمایه",
        "عرضه اولیه",
        "قیمت بیت کوین",
        "قیمت بیت‌کوین",
        "قیمت تتر",
        "بازار رمزارز",
        "بازار رمز ارز"
    ],

    "وام و تسهیلات": [
        "وام ازدواج",
        "وام فرزندآوری",
        "وام مسکن",
        "وام اشتغال",
        "وام ضروری",
        "وام بانکی",
        "تسهیلات بانکی",
        "ثبت نام وام",
        "ثبت‌نام وام",
        "شرایط دریافت وام",
        "آغاز ثبت نام وام",
        "آغاز ثبت‌نام وام"
    ]
}


ACTION_WORDS = [
    "ثبت نام", "ثبت‌نام", "سامانه", "درخواست",
    "نام نویسی", "نام‌نویسی", "مشاهده شرایط",
    "شرایط استخدام", "ورود به سامانه", "خرید خودرو",
    "دریافت وام", "فرم ثبت نام", "فرم ثبت‌نام",
    "شرکت در مزایده", "ورود به مزایده",
    "دریافت اسناد", "ارسال پیشنهاد"
]


OFFICIAL_JOB_ORGANIZATIONS = [
    "بانک", "وزارت آموزش و پرورش", "آموزش و پرورش",
    "وزارت بهداشت", "دانشگاه علوم پزشکی",
    "وزارت علوم", "دانشگاه", "بیمارستان",
    "اورژانس", "نیروی انتظامی", "فراجا",
    "پلیس", "ارتش", "نیروی زمینی ارتش",
    "سپاه", "وزارت دفاع", "شهرداری",
    "سازمان دولتی", "دستگاه اجرایی",
    "وزارتخانه", "سازمان سنجش"
]


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def normalize_text(value):
    value = (value or "").lower()
    value = value.replace("ي", "ی").replace("ك", "ک")
    value = value.replace("‌", " ")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def contains_any(text, words):
    normalized = normalize_text(text)
    return any(normalize_text(word) in normalized for word in words)


def is_complete_job_post(text):
    text = normalize_text(text)

    has_organization = contains_any(
        text, OFFICIAL_JOB_ORGANIZATIONS
    )

    location_patterns = [
        r"استان\s+[\u0600-\u06FF]+",
        r"شهرستان\s+[\u0600-\u06FF]+",
        r"شهر\s+[\u0600-\u06FF]+",
        r"محل\s+خدمت\s*[:：]?\s*[\u0600-\u06FF]+",
        r"محل\s+استخدام\s*[:：]?\s*[\u0600-\u06FF]+",
        r"سراسر\s+کشور",
        r"تمام\s+کشور"
    ]

    has_location = any(
        re.search(pattern, text)
        for pattern in location_patterns
    )

    deadline_patterns = [
        r"مهلت.{0,50}(ثبت.?نام|ارسال|درخواست|رزومه)",
        r"آخرین مهلت",
        r"تا تاریخ",
        r"تا روز",
        r"تا پایان",
        r"مهلت ارسال",
        r"مهلت ثبت",
        r"پایان مهلت",
        r"مهلت نام نویسی",
        r"مهلت نام‌نویسی"
    ]

    has_deadline = any(
        re.search(pattern, text)
        for pattern in deadline_patterns
    )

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
        "درخواست استخدام",
        "سامانه جذب",
        "سایت سازمان"
    ]

    has_application_method = contains_any(
        text, application_patterns
    )

    return (
        has_organization
        and has_location
        and has_deadline
        and has_application_method
    )


def is_valid_car_announcement(text):
    text = normalize_text(text)

    automakers = [
        "ایران خودرو", "ایران‌خودرو",
        "سایپا", "بهمن موتور", "کرمان موتور",
        "مدیران خودرو", "فردا موتور",
        "ایران خودرو دیزل", "سایپا دیزل"
    ]

    sales_terms = [
        "فروش فوری", "پیش فروش", "پیش‌فروش",
        "ثبت نام", "ثبت‌نام", "طرح فروش",
        "قرعه کشی", "قرعه‌کشی",
        "فروش فوق العاده", "فروش فوق‌العاده",
        "فروش نقدی", "فروش اقساطی"
    ]

    return (
        contains_any(text, automakers)
        and contains_any(text, sales_terms)
    )


def is_valid_auction(text):
    text = normalize_text(text)

    has_auction = contains_any(
        text, ["مزایده", "مناقصه"]
    )

    has_official_context = contains_any(
        text,
        [
            "دولتی", "سازمان", "اداره کل",
            "وزارت", "شهرداری", "بانک",
            "شرکت دولتی", "دستگاه اجرایی",
            "ستاد ایران", "setadiran.ir",
            "سامانه تدارکات الکترونیکی دولت"
        ]
    )

    return has_auction and has_official_context


def is_confirmed_closure(text):
    text = normalize_text(text)

    confirmed_terms = [
        "تعطیل اعلام شد",
        "تعطیل خواهند بود",
        "تعطیل است",
        "تعطیل هستند",
        "تعطیلی اعلام شد",
        "غیرحضوری اعلام شد",
        "غیرحضوری خواهند بود",
        "فعالیت حضوری لغو شد",
        "فعالیت مدارس لغو شد",
        "فعالیت دانشگاه لغو شد",
        "با تصمیم استانداری",
        "طبق اعلام استانداری",
        "روابط عمومی اعلام کرد",
        "آموزش و پرورش اعلام کرد",
        "استانداری اعلام کرد"
    ]

    location_patterns = [
        r"استان\s+[\u0600-\u06FF]+",
        r"شهرستان\s+[\u0600-\u06FF]+",
        r"شهر\s+[\u0600-\u06FF]+",
        r"در\s+[\u0600-\u06FF]+\s+تعطیل",
        r"مدارس\s+[\u0600-\u06FF]+\s+تعطیل",
        r"تمام\s+کشور",
        r"سراسر\s+کشور"
    ]

    has_location = any(
        re.search(pattern, text)
        for pattern in location_patterns
    )

    date_patterns = [
        r"امروز",
        r"فردا",
        r"روز\s+شنبه|یکشنبه|دوشنبه|سه شنبه|چهارشنبه|پنجشنبه|جمعه",
        r"\d{1,2}\s+(?:آذر|دی|بهمن|اسفند|فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان)"
    ]

    has_date = any(
        re.search(pattern, text)
        for pattern in date_patterns
    )

    return (
        contains_any(text, confirmed_terms)
        and has_location
        and has_date
    )


def is_important_sports_news(text):
    text = normalize_text(text)

    sport_terms = [
        "فوتبال", "والیبال", "بسکتبال", "کشتی",
        "فوتسال", "تنیس", "لیگ برتر",
        "تیم ملی", "جام جهانی", "جام ملت‌ها",
        "جام ملت های آسیا", "المپیک"
    ]

    important_terms = [
        "نتیجه نهایی", "نتیجه بازی", "نتیجه دیدار",
        "با نتیجه", "به برتری رسید", "مساوی شد",
        "شکست داد", "جدول رده بندی", "جدول رده‌بندی",
        "رده بندی لیگ برتر", "رده‌بندی لیگ برتر",
        "برنامه مسابقات", "برنامه بازی ها",
        "برنامه بازی‌ها", "ساعت بازی",
        "زمان برگزاری مسابقه", "ساعت برگزاری مسابقه",
        "تاریخ برگزاری دیدار", "انتقال رسمی بازیکن",
        "رسماً به تیم پیوست", "قرارداد رسمی بازیکن",
        "تمدید قرارداد بازیکن", "بازی تیم ملی",
        "مسابقات تیم ملی", "انتخابی جام جهانی"
    ]

    return (
        contains_any(text, sport_terms)
        and contains_any(text, important_terms)
    )


def classify(title, summary="", source_category=""):
    text = normalize_text(title + " " + summary)

    if not text:
        return None

    if contains_any(text, BLOCK_WORDS):
        return None

    if contains_any(
        text,
        [
            "استخدام", "جذب نیرو", "آزمون استخدامی",
            "فرصت شغلی", "شرایط استخدام",
            "آگهی استخدام", "جذب کارمند",
            "دعوت به همکاری"
        ]
    ):
        if is_complete_job_post(text):
            return "استخدام و شغل"

        print("[حذف آگهی استخدام ناقص]", title)
        return None

    if contains_any(
        text,
        [
            "تعطیلی مدارس", "تعطیلی مدرسه",
            "تعطیلی دانشگاه", "تعطیلی ادارات",
            "تعطیلی بانک", "مدارس تعطیل",
            "دانشگاه تعطیل", "غیرحضوری",
            "غیر حضوری", "آموزش مجازی",
            "تعطیلی فردا", "تعطیلی امروز",
            "تعطیلی استان", "تعطیلی شهرستان",
            "تغییر ساعت کاری", "دورکاری ادارات"
        ]
    ):
        if is_confirmed_closure(text):
            return "تعطیلی و اطلاعیه‌ها"

        print("[حذف تعطیلی بدون تأیید، تاریخ یا محدوده]", title)
        return None

    if contains_any(
        text,
        [
            "فروش فوری", "پیش فروش", "پیش‌فروش",
            "ثبت نام خودرو", "ثبت‌نام خودرو",
            "قرعه کشی خودرو", "قرعه‌کشی خودرو",
            "طرح فروش خودرو", "فروش محصولات"
        ]
    ):
        if is_valid_car_announcement(text):
            return "خودرو و ثبت نام"

        print("[حذف خبر خودروی غیررسمی یا نامعتبر]", title)
        return None

    if contains_any(text, ["مزایده", "مناقصه"]):
        if is_valid_auction(text):
            return "مزایده و مناقصه"

        print("[حذف مزایده بدون نشانه منبع رسمی]", title)
        return None

    if is_important_sports_news(text):
        return "ورزش"

    if contains_any(
        text,
        [
            "قیمت دلار", "نرخ دلار", "قیمت ارز",
            "نرخ ارز", "قیمت یورو", "قیمت طلا",
            "قیمت سکه", "نرخ سکه", "بازار طلا",
            "بازار ارز", "بازار سکه", "شاخص بورس",
            "بورس تهران", "بازار سرمایه",
            "عرضه اولیه", "قیمت بیت کوین",
            "قیمت بیت‌کوین", "قیمت تتر",
            "بازار رمزارز", "بازار رمز ارز"
        ]
    ):
        return "بازار و سرمایه"

    if contains_any(
        text,
        [
            "وام ازدواج", "وام فرزندآوری",
            "وام مسکن", "وام اشتغال",
            "وام ضروری", "وام بانکی",
            "تسهیلات بانکی", "ثبت نام وام",
            "ثبت‌نام وام", "شرایط دریافت وام"
        ]
    ):
        return "وام و تسهیلات"

    return None


def extract_action_link(entry):
    possible_fields = []

    for field in ("content", "summary_detail", "description", "summary"):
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
            anchor_text = normalize_text(clean_text(anchor_text))

            if (
                url.startswith("https://")
                and contains_any(anchor_text, ACTION_WORDS)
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
                    entry.get("summary", "")
                    or entry.get("description", "")
                )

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
                    print("[خبر تکراری - همان منبع]", title)
                    continue

                normalized_title = normalize_text(title)

                cutoff = (
                    datetime.now(timezone.utc) - timedelta(days=3)
                ).isoformat()

                recent_items = conn.execute(
                    "SELECT title FROM items WHERE published >= ?",
                    (cutoff,)
                ).fetchall()

                duplicate = False

                for old_item in recent_items:
                    old_title = normalize_text(old_item[0] or "")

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

                if not PUBLISH_ENABLED:
                    print("انتشار غیرفعال است؛ خبر ثبت نشد.")
                    continue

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
                    "📢 کانال رصد فرصت ایران:\n"
                    "https://t.me/rasadirann"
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
            print(
                "خطا در منبع",
                source.get("name"),
                ":",
                error
            )

    conn.close()


if __name__ == "__main__":
    print("سامانه رصد فرصت ایران آغاز شد.")
    print(
        "انتشار خودکار:",
        "فعال" if PUBLISH_ENABLED else "غیرفعال"
    )

    if TEST_TELEGRAM_ON_START:
        print("ارسال پیام آزمایشی...")
        send_test_message()

    while True:
        try:
            poll_once()
        except Exception as error:
            print("خطای برنامه:", error)

        time.sleep(POLL_SECONDS)
