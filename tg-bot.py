import os
import json
import requests
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
from flask import Flask
from threading import Thread

app = Flask('')

@app.route('/')
def home():
    return "I'm alive"

def run_flask():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run_flask)
    t.daemon = True
    t.start()


# ================= CONFIG =================
BOT_TOKEN = os.getenv("TELEGRAM_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

# Change model here (see https://openrouter.ai/models for options)
MODEL_CHAT = "openai/gpt-oss-20b:free"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# File for persistent data
DATA_FILE = "bot_data.json"

# Load saved data or create defaults
try:
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        bot_data = json.load(f)
except FileNotFoundError:
    bot_data = {
        "instructions":
        "Вы — вежливый и полезный ассистент, который помогает клиентам с вопросами о наших услугах такие как помощь в переезде, доставки различных продуктов, такси, помощь по дому, и многое многое другое практически в любой стране.",
        "admin_ids": []
    }


def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(bot_data, f, ensure_ascii=False, indent=2)


# ================= AI CALL =================
def get_ai_reply(prompt: str) -> str:
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "HTTP-Referer": "https://yourapp.com",  # optional analytics
        "X-Title": "TelegramBot"
    }
    payload = {
        "model": MODEL_CHAT,
        "messages": [{
            "role": "user",
            "content": prompt
        }]
    }
    try:
        r = requests.post(OPENROUTER_URL,
                          headers=headers,
                          json=payload,
                          timeout=30)
        r.raise_for_status()
        resp = r.json()
        return resp["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print("❌ OpenRouter error:", e)
        return "❌ Не удалось получить ответ от AI."


# ================= HANDLERS =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Здравствуйте! Чем мы можем помочь?")


async def admin_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) != 1:
        await update.message.reply_text("Использование: /admin <пароль>")
        return

    if context.args[0] == ADMIN_PASSWORD:
        if update.effective_user.id not in bot_data["admin_ids"]:
            bot_data["admin_ids"].append(update.effective_user.id)
            save_data()
        await update.message.reply_text("✅ Режим администратора активирован.")
    else:
        await update.message.reply_text("❌ Неверный пароль.")


async def set_role(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in bot_data["admin_ids"]:
        await update.message.reply_text("У вас нет прав администратора.")
        return

    new_instr = " ".join(context.args)
    if not new_instr:
        await update.message.reply_text(
            "Использование: /setrole <инструкции для бота>")
        return

    bot_data["instructions"] = new_instr
    save_data()
    await update.message.reply_text("✅ Инструкции обновлены.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or update.effective_user.full_name
    user_text = update.message.text.strip()

    if user_id in bot_data["admin_ids"]:
        # === Admin conversation ===
        print(f"[ADMIN CHAT] {username} ({user_id}): {user_text}")

        prompt = f"ИНСТРУКЦИИ:\n{bot_data['instructions']}\n\nСообщение от администратора:\n{user_text}\nОтветь кратко."
        reply = get_ai_reply(prompt)

        print(f"[BOT → ADMIN] {reply}\n")
        await update.message.reply_text(reply)

    else:
        # === Client conversation ===
        print(f"[CLIENT CHAT] {username} ({user_id}): {user_text}")

        prompt = f"""
Вы — вежливый и краткий ассистент службы поддержки.
Инструкции от администратора: {bot_data['instructions']}

Правила:
1. Отвечайте вежливо.
2. Ответ всегда короткий — максимум 3–4 предложения.
3. Сначала подтвердите, что поняли клиента.
4. Задайте уточняющий вопрос, если нужно.

Клиент ({username}, ID {user_id}) говорит: {user_text}
"""
        reply = get_ai_reply(prompt)

        print(f"[BOT → CLIENT] {reply}\n")
        await update.message.reply_text(reply)

        # Forward conversation to all admins with full client info
        for admin_id in bot_data["admin_ids"]:
            await context.bot.send_message(
                admin_id,
                f"👤 Клиент: {username} (ID {user_id})\n📨 Сообщение: {user_text}\n🤖 Ответ бота: {reply}"
            )


# ================= MAIN =================
def main():
    # Start Flask server first
    keep_alive()
    
    # Build Telegram bot application
    telegram_app = Application.builder().token(BOT_TOKEN).build()

    telegram_app.add_handler(CommandHandler("start", start))
    telegram_app.add_handler(CommandHandler("admin", admin_login))
    telegram_app.add_handler(CommandHandler("setrole", set_role))
    telegram_app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("🚀 Бот запущен...")
    telegram_app.run_polling()


if __name__ == "__main__":
    main()
