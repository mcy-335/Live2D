"""配置、人设与对话记忆的读写。"""
import json
import os
import sqlite3
import time
from copy import deepcopy
from pathlib import Path
import key_store

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
DATA = ROOT / "data"
CONFIG_PATH = DATA / "config.json"
DB_PATH = DATA / "memory" / "chat.sqlite3"

DEFAULT_CONFIG = {
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "temperature": 0.9,
        "max_tokens": 600,
    },
    "gpt_sovits": {
        "enabled": True,
        "warm_mode": "auto",
        "endpoint": "http://127.0.0.1:9880",
        "ref_audio": "data/voice/gpt_sovits/reference_003.wav",
        "prompt_text": "孩子们在做什么？算了，由他们去吧。",
        "prompt_lang": "zh",
        "text_lang": "zh",
        "text_split_method": "cut5",
        "speed_factor": 1.0,
        "top_k": 15,
        "top_p": 1.0,
        "temperature": 1.0,
        "repetition_penalty": 1.35,
        "startup_wait": 150,
    },
    "files": {"character": "data/characters/feiyue/character.json"},
}


def _merge(base, override):
    out = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config():
    raw = {}
    if CONFIG_PATH.exists():
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        if raw.get("deepseek", {}).get("api_key"):
            key_store.migrate(CONFIG_PATH)
            raw["deepseek"].pop("api_key", None)
    cfg = _merge(DEFAULT_CONFIG, raw)
    cfg["deepseek"]["api_key"] = os.environ.get("DEEPSEEK_API_KEY", "").strip() or key_store.read_key()
    return cfg


def save_config(cfg, new_key=None):
    # Only an explicitly submitted replacement can change the stored key.
    clean = deepcopy(cfg)
    clean["deepseek"].pop("api_key", None)
    encoded = json.dumps(clean, ensure_ascii=False, indent=2).encode("utf-8")
    if new_key and new_key.strip():
        key_store.write_key(new_key)
    key_store.atomic_write(CONFIG_PATH, encoded)


def load_character(cfg=None):
    cfg = cfg or load_config()
    path = ROOT / cfg["files"]["character"]
    if not path.exists():
        raise FileNotFoundError(f"找不到人设文件: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_character(character, cfg=None):
    cfg = cfg or load_config()
    path = ROOT / cfg["files"]["character"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(character, ensure_ascii=False, indent=2), encoding="utf-8")


def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH))
    con.execute(
        "CREATE TABLE IF NOT EXISTS messages ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, character TEXT NOT NULL, "
        "role TEXT NOT NULL, content TEXT NOT NULL, ts REAL NOT NULL)"
    )
    return con


def add_message(character, role, content):
    add_messages(character, [(role, content)])


def add_messages(character, messages):
    con = _db()
    try:
        con.executemany(
            "INSERT INTO messages(character, role, content, ts) VALUES(?,?,?,?)",
            [(character, role, content, time.time()) for role, content in messages],
        )
        con.commit()
    finally:
        con.close()


def history(character, limit=16):
    con = _db()
    try:
        rows = con.execute(
            "SELECT role, content FROM messages WHERE character=? ORDER BY id DESC LIMIT ?",
            (character, int(limit)),
        ).fetchall()
    finally:
        con.close()
    return [{"role": r, "content": c} for r, c in reversed(rows)]


def clear_history(character):
    con = _db()
    try:
        con.execute("DELETE FROM messages WHERE character=?", (character,))
        con.commit()
    finally:
        con.close()
