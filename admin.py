import asyncio
import time

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup as M, Message

import db
import gemini
from config import ADMIN_IDS, SUBJ, SUBJECTS
from common import split
from keyboards import admin_kb, back_admin

router = Router()


class A(StatesGroup):
    title = State()
    minutes = State()
    pdf = State()
    keys = State()
    bc_msg = State()
    bc_btn = State()
    ch = State()
    user = State()
    adm = State()
    gkey = State()


async def guard_m(m: Message) -> bool:
    return await db.is_admin(m.from_user.id)


async def guard_c(c: CallbackQuery) -> bool:
    if await db.is_admin(c.from_user.id):
        return True
    await c.answer("Ruxsat yo'q", show_alert=True)
    return False


@router.message(Command("admin"))
@router.message(F.text == "🛠 Admin panel")
async def entry(m: Message, state: FSMContext):
    if not await guard_m(m):
        return
    await state.clear()
    await m.answer("🛠 <b>Admin panel</b>", reply_markup=admin_kb())


@router.callback_query(F.data == "a:home")
async def home(c: CallbackQuery, state: FSMContext):
    if not await guard_c(c):
        return
    await state.clear()
    await c.message.edit_text("🛠 <b>Admin panel</b>", reply_markup=admin_kb())
    await c.answer()


# ---- 1. Test qo'shish ----
@router.callback_query(F.data == "a:new")
async def new_test(c: CallbackQuery, state: FSMContext):
    if not await guard_c(c):
        return
    btns = [B(text=f"{e} {n}", callback_data=f"ans:{k}") for k, e, n in SUBJECTS]
    await c.message.answer("➕ Qaysi fan uchun test qo'shiladi?", reply_markup=M(inline_keyboard=[btns[i:i + 2] for i in range(0, len(btns), 2)]))
    await c.answer()


@router.callback_query(F.data.startswith("ans:"))
async def pick_subject(c: CallbackQuery, state: FSMContext):
    if not await guard_c(c):
        return
    await state.update_data(subject=c.data[4:])
    await state.set_state(A.title)
    await c.message.answer("📝 Test nomini yozing (masalan: Mock №1):")
    await c.answer()


@router.message(A.title, F.text)
async def t_title(m: Message, state: FSMContext):
    if not await guard_m(m):
        return
    await state.update_data(title=m.text.strip()[:150])
    await state.set_state(A.minutes)
    await m.answer("⏱ Vaqt (daqiqada), masalan 180:")


@router.message(A.minutes, F.text)
async def t_minutes(m: Message, state: FSMContext):
    if not m.text.strip().isdigit() or not 1 <= int(m.text) <= 600:
        await m.answer("Faqat raqam yozing (1-600).")
        return
    await state.update_data(minutes=int(m.text))
    await state.set_state(A.pdf)
    await m.answer("📄 Test PDF faylini yuboring:")


@router.message(A.pdf, F.document)
async def t_pdf(m: Message, state: FSMContext):
    if (m.document.mime_type or "") != "application/pdf":
        await m.answer("Faqat PDF fayl yuboring.")
        return
    await state.update_data(pdf=m.document.file_id)
    await state.set_state(A.keys)
    await m.answer("🔑 To'g'ri javoblarni yuboring: <code>abcdabcd...</code> yoki <code>1a2b3c...</code>")


@router.message(A.keys, F.text)
async def t_keys(m: Message, state: FSMContext, bot: Bot):
    keys = db.parse_keys(m.text)
    if not keys:
        await m.answer("❗ Format noto'g'ri. Faqat a-e harflari yoki 1a2b3c... ko'rinishi.")
        return
    d = await state.get_data()
    sj = d.get("subject", "math")
    tid = await db.q("INSERT INTO tests(title,pdf_id,total,minutes,keys,created,subject) VALUES(?,?,?,?,?,?,?)",
                     (d["title"], d["pdf"], len(keys), d["minutes"], keys, int(time.time()), sj), commit=True)
    await state.clear()
    await m.answer(f"✅ Test qo'shildi: {d['title']} ({len(keys)} savol). Xabarnoma yuborilmoqda...", reply_markup=back_admin())
    s = SUBJ[sj]
    subs = [r["uid"] for r in await db.q("SELECT uid FROM subject_subs WHERE subject=?", (sj,))]
    users = list(dict.fromkeys(subs + await db.notify_users()))
    await db.q("DELETE FROM subject_subs WHERE subject=?", (sj,), commit=True)
    text = (f"🔥 <b>Yangi mock test qo'shildi!</b>\n\n{s[1]} <b>{s[2]}</b> fanidan yangi mock tayyor.\n"
            f"📌 {d['title']}\n❓ {len(keys)} ta savol • ⏱ {d['minutes']} daqiqa\n\n🚀 Hoziroq sinab ko'ring va natijangizni biling!")
    kb = M(inline_keyboard=[[B(text="🚀 Testni boshlash", callback_data=f"t:{tid}")]])
    asyncio.create_task(spread(bot, users, text, kb))


