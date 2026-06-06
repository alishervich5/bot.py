import asyncio
import logging
import os
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ConversationHandler
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError, PhoneCodeInvalidError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = "8922403035:AAFGvXmPKN41fpnb1bKgmwcegJYRts1XcGk"
API_ID = 35338026
API_HASH = "778d3a48ad17c40c7fdb39a364396e24"

SESSIONS_DIR = "sessions"
os.makedirs(SESSIONS_DIR, exist_ok=True)

PHONE, CODE, PASSWORD, MESSAGE = range(4)
user_clients: dict[int, TelegramClient] = {}

def get_session_path(user_id: int) -> str:
    return os.path.join(SESSIONS_DIR, f"user_{user_id}")

async def get_client(user_id: int) -> TelegramClient:
    if user_id not in user_clients:
        client = TelegramClient(get_session_path(user_id), API_ID, API_HASH)
        user_clients[user_id] = client
    return user_clients[user_id]

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    client = await get_client(user_id)
    try:
        await client.connect()
        if await client.is_user_authorized():
            me = await client.get_me()
            await update.message.reply_text(
                f"✅ Siz allaqachon kirgansiz!\n"
                f"👤 Profil: {me.first_name} (@{me.username or 'username yoq'})\n\n"
                f"📢 Xabar yuborish uchun /send yozing."
            )
            return ConversationHandler.END
    except Exception:
        pass
    await update.message.reply_text(
        "👋 Xush kelibsiz!\n\n"
        "Bu bot sizning profilingizdan barcha gurublaringizga xabar yuboradi.\n\n"
        "📱 Telefon raqamingizni kiriting:\n"
        "Misol: +998901234567"
    )
    return PHONE

async def phone_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    phone = update.message.text.strip()
    if not phone.startswith("+"):
        await update.message.reply_text("❌ Raqam + bilan boshlanishi kerak.\nMisol: +998901234567")
        return PHONE
    context.user_data["phone"] = phone
    client = await get_client(user_id)
    try:
        await client.disconnect()
        await asyncio.sleep(1)
        await client.connect()
        await client.send_code_request(phone)
        await update.message.reply_text(
            "✅ Tasdiqlash kodi yuborildi!\n\n"
            "⚠️ Kod rasmiy Telegram xabarlariga keldi.\n\n"
            "🔢 Kodni nuqta bilan yozing:\n"
            "Misol: 1.2.3.4.5\n\n"
            "❌ /cancel — bekor qilish"
        )
        return CODE
    except Exception as e:
        await update.message.reply_text(f"❌ Xatolik: {str(e)}\nQaytadan /start bosing.")
        return ConversationHandler.END

async def code_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    code_raw = update.message.text.strip().replace(".", "").replace(" ", "")
    phone = context.user_data.get("phone")
    client = await get_client(user_id)
    try:
        await client.sign_in(phone, code_raw)
        me = await client.get_me()
        await update.message.reply_text(
            f"✅ Muvaffaqiyatli kirdingiz!\n"
            f"👤 {me.first_name} (@{me.username or 'username yoq'})\n\n"
            f"📢 Xabar yuborish uchun /send yozing."
        )
        return ConversationHandler.END
    except SessionPasswordNeededError:
        await update.message.reply_text("🔒 Ikki bosqichli himoya yoqilgan.\nParolingizni kiriting:")
        return PASSWORD
    except PhoneCodeInvalidError:
        await update.message.reply_text("❌ Kod noto'g'ri. Qaytadan kiriting:")
        return CODE
    except Exception as e:
        await update.message.reply_text(f"❌ Xatolik: {str(e)}\nQaytadan /start bosing.")
        return ConversationHandler.END

