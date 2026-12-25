import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from dotenv import load_dotenv

# Loglarni ko'rsatish sozlamasi
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# .env faylidan muhit o'zgaruvchilarini yuklash
load_dotenv(Path(__file__).resolve().parent / ".env")
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Dispatcher obyektini yaratish
dp = Dispatcher()

# Foydalanuvchi so'rovnoma javoblarini vaqtincha saqlash
user_ratings: dict[int, str] = {}

# --- Pastdagi menyu (Reply Keyboard) ---
MAIN_MENU = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="💼 Xizmatlar"),
            KeyboardButton(text="💰 Narxlar"),
        ],
        [
            KeyboardButton(text="📞 Aloqa"),
            KeyboardButton(text="📅 Navbatga yozilish"),
        ],
        [
            KeyboardButton(text="📝 So‘rovnoma"),
        ],
    ],
    resize_keyboard=True,
)

# --- Aloqa bo'limi uchun URL tugmasi ---
CONTACT_INLINE = InlineKeyboardMarkup(
    inline_keyboard=[
        [
            InlineKeyboardButton(
                text="💬 Telegram orqali yozish",
                url="https://t.me/xizmat_bot_admin",
            )
        ]
    ]
)

# --- Xizmatlar, narxlar, aloqa va yordam matnlari ---
SERVICES_TEXT = (
    "💼 Bizning xizmatlarimiz:\n\n"
    "1. 💻 Sayt yaratish (landing, vizitka, internet-do‘kon)\n"
    "2. 🤖 Telegram botlar yaratish va sozlash\n"
    "3. 🎨 Dizayn va brending\n"
    "4. 🛠 Texnik qo‘llab-quvvatlash"
)

PRICES_TEXT = (
    "💰 Taxminiy narxlar:\n\n"
    "• Sayt yaratish — 1 500 000 so‘mdan\n"
    "• Telegram bot — 800 000 so‘mdan\n"
    "• Dizayn — 500 000 so‘mdan\n"
    "• Texnik qo‘llab-quvvatlash — 300 000 so‘mdan/oy"
)

CONTACT_TEXT = (
    "📞 Biz bilan bog‘lanish:\n\n"
    "• Telefon: +998 90 123 45 67\n"
    "• Telegram: @xizmat_bot_admin\n"
    "• Ish vaqti: Du–Sh, 09:00–18:00"
)

BOOKING_TEXT = (
    "📅 Tez orada!\n"
    "Navbatga yozilish imkoniyati keyingi mavzuda qo‘shiladi."
)

HELP_TEXT = (
    "Yordam — mavjud buyruqlar:\n"
    "/start — Menyu ochish\n"
    "/services — Xizmatlar\n"
    "/prices — Narxlar\n"
    "/contact — Aloqa\n"
    "/survey — So‘rovnoma\n\n"
    "Shuningdek, pastdagi tugmalardan foydalanishingiz mumkin."
)

# --- So'rovnoma inline tugmalari ---
SERVICE_LABELS = {
    "sayt": "💻 Sayt yaratish",
    "bot": "🤖 Telegram bot",
    "dizayn": "🎨 Dizayn",
    "support": "🛠 Qo‘llab-quvvatlash",
}


def build_rating_keyboard() -> InlineKeyboardMarkup:
    """1-savol uchun baholash inline tugmalarini yaratadi."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"{i} ⭐️", callback_data=f"rate:{i}")
                for i in range(1, 6)
            ]
        ]
    )


def build_service_keyboard() -> InlineKeyboardMarkup:
    """2-savol uchun xizmat tanlash inline tugmalarini yaratadi."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💻 Sayt yaratish", callback_data="service:sayt"),
                InlineKeyboardButton(text="🤖 Telegram bot", callback_data="service:bot"),
            ],
            [
                InlineKeyboardButton(text="🎨 Dizayn", callback_data="service:dizayn"),
                InlineKeyboardButton(text="🛠 Qo‘llab-quvvatlash", callback_data="service:support"),
            ],
        ]
    )


# --- Buyruq va reply tugma handler'lari ---
@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """/start buyrug'i kelganda foydalanuvchi ismi bilan salomlashadi va menyuni ochadi."""
    ism = (
        message.from_user.first_name
        if message.from_user and message.from_user.first_name
        else "foydalanuvchi"
    )
    await message.answer(
        f"Assalomu alaykum, {ism}! Xizmat botiga xush kelibsiz.\n"
        "Pastdagi tugmalardan kerakli bo‘limni tanlang:",
        reply_markup=MAIN_MENU,
    )


@dp.message(Command("vaqt"))
async def cmd_vaqt(message: Message) -> None:
    """/vaqt buyrug'i uchun vaqtinchalik javob qaytaradi."""
    await message.answer("hozircha bu buyrug' ishlamaydi")