async def spread(bot, users, text, kb=None):
    ok = 0
    for i, u in enumerate(users):
        try:
            await bot.send_message(u, text, reply_markup=kb)
            ok += 1
        except Exception:
            pass
        if i % 25 == 24:
            await asyncio.sleep(1)
    return ok


# ---- 2. Testlar ----
@router.callback_query(F.data == "a:tests")
async def tests(c: CallbackQuery):
    if not await guard_c(c):
        return
    rows = await db.q("SELECT * FROM tests ORDER BY id DESC LIMIT 30")
    kb = [[B(text=f"{'✅' if r['active'] else '⛔'} {r['title']} ({r['total']})", callback_data=f"at:{r['id']}")] for r in rows]
    kb.append([B(text="⬅️ Admin panel", callback_data="a:home")])
    await c.message.edit_text("📋 Testlar:" if rows else "Testlar yo'q.", reply_markup=M(inline_keyboard=kb))
    await c.answer()


@router.callback_query(F.data.startswith("at:"))
async def test_one(c: CallbackQuery):
    if not await guard_c(c):
        return
    r = await db.q("SELECT * FROM tests WHERE id=?", (int(c.data[3:]),), one=True)
    if not r:
        await c.answer("Topilmadi", show_alert=True)
        return
    n = (await db.q("SELECT COUNT(*) c FROM attempts WHERE test_id=? AND finished=1", (r["id"],), one=True))["c"]
    kb = M(inline_keyboard=[[B(text="🔁 Faol/O'chirish", callback_data=f"atg:{r['id']}"), B(text="🗑 O'chirish", callback_data=f"atd:{r['id']}")],
                            [B(text="⬅️ Testlar", callback_data="a:tests")]])
    await c.message.edit_text(f"📐 <b>{r['title']}</b>\n❓ {r['total']} • ⏱ {r['minutes']} daq\nTopshirganlar: {n}\nHolat: {'faol' if r['active'] else 'o`chiq'}", reply_markup=kb)
    await c.answer()


@router.callback_query(F.data.startswith("atg:"))
async def test_toggle(c: CallbackQuery):
    if not await guard_c(c):
        return
    await db.q("UPDATE tests SET active=1-active WHERE id=?", (int(c.data[4:]),), commit=True)
    await c.answer("Bajarildi")
    await tests(c)


@router.callback_query(F.data.startswith("atd:"))
async def test_del(c: CallbackQuery):
    if not await guard_c(c):
        return
    tid = int(c.data[4:])
    await db.q("DELETE FROM attempts WHERE test_id=?", (tid,), commit=True)
    await db.q("DELETE FROM tests WHERE id=?", (tid,), commit=True)
    await c.answer("O'chirildi")
    await tests(c)


# ---- 3. Statistika ----
@router.callback_query(F.data == "a:stats")
async def stats(c: CallbackQuery):
    if not await guard_c(c):
        return
    s = await db.stats()
    await c.message.edit_text(
        f"📊 <b>Statistika</b>\n\n👥 Foydalanuvchilar: {s['users']}\n🆕 24 soat: {s['today']} • 7 kun: {s['week']}\n"
        f"🔥 7 kunda faol: {s['active7']}\n🔔 Bildirishnoma yoqilgan: {s['notify']}\n🚫 Bloklangan: {s['banned']}\n"
        f"📝 Testlar: {s['tests']}\n✅ Topshirilgan urinishlar: {s['attempts']}\n📈 O'rtacha ball: {s['avg']}\n"
        f"📡 Majburiy kanallar: {s['channels']}\n🤖 AI so'rovlar: {s['ai']}", reply_markup=back_admin())
    await c.answer()


