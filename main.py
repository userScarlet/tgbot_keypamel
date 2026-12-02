import sqlite3
import datetime
import uuid
import asyncio
from aiogram.filters import Command
from fastapi import FastAPI, Request
from aiogram import Bot, Dispatcher, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from pydantic import BaseModel
from contextlib import asynccontextmanager

# --- НАСТРОЙКИ ---
BOT_TOKEN = "9241775685:AAEkrb2rSpNV6q_hcEfZFPn8g4Cf4mOUUT0"
ADMIN_ID = 8667789136  # Твой Telegram ID
WEBHOOK_URL = "https://tgbot-keypamel.onrender.com"

# Настройка московского времени (UTC+3)
MSK_TZ = datetime.timezone(datetime.timedelta(hours=3))

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# --- БАЗА ДАННЫХ ---
conn = sqlite3.connect('keys.db', check_same_thread=False)
cursor = conn.cursor()
# Создаем таблицу с user_id для защиты от абуза
cursor.execute('''CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY, 
    username TEXT, 
    key TEXT UNIQUE, 
    date TEXT
)''')
conn.commit()

# --- ЗАПУСК И ОСТАНОВКА БОТА ВМЕСТЕ С СЕРВЕРОМ ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    await bot.set_webhook(f"{WEBHOOK_URL}/webhook")
    print("Бот запущен в режиме Webhook")
    yield
    await bot.session.close()

app = FastAPI(lifespan=lifespan)

# --- API ДЛЯ ИГРЫ (DYLIB) ---
class ActivationData(BaseModel):
    key: str
    public_ip: str
    local_ip: str
    # Добавили новые поля для устройства
    device_model: str = "Неизвестно"
    os_version: str = "Неизвестно"

@app.post("/api/activate")
async def activate(data: ActivationData):
    cursor.execute("SELECT username, date FROM users WHERE key=?", (data.key,))
    result = cursor.fetchone()
    
    if result:
        username, date = result
        
        # 2) Добавили ключ в сообщение админу + 4) Добавили устройство и версию ОС
        msg = (f"🔔 <b>Новая активация!</b>\n\n"
               f"🔑 Ключ: <code>{data.key}</code>\n"
               f"👤 Юзер: @{username}\n"
               f"📅 Выдан: {date}\n"
               f"📱 Устройство: {data.device_model} (iOS {data.os_version})\n"
               f"🌐 VPN IP (Публичный): <code>{data.public_ip}</code>\n"
               f"📡 Ориг IP (Локальный): <code>{data.local_ip}</code>")
        
        await bot.send_message(ADMIN_ID, msg)
        return {"status": "success"}
    return {"status": "error", "message": "Неверный ключ"}

# --- ОБРАБОТКА СООБЩЕНИЙ БОТА ---

# 3) Команда /start
@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    await message.answer("Привет.")

# 1) Выдача ключа (только один на человека) + 5) Время МСК
@dp.message(Command("getkey"))
async def get_key(message: types.Message):
    user_id = message.from_user.id
    username = message.from_user.username or "unknown"
    
    # Проверяем, нет ли уже ключа у этого user_id
    cursor.execute("SELECT key FROM users WHERE user_id=?", (user_id,))
    existing_user = cursor.fetchone()
    
    if existing_user:
        # Если ключ уже есть, показываем его и не даем новый
        await message.answer(f"У вас уже есть ключ: <code>{existing_user[0]}</code>\nПовторная выдача невозможна.")
        return

    # Генерируем новый ключ
    new_key = str(uuid.uuid4())[:8].upper()
    date = datetime.datetime.now(MSK_TZ).strftime("%Y-%m-%d %H:%M:%S МСК")
    
    # Сохраняем в базу
    cursor.execute("INSERT INTO users (user_id, username, key, date) VALUES (?, ?, ?, ?)", 
                   (user_id, username, new_key, date))
    conn.commit()
    
    await message.answer(f"🔑 Твой ключ: <code>{new_key}</code>\n\nВведи его в игре.")

# --- ВЕБХУК ДЛЯ TELEGRAM ---
@app.post("/webhook")
async def telegram_webhook(request: Request):
    update = types.Update(**(await request.json()))
    await dp.feed_update(bot, update)
    return {"ok": True}
