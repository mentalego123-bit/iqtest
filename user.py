import io
import json
import time
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, ChatJoinRequest, InlineKeyboardButton as B, InlineKeyboardMarkup as M, Message, ReplyKeyboardRemove, WebAppInfo

import db
import gemini
import service
from config import BOT_NAME, DEVELOPER, SUBJ, TOPICS, PUBLIC_URL
from common import missing_channels, split, sub_kb
from keyboards import MENU, subjects_kb, topics_kb

router = Router()
NOTMENU = F.text.not_in(list(MENU.values())) & ~F.text.startswith("/")


class S(StatesGroup):
    ai = State()
    photo = State()
    fb = State()
    take = State()


class Reg(StatesGroup):
    name = State()
    school = State()
    rename = State()


INFO = ("🎓 <b>Milliy Sertifikat Test Bot</b>\n\n"
        "Bu bot orqali fanlar bo'yicha mock testlarni topshirasiz, ball va darajangizni bilasiz, reytingda qatnashasiz "
        "va AI ustozdan yordam olasiz. Yangi testlar qo'shilganda xabar yuboriladi.\n\n"
        "👋 <b>Xush kelibsiz!</b> Ro'yxatdan o'tish uchun <b>ism va familiyangizni</b> yozing (masalan: <i>Ali Valiyev</i>).")
BAD_NAME = "❌ Ism-familiya noto'g'ri. Iltimos, haqiqiy <b>ism va familiyangizni</b> to'liq yozing (masalan: <i>Ali Valiyev</i>)."


AI_ERR = "⚠️ AI hozir javob bera olmadi. Birozdan so'ng qayta urinib ko'ring."


async def send_long(msg: Message, text: str, **kw):
    for part in split(text):
        await msg.answer(part, parse_mode=None, **kw)


async def home(msg: Message, bot: Bot, uid: int, first: str):
    miss = await missing_channels(bot, uid)
    if miss:
        await msg.answer("📡 Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling.\n🔒 Yopiq kanalda faqat <b>so'rov yuborish</b> kifoya.", reply_markup=sub_kb(miss))
        return
    has = await db.q("SELECT 1 FROM channels", one=True)
    head = f"🎉 Rahmat, <b>{first}</b>! Obuna tasdiqlandi — testlar ochildi." if has else f"👋 Xush kelibsiz, <b>{first}</b>!"
    await msg.answer(f"{head}\n\n👇 <b>Fanni tanlang:</b>", reply_markup=subjects_kb())


@router.message(CommandStart())
async def start(m: Message, command: CommandObject, state: FSMContext, bot: Bot):
    await state.clear()
    ref = int(command.args[4:]) if command.args and command.args.startswith("ref_") and command.args[4:].isdigit() else 0
    new = await db.add_user(m.from_user.id, m.from_user.full_name, m.from_user.username or "", ref)
    if new and ref:
        try:
            await bot.send_message(ref, f"🎉 Sizning havolangiz orqali {m.from_user.full_name} qo'shildi!")
        except Exception:
            pass
    u = await db.get_user(m.from_user.id)
    if not u["school"]:
        await state.set_state(Reg.name)
        await m.answer(INFO, reply_markup=ReplyKeyboardRemove())
        return
    x = await m.answer("🔄", reply_markup=ReplyKeyboardRemove())
    try:
        await x.delete()
    except Exception:
        pass
    await home(m, bot, m.from_user.id, u["name"].split()[0])


NOCMD = ~F.text.startswith("/")


@router.message(Reg.name, F.text, NOCMD)
async def reg_name(m: Message, state: FSMContext):
    n = " ".join(m.text.split())
    if not db.valid_name(n):
        await m.answer(BAD_NAME)
        return
    await state.update_data(name=n[:80])
    await state.set_state(Reg.school)
    await m.answer("🏫 Maktabingiz nomi yoki raqamini yozing (masalan: 12-maktab):")


