"""绯月桌宠本地后端：对话 / 人设 / 记忆 / 语音。

启动：python backend/server.py   （默认只监听 127.0.0.1:18753）
"""
import base64
from contextlib import asynccontextmanager
import logging
import os
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
sys.path.insert(0, str(BASE / "lib"))
sys.path.insert(0, str(BASE))
DATA = ROOT / "data"
DATA.mkdir(parents=True, exist_ok=True)


def _boot_log(text):
    try:
        with open(DATA / "backend.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except Exception:
        pass


# pythonw 启动时 stdout/stderr 为 None，uvicorn 需要有效的流
if sys.stdout is None or sys.stderr is None:
    _stream = open(DATA / "backend.log", "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = _stream
    if sys.stderr is None:
        sys.stderr = _stream

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

import brain
import store
import voice

logging.basicConfig(
    filename=str(DATA / "backend.log"),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)

HOST = "127.0.0.1"
PORT = int(os.environ.get("FEIYUE_PET_PORT", "18753"))

@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        await voice.runtime.close()


app = FastAPI(title="Feiyue Pet Backend", version="0.1.2", lifespan=lifespan)
LOCAL_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


@app.middleware("http")
async def local_only(request, call_next):
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if host not in LOCAL_HOSTS or (origin is not None and origin != "http://" + host):
        return JSONResponse({"detail": "仅允许桌宠本机页面访问"}, status_code=403)
    if request.headers.get("sec-fetch-site") == "cross-site" and request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "拒绝跨站请求"}, status_code=403)
    return await call_next(request)


class ChatIn(BaseModel):
    text: str
    defer_voice: bool = False


class TtsIn(BaseModel):
    text: str


class CharacterIn(BaseModel):
    name: str | None = None
    alias: str | None = None
    greeting: str | None = None
    system_prompt: str | None = None
    temperature: float | None = None
    history_limit: int | None = None
    emotions: dict | None = None


class SettingsIn(BaseModel):
    api_key: str | None = None
    model: str | None = None
    base_url: str | None = None


def _public_state(cfg, character):
    ds = cfg["deepseek"]
    gs = cfg.get("gpt_sovits", {})
    return {
        "character": character,
        "api_key_set": bool((ds.get("api_key") or "").strip()),
        "deepseek": {"model": ds.get("model"), "base_url": ds.get("base_url")},
        "gpt_sovits": {
            "enabled": gs.get("enabled"),
            "endpoint": gs.get("endpoint"),
            "ref_audio": gs.get("ref_audio"),
            "prompt_text": gs.get("prompt_text"),
            "prompt_lang": gs.get("prompt_lang"),
            "text_lang": gs.get("text_lang"),
        },
    }


@app.get("/api/health")
async def health():
    cfg = store.load_config()
    character = store.load_character(cfg)
    return {
        "ok": True,
        "service": "FeiyuePet",
        "time": time.time(),
        "character": character.get("name"),
        "llm_configured": bool((cfg["deepseek"].get("api_key") or "").strip()),
        "gpt_sovits_enabled": bool(cfg.get("gpt_sovits", {}).get("enabled")),
        "gpt_sovits_endpoint": cfg.get("gpt_sovits", {}).get("endpoint"),
        "model": cfg["deepseek"].get("model"),
    }


@app.get("/api/character")
async def get_character():
    cfg = store.load_config()
    character = store.load_character(cfg)
    return _public_state(cfg, character)


@app.put("/api/character")
async def put_character(body: CharacterIn):
    cfg = store.load_config()
    character = store.load_character(cfg)
    for key, value in body.model_dump(exclude_none=True).items():
        character[key] = value
    store.save_character(character, cfg)
    return {"ok": True, "character": character}


@app.post("/api/settings")
async def post_settings(body: SettingsIn):
    cfg = store.load_config()
    ds = cfg["deepseek"]
    if body.base_url and body.base_url.strip().rstrip("/") != "https://api.deepseek.com":
        raise HTTPException(status_code=400, detail="请使用 DeepSeek 官方接口")
    if body.model:
        ds["model"] = body.model.strip()
    if body.base_url:
        ds["base_url"] = body.base_url.strip()
    store.save_config(cfg, new_key=body.api_key)
    cfg = store.load_config()
    character = store.load_character(cfg)
    return {"ok": True, **_public_state(cfg, character)}


