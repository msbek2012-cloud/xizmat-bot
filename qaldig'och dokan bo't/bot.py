import asyncio
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramNetworkError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from dotenv import load_dotenv

# .env fayldan muhit o'zgaruvchilarini yuklash
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Ma'lumotlar bazasi fayli bot.py bilan bir papkada joylashadi
DB_PATH = Path(__file__).parent / "dokon.db"

# Boshlang'ich mahsulotlar ro'yxati
BOSHLANGICH_MAHSULOTLAR = [
    ("Televizor 43 dyuym", "Televizorlar", 3900000, 5),
    ("Smart televizor 55 dyuym", "Televizorlar", 6400000, 3),
    ("Muzlatgich ikki kamerali", "Oshxona texnikasi", 7200000, 4),
    ("Mikroto‘lqinli pech", "Oshxona texnikasi", 1250000, 6),
    ("Elektr choynak", "Oshxona texnikasi", 280000, 15),
    ("Kir yuvish mashinasi 7 kg", "Uy uchun", 4500000, 3),
    ("Chang yutgich", "Uy uchun", 1450000, 7),
    ("Dazmol", "Uy uchun", 390000, 10),
    ("Konditsioner 12", "Iqlim texnikasi", 5300000, 4),
    ("Moyli isitgich", "Iqlim texnikasi", 650000, 8),
]


def narx_format(narx: int) -> str:
    """Narxni 3 900 000 ko'rinishida formatlash."""
    return f"{narx:,}".replace(",", " ")


