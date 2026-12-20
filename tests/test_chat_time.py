"""Offline checks for local dates, elapsed time and per-character memory."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import server
import chat_time
from server import brain, providers, store


EAST = timezone(timedelta(hours=8))
NOW = datetime(2026, 1, 1, 0, 3, tzinfo=EAST).timestamp()


class ChatTimeTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(chat_time, "time", return_value=NOW))

    def test_same_instant_on_both_sides_of_local_new_year(self):
        history = [NOW - 300]
        local = chat_time.context(history, zone=EAST)
        self.assertIn("2026年01月01日 星期四 00:03:00（UTC+08:00）", local)
        self.assertIn("2025年12月31日 23:58:00（昨天）", local)
        self.assertIn("相隔1个自然日，实际过去5分钟", local)
        west = chat_time.context(history, zone=timezone(timedelta(hours=-5)))
        self.assertIn("2025年12月31日 星期三 11:03:00（UTC-05:00）", west)
        self.assertIn("相隔0个自然日，实际过去5分钟", west)

    def test_follow_up_keeps_dates_and_clock_advances(self):
        then = NOW - 3 * 86400 - 3600
        self.assertIn("相隔4个自然日，实际过去3天1小时", chat_time.context([then], zone=EAST))
        self.clock.return_value += 120
        follow_up = chat_time.context([then, then, NOW, NOW], zone=EAST)
        self.assertIn("00:05:00", follow_up)
        self.assertIn("相隔0个自然日，实际过去2分钟", follow_up)
        self.assertIn("第1至2条在2025-12-28（4天前）", follow_up)
        self.assertIn("第3至4条在2026-01-01（今天）", follow_up)

    def test_missing_bad_or_future_timestamp(self):
        for rows in ([], [None], ["bad"], [float("nan")], [-1e30], [NOW - 60, NOW + 1]):
            with self.subTest(rows=rows):
                prompt = chat_time.context(rows, zone=EAST)
                self.assertIn("没有可靠的上次对话时间", prompt)
                self.assertNotIn("实际过去", prompt)

    def test_all_providers_and_both_request_modes(self):
        cfg = deepcopy(store.DEFAULT_CONFIG)
        rows = [{"role": "user", "content": "之前", "ts": NOW - 3600}]
        for provider in providers.CATALOG:
            cfg["active_provider"] = provider
            if provider != "ollama":
                cfg[provider]["api_key"] = "fake-test"
            for stream in (True, False):
                with self.subTest(provider=provider, stream=stream):
                    *_, payload = brain._request(cfg, {}, "现在", rows, stream)
                    messages = payload["messages"]
                    self.assertIn("实际过去1小时", messages[0]["content"])
                    self.assertEqual(messages[1:], [{"role": "user", "content": "之前"},
                                                    {"role": "user", "content": "现在"}])
        *_, payload = brain._request(cfg, {"history_limit": 0}, "现在", rows, True)
        self.assertIn("没有可靠的上次对话时间", payload["messages"][0]["content"])
        self.assertEqual(len(payload["messages"]), 2)

    def test_saved_times_follow_character_platform_and_clear(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "DB_PATH", Path(folder) / "test.db"))
        cfg = deepcopy(store.DEFAULT_CONFIG)
        cfg["deepseek"]["api_key"] = "fake-test"
        self.enterContext(patch.object(store, "load_config", return_value=cfg))
        self.enterContext(patch.object(store, "load_character", return_value={"id": "capitano"}))
        for cid, hours in (("capitano", 72), ("capitano::qwen", 2), ("feiyue", 1)):
            with patch.object(store.time, "time", return_value=NOW - hours * 3600):
                store.add_messages(cid, [("user", "你好"), ("assistant", "早")])

        def prompt():
            config, character, text, _, rows = server._chat_context(server.ChatIn(text="多久了"))
            *_, payload = brain._request(config, character, text, rows, True)
            return payload["messages"][0]["content"]

        self.assertIn("实际过去3天", prompt())
        self.assertEqual(store.history("capitano"), [{"role": "user", "content": "你好"},
                                                    {"role": "assistant", "content": "早"}])
        cfg["deepseek"]["share_history"] = True
        self.assertIn("实际过去2小时", prompt())
        store.clear_history("capitano")
        self.assertIn("没有可靠的上次对话时间", prompt())
        self.assertEqual(len(store.history("feiyue")), 2)


if __name__ == "__main__":
    unittest.main()
