import asyncio
import base64

import aiohttp

from config import GEMINI_MODELS
import db

SYSTEM = (
    "Sen Milliy Sertifikat (O'zbekiston) uchun matematika ustozisan. FAQAT matematika bo'yicha javob ber; "
    "boshqa mavzularda muloyimlik bilan rad et. O'zbek tilida, aniq va bosqichma-bosqich tushuntir. "
    "LaTeX ishlatma: oddiy matn va unicode belgilar (√, ², ³, ÷, ×, ≤, ≥, π) yoz. Oxirida 'Javob:' qatorini yoz."
)


class GeminiError(Exception):
    pass


async def ask(prompt, data=None, mime="image/jpeg", system=SYSTEM, keys=None):
    keys = keys or await db.get_keys()
    if not keys:
        raise GeminiError("Gemini API kalit qo'yilmagan (Admin panel → Gemini API).")
    parts = [{"text": prompt}]
    if data:
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}})
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4096},
    }
    last = "noma'lum xato"
    timeout = aiohttp.ClientTimeout(total=90)
    async with aiohttp.ClientSession(timeout=timeout) as s:
        for attempt in range(2):
            for model in GEMINI_MODELS:
                for key in keys:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                    try:
                        async with s.post(url, json=body, headers={"x-goog-api-key": key}) as r:
                            js = await r.json(content_type=None)
                            if r.status == 200:
                                cands = js.get("candidates") or []
                                if cands:
                                    txt = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", [])).strip()
                                    if txt:
                                        await db.bump_ai()
                                        return txt
                                last = "bo'sh javob"
                            else:
                                last = f"{r.status}: {js.get('error', {}).get('message', '')[:120]}"
                    except Exception as e:
                        last = str(e)[:120]
            await asyncio.sleep(2)
    raise GeminiError(last)
