from aiogram import Bot
from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup as M

import db


async def missing_channels(bot: Bot, uid: int):
    miss = []
    for ch in await db.q("SELECT * FROM channels"):
        try:
            m = await bot.get_chat_member(ch["chat_id"], uid)
            if m.status not in ("left", "kicked"):
                continue
        except Exception:
            continue
        if ch["kind"] == "private" and await db.q("SELECT 1 FROM join_requests WHERE chat_id=? AND uid=?", (ch["chat_id"], uid), one=True):
            continue
        miss.append(ch)
    return miss


def sub_kb(miss):
    rows = [[B(text=f"{'🔒' if c['kind'] == 'private' else '📡'} {c['title']}", url=c["link"])] for c in miss]
    rows.append([B(text="✅ Obuna bo'ldim", callback_data="chk_sub")])
    return M(inline_keyboard=rows)


def split(text, n=4000):
    out = []
    while len(text) > n:
        cut = text.rfind("\n", 0, n)
        cut = cut if cut > 500 else n
        out.append(text[:cut])
        text = text[cut:]
    out.append(text)
    return out
