"""阿蕾奇诺桌宠本地后端，提供对话、人设、记忆与语音。

启动：python backend/server.py   （默认只监听 127.0.0.1:18753）
"""
import asyncio
import base64
from contextlib import aclosing, asynccontextmanager
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import Literal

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
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

import brain
import http_clients
import providers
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
    setup = asyncio.create_task(http_clients.prepare())
    try:
        yield
    finally:
        await voice.runtime.close()
        await setup
        await http_clients.close()


app = FastAPI(title="绯月桌宠", version="0.1.7", lifespan=lifespan)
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
    character_id: str | None = None
    defer_voice: bool = False
    provider: str | None = None
    model: str | None = None


class TtsIn(BaseModel):
    text: str
    character_id: str | None = None


class CharacterIn(BaseModel):
    name: str | None = None
    alias: str | None = None
    greeting: str | None = None
    system_prompt: str | None = None
    temperature: float | None = None
    history_limit: int | None = None
    emotions: dict | None = None


class SettingsIn(BaseModel):
    character_id: str | None = None
    provider: Literal["deepseek", "qwen", "doubao", "ollama"] | None = None
    workspace_id: str | None = None
    share_history: bool | None = None
    character: CharacterIn | None = None
    api_key: str | None = None
    model: str | None = None
    base_url: str | None = None
    warm_mode: Literal["auto", "on_demand"] | None = None