# Telegram buyruqlarida tutuq belgisi (') ishlamagani sababli /g'oya va /goya shakllari qo'llab-quvvatlanadi
@dp.message(Command("goya"))
@dp.message(F.text.regexp(r"^/g['‘’`ʼ]oya(?:@\w+)?(?:\s|$)"))
async def cmd_goya(message: Message) -> None:
    """/g'oya buyrug'i kelganda loyiha g'oyalarini tavsiya qiladi."""
    goyalar = (
        "Mana bir nechta loyiha g'oyalari:\n"
        "1. Kunlik vazifalar (To-Do) boti\n"
        "2. Xarajatlar va byudjet hisoblagich\n"
        "3. So'z yodlash uchun viktorina o'yini\n"
        "4. Ob-havo va valyuta kurslari ma'lumotchisi\n\n"
        "bugun shulardan birontasini AI yordamida yoki o'zingiz yasab ko'ring"
    )
    await message.answer(goyalar)


@dp.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """/help buyrug'i: mavjud buyruqlar ro'yxati."""
    await message.answer(HELP_TEXT, reply_markup=MAIN_MENU)


@dp.message(Command("services"))
@dp.message(F.text == "💼 Xizmatlar")
async def cmd_services(message: Message) -> None:
    """Xizmatlar ro'yxatini yuboradi."""
    await message.answer(SERVICES_TEXT, reply_markup=MAIN_MENU)


@dp.message(Command("prices"))
@dp.message(F.text == "💰 Narxlar")
async def cmd_prices(message: Message) -> None:
    """Narxlar ro'yxatini yuboradi."""
    await message.answer(PRICES_TEXT, reply_markup=MAIN_MENU)


@dp.message(Command("contact"))
@dp.message(F.text == "📞 Aloqa")
async def cmd_contact(message: Message) -> None:
    """Aloqa ma'lumotlari va URL tugmasini yuboradi."""
    await message.answer(CONTACT_TEXT, reply_markup=CONTACT_INLINE)


@dp.message(F.text == "📅 Navbatga yozilish")
async def cmd_booking(message: Message) -> None:
    """Navbatga yozilish haqida vaqtinchalik xabar yuboradi."""
    await message.answer(BOOKING_TEXT, reply_markup=MAIN_MENU)


@dp.message(Command("survey"))
@dp.message(F.text == "📝 So‘rovnoma")
async def cmd_survey(message: Message) -> None:
    """So'rovnomani boshlaydi (1-savol)."""
    if message.from_user:
        user_ratings.pop(message.from_user.id, None)
    await message.answer(
        "📝 Qisqa so‘rovnoma (1/2):\n\nXizmatimizni baholang:",
        reply_markup=build_rating_keyboard(),
    )


# --- So'rovnoma inline tugmalari handler'lari ---
@dp.callback_query(F.data.startswith("rate:"))
async def handle_rating_callback(callback: CallbackQuery) -> None:
    """1-savol javobini qabul qilib, 2-savolga o'tadi."""
    await callback.answer()
    if not callback.data or not isinstance(callback.message, Message):
        return

    rating = callback.data.split(":", 1)[1]
    user_ratings[callback.from_user.id] = rating

    await callback.message.edit_text(
        f"Bahoyingiz: {rating} ⭐️\n\n"
        "📝 Qisqa so‘rovnoma (2/2):\n\nQaysi xizmatimizdan foydalangansiz?",
        reply_markup=build_service_keyboard(),
    )


@dp.callback_query(F.data.startswith("service:"))
async def handle_service_callback(callback: CallbackQuery) -> None:
    """2-savol javobini qabul qilib, so'rovnomani yakunlaydi."""
    await callback.answer()
    if not callback.data or not isinstance(callback.message, Message):
        return

    service_key = callback.data.split(":", 1)[1]
    service_name = SERVICE_LABELS.get(service_key, service_key)
    rating = user_ratings.get(callback.from_user.id, "—")

    await callback.message.edit_text(
        "🙏 So‘rovnomada qatnashganingiz uchun rahmat!\n\n"
        f"• Baho: {rating} ⭐️\n"
        f"• Xizmat: {service_name}\n\n"
        "🎁 Sizning chegirma kodingiz: XIZMAT10\n"
        "(Keyingi buyurtmangizda 10% chegirma beradi.)"
    )


async def main() -> None:
    """Botni ishga tushirish funksiyasi."""
    if not BOT_TOKEN or BOT_TOKEN == "SIZNING_BOTFATHER_TOKENINGIZ":
        raise ValueError(".env faylida BOT_TOKEN topilmadi!")

    bot = Bot(token=BOT_TOKEN)
    logger.info("Bot ishga tushdi... To'xtatish uchun Ctrl+C bosing.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
