
import os
import sqlite3
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# ---------------- تنظیمات اصلی ----------------

BOT_TOKEN ="9003136004:AAGBzxTSwGWvomoyTX26ksiv5DQLGzJ02t8"
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tehran")

DB_NAME = "salon.db"
SERVICE_DURATION = 90
BOOKING_DAYS = 14

SLOTS = [
    ("08:30", "10:00"),
    ("10:00", "11:30"),
    ("17:30", "19:00"),
    ("19:00", "20:30"),
]

# ---------------- فهرست خدمات ----------------

SERVICES = {
    1: {
        "name": "پاکسازی تخصصی",
        "price": "۸۰۰٬۰۰۰ تومان",
    },
    2: {
        "name": "کنترل چربی",
        "price": "۱٬۰۰۰٬۰۰۰ تومان",
    },
    3: {
        "name": "آبرسانی تخصصی",
        "price": "۱٬۰۰۰٬۰۰۰ تا ۱٬۳۰۰٬۰۰۰ تومان",
    },
    4: {
        "name": "آبرسانی و اکسیژن‌رسانی",
        "price": "۱٬۵۰۰٬۰۰۰ تومان",
    },
    5: {
        "name": "پکیج کاربوکسی",
        "price": "۲٬۵۰۰٬۰۰۰ تومان",
    },
    6: {
        "name": "اسیدتراپی",
        "price": "۱٬۵۰۰٬۰۰۰ تا ۲٬۰۰۰٬۰۰۰ تومان",
    },
    7: {
        "name": "سوپرفیشال",
        "price": "۲٬۰۰۰٬۰۰۰ تا ۲٬۳۰۰٬۰۰۰ تومان",
    },
    8: {
        "name": "پلاژن‌تراپی",
        "price": "۱٬۵۰۰٬۰۰۰ تومان",
    },
    9: {
        "name": "فیشال VIP",
        "price": "۴٬۰۰۰٬۰۰۰ تومان",
    },
    10: {
        "name": "فیشال CIP",
        "price": "۵٬۰۰۰٬۰۰۰ تومان",
    },
}


# ---------------- پایگاه داده ----------------

def connect_db():
    return sqlite3.connect(DB_NAME)


