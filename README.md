# Milliy Sertifikat Test Bot
Dasturchi: Isoqov Mironshoh

Barcha fayllar bitta papkada (ildizda), papkalar yo`q.

Ishga tushirish: pip install -r requirements.txt && python main.py
Host: Dockerfile yoki Procfile tayyor. Host bergan portni bot o`zi oladi (PORT).

config.py: PUBLIC_URL ga host manzilini (HTTPS) yozing - test web ilovasi shu manzilda ochiladi.
Gemini kalit: botda /admin -> Gemini API.
Baza: bot_data.db (doimiy saqlash uchun hostda volume ulang).