@router.message(Reg.school, F.text, NOCMD)
async def reg_school(m: Message, state: FSMContext, bot: Bot):
    if not db.valid_school(m.text):
        await m.answer("❌ Maktab nomi noto'g'ri. Iltimos, maktabingiz nomi yoki raqamini yozing (masalan: <i>12-maktab</i>).")
        return
    d = await state.get_data()
    await db.q("UPDATE users SET name=?, school=? WHERE tg_id=?", (d["name"], m.text.strip()[:100], m.from_user.id), commit=True)
    await state.clear()
    await m.answer("✅ Ro'yxatdan o'tdingiz!")
    await home(m, bot, m.from_user.id, d["name"].split()[0])


@router.message(Command("ism"))
async def rename_start(m: Message, state: FSMContext):
    await state.set_state(Reg.rename)
    await m.answer("✍️ Yangi ism va familiyangizni yozing:")


@router.message(Reg.rename, F.text, NOCMD)
async def rename_save(m: Message, state: FSMContext):
    n = " ".join(m.text.split())
    if not db.valid_name(n):
        await m.answer(BAD_NAME)
        return
    await db.q("UPDATE users SET name=? WHERE tg_id=?", (n[:80], m.from_user.id), commit=True)
    await state.clear()
    await m.answer(f"✅ Ism o'zgartirildi: <b>{n[:80]}</b>")


@router.chat_join_request()
async def join_req(e: ChatJoinRequest):
    await db.q("INSERT OR IGNORE INTO join_requests(chat_id,uid) VALUES(?,?)", (str(e.chat.id), e.from_user.id), commit=True)


@router.callback_query(F.data == "chk_sub")
async def chk_sub(c: CallbackQuery, bot: Bot):
    miss = await missing_channels(bot, c.from_user.id)
    if miss:
        await c.answer("Hali barcha kanalga obuna bo'lmadingiz yoki so'rov yubormadingiz!", show_alert=True)
        return
    try:
        await c.message.delete()
    except Exception:
        pass
    u = await db.get_user(c.from_user.id)
    await home(c.message, bot, c.from_user.id, (u["name"] if u else c.from_user.first_name).split()[0])
    await c.answer()


# ---------- 1. Mock test ----------
@router.message(Command("test"))
@router.message(F.text == MENU["test"])
async def test_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("👇 <b>Fanni tanlang:</b>", reply_markup=subjects_kb())


@router.callback_query(F.data == "back:subj")
async def back_subj(c: CallbackQuery):
    await c.message.edit_text("👇 <b>Fanni tanlang:</b>", reply_markup=subjects_kb())
    await c.answer()


@router.callback_query(F.data.startswith("subj:"))
async def subject_tests(c: CallbackQuery):
    key = c.data[5:]
    s = SUBJ.get(key)
    if not s:
        await c.answer()
        return
    rows = await db.q("SELECT * FROM tests WHERE active=1 AND subject=? ORDER BY id DESC LIMIT 30", (key,))
    if not rows:
        await db.q("INSERT OR IGNORE INTO subject_subs(uid,subject) VALUES(?,?)", (c.from_user.id, key), commit=True)
        await c.message.answer(f"⏳ <b>{s[2]}</b> bo'yicha mock testlar tez orada qo'shiladi.\n\n🔔 Qo'shilganda sizga albatta xabar beramiz!")
        await c.answer("Tez orada qo'shiladi 🔔")
        return
    kb = [[B(text=f"{r['title']} • {r['total']} savol • {r['minutes']} daq", callback_data=f"t:{r['id']}")] for r in rows]
    kb.append([B(text="⬅️ Fanlar", callback_data="back:subj")])
    await c.message.edit_text(f"{s[1]} <b>{s[2]}</b> testlari:", reply_markup=M(inline_keyboard=kb))
    await c.answer()


