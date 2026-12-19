"""语音合成：GPT-SoVITS。"""
import asyncio
import os
import re
import time
from pathlib import Path

import httpx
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


async def _post(url, payload, startup_wait, child):
    deadline = time.monotonic() + float(startup_wait)
    async with httpx.AsyncClient(timeout=600.0, trust_env=False) as client:
        while True:
            if child is not None and child.poll() is not None:
                raise VoiceError("本地语音引擎启动失败，请检查显存及语音配置")
            try:
                return await client.post(url, json=payload)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                if time.monotonic() >= deadline:
                    raise VoiceError(f"GPT-SoVITS 服务未就绪（{url}）：{exc}")
                await asyncio.sleep(.5)


async def gpt_sovits_bytes(cfg, text):
    """调用 GPT-SoVITS api_v2 的 /tts（零样本 / 微调模型）。"""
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
    last_error = "GPT-SoVITS 未返回音频"
    async with runtime.session(gs) as child:
        for index, variant in enumerate(variants):
            payload = dict(base_payload, text=variant)
            response = await _post(url, payload, gs.get("startup_wait", 150), child)
            mime = response.headers.get("content-type", "audio/wav").split(";")[0].strip()
            if response.status_code < 400 and response.content and "json" not in mime:
                return response.content, mime
            last_error = f"GPT-SoVITS 返回 {response.status_code}: {response.text[:300]}"
            if index < len(variants) - 1:
                await asyncio.sleep(0.2)
    raise VoiceError(last_error)


async def synth(cfg, character, text):
    audio, mime = await gpt_sovits_bytes(cfg, text)
    return audio, mime, []