def baza_ulanish() -> sqlite3.Connection:
    """SQLite bazasiga ulanish."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def baza_tayyorlash() -> None:
    """Jadvallarni yaratish va mahsulotlar bo'sh bo'lsa boshlang'ich ma'lumotlarni yozish."""
    with baza_ulanish() as conn:
        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS mahsulotlar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nomi TEXT NOT NULL,
                toifa TEXT NOT NULL,
                narx INTEGER NOT NULL,
                qoldiq INTEGER NOT NULL
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS savat (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                mahsulot_id INTEGER NOT NULL,
                soni INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (mahsulot_id) REFERENCES mahsulotlar (id)
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS buyurtmalar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                ism TEXT NOT NULL,
                telefon TEXT NOT NULL,
                manzil TEXT NOT NULL,
                jami INTEGER NOT NULL,
                vaqt TEXT NOT NULL,
                holat TEXT NOT NULL DEFAULT 'yangi'
            )
            """
        )

        # Agar eski tuzilmadagi bo'sh buyurtmalar jadvali bo'lsa, yangilab olish
        ustunlar = {
            row["name"]
            for row in cursor.execute("PRAGMA table_info(buyurtmalar)").fetchall()
        }
        if "ism" not in ustunlar:
            mavjud_soni = cursor.execute(
                "SELECT COUNT(*) FROM buyurtmalar"
            ).fetchone()[0]
            if mavjud_soni == 0:
                cursor.execute("DROP TABLE buyurtmalar")
                cursor.execute(
                    """
                    CREATE TABLE buyurtmalar (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        ism TEXT NOT NULL,
                        telefon TEXT NOT NULL,
                        manzil TEXT NOT NULL,
                        jami INTEGER NOT NULL,
                        vaqt TEXT NOT NULL,
                        holat TEXT NOT NULL DEFAULT 'yangi'
                    )
                    """
                )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS buyurtma_mahsulotlari (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                buyurtma_id INTEGER NOT NULL,
                mahsulot_id INTEGER NOT NULL,
                soni INTEGER NOT NULL,
                narx INTEGER NOT NULL,
                FOREIGN KEY (buyurtma_id) REFERENCES buyurtmalar (id),
                FOREIGN KEY (mahsulot_id) REFERENCES mahsulotlar (id)
            )
            """
        )

        # Agar mahsulotlar jadvali bo'sh bo'lsa, 10 ta mahsulotni qo'shish
        cursor.execute("SELECT COUNT(*) FROM mahsulotlar")
        soni = cursor.fetchone()[0]
        if soni == 0:
            cursor.executemany(
                """
                INSERT INTO mahsulotlar (nomi, toifa, narx, qoldiq)
                VALUES (?, ?, ?, ?)
                """,
                BOSHLANGICH_MAHSULOTLAR,
            )

        conn.commit()


def toifalarni_olish() -> list[str]:
    """Bazadan barcha mahsulot toifalarini olish."""
    with baza_ulanish() as conn:
        rows = conn.execute(
            "SELECT DISTINCT toifa FROM mahsulotlar ORDER BY id"
        ).fetchall()
    return [row["toifa"] for row in rows]


def toifa_mahsulotlari(toifa: str) -> list[sqlite3.Row]:
    """Berilgan toifadagi mahsulotlarni bazadan olish."""
    with baza_ulanish() as conn:
        return conn.execute(
            "SELECT id, nomi, narx FROM mahsulotlar WHERE toifa = ? ORDER BY id",
            (toifa,),
        ).fetchall()


def mahsulot_olish(mahsulot_id: int) -> sqlite3.Row | None:
    """ID bo'yicha bitta mahsulot ma'lumotlarini olish."""
    with baza_ulanish() as conn:
        return conn.execute(
            "SELECT id, nomi, toifa, narx, qoldiq FROM mahsulotlar WHERE id = ?",
            (mahsulot_id,),
        ).fetchone()


def savatga_qoshish(user_id: int, mahsulot_id: int) -> bool:
    """Mahsulotni ombor qoldig'iga qarab savatga qo'shish yoki sonini oshirish."""
    with baza_ulanish() as conn:
        mahsulot = conn.execute(
            "SELECT qoldiq FROM mahsulotlar WHERE id = ?",
            (mahsulot_id,),
        ).fetchone()
        if mahsulot is None or mahsulot["qoldiq"] <= 0:
            return False

        mavjud = conn.execute(
            "SELECT id, soni FROM savat WHERE user_id = ? AND mahsulot_id = ?",
            (user_id, mahsulot_id),
        ).fetchone()
        if mavjud:
            if mavjud["soni"] >= mahsulot["qoldiq"]:
                return False
            conn.execute(
                "UPDATE savat SET soni = soni + 1 WHERE id = ?",
                (mavjud["id"],),
            )
        else:
            conn.execute(
                "INSERT INTO savat (user_id, mahsulot_id, soni) VALUES (?, ?, 1)",
                (user_id, mahsulot_id),
            )
        conn.commit()
        return True


def savatni_olish(user_id: int) -> list[sqlite3.Row]:
    """Foydalanuvchi savatidagi mahsulotlarni olish."""
    with baza_ulanish() as conn:
        return conn.execute(
            """
            SELECT s.mahsulot_id, s.soni, m.nomi, m.narx
            FROM savat s
            JOIN mahsulotlar m ON s.mahsulot_id = m.id
            WHERE s.user_id = ?
            ORDER BY s.id
            """,
            (user_id,),
        ).fetchall()


def savatni_tozalash(user_id: int) -> None:
    """Foydalanuvchi savatini tozalash."""
    with baza_ulanish() as conn:
        conn.execute("DELETE FROM savat WHERE user_id = ?", (user_id,))
        conn.commit()


def buyurtma_yaratish(
    user_id: int,
    ism: str,
    telefon: str,
    manzil: str,
    vaqt: str,
) -> tuple[int, int] | None:
    """Savatdan buyurtma yaratish va savatni tozalash."""
    with baza_ulanish() as conn:
        cursor = conn.cursor()
        mahsulotlar = cursor.execute(
            """
            SELECT s.mahsulot_id, s.soni, m.narx
            FROM savat s
            JOIN mahsulotlar m ON s.mahsulot_id = m.id
            WHERE s.user_id = ?
            ORDER BY s.id
            """,
            (user_id,),
        ).fetchall()

        if not mahsulotlar:
            return None

        jami = sum(item["soni"] * item["narx"] for item in mahsulotlar)
        cursor.execute(
            """
            INSERT INTO buyurtmalar (user_id, ism, telefon, manzil, jami, vaqt, holat)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, ism, telefon, manzil, jami, vaqt, "yangi"),
        )
        buyurtma_id = cursor.lastrowid

        cursor.executemany(
            """
            INSERT INTO buyurtma_mahsulotlari (buyurtma_id, mahsulot_id, soni, narx)
            VALUES (?, ?, ?, ?)
            """,
            [
                (buyurtma_id, item["mahsulot_id"], item["soni"], item["narx"])
                for item in mahsulotlar
            ],
        )
        cursor.execute("DELETE FROM savat WHERE user_id = ?", (user_id,))
        conn.commit()
        return buyurtma_id, jami


