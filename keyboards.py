from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup as M, KeyboardButton as K, ReplyKeyboardMarkup as R

from config import SUBJECTS, TOPICS

MENU = {
    "test": "📝 Mock test", "res": "📊 Natijalarim", "top": "🏆 Reyting", "ai": "🤖 AI yechuvchi",
    "photo": "📷 Rasmdan yechish", "err": "🧠 Xatolar tahlili", "daily": "📅 Kunlik masala", "form": "📐 Formulalar",
    "prof": "👤 Profil", "notif": "🔔 Bildirishnoma", "ref": "🎁 Do'st taklif", "fb": "💬 Fikr bildirish",
    "help": "❓ Yordam", "dev": "👨‍💻 Dasturchi", "plan": "🎯 AI maslahat",
}


def main_kb(admin=False):
    v = MENU
    rows = [[v["test"], v["res"]], [v["ai"], v["photo"]], [v["err"], v["daily"]], [v["form"], v["plan"]],
            [v["top"], v["prof"]], [v["notif"], v["ref"]], [v["fb"], v["help"]], [v["dev"]]]
    if admin:
        rows.append(["🛠 Admin panel"])
    return R(keyboard=[[K(text=t) for t in r] for r in rows], resize_keyboard=True)


def subjects_kb():
    btns = [B(text=f"{e} {n}", callback_data=f"subj:{k}") for k, e, n in SUBJECTS]
    return M(inline_keyboard=[btns[i:i + 2] for i in range(0, len(btns), 2)])


def topics_kb():
    return M(inline_keyboard=[[B(text=t, callback_data=f"form:{i}")] for i, t in enumerate(TOPICS)])


def admin_kb():
    b = lambda t, d: B(text=t, callback_data=d)
    return M(inline_keyboard=[
        [b("➕ Test qo'shish", "a:new"), b("📋 Testlar", "a:tests")],
        [b("📊 Statistika", "a:stats"), b("📢 Reklama", "a:bc")],
        [b("📡 Majburiy kanal", "a:ch"), b("👥 Foydalanuvchi", "a:user")],
        [b("👮 Admin qo'shish", "a:addadm"), b("💬 Fikrlar", "a:fb")],
        [b("🔑 Gemini API", "a:gem")],
    ])


def back_admin():
    return M(inline_keyboard=[[B(text="⬅️ Admin panel", callback_data="a:home")]])
