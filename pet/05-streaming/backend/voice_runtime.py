"""One on-demand voice worker per backend. Never stop an external endpoint."""
import asyncio
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
IDLE_SECONDS = 10 * 60


def _run_worker():
    # stdin is a private pipe. Closing it also works when the desktop shell
    # or the backend exits abruptly, including with the Windows venv launcher.
    import runpy
    import threading
    import time
    import ctypes
    import msvcrt

    pipe = ctypes.c_void_p(msvcrt.get_osfhandle(0))
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)

    def watch_parent():
        try:
            # A blocking read on a synchronous Windows pipe can also stall
            # libraries inspecting stdin while they import.
            while kernel.PeekNamedPipe(pipe, None, 0, None, None, None):
                time.sleep(.5)
        finally:
            os._exit(0)

    threading.Thread(target=watch_parent, daemon=True).start()
    sys.path[0] = os.getcwd()
    runpy.run_path("api_v2.py", run_name="__main__")


def _spawn(port):
    base = ROOT / ".gpt_sovits"
    python = base / "venv/Scripts/python.exe"
    folder = base / "GPT-SoVITS-main"
    config = folder / "GPT_SoVITS/configs/tts_infer_pet.yaml"
    if not all(p.is_file() for p in (python, folder / "api_v2.py", config)):
        raise RuntimeError("缺少本地语音引擎或配置文件")
    env = os.environ.copy()
    env.pop("DEEPSEEK_API_KEY", None)
    cache = Path(env.get("FEIYUE_PET_HOME") or Path(env["LOCALAPPDATA"]) / "FeiyuePet") / "mpl-cache"
    try:
        cache.mkdir(exist_ok=True, parents=True)
    except OSError:
        cache = ROOT / "petdata/mpl-cache"
        cache.mkdir(exist_ok=True, parents=True)
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8",
               NO_PROXY="127.0.0.1,localhost", MPLCONFIGDIR=str(cache))
    return subprocess.Popen(
        [str(python), "-u", str(Path(__file__).resolve()), "-a", "127.0.0.1",
         "-p", str(port), "-c", str(config)], cwd=folder, env=env,
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW)


async def _listening(port):
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), .3)
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    await writer.wait_closed()
    return True


class VoiceRuntime:
    def __init__(self, idle_seconds=IDLE_SECONDS):
        self.idle_seconds = idle_seconds
        self.lock = asyncio.Lock()
        self.child = self.timer = self.port = None
        self.active = 0
        self.deadline = 0

    def _touch(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        if self.child is not None and not self.active:
            loop = asyncio.get_running_loop()
            self.deadline = loop.time() + self.idle_seconds
            self.timer = loop.call_at(self.deadline, lambda: loop.create_task(self._expire()))

    async def _expire(self):
        async with self.lock:
            if not self.active and asyncio.get_running_loop().time() >= self.deadline:
                await self._stop()

    async def _stop(self):
        child = self.child
        if child is None:
            return
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        child.stdin.close()
        try:
            await asyncio.to_thread(child.wait, timeout=8)
        except subprocess.TimeoutExpired:
            # Only the process object that we created is eligible for cleanup.
            child.terminate()
            await asyncio.to_thread(child.wait, timeout=5)
        self.child = self.port = None
        logging.info("Local voice worker released")

    async def close(self):
        async with self.lock:
            await self._stop()

    async def _ensure(self, settings):
        endpoint = urlsplit(settings.get("endpoint") or "http://127.0.0.1:9880")
        if endpoint.scheme != "http" or endpoint.hostname not in ("127.0.0.1", "localhost") or not endpoint.port:
            return None
        port = endpoint.port
        if self.child is not None:
            if self.child.poll() is None and self.port == port:
                return self.child
            if self.active:
                raise RuntimeError("语音服务正在切换，请稍后重试")
            await self._stop()
        if await _listening(port):
            return None
        self.child = await asyncio.to_thread(_spawn, port)
        self.port = port
        logging.info("Local voice worker started, idle timeout %ss", self.idle_seconds)
        return self.child

    async def warm(self, settings):
        if not settings.get("enabled", True):
            return "disabled"
        async with self.lock:
            child = await self._ensure(settings)
            self._touch()
            return "managed" if child is not None else "external"

    @asynccontextmanager
    async def session(self, settings):
        if not settings.get("enabled", True):
            raise RuntimeError("语音已关闭")
        async with self.lock:
            child = await self._ensure(settings)
            self.active += 1
            self._touch()
        try:
            yield child
        finally:
            async with self.lock:
                self.active -= 1
                self._touch()


runtime = VoiceRuntime()

if __name__ == "__main__":
    _run_worker()