def oxirgi_buyurtmalar(user_id: int, limit: int = 5) -> list[sqlite3.Row]:
    """Foydalanuvchining oxirgi buyurtmalarini olish."""
    with baza_ulanish() as conn:
        return conn.execute(
            """
            SELECT id, vaqt, jami, holat
            FROM buyurtmalar
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()


def asosiy_menyu() -> ReplyKeyboardMarkup:
    """Asosiy menyu tugmalari."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛍 Katalog")],
            [
                KeyboardButton(text="🛒 Savat"),
                KeyboardButton(text="📦 Buyurtmalarim"),
            ],
        ],
        resize_keyboard=True,
    )


def toifalar_klaviaturasi() -> InlineKeyboardMarkup:
    """Toifalar uchun inline tugmalar."""
    toifalar = toifalarni_olish()
    tugmalar = [
        [InlineKeyboardButton(text=toifa, callback_data=f"toifa:{toifa}")]
        for toifa in toifalar
    ]
    return InlineKeyboardMarkup(inline_keyboard=tugmalar)


def mahsulotlar_klaviaturasi(toifa: str) -> InlineKeyboardMarkup:
    """Tanlangan toifadagi mahsulotlar uchun inline tugmalar."""
    mahsulotlar = toifa_mahsulotlari(toifa)
    tugmalar = [
        [
            InlineKeyboardButton(
                text=f"{m['nomi']} — {narx_format(m['narx'])}",
                callback_data=f"mahsulot:{m['id']}",
            )
        ]
        for m in mahsulotlar
    ]
    tugmalar.append(
        [InlineKeyboardButton(text="⬅️ Toifalarga qaytish", callback_data="katalog")]
    )
    return InlineKeyboardMarkup(inline_keyboard=tugmalar)


class BuyurtmaHolati(StatesGroup):
    """Buyurtma berish jarayoni uchun FSM holatlari."""

    telefon = State()
    manzil = State()


def telefon_klaviaturasi() -> ReplyKeyboardMarkup:
    """Telefon raqamni kontakt orqali yuborish tugmasi."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


dp = Dispatcher()


@dp.message(CommandStart())
async def start_handler(message: Message) -> None:
    """/start buyrug'iga javob berish."""
    await message.answer(
        "Assalomu alaykum! “Qaldirg‘och” maishiy texnika do‘koniga xush kelibsiz!\n"
        "Quyidagi bo‘limlardan birini tanlang:",
        reply_markup=asosiy_menyu(),
    )


@dp.message(F.text == "🛍 Katalog")
async def katalog_handler(message: Message) -> None:
    """Katalog tugmasi bosilganda toifalarni chiqarish."""
    await message.answer(
        "Mahsulot toifasini tanlang:",
        reply_markup=toifalar_klaviaturasi(),
    )


@dp.message(F.text == "🛒 Savat")
async def savat_handler(message: Message) -> None:
    """Savat tugmasi bosilganda savat tarkibini chiqarish."""
    mahsulotlar = savatni_olish(message.from_user.id)
    if not mahsulotlar:
        await message.answer("Sizning savatingiz hozircha bo‘sh.")
        return

    qatorlar = ["🛒 <b>Savatingiz:</b>\n"]
    jami_summa = 0
    for indeks, item in enumerate(mahsulotlar, start=1):
        summa = item["soni"] * item["narx"]
        jami_summa += summa
        qatorlar.append(
            f"{indeks}. {item['nomi']}\n"
            f"   {item['soni']} ta × {narx_format(item['narx'])} = {narx_format(summa)} so‘m"
        )

    qatorlar.append(f"\n💰 <b>Jami summa:</b> {narx_format(jami_summa)} so‘m")

    tugmalar = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Buyurtma berish",
                    callback_data="buyurtma_berish",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🗑 Savatni tozalash",
                    callback_data="savat_tozalash",
                )
            ],
        ]
    )
    await message.answer(
        "\n".join(qatorlar),
        reply_markup=tugmalar,
        parse_mode="HTML",
    )


