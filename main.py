import asyncio
import json
import logging
from datetime import datetime, timedelta

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat, CallbackQuery, Message

import db
from aiohttp import web as aweb

import webapp
from config import ADMIN_IDS, BOT_TOKEN, PUBLIC_URL, WEB_PORT
import admin
import user
from common import missing_channels, sub_kb

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")


class Guard(BaseMiddleware):
    async def __call__(self, handler, event, data):
        u = event.from_user
        if u is None:
            return await handler(event, data)
        row = await db.get_user(u.id)
        is_start = isinstance(event, Message) and event.text and event.text.startswith("/start")
        if not row:
            if is_start:
                return await handler(event, data)
            if isinstance(event, Message):
                await event.answer("Boshlash uchun /start bosing.")
            return
        if row["banned"]:
            return
        if not row["school"]:
            return await handler(event, data)
        if await db.is_admin(u.id):
            return await handler(event, data)
        if isinstance(event, CallbackQuery) and event.data == "chk_sub":
            return await handler(event, data)
        if isinstance(event, Message) and event.text and event.text.startswith("/start"):
            return await handler(event, data)
        miss = await missing_channels(data["bot"], u.id)
        if miss:
            text = "📡 Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:"
            if isinstance(event, CallbackQuery):
                await event.message.answer(text, reply_markup=sub_kb(miss))
                await event.answer()
            else:
                await event.answer(text, reply_markup=sub_kb(miss))
            return
        return await handler(event, data)


async def daily_loop(bot: Bot):
    while True:
        try:
            now = datetime.utcnow() + timedelta(hours=5)
            key = "daily_sent_" + db.today_str()
            if now.hour >= 8 and not await db.get_setting(key):
                await db.set_setting(key, "1")
                d = await user.get_daily()
                if d:
                    for i, uid in enumerate(await db.notify_users()):
                        try:
                            await bot.send_message(uid, "📅 <b>Kunlik masala tayyor!</b>\n\n🔔 Bot menyusida «Kunlik masala» ni bosing.")
                        except Exception:
                            pass
                        if i % 25 == 24:
                            await asyncio.sleep(1)
        except Exception:
            logging.exception("daily_loop")
        await asyncio.sleep(300)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN .env faylda yo'q!")
    await db.init()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(Guard())
    dp.callback_query.outer_middleware(Guard())
    dp.include_router(user.router)
    dp.include_router(admin.router)
    cmds = [("start", "Testlarni boshlash"), ("test", "Fan tanlash"), ("natijam", "Mening natijalarim"), ("reyting", "TOP-10 reyting"),
            ("ism", "Ismni o'zgartirish"), ("ai", "AI masala yechuvchi"), ("rasm", "Rasmdan masala yechish"), ("xatolar", "Xatolar tahlili"),
            ("kunlik", "Kunlik masala"), ("formula", "Formulalar"), ("maslahat", "AI maslahat"), ("profil", "Profilim"),
            ("bildirish", "Bildirishnomani yoqish/o'chirish"), ("taklif", "Do'st taklif qilish"), ("fikr", "Fikr bildirish"),
            ("yordam", "Yordam"), ("dasturchi", "Dasturchi haqida")]
    await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in cmds])
    for aid in ADMIN_IDS:
        try:
            await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in cmds] + [BotCommand(command="admin", description="Admin panel")], scope=BotCommandScopeChat(chat_id=aid))
        except Exception:
            pass
    if PUBLIC_URL:
        runner = aweb.AppRunner(webapp.make_app(bot))
        await runner.setup()
        await aweb.TCPSite(runner, "0.0.0.0", WEB_PORT).start()
        logging.info("Web ilova: %s (port %s)", PUBLIC_URL, WEB_PORT)
    asyncio.create_task(daily_loop(bot))
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Bot ishga tushdi")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