# ---- 4. Reklama ----
@router.callback_query(F.data == "a:bc")
async def bc(c: CallbackQuery, state: FSMContext):
    if not await guard_c(c):
        return
    await state.set_state(A.bc_msg)
    await c.message.answer("📢 Reklama xabarini yuboring (matn, rasm yoki video):")
    await c.answer()


@router.message(A.bc_msg)
async def bc_msg(m: Message, state: FSMContext):
    await state.update_data(mid=m.message_id, cid=m.chat.id)
    await state.set_state(A.bc_btn)
    await m.answer("🔘 Tugma kerak bo'lsa, har qatorga bittadan yozing:\n<code>Matn | https://link | rang</code>\nRang: yashil / qizil / ko'k (ixtiyoriy). Kerak bo'lmasa: <code>-</code>")


COLORS = {"green": "success", "yashil": "success", "red": "danger", "qizil": "danger", "blue": "primary", "ko'k": "primary", "kok": "primary"}


def build_kbs(text):
    styled, plain = [], []
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|")]
        if len(p) < 2 or not p[1].startswith(("http://", "https://", "tg://")):
            continue
        st = COLORS.get(p[2].lower()) if len(p) > 2 else None
        styled.append([B(text=p[0][:60], url=p[1], **({"style": st} if st else {}))])
        plain.append([B(text=p[0][:60], url=p[1])])
    if not plain:
        return None, None
    return M(inline_keyboard=styled), M(inline_keyboard=plain)


@router.message(A.bc_btn, F.text)
async def bc_send(m: Message, state: FSMContext, bot: Bot):
    d = await state.get_data()
    await state.clear()
    kb, plain = build_kbs(m.text)
    users = await db.all_users()
    st = await m.answer(f"📤 Yuborilmoqda: {len(users)} ta...")
    ok = fail = 0
    for i, u in enumerate(users):
        try:
            try:
                await bot.copy_message(u, d["cid"], d["mid"], reply_markup=kb)
            except TelegramBadRequest:
                if kb is None:
                    raise
                await bot.copy_message(u, d["cid"], d["mid"], reply_markup=plain)
            ok += 1
        except Exception:
            fail += 1
        if i % 25 == 24:
            await asyncio.sleep(1)
    await st.edit_text(f"✅ Reklama yuborildi.\nMuvaffaqiyatli: {ok}\nXato: {fail}", reply_markup=back_admin())


# ---- 5. Majburiy kanal ----
@router.callback_query(F.data == "a:ch")
async def ch_list(c: CallbackQuery):
    if not await guard_c(c):
        return
    rows = await db.q("SELECT * FROM channels")
    kb = [[B(text=f"🗑 {'🔒' if r['kind'] == 'private' else '📡'} {r['title']}", callback_data=f"chd:{r['id']}")] for r in rows]
    kb.append([B(text="➕ Kanal qo'shish", callback_data="a:chadd")])
    kb.append([B(text="⬅️ Admin panel", callback_data="a:home")])
    await c.message.edit_text("📡 <b>Majburiy kanallar</b>\nO'chirish uchun bosing.", reply_markup=M(inline_keyboard=kb))
    await c.answer()


@router.callback_query(F.data == "a:chadd")
async def ch_add(c: CallbackQuery, state: FSMContext):
    if not await guard_c(c):
        return
    await state.set_state(A.ch)
    await c.message.answer("Kanalni qo'shish: <code>@kanal</code>, havola, ID (<code>-100...</code>) yuboring yoki kanaldan <b>xabar forward</b> qiling.\nYopiq kanal uchun forward yoki ID kerak. Bot kanalda ADMIN bo'lishi shart.\n🔒 Yopiq kanalda foydalanuvchi faqat so'rov yuborsa yetadi (bot so'rovni qabul qilmaydi).")
    await c.answer()


