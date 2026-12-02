import sqlite3
import datetime
import uuid
import asyncio
from aiogram.filters import Command
from fastapi import FastAPI, Request
from aiogram import Bot, Dispatcher, types, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from pydantic import BaseModel
from contextlib import asynccontextmanager

# --- НАСТРОЙКИ ---
BOT_TOKEN = "9241775685:AAEkrb2rSpNV6q_hcEfZFPn8g4Cf4mOUUT0"
ADMIN_ID = 8667789136  
WEBHOOK_URL = "https://tgbot-keypamel.onrender.com"
MSK_TZ = datetime.timezone(datetime.timedelta(hours=3))

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())

# --- БАЗА ДАННЫХ ---
conn = sqlite3.connect('keys.db', check_same_thread=False)
cursor = conn.cursor()
# Таблица со всеми полями, которые присылает Dylib
cursor.execute('''CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY, 
    username TEXT, 
    key TEXT UNIQUE, 
    date TEXT,
    device_name TEXT,
    device_model TEXT,
    os_version TEXT,
    ram TEXT,
    storage TEXT,
    last_ip TEXT,
    activation_count INTEGER DEFAULT 0,
    pending_command TEXT DEFAULT NULL
)''')
conn.commit()

# --- СОСТОЯНИЯ ---
class AdminStates(StatesGroup):
    waiting_for_key = State()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await bot.set_webhook(f"{WEBHOOK_URL}/webhook")
    print("Бот запущен")
    yield
    await bot.session.close()

app = FastAPI(lifespan=lifespan)

# --- API ДЛЯ ИГРЫ (DYLIB) ---
class ActivationData(BaseModel):
    key: str
    public_ip: str
    local_ip: str
    device_name: str
    device_model: str
    os_version: str
    ram: str
    storage: str

@app.post("/api/activate")
async def activate(data: ActivationData):
    cursor.execute("SELECT username, date, activation_count FROM users WHERE key=?", (data.key,))
    result = cursor.fetchone()
    
    if result:
        username, date, count = result
        
        # Определяем тип входа
        if count == 0:
            title = "🔔 <b>Новая активация!</b>"
        else:
            title = "🔁 <b>Повторный вход!</b>"
            
        # Форматируем красивое сообщение со ВСЕМИ данными
        msg = (
            f"{title}\n\n"
            f"🔑 <b>Ключ:</b> <code>{data.key}</code>\n"
            f"👤 <b>Пользователь:</b> @{username}\n"
            f"📅 <b>Дата выдачи:</b> {date}\n"
            f"───────────────\n"
            f"📱 <b>Устройство:</b> {data.device_name} ({data.device_model})\n"
            f"🍏 <b>iOS:</b> {data.os_version} | <b>RAM:</b> {data.ram} | <b>ROM:</b> {data.storage}\n"
            f"───────────────\n"
            f"🌐 <b>VPN IP:</b> <code>{data.public_ip}</code>\n"
            f"📡 <b>Локальный IP:</b> <code>{data.local_ip}</code>"
        )
        await bot.send_message(ADMIN_ID, msg)
        
        # Обновляем инфу в базе и увеличиваем счетчик
        cursor.execute('''UPDATE users SET 
            activation_count = activation_count + 1,
            device_name = ?, device_model = ?, os_version = ?, 
            ram = ?, storage = ?, last_ip = ?
            WHERE key = ?''', 
            (data.device_name, data.device_model, data.os_version, data.ram, data.storage, data.public_ip, data.key))
        conn.commit()
        
        return {"status": "success"}
    return {"status": "error", "message": "Неверный ключ"}

# Эндпоинт для проверки команд (перезагрузка)
@app.get("/api/check_command")
async def check_command(key: str):
    cursor.execute("SELECT pending_command FROM users WHERE key=?", (key,))
    result = cursor.fetchone()
    if result and result[0]:
        cmd = result[0]
        # Сбрасываем команду после прочтения
        cursor.execute("UPDATE users SET pending_command = NULL WHERE key=?", (key,))
        conn.commit()
        return {"command": cmd}
    return {"command": None}

