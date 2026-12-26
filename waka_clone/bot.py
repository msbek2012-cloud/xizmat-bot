import asyncio
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from dotenv import load_dotenv

# Loglarni ko'rsatish sozlamasi
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# .env faylidan muhit o'zgaruvchilarini yuklash (override=True: tizimdagi eski o'zgaruvchilarni ustidan yozadi)
load_dotenv(Path(__file__).resolve().parent / ".env", override=True)
BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
_admin_id_raw = os.getenv("ADMIN_ID", "").strip()
try:
    ADMIN_ID: int | None = int(_admin_id_raw) if _admin_id_raw else None
except ValueError:
    ADMIN_ID = None
    logger.warning(".env faylidagi ADMIN_ID noto'g'ri formatda: %s", _admin_id_raw)

# Dispatcher obyektini yaratish
dp = Dispatcher()

# Foydalanuvchi so'rovnoma javoblarini vaqtincha saqlash
user_ratings: dict[int, str] = {}


class BronHolati(StatesGroup):
    """Navbatga yozilish (bron) jarayoni bosqichlari."""

    ism = State()
    telefon = State()
    xizmat = State()
    sana = State()
    necha_kishi = State()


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

# --- Kontakt so'rash tugmasi (request_contact=True) ---
CONTACT_REQUEST_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📱 Kontakt yuborish", request_contact=True)],
    ],
    resize_keyboard=True,
    one_time_keyboard=True,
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

HELP_TEXT = (
    "Yordam — mavjud buyruqlar:\n"
    "/start — Menyu ochish\n"
    "/narxlar — Narxlar\n"
    "/vaqt — Vaqt\n"
    "/goya — Loyiha g‘oyalari\n"
    "/services — Xizmatlar\n"
    "/prices — Narxlar\n"
    "/contact — Aloqa\n"
    "/survey — So‘rovnoma\n"
    "/bron — Navbatga yozilish\n"
    "/bekor — Bronni bekor qilish\n"
    "/id — Telegram ID ni ko‘rish\n\n"
    "Shuningdek, pastdagi tugmalardan foydalanishingiz mumkin."
)

# --- So'rovnoma inline tugmalari ---
SERVICE_LABELS = {
    "sayt": "💻 Sayt yaratish",
    "bot": "🤖 Telegram bot",
    "dizayn": "🎨 Dizayn",
    "support": "🛠 Qo‘llab-quvvatlash",
}


def build_bron_service_keyboard() -> InlineKeyboardMarkup:
    """Bron jarayoni uchun xizmat tanlash inline tugmalarini yaratadi."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💻 Sayt yaratish", callback_data="bron_xizmat:sayt"),
                InlineKeyboardButton(text="🤖 Telegram bot", callback_data="bron_xizmat:bot"),
            ],
            [
                InlineKeyboardButton(text="🎨 Dizayn", callback_data="bron_xizmat:dizayn"),
                InlineKeyboardButton(text="🛠 Qo‘llab-quvvatlash", callback_data="bron_xizmat:support"),
            ],
        ]
    )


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
async def cmd_start(message: Message, state: FSMContext) -> None:
    """/start buyrug'i kelganda foydalanuvchi ismi bilan salomlashadi va menyuni ochadi."""
    await state.clear()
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


@dp.message(Command("id"))
async def cmd_id(message: Message) -> None:
    """/id buyrug'i: foydalanuvchiga o'z Telegram ID sini ko'rsatadi."""
    if message.from_user:
        await message.answer(
            f"Sizning Telegram ID’ingiz: {message.from_user.id}",
            reply_markup=MAIN_MENU,
        )