async def password_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    password = update.message.text.strip()
    client = await get_client(user_id)
    try:
        await client.sign_in(password=password)
        me = await client.get_me()
        await update.message.reply_text(
            f"✅ Muvaffaqiyatli kirdingiz!\n"
            f"👤 {me.first_name}\n\n"
            f"📢 Xabar yuborish uchun /send yozing."
        )
        return ConversationHandler.END
    except Exception as e:
        await update.message.reply_text(f"❌ Parol noto'g'ri: {str(e)}")
        return PASSWORD

async def send_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    client = await get_client(user_id)
    await client.connect()
    if not await client.is_user_authorized():
        await update.message.reply_text("❌ Avval /start orqali kiring.")
        return ConversationHandler.END
    await update.message.reply_text(
        "✍️ Barcha gurublaringizga yubormoqchi bo'lgan xabarni yozing:\n\n"
        "❌ /cancel — bekor qilish"
    )
    return MESSAGE

async def broadcast_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message_text = update.message.text
    client = await get_client(user_id)
    await update.message.reply_text("⏳ Gurublar ro'yxati yuklanmoqda...")
    try:
        await client.connect()
        dialogs = await client.get_dialogs()
        groups = [d for d in dialogs if d.is_group or (d.is_channel and hasattr(d.entity, 'megagroup') and d.entity.megagroup)]
        if not groups:
            await update.message.reply_text("❌ Siz hech qanday gurubga a'zo emassiz.")
            return ConversationHandler.END
        await update.message.reply_text(f"📋 {len(groups)} ta gurub topildi. Yuborilmoqda...")
        success = 0
        failed = 0
        for dialog in groups:
            try:
                await client.send_message(dialog.entity, message_text)
                success += 1
                await asyncio.sleep(2)
            except Exception as e:
                logger.warning(f"Yuborib bo'lmadi {dialog.name}: {e}")
                failed += 1
        await update.message.reply_text(
            f"✅ Yuborish yakunlandi!\n\n"
            f"✔️ Muvaffaqiyatli: {success} ta\n"
            f"❌ Yuborilmadi: {failed} ta\n\n"
            f"📢 Yana yuborish uchun /send yozing."
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Xatolik: {str(e)}")
    return ConversationHandler.END

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    client = await get_client(user_id)
    await client.connect()
    if not await client.is_user_authorized():
        await update.message.reply_text("❌ Avval /start orqali kiring.")
        return
    me = await client.get_me()
    dialogs = await client.get_dialogs()
    groups = [d for d in dialogs if d.is_group or (d.is_channel and hasattr(d.entity, 'megagroup') and d.entity.megagroup)]
    await update.message.reply_text(
        f"👤 Profil:\n\n"
        f"📛 Ism: {me.first_name} {me.last_name or ''}\n"
        f"🔗 Username: @{me.username or 'yoq'}\n"
        f"📱 Raqam: +{me.phone}\n"
        f"👥 Gurublar: {len(groups)} ta\n\n"
        f"📢 Xabar yuborish: /send\n"
        f"🚪 Chiqish: /logout"
    )

async def logout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    client = await get_client(user_id)
    await client.connect()
    await client.log_out()
    session_file = get_session_path(user_id) + ".session"
    if os.path.exists(session_file):
        os.remove(session_file)
    user_clients.pop(user_id, None)
    await update.message.reply_text("✅ Akkauntdan chiqdingiz.\n/start — qaytadan kirish")

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Bekor qilindi.\n/start — qaytadan boshlash")
    return ConversationHandler.END

def main():
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(60)
        .read_timeout(60)
        .write_timeout(60)
        .build()
    )
    login_conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, phone_handler)],
            CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, code_handler)],
            PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, password_handler)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    send_conv = ConversationHandler(
        entry_points=[CommandHandler("send", send_command)],
        states={
            MESSAGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, broadcast_message)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    app.add_handler(login_conv)
    app.add_handler(send_conv)
    app.add_handler(CommandHandler("profile", profile))
    app.add_handler(CommandHandler("logout", logout))
    print("🤖 Bot ishga tushdi!")
    app.run_polling()

if __name__ == "__main__":
    main()