@router.callback_query(F.data.startswith("t:"))
async def test_card(c: CallbackQuery):
    t = await db.q("SELECT * FROM tests WHERE id=? AND active=1", (int(c.data[2:]),), one=True)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    s = SUBJ.get(t["subject"], ("", "📐", "Matematika"))
    kb = M(inline_keyboard=[[B(text="🚀 Boshlash", callback_data=f"go:{t['id']}")], [B(text="⬅️ Fanlar", callback_data="back:subj")]])
    await c.message.edit_text(
        f"{s[1]} <b>{t['title']}</b>\n\n📚 Fan: {s[2]}\n❓ Savollar: {t['total']} ta\n⏱ Vaqt: {t['minutes']} daqiqa\n\n"
        "Boshlaganingizda PDF yuboriladi va vaqt hisoblanadi.", reply_markup=kb)
    await c.answer()


@router.callback_query(F.data.startswith("go:"))
async def go(c: CallbackQuery, state: FSMContext):
    t = await db.q("SELECT * FROM tests WHERE id=? AND active=1", (int(c.data[3:]),), one=True)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    now = int(time.time())
    aid = await db.q("INSERT INTO attempts(uid,test_id,started,deadline) VALUES(?,?,?,?)",
                     (c.from_user.id, t["id"], now, now + t["minutes"] * 60), commit=True)
    if PUBLIC_URL:
        url = f"{PUBLIC_URL.rstrip('/')}/?a={aid}"
        kb = M(inline_keyboard=[[B(text="🌐 Testni ochish", web_app=WebAppInfo(url=url))]])
        await c.message.answer(f"✅ <b>{t['title']}</b> tayyor!\n⏱ Vaqt: {t['minutes']} daqiqa\n\nPastdagi tugmani bosib testni ishlang. Tugagach natija shu yerga keladi.", reply_markup=kb)
        await c.answer()
        return
    await state.set_state(S.take)
    await state.update_data(aid=aid)
    await c.message.answer_document(t["pdf_id"], caption=f"📐 {t['title']}")
    await c.message.answer(
        f"✍️ Javoblarni <b>bitta xabarda</b> yuboring: <code>abcdabcd...</code> ({t['total']} ta harf) "
        f"yoki <code>1a2b3c...</code> ko'rinishida.\n⏱ Vaqt: {t['minutes']} daqiqa. Variantlar: a b c d (e).")
    await c.answer()


@router.message(S.take, F.text, NOTMENU)
async def take_answers(m: Message, state: FSMContext, bot: Bot):
    d = await state.get_data()
    a = await db.q("SELECT * FROM attempts WHERE id=?", (d.get("aid"),), one=True)
    if not a or a["finished"]:
        await state.clear()
        return
    t = await db.q("SELECT * FROM tests WHERE id=?", (a["test_id"],), one=True)
    ans = db.parse_keys(m.text)
    if ans is None or len(ans) != t["total"]:
        await m.answer(f"❗ Aynan {t['total']} ta javob yuboring (masalan: <code>abcd...</code>). Hozir: {len(ans) if ans else 0} ta.")
        return
    await service.finalize(bot, a["id"], ans, m.from_user.id)
    await state.clear()


# ---------- 6. Xatolar tahlili ----------
async def wrong_kb(a):
    wrong = json.loads(a["wrong"] or "[]")
    rows, row = [], []
    for n in wrong:
        row.append(B(text=str(n), callback_data=f"anq:{a['id']}:{n}"))
        if len(row) == 6:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return M(inline_keyboard=rows)


@router.callback_query(F.data.startswith("an:"))
async def an_list(c: CallbackQuery):
    a = await db.q("SELECT * FROM attempts WHERE id=? AND uid=?", (int(c.data[3:]), c.from_user.id), one=True)
    if not a:
        await c.answer("Topilmadi", show_alert=True)
        return
    await c.message.answer("Qaysi savol tahlil qilinsin?", reply_markup=await wrong_kb(a))
    await c.answer()


@router.message(Command("xatolar"))
@router.message(F.text == MENU["err"])
async def err_menu(m: Message, state: FSMContext):
    await state.clear()
    a = await db.q("SELECT * FROM attempts WHERE uid=? AND finished=1 AND wrong!='[]' ORDER BY id DESC LIMIT 1", (m.from_user.id,), one=True)
    if not a:
        await m.answer("Tahlil uchun xatolar yo'q. Avval test topshiring 📝")
        return
    await m.answer("Oxirgi testingizdagi xato savollar. Birini tanlang:", reply_markup=await wrong_kb(a))