@router.message(A.ch)
async def ch_save(m: Message, state: FSMContext, bot: Bot):
    import re
    ref = None
    fo = getattr(m, "forward_origin", None)
    if fo is not None and getattr(fo, "chat", None) is not None:
        ref = fo.chat.id
    elif m.text:
        t = m.text.strip()
        if re.fullmatch(r"-?\d+", t):
            ref = int(t)
        elif t.startswith("https://t.me/+") or "joinchat" in t:
            await m.answer("❌ Yopiq kanal havolasidan ID bilmayman. Kanaldan xabar forward qiling yoki ID yuboring.")
            return
        elif t.startswith("https://t.me/"):
            ref = "@" + t.split("/")[-1]
        else:
            ref = t if t.startswith("@") else "@" + t
    if ref is None:
        await m.answer("Kanal ma'lumotini yuboring.")
        return
    try:
        chat = await bot.get_chat(ref)
        me = await bot.get_me()
        mem = await bot.get_chat_member(chat.id, me.id)
        if mem.status not in ("administrator", "creator"):
            raise ValueError("bot kanalda admin emas")
        if chat.username:
            kind, link = "public", f"https://t.me/{chat.username}"
        else:
            il = await bot.create_chat_invite_link(chat.id, name="MockBot", creates_join_request=True)
            kind, link = "private", il.invite_link
    except Exception as e:
        await m.answer(f"❌ Qo'shib bo'lmadi: {str(e)[:120]}\nBotni kanalga admin qiling (yopiq kanalda 'Invite users' huquqi bilan) va qayta yuboring.")
        return
    await db.q("INSERT INTO channels(chat_id,title,link,kind) VALUES(?,?,?,?)", (str(chat.id), chat.title or str(ref), link, kind), commit=True)
    await state.clear()
    await m.answer(f"✅ Majburiy kanal qo'shildi: {chat.title} ({'yopiq 🔒 — so`rov yuborish yetarli' if kind == 'private' else 'ochiq 📡'})", reply_markup=back_admin())


@router.callback_query(F.data.startswith("chd:"))
async def ch_del(c: CallbackQuery):
    if not await guard_c(c):
        return
    await db.q("DELETE FROM channels WHERE id=?", (int(c.data[4:]),), commit=True)
    await c.answer("O'chirildi")
    await ch_list(c)


# ---- 6. Foydalanuvchi ----
@router.callback_query(F.data == "a:user")
async def user_q(c: CallbackQuery, state: FSMContext):
    if not await guard_c(c):
        return
    await state.set_state(A.user)
    await c.message.answer("👥 Foydalanuvchi ID yoki @username yuboring:")
    await c.answer()


@router.message(A.user, F.text)
async def user_find(m: Message, state: FSMContext):
    t = m.text.strip().lstrip("@")
    u = await db.get_user(int(t)) if t.isdigit() else await db.q("SELECT * FROM users WHERE username=?", (t,), one=True)
    if not u:
        await m.answer("Topilmadi.")
        return
    await state.clear()
    r = await db.q("SELECT COUNT(*) c FROM attempts WHERE uid=? AND finished=1", (u["tg_id"],), one=True)
    kb = M(inline_keyboard=[[B(text="✅ Blokdan chiqarish" if u["banned"] else "🚫 Bloklash", callback_data=f"ub:{u['tg_id']}")]])
    await m.answer(f"👤 {u['name']} (@{u['username'] or '-'})\n🆔 <code>{u['tg_id']}</code>\n📝 Testlar: {r['c']}\nHolat: {'bloklangan' if u['banned'] else 'faol'}", reply_markup=kb)


@router.callback_query(F.data.startswith("ub:"))
async def user_ban(c: CallbackQuery):
    if not await guard_c(c):
        return
    uid = int(c.data[3:])
    if uid in ADMIN_IDS:
        await c.answer("Adminni bloklab bo'lmaydi", show_alert=True)
        return
    await db.q("UPDATE users SET banned=1-banned WHERE tg_id=?", (uid,), commit=True)
    await c.answer("Bajarildi", show_alert=True)


