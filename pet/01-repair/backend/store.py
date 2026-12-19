"""配置、人设与对话记忆的读写。"""
import json
import os
import sqlite3
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
DATA = ROOT / "data"
CONFIG_PATH = DATA / "config.json"
DB_PATH = DATA / "memory" / "chat.sqlite3"

DEFAULT_CONFIG = {
    "deepseek": {
        "api_key": "",
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "temperature": 0.9,
        "max_tokens": 600,
    },
    "gpt_sovits": {
        "enabled": True,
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
        "startup_wait": 60,
    },
    "files": {"character": "data/characters/feiyue/character.json"},
}


def _merge(base, override):
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config():
    raw = {}
    if CONFIG_PATH.exists():
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
    cfg = _merge(DEFAULT_CONFIG, raw)
    env_key = os.environ.get("DEEPSEEK_API_KEY")
    if env_key:
        cfg["deepseek"]["api_key"] = env_key
    return cfg


def save_config(cfg):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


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
    con = _db()
    try:
        con.execute(
            "INSERT INTO messages(character, role, content, ts) VALUES(?,?,?,?)",
            (character, role, content, time.time()),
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
