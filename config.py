import os

BOT_TOKEN = "9209146806:AAHRAgiSSEHU0b1FLJkJqF8IjDFpL97qCyk"
ADMIN_IDS = [8975997131]
GEMINI_KEYS = []  # kalit admin paneldan qo'yiladi (Admin panel -> Gemini API)
GEMINI_MODELS = ["gemini-2.5-flash", "gemini-2.0-flash"]
DB_PATH = "bot_data.db"
PUBLIC_URL = ""  # Host manzilingiz (HTTPS), masalan "https://bot.sizning-domen.uz". Test web ilovasi shu manzilda ochiladi. Bo'sh bo'lsa test chat ichida ishlaydi.
WEB_PORT = int(os.environ.get("PORT", "8080"))
DEVELOPER = "Isoqov Mironshoh"
BOT_NAME = "Milliy Sertifikat Test Bot"
TOPICS = ["Algebra", "Funksiyalar", "Tenglamalar", "Tengsizliklar", "Progressiya", "Logarifm", "Trigonometriya", "Geometriya", "Hosila va integral", "Ehtimollik"]
SUBJECTS = [("math", "📐", "Matematika"), ("phys", "⚛️", "Fizika"), ("hist", "📜", "Tarix"), ("chem", "🧪", "Kimyo"),
            ("lang", "📚", "Ona tili"), ("bio", "🧬", "Biologiya"), ("eng", "🇬🇧", "Ingliz tili")]
SUBJ = {k: (k, e, n) for k, e, n in SUBJECTS}
TOPICS = ["Algebra", "Funksiyalar", "Tenglamalar", "Tengsizliklar", "Progressiya", "Logarifm", "Trigonometriya", "Geometriya", "Hosila va integral", "Ehtimollik"]