def init_db():
    with connect_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                customer_name TEXT,
                username TEXT,
                service_id INTEGER NOT NULL,
                booking_date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                status TEXT DEFAULT 'confirmed',
                created_at TEXT
            )
        """)


# ---------------- ابزارهای کمکی ----------------

def now():
    return datetime.now(ZoneInfo(TIMEZONE))


def to_persian_digits(value):
    return str(value).translate(
        str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    )


def format_date(value):
    return to_persian_digits(value)


def get_slot_datetime(day, start, end):
    start_dt = datetime.strptime(
        f"{day} {start}", "%Y-%m-%d %H:%M"
    )
    end_dt = datetime.strptime(
        f"{day} {end}", "%Y-%m-%d %H:%M"
    )
    return start_dt, end_dt


def is_slot_available(day, start, end):
    start_dt, end_dt = get_slot_datetime(day, start, end)

    if start_dt <= now().replace(tzinfo=None):
        return False

    with connect_db() as db:
        result = db.execute("""
            SELECT COUNT(*) FROM bookings
            WHERE booking_date = ?
            AND status = 'confirmed'
            AND start_time < ?
            AND end_time > ?
        """, (
            day,
            end_dt.strftime("%H:%M"),
            start_dt.strftime("%H:%M"),
        )).fetchone()

    return result[0] == 0


def save_booking(user, service_id, day, start, end):
    start_dt, end_dt = get_slot_datetime(day, start, end)

    if start_dt <= now().replace(tzinfo=None):
        return False

    with connect_db() as db:
        db.execute("BEGIN IMMEDIATE")

        conflict = db.execute("""
            SELECT COUNT(*) FROM bookings
            WHERE booking_date = ?
            AND status = 'confirmed'
            AND start_time < ?
            AND end_time > ?
        """, (
            day,
            end,
            start,
        )).fetchone()[0]

        if conflict:
            return False

        db.execute("""
            INSERT INTO bookings (
                user_id,
                customer_name,
                username,
                service_id,
                booking_date,
                start_time,
                end_time,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
        """, (
            user.id,
            user.full_name,
            user.username or "",
            service_id,
            day,
            start,
            end,
            now().isoformat(),
        ))

    return True


# ---------------- منوی اصلی ----------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("رزرو نوبت", callback_data="services")],
        [InlineKeyboardButton("نوبت‌های من", callback_data="mybookings")],
    ]

    await update.message.reply_text(
        "سلام 🌸\n"
        "به سامانه نوبت‌دهی سالن زیبایی خوش آمدید.\n\n"
        "برای رزرو نوبت یا مشاهده نوبت‌های قبلی خود یکی از گزینه‌ها را انتخاب کنید.",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------------- نمایش خدمات ----------------

async def show_services(query):
    keyboard = []

    for service_id, service in SERVICES.items():
        text = f"{service['name']} | {service['price']}"
        keyboard.append([
            InlineKeyboardButton(
                text,
                callback_data=f"service_{service_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton("بازگشت به منوی اصلی", callback_data="home")
    ])

    await query.edit_message_text(
        "🌸 لطفاً پکیج موردنظر خود را انتخاب کنید:\n\n"
        "مدت زمان تمام خدمات: ۹۰ دقیقه",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------------- انتخاب تاریخ ----------------

async def show_dates(query):
    keyboard = []

    for i in range(BOOKING_DAYS):
        day = now().date() + timedelta(days=i)
        day_text = day.strftime("%Y-%m-%d")

        keyboard.append([
            InlineKeyboardButton(
                to_persian_digits(day.strftime("%Y/%m/%d")),
                callback_data=f"date_{day_text}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton("بازگشت", callback_data="services")
    ])

    await query.edit_message_text(
        "📅 لطفاً تاریخ موردنظر خود را انتخاب کنید:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------------- نمایش ساعت‌های آزاد ----------------

async def show_slots(query, context, day):
    context.user_data["selected_date"] = day

    keyboard = []

    for index, (start, end) in enumerate(SLOTS):
        if is_slot_available(day, start, end):
            keyboard.append([
                InlineKeyboardButton(
                    f"{to_persian_digits(start)} تا {to_persian_digits(end)}",
                    callback_data=f"slot_{index}"
                )
            ])

    keyboard.append([
        InlineKeyboardButton("بازگشت به تاریخ‌ها", callback_data="dates")
    ])

    if len(keyboard) == 1:
        message = "متأسفانه در این تاریخ نوبت آزادی وجود ندارد."
    else:
        message = "🕒 ساعت موردنظر خود را انتخاب کنید:"

    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------------- تأیید رزرو ----------------

async def confirm_booking(query, context, slot_index):
    service_id = context.user_data.get("selected_service")
    day = context.user_data.get("selected_date")

    if not service_id or not day:
        await query.edit_message_text(
            "اطلاعات رزرو پیدا نشد. لطفاً از ابتدا شروع کنید."
        )
        return

    start, end = SLOTS[slot_index]
    service = SERVICES[service_id]

    keyboard = [
        [
            InlineKeyboardButton("تأیید نهایی رزرو", callback_data="confirm"),
        ],
        [
            InlineKeyboardButton("انصراف", callback_data="home"),
        ],
    ]

    context.user_data["selected_slot"] = slot_index

    await query.edit_message_text(
        "لطفاً اطلاعات رزرو خود را بررسی کنید:\n\n"
        f"🌸 خدمت: {service['name']}\n"
        f"💰 قیمت: {service['price']}\n"
        f"📅 تاریخ: {to_persian_digits(day)}\n"
        f"🕒 ساعت: {to_persian_digits(start)} تا {to_persian_digits(end)}\n"
        "⏱ مدت خدمت: ۹۰ دقیقه\n\n"
        "آیا رزرو را تأیید می‌کنید؟",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def complete_booking(query, context):
    service_id = context.user_data.get("selected_service")
    day = context.user_data.get("selected_date")
    slot_index = context.user_data.get("selected_slot")

    if service_id is None or day is None or slot_index is None:
        await query.edit_message_text(
            "اطلاعات رزرو ناقص است. لطفاً دوباره اقدام کنید."
        )
        return

    start, end = SLOTS[slot_index]
    user = query.from_user

    success = save_booking(user, service_id, day, start, end)

    if not success:
        await query.edit_message_text(
            "متأسفانه این ساعت دیگر آزاد نیست یا زمان آن گذشته است.\n"
            "لطفاً یک ساعت دیگر انتخاب کنید."
        )
        return

    service = SERVICES[service_id]

    await query.edit_message_text(
        "✅ نوبت شما با موفقیت ثبت شد.\n\n"
        f"🌸 خدمت: {service['name']}\n"
        f"💰 قیمت: {service['price']}\n"
        f"📅 تاریخ: {to_persian_digits(day)}\n"
        f"🕒 ساعت: {to_persian_digits(start)} تا {to_persian_digits(end)}\n\n"
        "از انتخاب شما سپاسگزاریم ❤️"
    )

    if ADMIN_ID:
        admin_message = (
            "🔔 رزرو جدید ثبت شد!\n\n"
            f"👤 نام مشتری: {user.full_name}\n"
            f"🆔 شناسه تلگرام: {user.id}\n"
            f"📱 نام کاربری: @{user.username or 'ندارد'}\n"
            f"🌸 خدمت: {service['name']}\n"
            f"💰 قیمت: {service['price']}\n"
            f"📅 تاریخ: {to_persian_digits(day)}\n"
            f"🕒 ساعت: {to_persian_digits(start)} تا {to_persian_digits(end)}"
        )

        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=admin_message,
            )
        except Exception as error:
            print("خطا در ارسال پیام به مدیر:", error)

    context.user_data.clear()


# ---------------- مشاهده نوبت‌های مشتری ----------------

async def my_bookings(query):
    user_id = query.from_user.id

    with connect_db() as db:
        bookings = db.execute("""
            SELECT service_id, booking_date, start_time, end_time
            FROM bookings
            WHERE user_id = ?
            AND status = 'confirmed'
            ORDER BY booking_date, start_time
        """, (user_id,)).fetchall()

    if not bookings:
        await query.edit_message_text(
            "شما هنوز نوبتی ثبت نکرده‌اید.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("رزرو نوبت", callback_data="services")],
                [InlineKeyboardButton("بازگشت", callback_data="home")],
            ]),
        )
        return

    message = "📋 نوبت‌های ثبت‌شده شما:\n\n"

    for item in bookings:
        service_id, day, start, end = item
        service = SERVICES[service_id]

        message += (
            f"🌸 {service['name']}\n"
            f"📅 {to_persian_digits(day)}\n"
            f"🕒 {to_persian_digits(start)} تا {to_persian_digits(end)}\n"
            f"💰 {service['price']}\n\n"
        )

    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("بازگشت", callback_data="home")]
        ]),
    )


# ---------------- پنل مدیریت ----------------

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("شما اجازه دسترسی به این بخش را ندارید.")
        return

    with connect_db() as db:
        bookings = db.execute("""
            SELECT customer_name, username, service_id,
                   booking_date, start_time, end_time, user_id
            FROM bookings
            WHERE status = 'confirmed'
            ORDER BY booking_date, start_time
        """).fetchall()

    if not bookings:
        await update.message.reply_text("هنوز نوبتی ثبت نشده است.")
        return

    message = "📋 فهرست نوبت‌های ثبت‌شده:\n\n"

    for booking in bookings:
        name, username, service_id, day, start, end, user_id = booking
        service = SERVICES[service_id]

        message += (
            f"👤 مشتری: {name}\n"
            f"📱 نام کاربری: @{username or 'ندارد'}\n"
            f"🆔 شناسه: {user_id}\n"
            f"🌸 خدمت: {service['name']}\n"
            f"💰 قیمت: {service['price']}\n"
            f"📅 تاریخ: {to_persian_digits(day)}\n"
            f"🕒 ساعت: {to_persian_digits(start)} تا {to_persian_digits(end)}\n"
            "------------------------\n"
        )

    await update.message.reply_text(message)


# ---------------- مدیریت دکمه‌ها ----------------

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data

    if data == "home":
        keyboard = [
            [InlineKeyboardButton("رزرو نوبت", callback_data="services")],
            [InlineKeyboardButton("نوبت‌های من", callback_data="mybookings")],
        ]
        await query.edit_message_text(
            "به سامانه نوبت‌دهی سالن زیبایی خوش آمدید 🌸",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif data == "services":
        await show_services(query)

    elif data.startswith("service_"):
        service_id = int(data.split("_")[1])
        context.user_data["selected_service"] = service_id
        await show_dates(query)

    elif data == "dates":
        await show_dates(query)

    elif data.startswith("date_"):
        day = data.replace("date_", "")
        await show_slots(query, context, day)

    elif data.startswith("slot_"):
        slot_index = int(data.split("_")[1])
        await confirm_booking(query, context, slot_index)

    elif data == "confirm":
        await complete_booking(query, context)

    elif data == "mybookings":
        await my_bookings(query)


# ---------------- اجرای ربات ----------------

def main():
    if not BOT_TOKEN:
        raise RuntimeError("متغیر BOT_TOKEN تنظیم نشده است.")

    if ADMIN_ID == 0:
        raise RuntimeError("متغیر ADMIN_ID تنظیم نشده است.")

    init_db()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(CallbackQueryHandler(button_handler))

    print("Salon booking bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