@router.callback_query(F.data.startswith("anq:"))
async def an_q(c: CallbackQuery, bot: Bot):
    _, aid, n = c.data.split(":")
    a = await db.q("SELECT * FROM attempts WHERE id=? AND uid=?", (int(aid), c.from_user.id), one=True)
    t = await db.q("SELECT * FROM tests WHERE id=?", (a["test_id"],), one=True) if a else None
    if not a or not t:
        await c.answer("Topilmadi", show_alert=True)
        return
    n = int(n)
    await c.answer("AI tahlil qilmoqda...")
    wait = await c.message.answer("⏳ AI yechimni tayyorlayapti...")
    try:
        buf = io.BytesIO()
        await bot.download(t["pdf_id"], destination=buf)
        prompt = (f"Ilova qilingan PDF test. {n}-savolni toping va to'liq yeching. To'g'ri javob: {t['keys'][n-1].upper()}. "
                  f"O'quvchi {a['answers'][n-1].upper()} deb belgilagan. Nima uchun xato ekanini va to'g'ri yechimni bosqichma-bosqich tushuntiring.")
        res = await gemini.ask(prompt, buf.getvalue(), "application/pdf")
        await wait.delete()
        await send_long(c.message, f"🧠 {n}-savol tahlili\n\n{res}")
    except Exception:
        await wait.edit_text(AI_ERR)


# ---------- 2. Natijalar, 3. Reyting ----------
@router.message(Command("natijam"))
@router.message(F.text == MENU["res"])
async def results(m: Message, state: FSMContext):
    await state.clear()
    rows = await db.q("SELECT a.*, t.title, t.total FROM attempts a JOIN tests t ON t.id=a.test_id WHERE a.uid=? AND a.finished=1 ORDER BY a.id DESC LIMIT 10", (m.from_user.id,))
    if not rows:
        await m.answer("Hali natijalar yo'q. 📝 Mock test topshiring!")
        return
    lines = [f"• {r['title']}: {r['score']}/{r['total']} ({r['score']*100/r['total']:.1f}) — {db.grade(r['score']*100/r['total'])}" for r in rows]
    await m.answer("📊 <b>So'nggi natijalaringiz</b>\n\n" + "\n".join(lines))


@router.message(Command("reyting"))
@router.message(F.text == MENU["top"])
async def top(m: Message, state: FSMContext):
    await state.clear()
    rows = await db.q("""SELECT u.name, MAX(a.score*100.0/t.total) p FROM attempts a JOIN tests t ON t.id=a.test_id
        JOIN users u ON u.tg_id=a.uid WHERE a.finished=1 GROUP BY a.uid ORDER BY p DESC LIMIT 10""")
    if not rows:
        await m.answer("Reyting hali bo'sh.")
        return
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"{medals[i] if i < 3 else str(i+1)+'.'} {r['name']} — {r['p']:.1f}" for i, r in enumerate(rows)]
    await m.answer("🏆 <b>Top 10</b>\n\n" + "\n".join(lines))


# ---------- 4,5. AI yechuvchi ----------
@router.message(Command("ai"))
@router.message(F.text == MENU["ai"])
async def ai_start(m: Message, state: FSMContext):
    await state.set_state(S.ai)
    await m.answer("🤖 Matematik masalani matn bilan yozing. Rasm yuborsangiz ham yechaman.")


@router.message(Command("rasm"))
@router.message(F.text == MENU["photo"])
async def photo_start(m: Message, state: FSMContext):
    await state.set_state(S.photo)
    await m.answer("📷 Masala rasmini yuboring (aniq va yorug' bo'lsin).")


async def solve(m: Message, bot: Bot, prompt: str, data=None):
    wait = await m.answer("⏳ AI yechmoqda...")
    try:
        res = await gemini.ask(prompt, data)
        await wait.delete()
        await send_long(m, res)
    except Exception:
        await wait.edit_text(AI_ERR)


