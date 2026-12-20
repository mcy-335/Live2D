"""Offline regression tests. No models, user database or real credentials needed."""
import asyncio
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import server
import voice_runtime


class VoiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.rt = voice_runtime.VoiceRuntime()
        self.cfg = {"enabled": True, "endpoint": "http://127.0.0.1:9880"}
        self.listen = AsyncMock(return_value=False)
        self.spawn = Mock(side_effect=lambda port: Mock(poll=Mock(return_value=None)))
        for key, obj in (("_listening", self.listen), ("_spawn", self.spawn), ("logging", Mock())):
            p = patch.object(voice_runtime, key, obj)
            p.start()
            self.addCleanup(p.stop)
        self.addAsyncCleanup(self.rt.close)

    async def test_one_worker_across_repeated_focus_and_chat(self):
        self.assertEqual(self.rt.idle_seconds, 1200)
        await asyncio.gather(*(self.rt.warm(self.cfg) for _ in range(8)))
        self.spawn.assert_called_once_with(9880)
        worker = self.rt.child
        await self.rt.configure(dict(self.cfg, warm_mode="on_demand"))
        self.assertEqual(self.rt.idle_seconds, 600)
        async with self.rt.session(self.cfg):
            self.assertEqual(self.rt.idle_seconds, 1200)
            async with self.rt.session(self.cfg):
                self.rt.deadline = 0
                await self.rt._expire()
                self.assertIs(self.rt.child, worker)
            self.assertIsNone(self.rt.timer)
        self.assertIsNotNone(self.rt.timer)
        await self.rt._expire()
        worker.stdin.close.assert_not_called()
        self.rt.deadline = 0
        await self.rt._expire()
        worker.stdin.close.assert_called_once()
        self.assertIsNone(self.rt.child)
        await self.rt.warm(self.cfg)
        self.assertIsNot(self.rt.child, worker)

    async def test_disabled_or_external_endpoint_not_owned(self):
        self.assertEqual(await self.rt.warm(dict(self.cfg, enabled=False)), "disabled")
        self.listen.return_value = True
        self.assertEqual(await self.rt.warm(self.cfg), "external")
        async with self.rt.session(self.cfg) as proc:
            self.assertIsNone(proc)
        await self.rt.close()
        self.spawn.assert_not_called()

    async def test_switch_cancels_primer_and_releases_old_weights(self):
        entered = asyncio.Event()
        self.listen.side_effect = [False, True, False]
        self.spawn.side_effect = lambda *args: Mock(poll=Mock(return_value=None))
        async def primer():
            async with self.rt.session(self.cfg):
                entered.set()
                await asyncio.sleep(5)
        await self.rt.warm(self.cfg, primer)
        await asyncio.wait_for(entered.wait(), 1)
        proc = self.rt.child
        await asyncio.wait_for(self.rt.reset(), 1)
        self.assertEqual(self.rt.active, 0)
        proc.stdin.close.assert_called_once()
        alt = dict(self.cfg, sovits_weights_path='data/voice/capitano/voice.pth')
        await self.rt.warm(alt)
        self.assertIsNot(proc, self.rt.child)
        self.assertEqual(self.rt.weights, {
            'vits_weights_path': str(voice_runtime.ROOT / alt['sovits_weights_path'])})

    async def test_switch_protects_active_speech(self):
        async with self.rt.session(self.cfg) as proc:
            with self.assertRaisesRegex(RuntimeError, "正在播放"):
                await self.rt.reset()
            proc.stdin.close.assert_not_called()
        await self.rt.reset()
        proc.stdin.close.assert_called_once()

    async def test_worker_crash_and_failed_request(self):
        await self.rt.warm(self.cfg)
        self.rt.child.poll.return_value = 1
        with self.assertRaises(ValueError):
            async with self.rt.session(self.cfg):
                raise ValueError()
        self.assertEqual(self.spawn.call_count, 2)
        self.assertEqual(self.rt.active, 0)
        self.assertIsNotNone(self.rt.timer)

    async def test_text_does_not_wait_for_speech(self):
        config = {"gpt_sovits": self.cfg}
        with patch.object(server.store, "load_config", return_value=config), \
                patch.object(server.store, "load_character", return_value={}), \
                patch.object(server.store, "history", return_value=[]), \
                patch.object(server.store, "add_message") as add, \
                patch.object(server.brain, "chat", return_value=("[emotion=happy]hello", {})), \
                patch.object(server.voice, "synth", return_value=(b"RIFF", "audio/wav", [])) as synth:
            text = await server.chat(server.ChatIn(text="test", defer_voice=True))
            self.assertTrue(text["voice_pending"])
            self.assertIsNone(text["audio"])
            self.assertEqual(text["reply"], "hello")
            self.assertEqual(text["emotion"], "happy")
            self.assertEqual(add.call_count, 2)
            synth.assert_not_awaited()
            classic = await server.chat(server.ChatIn(text="test"))
            self.assertTrue(classic["audio"])
            self.cfg["enabled"] = False
            silent = await server.chat(server.ChatIn(text="test", defer_voice=True))
            self.assertFalse(silent["voice_pending"])
            synth.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