@dp.message(F.text == "📦 Buyurtmalarim")
async def buyurtmalar_handler(message: Message) -> None:
    """Buyurtmalarim tugmasi bosilganda oxirgi 5 ta buyurtmani ko'rsatish."""
    buyurtmalar = oxirgi_buyurtmalar(message.from_user.id, limit=5)
    if not buyurtmalar:
        await message.answer("Sizda hozircha buyurtmalar mavjud emas.")
        return

    qatorlar = ["📦 <b>Oxirgi buyurtmalaringiz:</b>\n"]
    for b in buyurtmalar:
        qatorlar.append(
            f"🔹 <b>Buyurtma №{b['id']}</b>\n"
            f"   🕒 Vaqt: {b['vaqt']}\n"
            f"   💰 Summa: {narx_format(b['jami'])} so‘m\n"
            f"   📌 Holat: {b['holat']}"
        )

    await message.answer("\n\n".join(qatorlar), parse_mode="HTML")


@dp.callback_query(F.data == "katalog")
async def katalog_callback(callback: CallbackQuery) -> None:
    """Toifalar ro'yxatiga qaytish."""
    await callback.message.edit_text(
        "Mahsulot toifasini tanlang:",
        reply_markup=toifalar_klaviaturasi(),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("toifa:"))
async def toifa_callback(callback: CallbackQuery) -> None:
    """Toifa bosilganda shu toifadagi mahsulotlarni ko'rsatish."""
    toifa = callback.data.split(":", 1)[1]
    await callback.message.edit_text(
        f"📂 Toifa: {toifa}\nMahsulotni tanlang:",
        reply_markup=mahsulotlar_klaviaturasi(toifa),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("mahsulot:"))
async def mahsulot_callback(callback: CallbackQuery) -> None:
    """Mahsulot bosilganda uning ma'lumotlarini ko'rsatish."""
    mahsulot_id = int(callback.data.split(":", 1)[1])
    mahsulot = mahsulot_olish(mahsulot_id)

    if mahsulot is None:
        await callback.answer("Mahsulot topilmadi.", show_alert=True)
        return

    matn = (
        f"🛍 <b>{mahsulot['nomi']}</b>\n\n"
        f"📂 Toifasi: {mahsulot['toifa']}\n"
        f"💰 Narxi: {narx_format(mahsulot['narx'])} so‘m\n"
        f"📦 Ombordagi soni: {mahsulot['qoldiq']} ta"
    )
    tugmalar = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="➕ Savatga",
                    callback_data=f"savatga:{mahsulot['id']}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Ortga",
                    callback_data=f"toifa:{mahsulot['toifa']}",
                )
            ],
        ]
    )
    await callback.message.edit_text(
        matn,
        reply_markup=tugmalar,
        parse_mode="HTML",
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("savatga:"))
async def savatga_callback(callback: CallbackQuery) -> None:
    """Mahsulotni savatga qo'shish."""
    mahsulot_id = int(callback.data.split(":", 1)[1])
    mahsulot = mahsulot_olish(mahsulot_id)
    if mahsulot is None:
        await callback.answer("Mahsulot topilmadi.", show_alert=True)
        return

    if not savatga_qoshish(callback.from_user.id, mahsulot_id):
        if mahsulot["qoldiq"] <= 0:
            await callback.answer(
                "Bu mahsulot hozircha omborda qolmagan.",
                show_alert=True,
            )
        else:
            await callback.answer(
                f"Omborda faqat {mahsulot['qoldiq']} ta mavjud. Bundan ortiq qo‘shib bo‘lmaydi.",
                show_alert=True,
            )
        return

    await callback.answer("Savatga qo‘shildi ✅")


@dp.callback_query(F.data == "savat_tozalash")
async def savat_tozalash_callback(callback: CallbackQuery) -> None:
    """Savatni tozalash tugmasi bosilganda savatni bo'shatish."""
    savatni_tozalash(callback.from_user.id)
    await callback.message.edit_text("Sizning savatingiz hozircha bo‘sh.")
    await callback.answer("Savat tozalandi")


