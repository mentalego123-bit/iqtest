import json
import time
from datetime import datetime, timedelta

import aiosqlite

from config import ADMIN_IDS, DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(tg_id INTEGER PRIMARY KEY, name TEXT, username TEXT, notify INTEGER DEFAULT 1,
  banned INTEGER DEFAULT 0, referrer INTEGER DEFAULT 0, joined INTEGER);
CREATE TABLE IF NOT EXISTS tests(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, pdf_id TEXT, total INTEGER,
  minutes INTEGER, keys TEXT, active INTEGER DEFAULT 1, created INTEGER);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, test_id INTEGER, started INTEGER,
  deadline INTEGER, finished INTEGER DEFAULT 0, answers TEXT DEFAULT '', score INTEGER DEFAULT 0, wrong TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS channels(id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT, title TEXT, link TEXT);
CREATE TABLE IF NOT EXISTS admins(tg_id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, text TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS subject_subs(uid INTEGER, subject TEXT, PRIMARY KEY(uid,subject));
CREATE TABLE IF NOT EXISTS join_requests(chat_id TEXT, uid INTEGER, PRIMARY KEY(chat_id,uid));
"""


async def init():
    async with aiosqlite.connect(DB_PATH) as c:
        await c.executescript(SCHEMA)
        for stmt in ("ALTER TABLE tests ADD COLUMN subject TEXT DEFAULT 'math'",
                     "ALTER TABLE users ADD COLUMN school TEXT DEFAULT ''",
                     "ALTER TABLE channels ADD COLUMN kind TEXT DEFAULT 'public'"):
            try:
                await c.execute(stmt)
            except Exception:
                pass
        await c.commit()


async def q(sql, args=(), one=False, commit=False):
    async with aiosqlite.connect(DB_PATH) as c:
        c.row_factory = aiosqlite.Row
        cur = await c.execute(sql, args)
        if commit:
            await c.commit()
            return cur.lastrowid
        rows = await cur.fetchall()
        if one:
            return rows[0] if rows else None
        return rows


async def is_admin(uid):
    if uid in ADMIN_IDS:
        return True
    return await q("SELECT 1 FROM admins WHERE tg_id=?", (uid,), one=True) is not None


async def add_user(uid, name, username, ref=0):
    if await q("SELECT 1 FROM users WHERE tg_id=?", (uid,), one=True):
        await q("UPDATE users SET username=? WHERE tg_id=?", (username, uid), commit=True)
        return False
    ref = ref if ref and ref != uid else 0
    await q("INSERT INTO users(tg_id,name,username,referrer,joined) VALUES(?,?,?,?,?)",
            (uid, name, username, ref, int(time.time())), commit=True)
    return True


async def get_user(uid):
    return await q("SELECT * FROM users WHERE tg_id=?", (uid,), one=True)


async def get_setting(k, default=""):
    r = await q("SELECT v FROM settings WHERE k=?", (k,), one=True)
    return r["v"] if r else default


async def set_setting(k, v):
    await q("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v), commit=True)


async def bump_ai():
    await set_setting("ai_count", str(int(await get_setting("ai_count", "0")) + 1))


async def get_keys():
    from config import GEMINI_KEYS
    k = await get_setting("gemini_key")
    return ([k] if k else []) + [x for x in GEMINI_KEYS if x != k]


async def notify_users():
    rows = await q("SELECT tg_id FROM users WHERE notify=1 AND banned=0")
    return [r["tg_id"] for r in rows]


async def all_users():
    rows = await q("SELECT tg_id FROM users WHERE banned=0")
    return [r["tg_id"] for r in rows]


async def stats():
    now = int(time.time())
    day = now - 86400
    week = now - 7 * 86400
    s = {}
    s["users"] = (await q("SELECT COUNT(*) c FROM users", one=True))["c"]
    s["today"] = (await q("SELECT COUNT(*) c FROM users WHERE joined>?", (day,), one=True))["c"]
    s["week"] = (await q("SELECT COUNT(*) c FROM users WHERE joined>?", (week,), one=True))["c"]
    s["active7"] = (await q("SELECT COUNT(DISTINCT uid) c FROM attempts WHERE started>?", (week,), one=True))["c"]
    s["banned"] = (await q("SELECT COUNT(*) c FROM users WHERE banned=1", one=True))["c"]
    s["notify"] = (await q("SELECT COUNT(*) c FROM users WHERE notify=1", one=True))["c"]
    s["tests"] = (await q("SELECT COUNT(*) c FROM tests", one=True))["c"]
    s["attempts"] = (await q("SELECT COUNT(*) c FROM attempts WHERE finished=1", one=True))["c"]
    avg = await q("SELECT AVG(score*100.0/NULLIF(t.total,0)) a FROM attempts a JOIN tests t ON t.id=a.test_id WHERE a.finished=1", one=True)
    s["avg"] = round(avg["a"] or 0, 1)
    s["channels"] = (await q("SELECT COUNT(*) c FROM channels", one=True))["c"]
    s["ai"] = await get_setting("ai_count", "0")
    return s


def grade(pct):
    for lim, g in ((70, "A+"), (65, "A"), (60, "B+"), (55, "B"), (50, "C+"), (46, "C")):
        if pct >= lim:
            return g
    return "Sertifikat yo'q"


def parse_keys(text):
    import re
    t = re.sub(r"[\s,.;:\-]", "", text.lower())
    if re.fullmatch(r"(\d+[a-e])+", t):
        pairs = re.findall(r"(\d+)([a-e])", t)
        pairs.sort(key=lambda p: int(p[0]))
        nums = [int(p[0]) for p in pairs]
        if nums != list(range(1, len(nums) + 1)):
            return None
        return "".join(p[1] for p in pairs)
    if re.fullmatch(r"[a-e]+", t):
        return t
    return None


def today_str():
    return (datetime.utcnow() + timedelta(hours=5)).strftime("%Y-%m-%d")


_MASH = ("asdf", "sdfg", "dfgh", "fghj", "ghjk", "hjkl", "qwer", "wert", "erty", "rtyu", "tyui", "yuio", "uiop", "zxcv", "xcvb", "cvbn", "vbnm", "qaz", "wsx")


def valid_name(n):
    import re
    parts = n.split()
    if not 2 <= len(parts) <= 4 or len({p.lower() for p in parts}) != len(parts):
        return False
    for p in parts:
        low = p.lower()
        if not re.fullmatch(r"[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ'`’ʻʼ\-]{2,25}", p):
            return False
        if re.search(r"(.)\1\1", low) or not re.search(r"[aeiouyаеёиоуэюяўо]", low):
            return False
        if re.search(r"[^aeiouyаеёиоуэюяў'`’ʻʼ\-]{5,}", low) or any(x in low for x in _MASH):
            return False
    return True


def valid_school(t):
    import re
    t = t.strip()
    return 2 <= len(t) <= 100 and not re.search(r"(.)\1\1", t.lower()) and bool(re.search(r"[A-Za-zА-Яа-я0-9]", t)) and not any(x in t.lower() for x in _MASH)