# ---- 7. Admin qo'shish ----
@router.callback_query(F.data == "a:addadm")
async def adm_add(c: CallbackQuery, state: FSMContext):
    if c.from_user.id not in ADMIN_IDS:
        await c.answer("Faqat asosiy admin", show_alert=True)
        return
    await state.set_state(A.adm)
    await c.message.answer("👮 Yangi admin Telegram ID sini yuboring:")
    await c.answer()


@router.message(A.adm, F.text)
async def adm_save(m: Message, state: FSMContext):
    if m.from_user.id not in ADMIN_IDS or not m.text.strip().isdigit():
        await m.answer("Faqat raqamli ID yuboring.")
        return
    await db.q("INSERT OR IGNORE INTO admins(tg_id) VALUES(?)", (int(m.text),), commit=True)
    await state.clear()
    await m.answer("✅ Admin qo'shildi.", reply_markup=back_admin())


# ---- 8. Fikrlar ----
@router.callback_query(F.data == "a:fb")
async def fb(c: CallbackQuery):
    if not await guard_c(c):
        return
    rows = await db.q("SELECT * FROM feedback ORDER BY id DESC LIMIT 10")
    txt = "\n\n".join(f"👤 {r['uid']}: {r['text']}" for r in rows) or "Fikrlar yo'q."
    await c.message.answer(txt[:4000], parse_mode=None, reply_markup=back_admin())
    await c.answer()


# ---- 9. Gemini API ----
def mask(k):
    return k[:5] + "…" + k[-4:]


async def gemini_test(key=None):
    t0 = time.time()
    r = await gemini.ask("2+2*2 nechaga teng? Faqat javobni yozing.", keys=[key] if key else None)
    return r[:80], time.time() - t0


@router.callback_query(F.data == "a:gem")
async def gem(c: CallbackQuery, state: FSMContext):
    if not await guard_c(c):
        return
    await state.clear()
    keys = await db.get_keys()
    st = f"✅ Kalit bor: <code>{mask(keys[0])}</code>" if keys else "❌ Kalit qo'yilmagan"
    kb = M(inline_keyboard=[[B(text="🔑 Kalit qo'yish", callback_data="a:gkey"), B(text="🧪 Testlash", callback_data="a:gtest")],
                            [B(text="⬅️ Admin panel", callback_data="a:home")]])
    await c.message.edit_text(f"🤖 <b>Gemini API</b>\n{st}", reply_markup=kb)
    await c.answer()


@router.callback_query(F.data == "a:gkey")
async def gkey(c: CallbackQuery, state: FSMContext):
    if not await guard_c(c):
        return
    await state.set_state(A.gkey)
    await c.message.answer("🔑 Gemini API kalitni yuboring (<code>AQ.</code> yoki <code>AIza</code> bilan boshlanadi). Xabar xavfsizlik uchun o'chiriladi va kalit avval test qilinadi.")
    await c.answer()


@router.message(A.gkey, F.text)
async def gkey_save(m: Message, state: FSMContext):
    if not await guard_m(m):
        return
    key = m.text.strip()
    try:
        await m.delete()
    except Exception:
        pass
    if len(key) < 20 or " " in key:
        await m.answer("❌ Kalit formati noto'g'ri. Qayta yuboring.")
        return
    wait = await m.answer("⏳ Kalit test qilinmoqda...")
    try:
        r, sec = await gemini_test(key)
    except Exception as e:
        await wait.edit_text(f"❌ Kalit ishlamadi: {str(e)[:150]}\nSaqlanmadi. Boshqa kalit yuboring.", parse_mode=None)
        return
    await db.set_setting("gemini_key", key)
    await state.clear()
    await wait.edit_text(f"✅ Kalit ishlayapti va saqlandi ({sec:.1f}s)\nTest javobi: {r}", parse_mode=None, reply_markup=back_admin())


@router.callback_query(F.data == "a:gtest")
async def gtest(c: CallbackQuery):
    if not await guard_c(c):
        return
    await c.answer("Tekshirilmoqda...")
    try:
        r, sec = await gemini_test()
        await c.message.answer(f"✅ Gemini ishlayapti ({sec:.1f}s)\nJavob: {r}", parse_mode=None, reply_markup=back_admin())
    except Exception as e:
        await c.message.answer(f"❌ Gemini xatosi: {str(e)[:150]}", parse_mode=None, reply_markup=back_admin())