@dp.callback_query(F.data == "buyurtma_berish")
async def buyurtma_berish_callback(
    callback: CallbackQuery, state: FSMContext
) -> None:
    """Buyurtma berishni boshlash va telefon raqamni so'rash."""
    if not savatni_olish(callback.from_user.id):
        await callback.answer("Savatingiz bo‘sh.", show_alert=True)
        return

    await state.set_state(BuyurtmaHolati.telefon)
    await callback.message.answer(
        "📞 Buyurtma berish uchun telefon raqamingizni yuboring "
        "(pastdagi tugmani bosing).\nBekor qilish uchun /bekor yozing.",
        reply_markup=telefon_klaviaturasi(),
    )
    await callback.answer()


@dp.message(Command("bekor"))
async def bekor_handler(message: Message, state: FSMContext) -> None:
    """Buyurtma berish jarayonini bekor qilish."""
    await state.clear()
    await message.answer(
        "❌ Buyurtma berish bekor qilindi.",
        reply_markup=asosiy_menyu(),
    )


@dp.message(BuyurtmaHolati.telefon, F.contact)
async def telefon_handler(message: Message, state: FSMContext) -> None:
    """Kontakt orqali yuborilgan telefon raqamni qabul qilish."""
    await state.update_data(telefon=message.contact.phone_number)
    await state.set_state(BuyurtmaHolati.manzil)
    await message.answer(
        "📍 Yetkazib berish manzilini kiriting (kamida 5 ta belgi).\n"
        "Bekor qilish uchun /bekor yozing.",
        reply_markup=ReplyKeyboardRemove(),
    )


@dp.message(BuyurtmaHolati.telefon)
async def telefon_xato_handler(message: Message) -> None:
    """Kontakt o'rniga boshqa xabar yuborilganda qayta so'rash."""
    await message.answer(
        "Iltimos, pastdagi “📱 Telefon raqamni yuborish” tugmasini bosing "
        "(yoki /bekor yozing).",
        reply_markup=telefon_klaviaturasi(),
    )


@dp.message(BuyurtmaHolati.manzil)
async def manzil_handler(message: Message, state: FSMContext) -> None:
    """Yetkazib berish manzilini qabul qilish va buyurtmani saqlash."""
    manzil = (message.text or "").strip()
    if len(manzil) < 5:
        await message.answer(
            "Manzil kamida 5 ta belgidan iborat bo‘lishi kerak. "
            "Iltimos, qaytadan kiriting (yoki /bekor yozing):"
        )
        return

    malumot = await state.get_data()
    telefon = malumot["telefon"]
    ism = message.from_user.full_name
    vaqt = datetime.now().strftime("%d.%m.%Y %H:%M")

    natija = buyurtma_yaratish(
        user_id=message.from_user.id,
        ism=ism,
        telefon=telefon,
        manzil=manzil,
        vaqt=vaqt,
    )
    await state.clear()

    if natija is None:
        await message.answer(
            "Savatingiz bo‘sh ekan. Buyurtma yaratilmadi.",
            reply_markup=asosiy_menyu(),
        )
        return

    buyurtma_id, jami = natija
    await message.answer(
        f"✅ Buyurtma №{buyurtma_id} qabul qilindi!\n"
        f"💰 Jami summa: {narx_format(jami)} so‘m",
        reply_markup=asosiy_menyu(),
    )


async def main() -> None:
    """Botni ishga tushirish."""
    if not BOT_TOKEN:
        raise ValueError(".env faylida BOT_TOKEN topilmadi!")

    baza_tayyorlash()
    bot = Bot(token=BOT_TOKEN)
    try:
        print("Bot ishga tushdi! To‘xtatish uchun Ctrl+C bosing.")
        await dp.start_polling(bot)
    except TelegramNetworkError:
        print(
            "Xatolik: Telegram serveriga (api.telegram.org) ulanib bo‘lmadi.\n"
            "Internet, DNS yoki VPN ulanishini tekshirib, qayta urinib ko‘ring."
        )
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