@dp.message(Command("bekor"), StateFilter("*"))
async def cmd_bekor(message: Message, state: FSMContext) -> None:
    """/bekor buyrug'i: istalgan bosqichda bronni to'xtatib, asosiy menyuni qaytaradi."""
    hozirgi_holat = await state.get_state()
    await state.clear()
    if hozirgi_holat is not None:
        await message.answer(
            "❌ Bron bekor qilindi. Asosiy menyuga qaytdingiz.",
            reply_markup=MAIN_MENU,
        )
    else:
        await message.answer(
            "Hozir faol bron jarayoni yo‘q.",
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
@dp.message(Command("narxlar"))
@dp.message(F.text == "💰 Narxlar")
async def cmd_prices(message: Message) -> None:
    """Narxlar ro'yxatini yuboradi."""
    await message.answer(PRICES_TEXT, reply_markup=MAIN_MENU)


@dp.message(Command("contact"))
@dp.message(F.text == "📞 Aloqa")
async def cmd_contact(message: Message) -> None:
    """Aloqa ma'lumotlari va URL tugmasini yuboradi."""
    await message.answer(CONTACT_TEXT, reply_markup=CONTACT_INLINE)


@dp.message(Command("bron"))
@dp.message(F.text == "📅 Navbatga yozilish")
async def cmd_booking(message: Message, state: FSMContext) -> None:
    """Navbatga yozilish (bron) jarayonini boshlaydi."""
    await state.clear()
    await state.set_state(BronHolati.ism)
    await message.answer(
        "📅 Navbatga yozilish\n\n"
        "Ismingizni yozing:\n"
        "To‘xtatish uchun: /bekor",
        reply_markup=ReplyKeyboardRemove(),
    )


@dp.message(BronHolati.ism)
async def bron_ism(message: Message, state: FSMContext) -> None:
    """1-bosqich: foydalanuvchi ismini qabul qiladi va kontakt so'raydi."""
    if not message.text or not message.text.strip():
        await message.answer(
            "Iltimos, ismingizni matn ko‘rinishida yozing:\nTo‘xtatish uchun: /bekor"
        )
        return

    await state.update_data(ism=message.text.strip())
    await state.set_state(BronHolati.telefon)
    await message.answer(
        "Telefon raqamingizni yuboring (tugmani bosing yoki qo‘lda yozing):",
        reply_markup=CONTACT_REQUEST_KB,
    )


@dp.message(BronHolati.telefon)
async def bron_telefon(message: Message, state: FSMContext) -> None:
    """2-bosqich: kontakt tugmasi yoki matn orqali telefon raqamini qabul qiladi."""
    telefon = (
        message.contact.phone_number
        if message.contact and message.contact.phone_number
        else (message.text.strip() if message.text else "")
    )
    if not telefon or sum(c.isdigit() for c in telefon) < 7:
        await message.answer(
            "Iltimos, quyidagi tugma orqali kontakt yuboring yoki to‘g‘ri telefon raqamini yozing (masalan: +998 90 123 45 67):",
            reply_markup=CONTACT_REQUEST_KB,
        )
        return

    await state.update_data(telefon=telefon)
    await state.set_state(BronHolati.xizmat)
    await message.answer("✅ Telefon raqami qabul qilindi.", reply_markup=ReplyKeyboardRemove())
    await message.answer(
        "Qaysi xizmat turini tanlaysiz?",
        reply_markup=build_bron_service_keyboard(),
    )


@dp.callback_query(BronHolati.xizmat, F.data.startswith("bron_xizmat:"))
async def bron_xizmat_callback(callback: CallbackQuery, state: FSMContext) -> None:
    """3-bosqich: inline tugma orqali xizmat turini qabul qiladi."""
    await callback.answer()
    if not callback.data or not isinstance(callback.message, Message):
        return

    xizmat_kalit = callback.data.split(":", 1)[1]
    xizmat_nomi = SERVICE_LABELS.get(xizmat_kalit, xizmat_kalit)
    await state.update_data(xizmat=xizmat_nomi)
    await state.set_state(BronHolati.sana)

    await callback.message.edit_text(f"Tanlangan xizmat: {xizmat_nomi}")
    await callback.message.answer("Qaysi sana va vaqtga bron qilmoqchisiz?")


@dp.message(BronHolati.xizmat)
async def bron_xizmat_matn(message: Message) -> None:
    """Agar foydalanuvchi inline tugma o'rniga matn yozsa, tugmani tanlashni so'raydi."""
    await message.answer(
        "Iltimos, quyidagi inline tugmalardan birini tanlang:",
        reply_markup=build_bron_service_keyboard(),
    )


@dp.message(BronHolati.sana)
async def bron_sana(message: Message, state: FSMContext) -> None:
    """4-bosqich: sana va vaqtni qabul qiladi."""
    if not message.text or not message.text.strip():
        await message.answer("Iltimos, sana va vaqtni matn ko‘rinishida yozing:")
        return

    await state.update_data(sana=message.text.strip())
    await state.set_state(BronHolati.necha_kishi)
    await message.answer("Necha kishi bo‘lasiz? (1 dan 10 gacha son yozing):")


@dp.message(BronHolati.necha_kishi)
async def bron_necha_kishi(message: Message, state: FSMContext) -> None:
    """5-bosqich: 1 dan 10 gacha sonni tekshiradi va bronni yakunlaydi."""
    matn = (message.text or "").strip()
    if not (matn.isascii() and matn.isdigit() and 1 <= int(matn) <= 10):
        await message.answer("1 dan 10 gacha son yozing, masalan: 4")
        return

    necha_kishi = int(matn)
    malumot = await state.get_data()
    await state.clear()

    xulosa = (
        f"• Ism: {malumot.get('ism', '—')}\n"
        f"• Telefon: {malumot.get('telefon', '—')}\n"
        f"• Xizmat: {malumot.get('xizmat', '—')}\n"
        f"• Sana va vaqt: {malumot.get('sana', '—')}\n"
        f"• Necha kishi: {necha_kishi}"
    )

    await message.answer(
        f"✅ Bron qabul qilindi!\n\n{xulosa}",
        reply_markup=MAIN_MENU,
    )

    if ADMIN_ID is not None and message.bot is not None:
        foydalanuvchi = (
            f"@{message.from_user.username}"
            if message.from_user and message.from_user.username
            else f"ID: {message.from_user.id if message.from_user else 'noma’lum'}"
        )
        admin_xabar = f"🔔 Yangi bron\n\n{xulosa}\n• Foydalanuvchi: {foydalanuvchi}"
        try:
            await message.bot.send_message(chat_id=ADMIN_ID, text=admin_xabar)
        except Exception as exc:
            logger.warning("ADMIN_ID ga xabar yuborib bo'lmadi: %s", exc)
    elif ADMIN_ID is None:
        logger.warning("ADMIN_ID .env faylida ko'rsatilmagan.")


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
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Menyu ochish"),
                BotCommand(command="narxlar", description="Xizmatlar narxi"),
                BotCommand(command="vaqt", description="Vaqt haqida"),
                BotCommand(command="goya", description="Loyiha g'oyalari"),
                BotCommand(command="services", description="Xizmatlar ro'yxati"),
                BotCommand(command="contact", description="Aloqa ma'lumotlari"),
                BotCommand(command="survey", description="So'rovnoma"),
                BotCommand(command="bron", description="Navbatga yozilish"),
                BotCommand(command="id", description="Telegram ID ni ko'rish"),
                BotCommand(command="help", description="Yordam"),
            ]
        )
        await dp.start_polling(bot)
    except TelegramUnauthorizedError:
        logger.error(
            "BOT_TOKEN yaroqsiz yoki BotFather'da bekor qilingan (Unauthorized). "
            "@BotFather dan yangi token olib .env fayliga yozing."
        )
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