@router.message(S.ai, F.text, NOTMENU)
async def ai_text(m: Message, bot: Bot):
    await solve(m, bot, f"Masalani yech:\n{m.text}")


@router.message(S.ai, F.photo)
@router.message(S.photo, F.photo)
async def ai_photo(m: Message, bot: Bot):
    buf = io.BytesIO()
    await bot.download(m.photo[-1], destination=buf)
    await solve(m, bot, "Rasmdagi matematik masalani yech." + (f"\nIzoh: {m.caption}" if m.caption else ""), buf.getvalue())


@router.message(S.photo, F.text, NOTMENU)
async def photo_wrong(m: Message):
    await m.answer("Iltimos, rasm yuboring 📷")


# ---------- 7. Kunlik masala ----------
@router.message(Command("kunlik"))
@router.message(F.text == MENU["daily"])
async def daily(m: Message, state: FSMContext):
    await state.clear()
    d = await get_daily()
    if not d:
        await m.answer(AI_ERR)
        return
    kb = M(inline_keyboard=[[B(text="✅ Yechimni ko'rish", callback_data="dsol")]])
    await send_long(m, "📅 Kunlik masala\n\n" + d["q"], reply_markup=kb)


async def get_daily():
    key = "daily_" + db.today_str()
    raw = await db.get_setting(key)
    if raw:
        return json.loads(raw)
    try:
        txt = await gemini.ask("Milliy sertifikat darajasida bitta o'rtacha qiyinlikdagi matematik masala tuz. Format: birinchi qismda faqat MASALA matni, so'ng alohida qatorda '###YECHIM###', undan keyin to'liq yechim va javob.")
    except Exception:
        return None
    qpart, _, sol = txt.partition("###YECHIM###")
    d = {"q": qpart.strip(), "s": sol.strip() or "Yechim topilmadi."}
    await db.set_setting(key, json.dumps(d))
    return d


@router.callback_query(F.data == "dsol")
async def dsol(c: CallbackQuery):
    d = await get_daily()
    if d:
        await send_long(c.message, "✅ Yechim\n\n" + d["s"])
    await c.answer()


# ---------- 8. Formulalar ----------
@router.message(Command("formula"))
@router.message(F.text == MENU["form"])
async def form_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("📐 Mavzuni tanlang:", reply_markup=topics_kb())


@router.callback_query(F.data.startswith("form:"))
async def form_topic(c: CallbackQuery):
    topic = TOPICS[int(c.data[5:])]
    key = "form_" + topic
    txt = await db.get_setting(key)
    await c.answer()
    if not txt:
        wait = await c.message.answer("⏳ Tayyorlanmoqda...")
        try:
            txt = await gemini.ask(f"'{topic}' mavzusi bo'yicha Milliy sertifikat uchun eng muhim formulalar va qisqa misol. Ixcham ro'yxat.")
        except Exception:
            await wait.edit_text(AI_ERR)
            return
        await wait.delete()
        await db.set_setting(key, txt)
    await send_long(c.message, f"📐 {topic}\n\n{txt}")


# ---------- 9. Profil, 10. Bildirishnoma, 11. Taklif ----------
@router.message(Command("profil"))
@router.message(F.text == MENU["prof"])
async def profile(m: Message, state: FSMContext):
    await state.clear()
    u = await db.get_user(m.from_user.id)
    r = await db.q("SELECT COUNT(*) c, MAX(score*100.0/t.total) b, AVG(score*100.0/t.total) a FROM attempts a JOIN tests t ON t.id=a.test_id WHERE a.uid=? AND a.finished=1", (m.from_user.id,), one=True)
    refs = (await db.q("SELECT COUNT(*) c FROM users WHERE referrer=?", (m.from_user.id,), one=True))["c"]
    await m.answer(f"👤 <b>{u['name']}</b>\n🆔 <code>{u['tg_id']}</code>\n📝 Testlar: {r['c']}\n🏆 Eng yaxshi: {(r['b'] or 0):.1f}\n"
                   f"📈 O'rtacha: {(r['a'] or 0):.1f}\n🎁 Takliflar: {refs}\n🔔 Bildirishnoma: {'yoqilgan' if u['notify'] else 'o`chiq'}")


