"""角色配置与切换的离线测试。"""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import store


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        data = root / "data"
        original = data / "characters" / "feiyue"
        original.mkdir(parents=True)
        (original / "character.json").write_text('{"id":"feiyue"}', encoding="utf-8")
        folder = data / "characters" / "test"
        folder.mkdir(parents=True)
        model = root / "public" / "characters" / "test"
        model.mkdir(parents=True)
        (model / "model.model3.json").write_text("{}", encoding="utf-8")
        (folder / "character.json").write_text('{"id":"test","name":"测试"}', encoding="utf-8")
        (root / "ref.wav").touch()
        (root / "voice.pth").touch()
        (folder / "profile.json").write_text(json.dumps({"name": "测试", "voice": {
            "ref_audio": "ref.wav", "sovits_weights_path": "voice.pth", "prompt_text": "测试句"
        }}, ensure_ascii=False), encoding="utf-8")
        for name, value in (("ROOT", root), ("DATA", data), ("CONFIG_PATH", data / "config.json"),
                            ("DB_PATH", data / "test.sqlite3")):
            p = patch.object(store, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(store.key_store, "read_key", return_value="")
        p.start()
        self.addCleanup(p.stop)

    def test_switch_and_save_preserve_original_voice(self):
        self.assertEqual([p["id"] for p in store.list_profiles()], ["feiyue", "test"])
        store.select_profile("test")
        cfg = store.load_config()
        self.assertEqual(store.load_character(cfg)["id"], "test")
        self.assertEqual(cfg["gpt_sovits"]["ref_audio"], "ref.wav")
        cfg["gpt_sovits"]["warm_mode"] = "on_demand"
        store.save_config(cfg)
        store.select_profile("feiyue")
        cfg = store.load_config()
        self.assertEqual(store.load_character(cfg)["id"], "feiyue")
        self.assertIn("reference_003", cfg["gpt_sovits"]["ref_audio"])
        self.assertEqual(cfg["gpt_sovits"]["warm_mode"], "on_demand")
        self.assertNotIn("sovits_weights_path", cfg["gpt_sovits"])

    def test_invalid_and_incomplete_profiles_are_rejected(self):
        with self.assertRaises(ValueError):
            store.get_profile("../test")
        (store.ROOT / "voice.pth").unlink()
        with self.assertRaises(ValueError):
            store.get_profile("test")
        self.assertEqual([p["id"] for p in store.list_profiles()], ["feiyue"])

    def test_history_and_clear_stay_with_each_character_even_when_sharing(self):
        def scope(cid):
            store.select_profile(cid)
            cfg = store.load_config()
            cfg["deepseek"]["share_history"] = True
            return store.providers.memory_scope(cfg, store.load_character(cfg)["id"])

        first, original = scope("feiyue")
        store.add_message(first, "user", "first")
        second, other = scope("test")
        self.assertEqual(store.history(other), [])
        store.add_message(second, "user", "second")
        self.assertEqual(store.history(original), [{"role": "user", "content": "first"}])
        store.clear_history("test")
        self.assertEqual(store.history(other), [])
        self.assertEqual(store.history(scope("feiyue")[1]), [{"role": "user", "content": "first"}])
