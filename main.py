import sqlite3
import datetime
import uuid
import requests
from fastapi import FastAPI, Request
from aiogram import Bot, Dispatcher, types, executor
from pydantic import BaseModel

# --- НАСТРОЙКИ ---
BOT_TOKEN = "9241775685:AAEkrb2rSpNV6q_hcEfZFPn8g4Cf4mOUUT0"
ADMIN_ID = 8667789136 # Твой ID
WEBHOOK_URL = "https://имя-твоего-приложения.onrender.com" # Получишь после деплоя на Render

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(bot)
app = FastAPI()

# --- БАЗА ДАННЫХ (SQLite) ---
conn = sqlite3.connect('keys.db', check_same_thread=False)
cursor = conn.cursor()
cursor.execute('''CREATE TABLE IF NOT EXISTS users (key TEXT PRIMARY KEY, username TEXT, date TEXT)''')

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
        # Формируем красивое сообщение для тебя (Админа)
        msg = (f"🔔 **Новая активация!**\n\n"
               f"👤 Юзер: @{username}\n"
               f"📅 Выдан: {date}\n"
               f"🌐 VPN IP (Публичный): `{data.public_ip}`\n"
               f"📡 Ориг IP (Локальный): `{data.local_ip}`")
        await bot.send_message(ADMIN_ID, msg, parse_mode='Markdown')
        return {"status": "success"}
    else:
        return {"status": "error", "message": "Неверный ключ"}

# --- БОТ ---
@dp.message_handler(commands=['getkey'])
async def get_key(message: types.Message):
    user = message.from_user
    new_key = str(uuid.uuid4())[:8].upper()
    date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute("INSERT INTO users (key, username, date) VALUES (?, ?, ?)", (new_key, user.username, date))
    conn.commit()
    
    await message.answer(f"🔑 Твой ключ: `{new_key}`\n\nВведи его в игре.", parse_mode='Markdown')

# --- ВЕБХУК ДЛЯ RENDER ---
@app.on_event("startup")
async def on_startup():
    await bot.set_webhook(f"{WEBHOOK_URL}/webhook")

@app.post("/webhook")
async def telegram_webhook(request: Request):
    update = types.Update(**(await request.json()))
    await dp.process_update(update)
    return {"ok": True}