@app.post("/api/chat")
async def chat(body: ChatIn):
    text = " ".join(body.text.split())
    if not text:
        raise HTTPException(status_code=400, detail="空消息")
    if len(text) > 2000:
        raise HTTPException(status_code=400, detail="消息太长了，请控制在 2000 字以内")
    cfg = store.load_config()
    character = store.load_character(cfg)
    cid = character.get("id", "default")
    rows = store.history(cid, int(character.get("history_limit", 16)))
    try:
        content, meta = await brain.chat(cfg, character, text, rows)
        emotion, reply = brain.parse_reply(content)
    except brain.BrainError as exc:
        logging.warning("chat failed: %s", exc)
        return {
            "error": str(exc),
            "reply": "……我的大脑暂时连不上了。等一下再试试吧。",
            "emotion": "sad",
            "audio": None,
            "mime": None,
            "warnings": [],
        }

    if not reply:
        reply = "嗯。"
    store.add_message(cid, "user", text)
    store.add_message(cid, "assistant", reply)

    warnings = []
    if meta.get("mock"):
        warnings.append("尚未配置 DeepSeek API Key，当前是占位回复")
    audio_b64 = mime = None
    speak = bool(cfg["gpt_sovits"].get("enabled") and voice.has_speech(reply))
    if speak and not body.defer_voice:
        try:
            audio, mime, voice_warnings = await voice.synth(cfg, character, reply)
            warnings.extend(voice_warnings)
            audio_b64 = base64.b64encode(audio).decode("ascii")
        except Exception as exc:
            logging.warning("tts failed: %s", exc)
            warnings.append(f"语音合成失败：{exc}")

    return {
        "reply": reply,
        "voice_pending": speak and body.defer_voice,
        "emotion": emotion,
        "audio": audio_b64,
        "mime": mime,
        "warnings": warnings,
        "mock": bool(meta.get("mock")),
    }


@app.post("/api/voice/warm")
async def warm_voice():
    try:
        state = await voice.runtime.warm(store.load_config()["gpt_sovits"])
        return {"state": state}
    except Exception:
        logging.exception("Voice warm-up failed")
        raise HTTPException(status_code=503, detail="本地语音预热失败")


@app.post("/api/tts")
async def tts(body: TtsIn):
    text = " ".join(body.text.split())
    if not text:
        raise HTTPException(status_code=400, detail="空文本")
    cfg = store.load_config()
    character = store.load_character(cfg)
    try:
        audio, mime, warnings = await voice.synth(cfg, character, text)
    except Exception as exc:
        logging.warning("Local voice request failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="语音暂不可用，文字聊天仍可使用")
    return {
        "audio": base64.b64encode(audio).decode("ascii"),
        "mime": mime,
        "warnings": warnings,
    }


@app.get("/api/history")
async def get_history(limit: int = 50):
    cfg = store.load_config()
    character = store.load_character(cfg)
    rows = store.history(character.get("id", "default"), max(1, min(limit, 200)))
    return {"history": rows}


@app.post("/api/clear")
async def clear_history():
    cfg = store.load_config()
    character = store.load_character(cfg)
    store.clear_history(character.get("id", "default"))
    return {"ok": True}


PUBLIC = ROOT / "public"
if PUBLIC.exists():
    app.mount("/", StaticFiles(directory=str(PUBLIC), html=True), name="web")


if __name__ == "__main__":
    if "--open" in sys.argv:
        import threading
        import webbrowser
        import httpx
        import socket

        url = f"http://{HOST}:{PORT}"
        try:
            with socket.create_connection((HOST, PORT), timeout=.15):
                pass
        except OSError:
            pass
        else:
            try:
                with httpx.Client(timeout=1.5, trust_env=False) as client:
                    check = client.get(url + "/api/health")
                if check.json().get("service") == "FeiyuePet":
                    webbrowser.open(url + "/?pet=1")
                    sys.exit(0)
            except (ValueError, AttributeError, httpx.HTTPError):
                pass
            sys.exit("启动端口已被其他程序占用")
        threading.Timer(1.0, lambda: webbrowser.open(url + "/?pet=1")).start()
    try:
        uvicorn.run(app, host=HOST, port=PORT, log_level="warning", access_log=False, log_config=None)
    except BaseException:
        import traceback

        _boot_log("FATAL: " + traceback.format_exc())
        raise
