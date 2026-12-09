
import os
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ---------------- تنظیمات اصلی ----------------

BOT_TOKEN ="9003136004:AAGBzxTSwGWvomoyTX26ksiv5DQLGzJ02t8"
ADMIN_ID = 8742406019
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
    1: {"name": "پاکسازی تخصصی", "price": "۸۰۰٬۰۰۰ تومان"},
    2: {"name": "کنترل چربی", "price": "۱٬۰۰۰٬۰۰۰ تومان"},
    3: {"name": "آبرسانی تخصصی", "price": "۱٬۰۰۰٬۰۰۰ تا ۱٬۳۰۰٬۰۰۰ تومان"},
    4: {"name": "آبرسانی و اکسیژن‌رسانی", "price": "۱٬۵۰۰٬۰۰۰ تومان"},
    5: {"name": "پکیج کاربوکسی", "price": "۲٬۵۰۰٬۰۰۰ تومان"},
    6: {"name": "اسیدتراپی", "price": "۱٬۵۰۰٬۰۰۰ تا ۲٬۰۰۰٬۰۰۰ تومان"},
    7: {"name": "سوپرفیشال", "price": "۲٬۰۰۰٬۰۰۰ تا ۲٬۳۰۰٬۰۰۰ تومان"},
    8: {"name": "پلاژن‌تراپی", "price": "۱٬۵۰۰٬۰۰۰ تومان"},
    9: {"name": "فیشال VIP", "price": "۴٬۰۰۰٬۰۰۰ تومان"},
    10: {"name": "فیشال CIP", "price": "۵٬۰۰۰٬۰۰۰ تومان"},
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
                created_at TEXT,
                phone TEXT
            )
        """)

        # افزودن ستون شماره تماس به دیتابیس‌های قدیمی
        columns = [
            row[1] for row in
            db.execute("PRAGMA table_info(bookings)").fetchall()
        ]

        if "phone" not in columns:
            db.execute(
                "ALTER TABLE bookings ADD COLUMN phone TEXT"
            )


# ---------------- ابزارهای کمکی ----------------

def now():
    return datetime.now(ZoneInfo(TIMEZONE))


def to_persian_digits(value):
    return str(value).translate(
        str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    )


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
            end,
            start,
        )).fetchone()

    return result[0] == 0


def save_booking(user, service_id, day, start, end, customer_name, phone):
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
                created_at,
                phone
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?)
        """, (
            user.id,
            customer_name,
            user.username or "",
            service_id,
            day,
            start,
            end,
            now().isoformat(),
            phone,
        ))

    return True


