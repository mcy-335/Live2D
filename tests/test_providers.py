"""Check routing, Windows credential separation and memory with disposable data."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import server
import httpx
from server import store, brain, providers, http_clients
import key_store


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        self.enterContext(patch.object(store, "CONFIG_PATH", root / "config.json"))
        self.enterContext(patch.object(store, "DB_PATH", root / "chat.db"))
        self.enterContext(patch.object(key_store, "_PRIVATE", root / "vault"))
        self.enterContext(patch.object(store, "load_character", return_value={"id":"test", "name":"阿蕾奇诺"}))
        self.enterContext(patch.dict(os.environ, {k:"" for k in providers.ENV_KEYS.values()}))
        store.CONFIG_PATH.write_text('{"deepseek":{"model":"deepseek-chat"}}', encoding="utf8")

    async def select(self, p, **kwargs):
        return await server.post_settings(server.SettingsIn(provider=p, **kwargs))

    async def test_write_access_denied_does_not_spin_or_replace_key(self):
        key_store.write_key("original-test-value")
        before = store.CONFIG_PATH.read_bytes()
        with patch.object(tempfile, "TMP_MAX", 5), patch.object(
            os, "open", side_effect=PermissionError("simulated denial")
        ) as create:
            with self.assertRaises(server.HTTPException) as err:
                await self.select("deepseek", api_key="replacement-test-value")
        self.assertEqual(err.exception.status_code, 503)
        self.assertEqual(create.call_count, 1)
        self.assertEqual(key_store.read_key(), "original-test-value")
        self.assertEqual(store.CONFIG_PATH.read_bytes(), before)
        await self.select("deepseek", api_key="valid-test-retry")
        self.assertEqual(key_store.read_key(), "valid-test-retry")

    async def test_pending_save_keeps_health_responsive_and_prevents_overwrite(self):
        entered, release = threading.Event(), threading.Event()
        save = store.save_config

        def delayed(*args, **kwargs):
            entered.set()
            if not release.wait(3):
                raise RuntimeError("save blocked the event loop")
            return save(*args, **kwargs)

        with patch.object(store, "save_config", delayed):
            task = asyncio.create_task(self.select("qwen", api_key="test-only"))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                self.assertTrue((await asyncio.wait_for(server.health(), .5))["ok"])
                with self.assertRaises(server.HTTPException) as err:
                    await self.select("doubao", api_key="test-only")
                self.assertEqual(err.exception.status_code, 409)
            finally:
                release.set()
                await task
        self.assertEqual(store.load_config()["active_provider"], "qwen")

    async def test_key_only_save_does_not_wait_for_voice(self):
        with patch.object(server.voice.runtime, "configure", new_callable=AsyncMock) as configure:
            await self.select("deepseek", api_key="test-only", warm_mode="auto")
            configure.assert_not_awaited()
            await self.select("deepseek", warm_mode="on_demand")
            configure.assert_awaited_once()

    async def test_private_keys_and_selection_survive_restart(self):
        key_store.write_key("secret-deepseek")
        self.assertEqual(store.load_config()["deepseek"]["model"], "deepseek-chat")
        for p in ("doubao", "qwen"):
            state = await self.select(p, api_key="secret-"+p)
            self.assertTrue(state["providers"][p]["api_key_set"])
            self.assertNotIn("secret-", json.dumps(state))
        await self.select("qwen", model="qwen-flash-character", api_key="")
        await self.select("ollama")
        await self.select("deepseek")
        check = store.load_config()
        self.assertEqual(check["active_provider"],"deepseek")
        self.assertEqual(check["qwen"]["model"], "qwen-flash-character")
        for p in providers.ENV_KEYS:
            self.assertEqual(check[p]["api_key"], "secret-"+p)
            self.assertNotIn(b"secret-", (self.root / "vault" / (p+".dpapi")).read_bytes())
        raw = store.CONFIG_PATH.read_text(encoding="utf8")
        self.assertNotIn("api_key", raw)
        self.assertNotIn("secret-", raw)

    async def test_reject_wrong_routing_and_missing_keys_before_save(self):
        before = store.CONFIG_PATH.read_bytes()
        for p, kwargs in (("deepseek", {"base_url":"https://example.invalid"}),
                          ("qwen", {"api_key":"test", "workspace_id":"evil.invalid/"}),
                          ("doubao", {}), ("ollama", {"api_key":"test"}),
                          ("ollama", {"model":"x:cloud"}), ("deepseek", {"model":"sk-do-not-log"})):
            with self.assertRaises(server.HTTPException):
                await self.select(p, **kwargs)
        self.assertEqual(store.CONFIG_PATH.read_bytes(),before)
        self.assertFalse(key_store._PRIVATE.exists())

    async def test_separate_history_and_explicit_sharing(self):
        store.add_message("test","user","old")
        store.add_message("test::qwen","user","new")
        for p,share,expected in (("deepseek",False,["old"]),("qwen",False,["new"]),
                                 ("qwen",True,["old","new"]),("doubao",False,[])):
            cfg = store.load_config()
            cfg["active_provider"] = p
            cfg[p]["share_history"] = share
            with patch.object(store, "load_config", return_value=cfg):
                *_, cid, rows = server._chat_context(server.ChatIn(text="hi"))
                self.assertEqual(cid, providers.memory_id("test",p))
                self.assertEqual([r["content"] for r in rows],expected)
        store.clear_history("test")
        self.assertEqual(store.history(["test","test::qwen"]), [])

    async def test_stale_window_cannot_send_to_a_different_provider(self):
        with self.assertRaises(server.HTTPException) as error:
            server._chat_context(server.ChatIn(text="test", provider="doubao"))
        self.assertEqual(error.exception.status_code, 409)
        self.assertFalse(store.DB_PATH.exists())

    async def test_cloud_sse_and_ollama_ndjson(self):
        hosts = {"qwen":"ws-test.cn-beijing.maas.aliyuncs.com","doubao":"ark.cn-beijing.volces.com",
                 "deepseek":"api.deepseek.com","ollama":"127.0.0.1"}
        cfg = store.load_config()
        for p in providers.ENV_KEYS:
            cfg[p]["api_key"] = "token-"+p
        cfg["qwen"]["workspace_id"] = "ws-test"
        seen = []

        def respond(request):
            p = providers.active(cfg)
            payload = json.loads(request.content)
            self.assertEqual(request.url.host, hosts[p])
            self.assertEqual(payload["model"],cfg[p]["model"])
            self.assertEqual(payload["messages"][-1]["content"],"测试")
            self.assertIn("阿蕾奇诺",payload["messages"][0]["content"])
            seen.append(p)
            message = {"content":"[emotion=happy]你好。","reasoning_content":"hidden"}
            if p == "ollama":
                self.assertNotIn("authorization",request.headers)
                self.assertFalse(payload["think"])
                if payload["stream"]:
                    return httpx.Response(200,text=json.dumps({"message":message})+'\n{"done":true}\n')
                return httpx.Response(200,json={"message":message})
            self.assertEqual(request.headers["authorization"], "Bearer token-"+p)
            if p=="doubao":
                self.assertEqual(payload["thinking"]["type"],"disabled")
            if payload["stream"]:
                row = json.dumps({"choices":[{"delta":message}]})
                return httpx.Response(200,text=f"data: {row}\n\ndata: [DONE]\n\n")
            return httpx.Response(200,json={"choices":[{"message":message}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            for pool in (http_clients.local,http_clients.cloud):
                self.enterContext(patch.object(pool, "get", AsyncMock(return_value=client)))
            for p in hosts:
                cfg["active_provider"] = p
                args = (cfg, {"name":"阿蕾奇诺"}, "测试", [])
                full,_ = await brain.chat(*args)
                streamed = "".join([s async for s in brain.stream_chat(*args)])
                self.assertEqual(full,streamed)
                self.assertEqual(brain.parse_reply(streamed),("happy","你好。"))
            self.assertEqual(len(seen),8)
