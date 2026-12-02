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
ADMIN_ID = 8667789136  # Твой Telegram ID (число без кавычек)
WEBHOOK_URL = "https://твое-имя-на-render.onrender.com"

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# --- БАЗА ДАННЫХ ---
conn = sqlite3.connect('keys.db', check_same_thread=False)
cursor = conn.cursor()
cursor.execute('''CREATE TABLE IF NOT EXISTS users (key TEXT PRIMARY KEY, username TEXT, date TEXT)''')

# --- ЗАПУСК И ОСТАНОВКА БОТА ВМЕСТЕ С СЕРВЕРОМ ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # При старте сервера устанавливаем вебхук и запускаем бота
    await bot.set_webhook(f"{WEBHOOK_URL}/webhook")
    print("Бот запущен в режиме Webhook")
    yield
    # При выключении закрываем сессию
    await bot.session.close()

app = FastAPI(lifespan=lifespan)

# --- API ДЛЯ ИГРЫ (DYLIB) ---
class ActivationData(BaseModel):
    key: str
    public_ip: str
    local_ip: str

@app.post("/api/activate")
async def activate(data: ActivationData):
    cursor.execute("SELECT username, date FROM users WHERE key=?", (data.key,))
    result = cursor.fetchone()
    
    if result:
        username, date = result
        msg = (f"🔔 <b>Новая активация!</b>\n\n"
               f"👤 Юзер: @{username}\n"
               f"📅 Выдан: {date}\n"
               f"🌐 VPN IP (Публичный): <code>{data.public_ip}</code>\n"
               f"📡 Ориг IP (Локальный): <code>{data.local_ip}</code>")
        await bot.send_message(ADMIN_ID, msg)
        return {"status": "success"}
    return {"status": "error", "message": "Неверный ключ"}

# --- ОБРАБОТКА СООБЩЕНИЙ БОТА ---
@dp.message(Command("getkey"))
async def get_key(message: types.Message):
    new_key = str(uuid.uuid4())[:8].upper()
    date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("INSERT INTO users (key, username, date) VALUES (?, ?, ?)", 
                   (new_key, message.from_user.username or "unknown", date))
    conn.commit()
    await message.answer(f"🔑 Твой ключ: <code>{new_key}</code>\n\nВведи его в игре.")

# --- ВЕБХУК ДЛЯ TELEGRAM ---
@app.post("/webhook")
async def telegram_webhook(request: Request):
    update = types.Update(**(await request.json()))
    await dp.feed_update(bot, update)
    return {"ok": True}
