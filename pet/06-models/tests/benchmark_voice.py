"""Opt-in local CUDA timing. No chat, user memory, playback, or network API."""
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import socket
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["FEIYUE_PET_HOME"] = str(ROOT / "petdata")
import server
from server import store, voice


async def main():
    cfg = deepcopy(store.DEFAULT_CONFIG)
    settings = cfg["gpt_sovits"]
    settings.update(json.loads(store.CONFIG_PATH.read_text(encoding="utf-8-sig"))["gpt_sovits"])
    with socket.socket() as temp:
        temp.bind(("127.0.0.1", 0))
        port = temp.getsockname()[1]
    settings.update(endpoint=f"http://127.0.0.1:{port}", seed=42)

    async def run(mode, text):
        phrases = voice.split_ready(text, True)[0] if mode == "segments" else [text]
        start = time.perf_counter()
        first = None
        queued = gap = 0
        for phrase in phrases:
            audio = bytearray()
            arrived = False
            async for chunk in voice.audio_chunks(cfg, phrase, mode != "classic"):
                audio.extend(chunk)
                if not arrived and len(audio) >= 44 + 4096:
                    arrived = True
                    now = time.perf_counter() - start
                    if first is None:
                        first = now
                    gap += max(0, now-first-queued-gap)
            assert audio[36:40] == b"data" and len(audio) > 4140
            fmt, channels, rate = struct.unpack_from("<HHI", audio, 20)
            assert (fmt, channels) == (1, 1) and struct.unpack_from("<H", audio, 34)[0] == 16
            assert max(audio[44:]) > 1
            queued += (len(audio)-44) / (2*rate)
        done = time.perf_counter()-start
        print(f"{mode}: 1st buffer {first:.3f}s; complete {done:.3f}s; {queued:.2f}s mono {rate}Hz; parts {len(phrases)}; phrase starvation {gap:.3f}s", flush=True)

    try:
        started = time.perf_counter()
        await voice.warm(cfg)
        await server.http_clients.local.get()
        await voice.runtime.primer
        print(f"startup + primer: {time.perf_counter()-started:.3f}s", flush=True)
        for text in ("今天辛苦了。剩下的事情，明天再处理吧。现在，去休息。",
                     "我知道你已经尽力了。今天就到这里吧，早点休息。"):
            await run("classic", text)
            await run("segments", text)
    finally:
        await voice.runtime.close()
        await server.http_clients.close()


if __name__ == "__main__":
    asyncio.run(main())
