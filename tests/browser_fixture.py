"""Opt-in, local-only Edge smoke test with actual GPU speech and synthetic chat."""
import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["FEIYUE_PET_HOME"] = str(ROOT / "petdata")
os.environ.pop("DEEPSEEK_API_KEY", None)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


os.environ["FEIYUE_PET_PORT"] = str(free_port())
import server
from server import store, voice


continue_chat = asyncio.Event()


async def synthetic_chat(cfg, character, text, rows):
    if text == "stop":
        yield "[emotion=focused]\n先听我说。"
        await asyncio.sleep(5)
        yield "这句话不该播放。"
    elif text == "next":
        yield "[emotion=neutral]\n收到，已经停下了。"
    else:
        yield "[emotion=soft_"
        yield "smile]\n今天"
        await asyncio.sleep(.1)
        yield "辛苦了。"
        # Withhold the continuation until the real player has driven the mouth.
        await asyncio.wait_for(continue_chat.wait(), 30)
        yield "剩下的事情，明天再处理吧。"


async def main():
    cfg = deepcopy(store.DEFAULT_CONFIG)
    cfg["gpt_sovits"].update(json.loads(store.CONFIG_PATH.read_text(encoding="utf-8-sig"))["gpt_sovits"])
    cfg["gpt_sovits"].update(endpoint=f"http://127.0.0.1:{free_port()}", seed=42, warm_mode="auto")
    cfg["deepseek"].update(model="deepseek-chat", api_key="test-only-ds")
    if os.environ.get("PET_MODELS_ONLY"):
        cfg["gpt_sovits"]["enabled"] = False

    def save(config, new_key=None):
        cfg.update(config)
        if new_key:
            cfg[config["active_provider"]]["api_key"] = new_key

    store.load_config = lambda: deepcopy(cfg)
    store.save_config = save
    store.load_character = lambda cfg: {"id":"fixture", "emotions":{"soft_smile":6, "focused":5}}
    store.save_character = lambda *args: None
    store.history = lambda *args, **kwargs: []
    store.add_messages = lambda *args: None
    store.clear_history = lambda *args: None
    server.brain.stream_chat = synthetic_chat

    @server.app.get("/api/_test/ready")
    async def ready(resume: bool = False):
        if resume:
            continue_chat.set()
        rt = voice.runtime
        return {"ready": bool(rt.primer and rt.primer.done() and not rt.unprimed and not rt.active)}

    # The production static-file mount at / would otherwise intercept this test route.
    routes = server.app.router.routes
    routes.insert(0, routes.pop())
    app = server.uvicorn.Server(server.uvicorn.Config(server.app, host=server.HOST, port=server.PORT,
                                                       log_level="warning", access_log=False))
    task = asyncio.create_task(app.serve())
    try:
        while not app.started:
            if task.done():
                await task
                raise RuntimeError("Test server failed")
            await asyncio.sleep(.1)
        proc = await asyncio.create_subprocess_exec("node", str(ROOT / "tests/browser_check.cjs"),
                                                    f"http://127.0.0.1:{server.PORT}")
        if await proc.wait():
            raise RuntimeError("Browser smoke test failed")
    finally:
        app.should_exit = True
        await task


if __name__ == "__main__":
    asyncio.run(main())