def _public_state(cfg, character):
    ds = cfg["deepseek"]
    provider = providers.active(cfg)
    gs = cfg.get("gpt_sovits", {})
    return {
        "character": character,
        "active_character": cfg.get("active_character", "feiyue"),
        "model_url": store.get_profile(cfg.get("active_character", "feiyue"))["model_url"],
        "characters": [{"id": p["id"], "name": p["name"]} for p in store.list_profiles()],
        "active_provider": provider,
        "providers": providers.public_catalog(cfg),
        "api_key_set": bool(cfg[provider].get("api_key")),
        "deepseek": {"model": ds.get("model"), "base_url": ds.get("base_url")},
        "gpt_sovits": {
            "enabled": gs.get("enabled"),
            "warm_mode": gs.get("warm_mode", "auto"),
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
    provider = providers.active(cfg)
    character = store.load_character(cfg)
    return {
        "ok": True,
        "service": "FeiyuePet",
        "time": time.time(),
        "character": character.get("name"),
        "llm_configured": provider == "ollama" or bool(cfg[provider].get("api_key")),
        "active_provider": provider,
        "gpt_sovits_enabled": bool(cfg.get("gpt_sovits", {}).get("enabled")),
        "gpt_sovits_endpoint": cfg.get("gpt_sovits", {}).get("endpoint"),
        "model": cfg[provider].get("model"),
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


_saving = threading.Lock()


class ProfileIn(BaseModel):
    id: str


@app.post("/api/character/select")
async def select_character(body: ProfileIn):
    if not _saving.acquire(blocking=False):
        raise HTTPException(409, "设置正在保存，请稍后重试")
    try:
        try:
            store.get_profile(body.id)
            cfg = store.load_config()
            if cfg.get("active_character", "feiyue") != body.id:
                await voice.runtime.reset()
                store.select_profile(body.id)
        except (ValueError, OSError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        cfg = store.load_config()
        return {"ok": True, **_public_state(cfg, store.load_character(cfg))}
    finally:
        _saving.release()


def _write_settings(body: SettingsIn):
    cfg = store.load_config()
    if body.character_id and body.character_id != cfg.get("active_character", "feiyue"):
        raise HTTPException(409, "另一窗口已切换角色，请重新打开设置。")
    old_warm = cfg["gpt_sovits"].get("warm_mode", "auto")
    # Legacy clients send a DeepSeek key without a provider. Never repurpose it.
    p = body.provider or ("deepseek" if body.api_key or body.base_url or body.model else providers.active(cfg))
    settings = cfg[p]
    new_key = (body.api_key or "").strip()
    if p == "ollama" and new_key:
        raise HTTPException(400, "本机模型不接收 API Key")
    if new_key and (not new_key.isascii() or not new_key.isprintable() or " " in new_key):
        raise HTTPException(400, "请只填写密钥本身，不要加空格或 Bearer")
    if p != "ollama" and p != providers.active(cfg) and not (settings.get("api_key") or new_key):
        raise HTTPException(400, "请先填写所选平台的 API Key")
    if body.base_url:
        if p != "deepseek":
            raise HTTPException(400, "仅使用平台预设地址")
        settings["base_url"] = body.base_url.strip()
    if p == "qwen" and body.workspace_id is not None:
        settings["workspace_id"] = body.workspace_id.strip()
    try:
        providers.url(p, settings)
        if body.model is not None:
            settings["model"] = providers.model_id(p, body.model)
            if settings["model"] not in providers.CATALOG[p]["models"]:
                settings["custom_model"] = settings["model"]
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if body.share_history is not None:
        settings["share_history"] = body.share_history
    cfg["active_provider"] = p
    if body.warm_mode:
        cfg["gpt_sovits"]["warm_mode"] = body.warm_mode
    store.save_config(cfg, new_key=new_key)
    cfg = store.load_config()
    character = store.load_character(cfg)
    if body.character:
        changes = body.character.model_dump(exclude_none=True)
        if any(character.get(k) != v for k, v in changes.items()):
            character.update(changes)
            store.save_character(character, cfg)
    updated_warm = cfg["gpt_sovits"] if body.warm_mode and body.warm_mode != old_warm else None
    return {"ok": True, **_public_state(cfg, character)}, updated_warm


def _save_once(body):
    # The worker owns the lock even if the requesting page goes away.
    if not _saving.acquire(blocking=False):
        raise HTTPException(409, "上一笔设置仍在保存，请稍后核对再试")
    start = time.monotonic()
    try:
        result = _write_settings(body)
        logging.info("Settings saved in %.0fms", (time.monotonic() - start) * 1000)
        return result
    except OSError as exc:
        # Never log the request, the secret, or exception text containing paths.
        logging.warning("Settings storage failed: %s code=%s",
                        type(exc).__name__, getattr(exc, "winerror", None) or exc.errno)
        if isinstance(exc, PermissionError):
            raise HTTPException(503, "Windows 拒绝写入，请检查桌宠配置目录和密钥目录的写入权限") from None
        raise HTTPException(503, "本机设置读写失败，请检查磁盘空间和文件占用") from None
    finally:
        _saving.release()


@app.post("/api/settings")
async def post_settings(body: SettingsIn):
    # Keep encryption and filesystem operations off the event loop.
    try:
        result, warm = await asyncio.wait_for(asyncio.to_thread(_save_once, body), timeout=6)
    except asyncio.TimeoutError:
        logging.warning("Settings storage timed out, result unknown")
        raise HTTPException(504, "本机保存超时，结果尚未确认。请稍后重新打开设置核对") from None
    if warm:
        try:
            await asyncio.wait_for(voice.runtime.configure(warm), timeout=1)
        except asyncio.TimeoutError:
            logging.warning("Voice idle timer update delayed after settings save")
    return result


def _chat_context(body):
    text = " ".join(body.text.split())
    if not text:
        raise HTTPException(status_code=400, detail="空消息")
    if len(text) > 2000:
        raise HTTPException(status_code=400, detail="消息太长了，请控制在 2000 字以内")
    cfg = store.load_config()
    if body.character_id and body.character_id != cfg.get("active_character", "feiyue"):
        raise HTTPException(409, "角色已切换，请重新载入桌宠。")
    provider = providers.active(cfg)
    if ((body.provider and body.provider != provider) or
            (body.model and body.model != cfg[provider]["model"])):
        raise HTTPException(409, "另一窗口已更改模型。请打开设置核对后重发。")
    character = store.load_character(cfg)
    cid, scope = providers.memory_scope(cfg, character.get("id", "default"))
    limit = max(0, int(character.get("history_limit", 16)))
    rows = store.history(scope, limit, include_time=True)
    return cfg, character, text, cid, rows


def _event(**fields):
    return (json.dumps(fields, ensure_ascii=False) + "\n").encode("utf-8")


async def _chat_events(cfg, character, text, cid, rows):
    content, previous = "", None
    offset = 0
    enabled = cfg["gpt_sovits"].get("enabled", True)
    started = time.monotonic()
    first_phrase = True
    try:
        async with aclosing(brain.stream_chat(cfg, character, text, rows)) as stream:
            async for delta in stream:
                content += delta
                emotion, reply = brain.visible_reply(content, character=character)
                if not reply or previous == (emotion, reply):
                    continue
                previous = (emotion, reply)
                parts = []
                if enabled:
                    parts, consumed = voice.split_ready(reply[offset:])
                    offset += consumed
                    if parts and first_phrase:
                        logging.info("Chat first phrase %.0fms", (time.monotonic()-started)*1000)
                        first_phrase = False
                yield _event(reply=reply, emotion=emotion, say=parts)
        emotion, reply = brain.visible_reply(content, final=True, character=character)
        tail = voice.split_ready(reply[offset:], final=True)[0] if enabled else []
        # Never save a partial assistant turn if the stream was interrupted.
        store.add_messages(cid, [("user", text), ("assistant", reply)])
        logging.info("Chat complete %.0fms", (time.monotonic()-started)*1000)
        yield _event(reply=reply, emotion=emotion, say=tail, done=True)
    except brain.BrainError as exc:
        logging.warning("Chat stream failed: %s", exc)
        yield _event(error=str(exc), done=True)


@app.post("/api/chat/stream")
async def chat_stream(body: ChatIn):
    return StreamingResponse(_chat_events(*_chat_context(body)), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store"})


@app.post("/api/chat")
async def chat(body: ChatIn):
    cfg, character, text, cid, rows = _chat_context(body)
    try:
        content, meta = await brain.chat(cfg, character, text, rows)
        emotion, reply = brain.visible_reply(content, final=True, character=character)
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

    store.add_message(cid, "user", text)
    store.add_message(cid, "assistant", reply)

    warnings = []
    if meta.get("mock"):
        warnings.append("当前平台尚未配置 API Key")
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
        state = await voice.warm(store.load_config())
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
    if body.character_id and body.character_id != cfg.get("active_character", "feiyue"):
        raise HTTPException(409, "角色已切换，请重新载入桌宠。")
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


@app.post("/api/tts/stream")
async def tts_stream(body: TtsIn):
    text = " ".join(body.text.split())
    if not voice.has_speech(text) or len(text) > 4000:
        raise HTTPException(status_code=400, detail="无有效语音文本或文本过长")
    cfg = store.load_config()
    if body.character_id and body.character_id != cfg.get("active_character", "feiyue"):
        raise HTTPException(409, "角色已切换，请重新载入桌宠。")
    if not cfg["gpt_sovits"].get("enabled", True):
        raise HTTPException(status_code=409, detail="语音已关闭")

    async def chunks():
        sent = False
        try:
            async with aclosing(voice.audio_chunks(cfg, text)) as stream:
                async for chunk in stream:
                    sent = True
                    yield chunk
        except Exception as exc:
            logging.warning("Voice stream failed (%s), started=%s", type(exc).__name__, sent)
            if sent:
                raise
            # An empty stream lets the client use the classic WAV route once.

    return StreamingResponse(chunks(), media_type="audio/wav", headers={"Cache-Control": "no-store"})


@app.get("/api/history")
async def get_history(limit: int = 50):
    cfg = store.load_config()
    character = store.load_character(cfg)
    _, scope = providers.memory_scope(cfg, character.get("id", "default"))
    rows = store.history(scope, max(1, min(limit, 200)))
    return {"history": brain.clean_history(rows)}


@app.post("/api/clear")
async def clear_history(character_id: str | None = None):
    cfg = store.load_config()
    if character_id and character_id != cfg.get("active_character", "feiyue"):
        raise HTTPException(409, "角色已切换，未清除记忆。")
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
