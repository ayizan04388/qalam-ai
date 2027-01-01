"""Qalam AI ka API.

POST /scripts        topic leta hai aur har step poora hote hi ek JSON line bhejta hai
GET  /scripts/{id}   bani hui script (share link ke liye)
GET  /s/{id}         wahi page, bani hui script ke saath
GET  /left           aaj is visitor ki kitni script bachi hain
"""

import hashlib
import hmac
import ipaddress
import json
import logging
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore

import anyio
from fastapi import FastAPI, HTTPException
from fastapi import Request as WebRequest
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types

from app import config, db
from app.pipeline import PipelineError, Request, Review, Script, run

log = logging.getLogger("uvicorn.error")

client = genai.Client(
    api_key=config.GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=45_000),  # ek jawab ke liye 45 second
)
STATIC = Path(__file__).parent / "static"
MAX_BODY = 10_000  # bytes; ek topic ke liye bahut hai
slots = BoundedSemaphore(config.AT_ONCE)



@asynccontextmanager
async def lifespan(_):
    db.init_db()
    yield
    db.close()


app = FastAPI(
    title="Qalam AI",
    lifespan=lifespan,
    docs_url=None if config.ON_RENDER else "/docs",
    openapi_url=None if config.ON_RENDER else "/openapi.json",
    redoc_url=None,
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")

# Browser sirf hamare server ki script, style aur font chalayega
PAGE_CSP = "; ".join(
    [
        "default-src 'none'",
        "script-src 'self'",
        "style-src 'self'",
        "font-src 'self'",
        "img-src 'self' data: blob:",
        "connect-src 'self'",
        "form-action 'self'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
    ]
)


@app.middleware("http")
async def security_headers(request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdigit():
            return JSONResponse({"detail": "The request has no size"}, 411)
        if int(size) > MAX_BODY:
            return JSONResponse({"detail": "The request is too big"}, 413)
    response = await call_next(request)
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    # static files har baar poochi jati hain par badli na hon to dobara download nahi hotin
    h["Cache-Control"] = "no-cache" if request.url.path.startswith("/static/") else "no-store"
    if config.ON_RENDER:
        h["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.get("/", include_in_schema=False)
@app.get("/s/{script_id}", include_in_schema=False)
def page():
    return FileResponse(STATIC / "index.html", headers={"Content-Security-Policy": PAGE_CSP})


def visitor(request: WebRequest) -> str:
    """Visitor ki pehchaan. IP address khud kabhi save nahi hota, sirf uska HMAC."""
    ip = request.client.host
    if config.ON_RENDER:  # wahan asli IP Cloudflare batata hai
        ip = request.headers.get("cf-connecting-ip") or ip
    try:  # IPv6 mein ek ghar ko karodon address milte hain, isliye poora /64 ek hi visitor hai
        address = ipaddress.ip_address(ip)
        if address.version == 6:
            ip = str(ipaddress.ip_network((address, 64), strict=False))
    except ValueError:
        pass
    digest = hmac.new(config.GEMINI_API_KEY.encode(), ip.encode(), hashlib.sha256)
    return f"visitor:{digest.hexdigest()[:32]}"


def as_step(name: str, result) -> dict:
    data = result.model_dump()
    if isinstance(result, Review):
        data["passed"] = result.passed
    if isinstance(result, Script):
        data["words"] = result.words
    return {"step": name, "data": data}


def line(step: str, data: dict) -> str:
    return json.dumps({"step": step, "data": data}, ensure_ascii=False) + "\n"


class ClosingStream(StreamingResponse):
    """Visitor beech mein chala jaye to bhi generator turant band hota hai. Iske bina
    band hona Python ki safai par tika rehta hai aur slot der tak atka reh sakta hai."""

    def __init__(self, generator, **options):
        super().__init__(generator, **options)
        self.generator = generator

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await anyio.to_thread.run_sync(self.generator.close)


def give_back(who: str):
    """Kuch mila nahi to try wapas. Din mein do hi baar, warna koi jaan-boojh kar
    fail karwa ke sabki limit khatam kar sakta hai."""
    if db.count_up(f"failed:{who}") <= 2:
        db.count_down(who)


def produce(req: Request, who: str) -> Iterator[str]:
    if not slots.acquire(blocking=False):
        db.count_down(who)
        db.count_down("scripts")  # Gemini tak baat gayi hi nahi
        yield line("error", {"message": "Many people are writing right now. Try again in a minute."})
        return
    steps = []
    try:
        for name, result in run(client, req):
            steps.append(as_step(name, result))
            yield line(**steps[-1])
        yield line("done", {"id": db.save_script(req.topic, steps)})
    except Exception as e:  # jawab shuru ho chuka hai, isliye galti bhi ek line ban kar jati hai
        if not isinstance(e, PipelineError):
            log.exception("Script banate waqt galti")
        if not any(s["step"] == "final" for s in steps):
            give_back(who)
        yield line("error", {"message": "The script could not be finished. Try again in a few minutes."})
    finally:
        slots.release()


@app.post("/scripts")
def create_script(body: Request, request: WebRequest):
    who = visitor(request)
    if db.count_up(who) > config.DAILY_SCRIPTS_PER_VISITOR:
        raise HTTPException(429, "You have used today's scripts. Come back tomorrow.")
    if db.count_up("scripts") > config.DAILY_SCRIPTS:
        raise HTTPException(503, "Today's scripts are used up for everyone. Come back tomorrow.")
    return ClosingStream(
        produce(body, who),
        media_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no"},  # beech ka server lines rok kar na rakhe
    )


@app.get("/scripts/{script_id}")
def get_script(script_id: str):
    script = db.load_script(script_id)
    if not script:
        raise HTTPException(404, "This script was not found. Scripts are deleted after 30 days.")
    return script


@app.get("/left")
def left(request: WebRequest):
    mine = config.DAILY_SCRIPTS_PER_VISITOR - db.count_today(visitor(request))
    everyone = config.DAILY_SCRIPTS - db.count_today("scripts")
    return {"left": max(0, min(mine, everyone)), "per_day": config.DAILY_SCRIPTS_PER_VISITOR}


@app.get("/health")
def health():
    return {"status": "ok"}
