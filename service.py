import json
import time

from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup as M

import db


async def finalize(bot, aid, ans, uid):
    a = await db.q("SELECT * FROM attempts WHERE id=? AND uid=?", (aid, uid), one=True)
    if not a or a["finished"]:
        return None
    t = await db.q("SELECT * FROM tests WHERE id=?", (a["test_id"],), one=True)
    if not t or len(ans) != t["total"]:
        return None
    late = int(time.time()) > a["deadline"] + 60
    wrong = [i + 1 for i, ch in enumerate(t["keys"]) if ans[i] != ch]
    score = t["total"] - len(wrong)
    await db.q("UPDATE attempts SET finished=1, answers=?, score=?, wrong=? WHERE id=?",
               (ans, score, json.dumps(wrong), a["id"]), commit=True)
    pct = score * 100 / t["total"]
    g = db.grade(pct)
    txt = (f"✅ <b>Natija</b>\n\n📐 {t['title']}\n✔️ To'g'ri: {score}/{t['total']}\n📈 Ball: {pct:.1f}\n🏅 Daraja: <b>{g}</b>")
    if late:
        txt += "\n⚠️ Vaqt tugaganidan keyin yuborildi."
    if wrong:
        txt += "\n❌ Xato savollar: " + ", ".join(map(str, wrong))
    kb = M(inline_keyboard=[[B(text="🧠 Xatolarni AI tahlil", callback_data=f"an:{a['id']}")]]) if wrong else None
    try:
        await bot.send_message(uid, txt, reply_markup=kb)
    except Exception:
        pass
    return {"score": score, "total": t["total"], "pct": round(pct, 1), "grade": g}