# --- БОТ: ВЫДАЧА КЛЮЧА ---
@dp.message(Command("getkey"))
async def get_key(message: types.Message):
    cursor.execute("SELECT key FROM users WHERE user_id=?", (message.from_user.id,))
    existing = cursor.fetchone()
    if existing:
        await message.answer(f"У вас уже есть ключ: <code>{existing[0]}</code>")
        return

    new_key = str(uuid.uuid4())[:8].upper()
    date = datetime.datetime.now(MSK_TZ).strftime("%Y-%m-%d %H:%M:%S МСК")
    
    cursor.execute("INSERT INTO users (user_id, username, key, date) VALUES (?, ?, ?, ?)", 
                   (message.from_user.id, message.from_user.username or "unknown", new_key, date))
    conn.commit()
    await message.answer(f"🔑 Твой ключ: <code>{new_key}</code>\n\nВведи его в игре.")

# --- БОТ: АДМИН-ПАНЕЛЬ (/controlkey) ---
@dp.message(Command("controlkey"))
async def control_key(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return 
    
    await message.answer("Отправь мне ключ, чтобы получить полную информацию:")
    await state.set_state(AdminStates.waiting_for_key)

@dp.message(AdminStates.waiting_for_key)
async def process_admin_key(message: types.Message, state: FSMContext):
    key = message.text.strip().upper()
    cursor.execute("SELECT * FROM users WHERE key=?", (key,))
    user = cursor.fetchone()
    
    if not user:
        await message.answer("❌ Ключ не найден в базе.")
        await state.clear()
        return
        
    # user = (0:user_id, 1:username, 2:key, 3:date, 4:dev_name, 5:dev_model, 6:os_ver, 7:ram, 8:storage, 9:last_ip, 10:count, 11:cmd)
    
    # Если девайс еще не заходил, ставим прочерки
    dev_name = user[4] or "Неизвестно"
    dev_model = user[5] or "Неизвестно"
    os_ver = user[6] or "Неизвестно"
    ram = user[7] or "Неизвестно"
    storage = user[8] or "Неизвестно"
    last_ip = user[9] or "Неизвестно"

    msg = (
        f"📊 <b>Информация по ключу</b>\n\n"
        f"🔑 <b>Ключ:</b> <code>{user[2]}</code>\n"
        f"👤 <b>Юзер:</b> @{user[1]} (ID: <code>{user[0]}</code>)\n"
        f"📅 <b>Выдан:</b> {user[3]}\n"
        f"🔁 <b>Входов в игру:</b> {user[10]}\n"
        f"───────────────\n"
        f"📱 <b>Устройство:</b> {dev_name} ({dev_model})\n"
        f"🍏 <b>iOS:</b> {os_ver} | <b>RAM:</b> {ram} | <b>ROM:</b> {storage}\n"
        f"🌐 <b>Последний IP:</b> <code>{last_ip}</code>"
    )
    
    # Инлайн кнопка
    builder = InlineKeyboardBuilder()
    builder.button(text="💥 Крашнуть игру", callback_data=f"reboot_{key}")
    
    await message.answer(msg, reply_markup=builder.as_markup())
    await state.clear()

@dp.callback_query(F.data.startswith("reboot_"))
async def reboot_device(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
        
    key = callback.data.split("_")[1]
    
    # Записываем команду в базу
    cursor.execute("UPDATE users SET pending_command = 'reboot' WHERE key=?", (key,))
    conn.commit()
    
    await callback.answer("✅ Команда на вылет отправлена!")
    await callback.message.edit_text(callback.message.html_text + "\n\n⏳ <i>Команда на вылет отправлена. Игра закроется в течение 30 секунд...</i>", reply_markup=None)

# --- ВЕБХУК ---
@app.post("/webhook")
async def telegram_webhook(request: Request):
    update = types.Update(**(await request.json()))
    await dp.feed_update(bot, update)
    return {"ok": True}
