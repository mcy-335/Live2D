"""Offline stream and cancellation checks. Uses only fake responses and synthetic PCM."""
import asyncio
from contextlib import aclosing
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import server
from server import brain, voice, store, http_clients
import httpx
import voice_runtime


class StreamTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cfg = deepcopy(store.DEFAULT_CONFIG)
        self.cfg["deepseek"]["api_key"] = "fake-test-only"
        db = patch.object(store, "add_messages")
        self.saved = db.start()
        self.addCleanup(db.stop)

    def mock_http(self, pool, handler):
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)
        self.addAsyncCleanup(client.aclose)
        mocked = patch.object(pool, "get", AsyncMock(return_value=client))
        mocked.start()
        self.addCleanup(mocked.stop)

    def events(self):
        return server._chat_events(self.cfg, {}, "测试", "demo", [])

    async def test_sse_split_emotion_reasoning_ignored_and_early_speech(self):
        next_sentence = asyncio.Event()

        class Body(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b": keep-alive\n\n"
                for piece in ["[", "emo", "tion=soft_", "smile]", "\n今天", "辛苦了。", "休息吧。"]:
                    if piece == "休息吧。":
                        await next_sentence.wait()
                    delta = {"content": piece, "reasoning_content": "PRIVATE"}
                    row = "data: "+json.dumps({"choices":[{"delta":delta}]}, ensure_ascii=False)+"\n\n"
                    for i in range(0, len(row.encode()), 7):
                        yield row.encode()[i:i+7]
                yield b"data: [DONE]\n\n"

        def responder(request):
            self.assertTrue(json.loads(request.content)["stream"])
            return httpx.Response(200, stream=Body(), headers={"content-type":"text/event-stream"})

        self.mock_http(http_clients.cloud, responder)
        events = self.events()
        first = json.loads(await asyncio.wait_for(anext(events), 1))
        self.assertEqual((first["reply"], first["emotion"]), ("今天", "soft_smile"))
        second = json.loads(await asyncio.wait_for(anext(events), 1))
        self.assertEqual(second["say"], ["今天辛苦了。"])
        self.saved.assert_not_called()
        next_sentence.set()
        rest = [json.loads(line) async for line in events]
        self.assertTrue(rest[-1]["done"])
        self.assertEqual(sum((e["say"] for e in rest), []), ["休息吧。"])
        self.saved.assert_called_once_with("demo", [("user", "测试"), ("assistant", "今天辛苦了。休息吧。")])

    async def test_no_partial_memory_on_broken_sse(self):
        line = b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'
        self.mock_http(http_clients.cloud, lambda req: httpx.Response(200, content=line))
        events = [json.loads(e) async for e in self.events()]
        self.assertIn("error", events[-1])
        self.saved.assert_not_called()

    async def test_silent_chat_and_reject_other_provider(self):
        self.cfg["gpt_sovits"]["enabled"] = False
        self.cfg["deepseek"]["api_key"] = ""
        result = [json.loads(e) async for e in self.events()]
        self.assertFalse(any(e["say"] for e in result))
        self.cfg["deepseek"].update(api_key="fake", base_url="http://invalid.test")
        with self.assertRaises(brain.BrainError):
            await anext(brain.stream_chat(self.cfg, {}, "", []))

    def test_numeric_text_short_fillers_and_punctuation(self):
        self.assertEqual(voice.split_ready("嗯。今天辛苦了。还有"), (["嗯。今天辛苦了。"], 8))
        self.assertEqual(voice.split_ready("下一场比赛是明天下午12:30，别迟到。", True)[0],
                         ["下一场比赛是明天下午12:30，别迟到。"])
        self.assertEqual(voice.split_ready("……😐", True)[0], [])
        self.assertEqual(voice.split_ready("我记得你昨天说过的话，今天再聊。", True)[0],
                         ["我记得你昨天说过的话，", "今天再聊。"])

    async def test_fragment_passes_before_end_and_cancellation_releases_worker(self):
        raw = BytesIO()
        with wave.open(raw, "wb") as wav:
            wav.setparams((1, 2, 32000, 0, "NONE", ""))
        released = asyncio.Event()

        class Body(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield raw.getvalue()[:13]
                yield raw.getvalue()[13:]
                yield b"\x00\x42"*3500
                await asyncio.Event().wait()

            async def aclose(self):
                released.set()

        def responder(request):
            payload = json.loads(request.content)
            self.assertEqual(payload["streaming_mode"], 1)
            self.assertFalse(payload["split_bucket"])
            self.assertEqual(payload["top_k"], 15)
            self.assertNotIn("authorization", request.headers)
            return httpx.Response(200, stream=Body(), headers={"content-type":"audio/wav"})

        self.mock_http(http_clients.local, responder)
        rt = voice_runtime.VoiceRuntime()
        with patch.object(voice, "runtime", rt), patch.object(rt, "_ensure", AsyncMock(return_value=None)):
            async with aclosing(voice.audio_chunks(self.cfg, "测试")) as stream:
                chunk = await asyncio.wait_for(anext(stream), 1)
                self.assertEqual(chunk[:4], b"RIFF")
                self.assertEqual(len(chunk), 7044)
                self.assertEqual(rt.active, 1)
            self.assertTrue(released.is_set())
            self.assertEqual(rt.active, 0)

    async def test_preheat_once_skip_if_real_request_arrived(self):
        rt = voice_runtime.VoiceRuntime()
        self.addAsyncCleanup(rt.close)
        child = Mock(poll=Mock(return_value=None))
        cfg = self.cfg["gpt_sovits"]
        with patch.object(voice_runtime, "_spawn", return_value=child), \
             patch.object(voice_runtime, "_listening", AsyncMock(side_effect=[False, True])):
            prime = AsyncMock()
            await rt.warm(cfg, prime)
            async with rt.session(cfg):
                await rt.primer
            prime.assert_not_awaited()
            await rt.warm(cfg, prime)
            prime.assert_not_awaited()
