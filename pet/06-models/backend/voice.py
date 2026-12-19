"""语音合成：GPT-SoVITS。"""
import asyncio
import logging
import os
import re
import time
from pathlib import Path

import httpx
import http_clients
from voice_runtime import runtime

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
_SPEAKABLE_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fffA-Za-z0-9]")
_KEEP_RE = re.compile(
    r"[^\u3400-\u4dbf\u4e00-\u9fffA-Za-z0-9"
    r"，。！？、；：,.!?;:\s"
    r"\"'‘’“”()（）《》〈〉【】\[\]「」『』—…·-]"
)


class VoiceError(Exception):
    pass


def sanitize_tts_text(text):
    """去掉 emoji、控制字符和 TTS 不支持的符号；只保留可朗读字符和常见标点。"""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = _KEEP_RE.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n+", "。", text)
    text = re.sub(r"[。]{2,}", "。", text)
    text = text.strip(" \t，,。")
    return text


def has_speech(text):
    return bool(_SPEAKABLE_RE.search(text))


def _tts_variants(text):
    sanitized = sanitize_tts_text(text)
    if not has_speech(sanitized):
        return []
    variants = [sanitized]
    # 特殊标点在某些 GPT-SoVITS 版本上会触发空文本/空张量问题，
    # 第一次失败时用“只保留汉字、字母、数字、逗号和句号”的版本重试。
    simple = re.sub(r"[^\u3400-\u4dbf\u4e00-\u9fffA-Za-z0-9，。]", "", sanitized)
    simple = simple.strip("，。")
    if simple:
        if not simple.endswith("。"):
            simple += "。"
        if simple != sanitized:
            variants.append(simple)
    return variants


def split_ready(text, final=False):
    """Speak complete sentences promptly. Keep short fillers with the next clause."""
    start = 0
    parts = []
    for match in re.finditer(r"[。！？!?；;\n]+[”’」』]*|[，,：:]|\.(?=\s)", text):
        end = match.end()
        phrase = text[start:end].strip()
        soft = match[0] in "，,：:"
        if len(_SPEAKABLE_RE.findall(phrase)) < (9 if soft else 4):
            continue
        # Avoid splitting quantities such as 10,000 and times such as 12:30.
        if soft and phrase[-2].isdigit():
            continue
        parts.append(phrase)
        start = end
    if final:
        tail = text[start:].strip()
        if has_speech(tail):
            parts.append(tail)
        start = len(text)
    return parts, start


async def _post(client, url, payload, startup_wait, child):
    deadline = time.monotonic() + float(startup_wait)
    while True:
        if child is not None and child.poll() is not None:
            raise VoiceError("本地语音引擎启动失败，请检查显存及语音配置")
        try:
            request = client.build_request("POST", url, json=payload)
            return await client.send(request, stream=True)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            if time.monotonic() >= deadline:
                raise VoiceError(f"GPT-SoVITS 服务未就绪（{url}）：{exc}")
            await asyncio.sleep(.25)


def _request_parts(cfg, text):
    gs = cfg.get("gpt_sovits", {})
    endpoint = (gs.get("endpoint") or "http://127.0.0.1:9880").rstrip("/")
    url = endpoint if endpoint.endswith("/tts") else endpoint + "/tts"
    ref = (gs.get("ref_audio") or "").strip()
    ref_path = ref if os.path.isabs(ref) else str(ROOT / ref)
    variants = _tts_variants(text)
    if not variants:
        raise VoiceError("回复中没有可朗读的文字")
    seed = gs.get("seed", -1)
    base_payload = {
        "text_lang": gs.get("text_lang", "zh"),
        "ref_audio_path": ref_path,
        "prompt_text": gs.get("prompt_text", ""),
        "prompt_lang": gs.get("prompt_lang", "zh"),
        "text_split_method": gs.get("text_split_method", "cut5"),
        "batch_size": 1,
        "media_type": "wav",
        "streaming_mode": False,
        "speed_factor": float(gs.get("speed_factor", 1.0)),
        "top_k": int(gs.get("top_k", 10)),
        "top_p": float(gs.get("top_p", 1.0)),
        "temperature": float(gs.get("temperature", 1.0)),
        "repetition_penalty": float(gs.get("repetition_penalty", 1.35)),
        "seed": int(seed) if seed is not None else -1,
        "parallel_infer": True,
        "split_bucket": True,
    }
    return gs, url, base_payload, variants


async def audio_chunks(cfg, text, streaming=True):
    """Mode 1 emits a single PCM WAV header followed by high quality fragments."""
    gs, url, base_payload, variants = _request_parts(cfg, text)
    if streaming:
        base_payload.update(streaming_mode=1, split_bucket=False)
    started = time.monotonic()
    async with runtime.session(gs) as child:
        client = await http_clients.local.get()
        for variant in variants:
            payload = dict(base_payload, text=variant)
            response = await _post(client, url, payload, gs.get("startup_wait", 150), child)
            try:
                mime = response.headers.get("content-type", "audio/wav").split(";")[0].strip()
                if response.status_code >= 400 or "json" in mime:
                    continue
                # Hold the header until actual samples arrive. Retry only before playback.
                head = bytearray()
                emitted = False
                async for chunk in response.aiter_bytes():
                    if not emitted:
                        head.extend(chunk)
                        if len(head) < 46:
                            continue
                        if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
                            break
                        chunk = bytes(head)
                        head.clear()
                        emitted = True
                        logging.info("Voice first PCM %.0fms, chars=%d, mode=%d",
                                     (time.monotonic()-started)*1000, len(variant), int(streaming))
                    yield chunk
                if emitted:
                    return
            finally:
                await response.aclose()
    raise VoiceError("GPT-SoVITS 未返回有效音频")


async def gpt_sovits_bytes(cfg, text):
    return b"".join([chunk async for chunk in audio_chunks(cfg, text, False)]), "audio/wav"


async def warm(cfg):
    async def prime():
        # Initialize CUDA, the text front end and reference cache silently.
        async for _ in audio_chunks(cfg, "你好。"):
            pass
        logging.info("Voice primer complete")

    return await runtime.warm(cfg["gpt_sovits"], prime)


async def synth(cfg, character, text):
    audio, mime = await gpt_sovits_bytes(cfg, text)
    return audio, mime, []