# ---------------- منوی اصلی ----------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()

    keyboard = [
        [InlineKeyboardButton("رزرو نوبت", callback_data="services")],
        [InlineKeyboardButton("نوبت‌های من", callback_data="mybookings")],
    ]

    await update.message.reply_text(
        "سلام 🌸\n"
        "به سامانه نوبت‌دهی سالن زیبایی آرزو شهابی خوش آمدید.\n\n"
        "برای رزرو نوبت یا مشاهده نوبت‌های خود یکی از گزینه‌ها را انتخاب کنید.",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------------- نمایش خدمات ----------------

async def show_services(query):
    keyboard = []

    for service_id, service in SERVICES.items():
        keyboard.append([
            InlineKeyboardButton(
                f"{service['name']} | {service['price']}",
                callback_data=f"service_{service_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton("بازگشت به منوی اصلی", callback_data="home")
    ])

    await query.edit_message_text(
        "🌸 لطفاً خدمت موردنظر خود را انتخاب کنید:\n\n"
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

    if service_id is None or day is None:
        await query.edit_message_text(
            "اطلاعات رزرو پیدا نشد. لطفاً از ابتدا شروع کنید."
        )
        return

    start, end = SLOTS[slot_index]
    service = SERVICES[service_id]

    keyboard = [
        [InlineKeyboardButton("تأیید نهایی رزرو", callback_data="confirm")],
        [InlineKeyboardButton("انصراف", callback_data="home")],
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


# ---------------- دریافت نام مشتری ----------------

async def ask_customer_name(query, context):
    context.user_data["waiting_for_name"] = True

    await query.edit_message_text(
        "👤 لطفاً نام و نام خانوادگی خود را وارد کنید:"
    )


async def collect_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("waiting_for_name"):
        return

    customer_name = update.message.text.strip()

    if len(customer_name) < 3 or len(customer_name) > 80:
        await update.message.reply_text(
            "لطفاً نام معتبر وارد کنید."
        )
        return

    context.user_data["customer_name"] = customer_name
    context.user_data["waiting_for_name"] = False
    context.user_data["waiting_for_phone"] = True

    keyboard = [
        [KeyboardButton(
            "📱 ارسال شماره تلفن من",
            request_contact=True
        )]
    ]

    await update.message.reply_text(
        "📱 لطفاً با زدن دکمه زیر شماره تلفن خود را ارسال کنید.\n\n"
        "شماره باید از حساب تلگرام خودتان ارسال شود.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard,
            resize_keyboard=True,
            one_time_keyboard=True,
        ),
    )


# ---------------- دریافت شماره تماس و ثبت رزرو ----------------

async def collect_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("waiting_for_phone"):
        return

    contact = update.message.contact

    if not contact or (
        contact.user_id is not None
        and contact.user_id != update.effective_user.id
    ):
        await update.message.reply_text(
            "لطفاً شماره تلفن خودتان را با دکمه ارسال شماره تلفن من بفرستید."
        )
        return

    phone = contact.phone_number
    user = update.effective_user

    service_id = context.user_data.get("selected_service")
    day = context.user_data.get("selected_date")
    slot_index = context.user_data.get("selected_slot")
    customer_name = context.user_data.get("customer_name")

    if (
        service_id is None
        or day is None
        or slot_index is None
        or not customer_name
    ):
        context.user_data.clear()
        await update.message.reply_text(
            "اطلاعات رزرو ناقص است. لطفاً دوباره از منوی اصلی شروع کنید.",
            reply_markup=ReplyKeyboardRemove(),
        )
        return

    start, end = SLOTS[slot_index]

    success = save_booking(
        user,
        service_id,
        day,
        start,
        end,
        customer_name,
        phone,
    )

    if not success:
        context.user_data.clear()
        await update.message.reply_text(
            "متأسفانه این ساعت دیگر آزاد نیست یا زمان آن گذشته است.\n"
            "لطفاً دوباره یک ساعت آزاد انتخاب کنید.",
            reply_markup=ReplyKeyboardRemove(),
        )
        return

    service = SERVICES[service_id]

    await update.message.reply_text(
        "✅ نوبت شما با موفقیت ثبت شد.\n\n"
        f"👤 نام: {customer_name}\n"
        f"📱 شماره تماس: {phone}\n"
        f"🌸 خدمت: {service['name']}\n"
        f"💰 قیمت: {service['price']}\n"
        f"📅 تاریخ: {to_persian_digits(day)}\n"
        f"🕒 ساعت: {to_persian_digits(start)} تا {to_persian_digits(end)}\n\n"
        "از انتخاب شما سپاسگزاریم ❤️",
        reply_markup=ReplyKeyboardRemove(),
    )

    if ADMIN_ID:
        admin_message = (
            "🔔 رزرو جدید ثبت شد!\n\n"
            f"👤 نام مشتری: {customer_name}\n"
            f"📞 شماره تماس: {phone}\n"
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


# ---------------- مشاهده و لغو نوبت‌های مشتری ----------------

async def my_bookings(query):
    user_id = query.from_user.id

    with connect_db() as db:
        bookings = db.execute("""
            SELECT id, service_id, booking_date, start_time, end_time
            FROM bookings
            WHERE user_id = ?
            AND status = 'confirmed'
            ORDER BY booking_date, start_time
        """, (user_id,)).fetchall()

    if not bookings:
        await query.edit_message_text(
            "شما در حال حاضر نوبت ثبت‌شده‌ای ندارید.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("رزرو نوبت", callback_data="services")],
                [InlineKeyboardButton("بازگشت", callback_data="home")],
            ]),
        )
        return

    message = "📋 نوبت‌های ثبت‌شده شما:\n\n"
    keyboard = []

    for booking in bookings:
        booking_id, service_id, day, start, end = booking
        service = SERVICES[service_id]

        message += (
            f"🌸 {service['name']}\n"
            f"📅 {to_persian_digits(day)}\n"
            f"🕒 {to_persian_digits(start)} تا {to_persian_digits(end)}\n"
            f"💰 {service['price']}\n\n"
        )

        booking_dt = datetime.strptime(
            f"{day} {start}", "%Y-%m-%d %H:%M"
        )

        if booking_dt > now().replace(tzinfo=None):
            keyboard.append([
                InlineKeyboardButton(
                    f"❌ لغو نوبت {to_persian_digits(booking_id)}",
                    callback_data=f"cancel_{booking_id}"
                )
            ])

    keyboard.append([
        InlineKeyboardButton("بازگشت به منوی اصلی", callback_data="home")
    ])

    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def cancel_booking(query, context, booking_id):
    user_id = query.from_user.id

    with connect_db() as db:
        booking = db.execute("""
            SELECT service_id, booking_date, start_time, end_time,
                   customer_name, phone
            FROM bookings
            WHERE id = ?
            AND user_id = ?
            AND status = 'confirmed'
        """, (booking_id, user_id)).fetchone()

        if not booking:
            await query.edit_message_text(
                "این نوبت پیدا نشد یا قبلاً لغو شده است."
            )
            return

        service_id, day, start, end, customer_name, phone = booking

        booking_dt = datetime.strptime(
            f"{day} {start}", "%Y-%m-%d %H:%M"
        )

        if booking_dt <= now().replace(tzinfo=None):
            await query.edit_message_text(
                "امکان لغو نوبت‌های گذشته وجود ندارد."
            )
            return

        db.execute("""
            UPDATE bookings
            SET status = 'cancelled'
            WHERE id = ?
            AND user_id = ?
            AND status = 'confirmed'
        """, (booking_id, user_id))

    service = SERVICES[service_id]

    await query.edit_message_text(
        "✅ نوبت شما با موفقیت لغو شد.\n\n"
        f"🌸 خدمت: {service['name']}\n"
        f"📅 تاریخ: {to_persian_digits(day)}\n"
        f"🕒 ساعت: {to_persian_digits(start)} تا {to_persian_digits(end)}"
    )

    if ADMIN_ID:
        admin_message = (
            "❌ یک نوبت لغو شد!\n\n"
            f"👤 نام مشتری: {customer_name}\n"
            f"📞 شماره تماس: {phone or 'ثبت نشده'}\n"
            f"🆔 شناسه تلگرام: {user_id}\n"
            f"🌸 خدمت: {service['name']}\n"
            f"📅 تاریخ: {to_persian_digits(day)}\n"
            f"🕒 ساعت: {to_persian_digits(start)} تا {to_persian_digits(end)}"
        )

        try:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=admin_message,
            )
        except Exception as error:
            print("خطا در ارسال پیام لغو به مدیر:", error)


# ---------------- پنل مدیریت ----------------

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text(
            "شما اجازه دسترسی به این بخش را ندارید."
        )
        return

    with connect_db() as db:
        bookings = db.execute("""
            SELECT customer_name, username, service_id,
                   booking_date, start_time, end_time, user_id, phone
            FROM bookings
            WHERE status = 'confirmed'
            ORDER BY booking_date, start_time
        """).fetchall()

    if not bookings:
        await update.message.reply_text("هنوز نوبتی ثبت نشده است.")
        return

    message = "📋 فهرست نوبت‌های ثبت‌شده:\n\n"

    for booking in bookings:
        name, username, service_id, day, start, end, user_id, phone = booking
        service = SERVICES[service_id]

        message += (
            f"👤 مشتری: {name}\n"
            f"📞 شماره تماس: {phone or 'ثبت نشده'}\n"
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
        context.user_data.clear()

        keyboard = [
            [InlineKeyboardButton("رزرو نوبت", callback_data="services")],
            [InlineKeyboardButton("نوبت‌های من", callback_data="mybookings")],
        ]

        await query.edit_message_text(
            "به سامانه نوبت‌دهی سالن زیبایی خوش آمدید 🌸",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif data == "services":
        context.user_data.clear()
        await show_services(query)

    elif data.startswith("service_"):
        service_id = int(data.split("_")[1])

        if service_id not in SERVICES:
            await query.edit_message_text("خدمت انتخاب‌شده معتبر نیست.")
            return

        context.user_data.clear()
        context.user_data["selected_service"] = service_id
        await show_dates(query)

    elif data == "dates":
        await show_dates(query)

    elif data.startswith("date_"):
        day = data.replace("date_", "")
        await show_slots(query, context, day)

    elif data.startswith("slot_"):
        slot_index = int(data.split("_")[1])

        if not 0 <= slot_index < len(SLOTS):
            await query.edit_message_text("ساعت انتخاب‌شده معتبر نیست.")
            return

        await confirm_booking(query, context, slot_index)

    elif data == "confirm":
        await ask_customer_name(query, context)

    elif data == "mybookings":
        await my_bookings(query)

    elif data.startswith("cancel_"):
        booking_id = int(data.split("_")[1])
        await cancel_booking(query, context, booking_id)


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

    app.add_handler(
        MessageHandler(
            filters.CONTACT,
            collect_phone
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            collect_name
        )
    )

    app.add_handler(CallbackQueryHandler(button_handler))

    print("Salon booking bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
