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
IDLE_SECONDS = 20 * 60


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

    staging = None

    def watch_parent():
        try:
            # A blocking read on a synchronous Windows pipe can also stall
            # libraries inspecting stdin while they import.
            while kernel.PeekNamedPipe(pipe, None, 0, None, None, None):
                time.sleep(.5)
        finally:
            # os._exit skips TemporaryDirectory's normal context cleanup.
            try:
                if staging is not None:
                    staging.cleanup()
            finally:
                os._exit(0)

    threading.Thread(target=watch_parent, daemon=True).start()
    sys.path[0] = os.getcwd()
    weights = os.environ.pop("FEIYUE_VOICE_WEIGHTS", "")
    if not weights:
        runpy.run_path("api_v2.py", run_name="__main__")
        return
    import json
    import tempfile
    import yaml
    config_index = sys.argv.index("-c") + 1
    config = yaml.safe_load(Path(sys.argv[config_index]).read_text(encoding="utf-8"))
    config["custom"].update(json.loads(weights))
    staging = tempfile.TemporaryDirectory(prefix="feiyue-voice-", ignore_cleanup_errors=True)
    with staging as temp:
        path = Path(temp) / "tts.yaml"
        path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
        sys.argv[config_index] = str(path)
        runpy.run_path("api_v2.py", run_name="__main__")


def _spawn(port, weights=None):
    base = ROOT / ".gpt_sovits"
    python = base / "venv/Scripts/python.exe"
    folder = base / "GPT-SoVITS-main"
    config = folder / "GPT_SoVITS/configs/tts_infer_pet.yaml"
    if not all(p.is_file() for p in (python, folder / "api_v2.py", config)):
        raise RuntimeError("缺少本地语音引擎或配置文件")
    env = os.environ.copy()
    for name in ("DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY", "ARK_API_KEY"):
        env.pop(name, None)
    cache = Path(env.get("FEIYUE_PET_HOME") or Path(env["LOCALAPPDATA"]) / "FeiyuePet") / "mpl-cache"
    try:
        cache.mkdir(exist_ok=True, parents=True)
    except OSError:
        cache = ROOT / "petdata/mpl-cache"
        cache.mkdir(exist_ok=True, parents=True)
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8",
               NO_PROXY="127.0.0.1,localhost", MPLCONFIGDIR=str(cache))
    env.pop("FEIYUE_VOICE_WEIGHTS", None)
    if weights:
        import json
        env["FEIYUE_VOICE_WEIGHTS"] = json.dumps(weights)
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
    def __init__(self, idle_seconds=None):
        self._fixed_timeout = idle_seconds
        self.idle_seconds = idle_seconds if idle_seconds is not None else IDLE_SECONDS
        self.lock = asyncio.Lock()
        self.child = self.timer = self.port = None
        self.weights = None
        self.primer = self.unprimed = None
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
        if self.primer and self.primer is not asyncio.current_task():
            self.primer.cancel()
        self.primer = self.unprimed = None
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
        self.weights = None
        logging.info("Local voice worker released")

    async def close(self):
        async with self.lock:
            primer = self.primer
            await self._stop()
        if primer:
            await asyncio.gather(primer, return_exceptions=True)

    async def reset(self):
        # A silent primer belongs to the old character. Its session exits
        # under the same lock, so await cancellation outside the lock.
        async with self.lock:
            primer = self.primer
            if primer and not primer.done():
                primer.cancel()
        if primer:
            await asyncio.gather(primer, return_exceptions=True)
        # Allow a stream aborted by the UI a moment to unwind. Never kill a
        # real request still being served for another window.
        deadline = asyncio.get_running_loop().time() + .65
        while True:
            async with self.lock:
                if not self.active:
                    await self._stop()
                    return
            if asyncio.get_running_loop().time() >= deadline:
                raise RuntimeError("语音正在播放或合成，请稍后切换角色")
            await asyncio.sleep(.04)

    def _configure(self, settings):
        if self._fixed_timeout is None:
            self.idle_seconds = 600 if settings.get("warm_mode") == "on_demand" else IDLE_SECONDS

    async def configure(self, settings):
        async with self.lock:
            self._configure(settings)
            self._touch()

    async def _ensure(self, settings):
        self._configure(settings)
        endpoint = urlsplit(settings.get("endpoint") or "http://127.0.0.1:9880")
        if endpoint.scheme != "http" or endpoint.hostname not in ("127.0.0.1", "localhost") or not endpoint.port:
            return None
        port = endpoint.port
        weights = {}
        for source, target in (("sovits_weights_path", "vits_weights_path"),
                               ("gpt_weights_path", "t2s_weights_path")):
            if settings.get(source):
                weights[target] = str((ROOT / settings[source]).resolve())
        if self.child is not None:
            if self.child.poll() is None and self.port == port and self.weights == weights:
                return self.child
            if self.active:
                raise RuntimeError("语音服务正在切换，请稍后重试")
            await self._stop()
        if await _listening(port):
            if weights:
                raise RuntimeError("语音端口由外部服务占用，无法确认角色权重")
            return None
        self.child = await asyncio.to_thread(_spawn, port, weights) if weights else await asyncio.to_thread(_spawn, port)
        self.weights = weights
        self.unprimed = self.child
        self.port = port
        logging.info("Local voice worker started, idle timeout %ss", self.idle_seconds)
        return self.child

    async def _prime(self, child, port, timeout, callback):
        # Do not queue dummy speech ahead of a real request waiting for startup.
        deadline = asyncio.get_running_loop().time() + timeout
        try:
            while self.unprimed is child and child.poll() is None:
                if await _listening(port):
                    if self.unprimed is child and not self.active:
                        await callback()
                    return
                if asyncio.get_running_loop().time() >= deadline:
                    return
                await asyncio.sleep(.4)
        except Exception as exc:
            logging.warning("Voice primer skipped (%s)", type(exc).__name__)

    async def warm(self, settings, prime=None):
        if not settings.get("enabled", True):
            return "disabled"
        async with self.lock:
            child = await self._ensure(settings)
            if (prime and child is not None and self.unprimed is child and
                    settings.get("warm_mode", "auto") == "auto" and
                    (self.primer is None or self.primer.done())):
                self.primer = asyncio.create_task(self._prime(
                    child, self.port, float(settings.get("startup_wait", 150)), prime))
            self._touch()
            return "managed" if child is not None else "external"

    @asynccontextmanager
    async def session(self, settings):
        if not settings.get("enabled", True):
            raise RuntimeError("语音已关闭")
        async with self.lock:
            child = await self._ensure(settings)
            self.unprimed = None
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