@router.message(Command("bildirish"))
@router.message(F.text == MENU["notif"])
async def notif(m: Message, state: FSMContext):
    await state.clear()
    u = await db.get_user(m.from_user.id)
    new = 0 if u["notify"] else 1
    await db.q("UPDATE users SET notify=? WHERE tg_id=?", (new, m.from_user.id), commit=True)
    await m.answer("🔔 Bildirishnomalar yoqildi (yangi testlar va kunlik masala)." if new else "🔕 Bildirishnomalar o'chirildi.")


@router.message(Command("taklif"))
@router.message(F.text == MENU["ref"])
async def ref(m: Message, bot: Bot, state: FSMContext):
    await state.clear()
    me = await bot.get_me()
    await m.answer(f"🎁 Do'stlaringizni taklif qiling:\nhttps://t.me/{me.username}?start=ref_{m.from_user.id}")


# ---------- 12. Fikr, 13. Yordam, 14. Dasturchi, 15. AI maslahat ----------
@router.message(Command("fikr"))
@router.message(F.text == MENU["fb"])
async def fb_start(m: Message, state: FSMContext):
    await state.set_state(S.fb)
    await m.answer("💬 Fikr yoki taklifingizni yozing:")


@router.message(S.fb, F.text, NOTMENU)
async def fb_save(m: Message, state: FSMContext, bot: Bot):
    await db.q("INSERT INTO feedback(uid,text,ts) VALUES(?,?,?)", (m.from_user.id, m.text, int(time.time())), commit=True)
    await state.clear()
    await m.answer("✅ Rahmat! Fikringiz adminga yuborildi.")
    from config import ADMIN_IDS
    for a in ADMIN_IDS:
        try:
            await bot.send_message(a, f"💬 Yangi fikr ({m.from_user.full_name}, {m.from_user.id}):\n{m.text}", parse_mode=None)
        except Exception:
            pass


@router.message(Command("yordam"))
@router.message(F.text == MENU["help"])
async def help_(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("❓ <b>Yordam</b>\n\n📝 Mock test — testni tanlab, PDFni yeching va javoblarni <code>abcd...</code> ko'rinishida yuboring.\n"
                   "🤖 AI yechuvchi — masalani yozing yoki rasmini yuboring.\n🧠 Xatolar tahlili — xato savollar yechimi.\n"
                   "📅 Kunlik masala, 📐 Formulalar, 🏆 Reyting, 🎯 AI maslahat.")


@router.message(Command("dasturchi"))
@router.message(F.text == MENU["dev"])
async def dev(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(f"👨‍💻 Dasturchi: <b>{DEVELOPER}</b>\n🎓 {BOT_NAME}")


@router.message(Command("maslahat"))
@router.message(F.text == MENU["plan"])
async def plan(m: Message, state: FSMContext):
    await state.clear()
    rows = await db.q("SELECT a.wrong, t.total, t.title FROM attempts a JOIN tests t ON t.id=a.test_id WHERE a.uid=? AND a.finished=1 ORDER BY a.id DESC LIMIT 5", (m.from_user.id,))
    if not rows:
        await m.answer("Maslahat uchun avval kamida bitta test topshiring 📝")
        return
    info = "; ".join(f"{r['title']}: {r['total']-len(json.loads(r['wrong']))}/{r['total']}, xato savollar {r['wrong']}" for r in rows)
    wait = await m.answer("⏳ AI tahlil qilmoqda...")
    try:
        res = await gemini.ask(f"O'quvchining oxirgi test natijalari: {info}. Qisqa tahlil va 7 kunlik matematika tayyorgarlik rejasi ber.")
        await wait.delete()
        await send_long(m, "🎯 AI maslahat\n\n" + res)
    except Exception:
        await wait.edit_text(AI_ERR)
