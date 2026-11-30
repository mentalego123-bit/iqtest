import hashlib
import hmac
import io
import json
import os
import re
import time
from urllib.parse import parse_qsl

from aiohttp import web

import db
import service
from config import BOT_TOKEN

_pdf_cache = {}


def check_init(init_data):
    try:
        data = dict(parse_qsl(init_data, keep_blank_values=True))
        h = data.pop("hash", None)
        if not h:
            return None
        s = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(hmac.new(secret, s.encode(), hashlib.sha256).hexdigest(), h):
            return None
        if time.time() - int(data.get("auth_date", "0")) > 86400:
            return None
        return json.loads(data["user"])["id"]
    except Exception:
        return None


def pdf_token(aid, uid):
    return hmac.new(BOT_TOKEN.encode(), f"pdf:{aid}:{uid}".encode(), hashlib.sha256).hexdigest()[:32]


async def load(request, need_uid=True):
    uid = check_init(request.headers.get("X-Init-Data", ""))
    try:
        aid = int(request.query.get("a") or (await request.json()).get("a"))
    except Exception:
        aid = 0
    if not uid or not aid:
        return None, None, None
    a = await db.q("SELECT * FROM attempts WHERE id=? AND uid=?", (aid, uid), one=True)
    t = await db.q("SELECT * FROM tests WHERE id=?", (a["test_id"],), one=True) if a else None
    return (uid, a, t) if a and t else (None, None, None)


async def api_info(request):
    uid, a, t = await load(request)
    if not a:
        return web.json_response({"ok": False}, status=403)
    if a["finished"]:
        return web.json_response({"ok": True, "done": True})
    return web.json_response({"ok": True, "title": t["title"], "total": t["total"], "deadline": a["deadline"], "now": int(time.time()),
                              "pdf": f"/pdf?a={a['id']}&t={pdf_token(a['id'], uid)}", "has_e": "e" in t["keys"]})


async def api_pdf(request):
    try:
        aid = int(request.query.get("a", "0"))
    except ValueError:
        return web.Response(status=403)
    a = await db.q("SELECT * FROM attempts WHERE id=?", (aid,), one=True)
    if not a or not hmac.compare_digest(request.query.get("t", ""), pdf_token(aid, a["uid"])):
        return web.Response(status=403)
    t = await db.q("SELECT * FROM tests WHERE id=?", (a["test_id"],), one=True)
    fid = t["pdf_id"]
    if fid not in _pdf_cache:
        buf = io.BytesIO()
        await request.app["bot"].download(fid, destination=buf)
        if len(_pdf_cache) > 8:
            _pdf_cache.clear()
        _pdf_cache[fid] = buf.getvalue()
    return web.Response(body=_pdf_cache[fid], content_type="application/pdf", headers={"Content-Disposition": "inline", "Cache-Control": "private, max-age=600"})


async def api_submit(request):
    uid, a, t = await load(request)
    if not a:
        return web.json_response({"ok": False}, status=403)
    try:
        ans = str((await request.json()).get("answers", "")).lower()
    except Exception:
        ans = ""
    if len(ans) != t["total"] or not re.fullmatch(r"[a-e\-]+", ans):
        return web.json_response({"ok": False}, status=400)
    res = await service.finalize(request.app["bot"], a["id"], ans, uid)
    if not res:
        return web.json_response({"ok": False}, status=409)
    return web.json_response({"ok": True, **res})


INDEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")


async def index(request):
    return web.FileResponse(INDEX, headers={"Cache-Control": "no-store"})


@web.middleware
async def cors(request, handler):
    if request.method == "OPTIONS":
        resp = web.Response(status=204)
    else:
        try:
            resp = await handler(request)
        except web.HTTPException as e:
            resp = e
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "X-Init-Data, Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


def make_app(bot):
    app = web.Application(middlewares=[cors])
    app["bot"] = bot
    app.add_routes([web.get("/", index), web.get("/api/info", api_info), web.get("/pdf", api_pdf), web.post("/api/submit", api_submit)])
    return app
