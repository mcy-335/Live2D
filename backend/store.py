"""配置、人设与对话记忆的读写。"""
import json
import os
import sqlite3
import time
from copy import deepcopy
from pathlib import Path
import key_store
import providers

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
DATA = ROOT / "data"
CONFIG_PATH = DATA / "config.json"
DB_PATH = DATA / "memory" / "chat.sqlite3"

DEFAULT_CONFIG = {
    "active_provider": "deepseek",
    "deepseek": {
        "base_url": providers.DEEPSEEK_BASE,
        "model": "deepseek-flash",
        "temperature": 0.9,
        "max_tokens": 600,
    },
    "qwen": {"model": "qwen-plus-character", "workspace_id": ""},
    "doubao": {"model": "doubao-seed-character-260628"},
    "ollama": {"model": "qwen3.5:4b"},
    "gpt_sovits": {
        "enabled": False,  # 公开版不附带参考音频和音色权重。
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
    for provider, env in providers.ENV_KEYS.items():
        cfg[provider]["api_key"] = os.environ.get(env, "").strip() or key_store.read_key(provider)
    profile = get_profile(cfg.get("active_character", "feiyue"))
    if profile["id"] != "feiyue":
        cfg["files"]["character"] = profile["character"]
        cfg["gpt_sovits"].update(profile.get("voice", {}))
    return cfg


def save_config(cfg, new_key=None):
    # Only an explicitly submitted replacement can change the stored key.
    clean = deepcopy(cfg)
    for provider in providers.CATALOG:
        clean[provider].pop("api_key", None)
    if clean.get("active_character", "feiyue") != "feiyue":
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")) if CONFIG_PATH.exists() else {}
        base = _merge(DEFAULT_CONFIG, raw)
        warm_mode = clean["gpt_sovits"].get("warm_mode", "auto")
        clean["gpt_sovits"] = base["gpt_sovits"]
        clean["gpt_sovits"]["warm_mode"] = warm_mode
        clean["files"] = base["files"]
    encoded = json.dumps(clean, ensure_ascii=False, indent=2).encode("utf-8")
    if new_key and new_key.strip():
        key_store.write_key(new_key, providers.active(cfg))
    key_store.atomic_write(CONFIG_PATH, encoded)


def get_profile(character_id):
    if character_id == "feiyue":
        return {"id": "feiyue", "name": "阿蕾奇诺", "model_url": "/model/model.model3.json"}
    if not isinstance(character_id, str) or not character_id or any(
            c not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for c in character_id):
        raise ValueError("角色编号无效")
    folder = DATA / "characters" / character_id
    manifest = json.loads((folder / "profile.json").read_text(encoding="utf-8"))
    model = manifest.get("model", "model.model3.json")
    model_dir = (ROOT / "public" / "characters" / character_id).resolve()
    model_path = (model_dir / model).resolve()
    if not model_path.is_relative_to(model_dir) or not model_path.is_file() or not model.endswith(".model3.json"):
        raise ValueError("角色模型文件不存在或路径无效")
    if not (folder / "character.json").is_file():
        raise ValueError("缺少角色人设")
    character = json.loads((folder / "character.json").read_text(encoding="utf-8"))
    if character.get("id") != character_id:
        raise ValueError("人设编号须与角色目录一致")
    voice = manifest.get("voice", {})
    allowed = {"enabled", "ref_audio", "prompt_text", "prompt_lang", "text_lang", "speed_factor",
               "sovits_weights_path", "gpt_weights_path"}
    if not isinstance(voice, dict) or set(voice) - allowed:
        raise ValueError("语音配置字段无效")
    if voice.get("enabled", True):
        for key in ("ref_audio", "sovits_weights_path", "gpt_weights_path"):
            if key == "gpt_weights_path" and not voice.get(key):
                continue
            value = voice.get(key, "")
            if not value or not (ROOT / value).is_file():
                raise ValueError(f"缺少语音文件 {key}")
    return {"id": character_id, "name": manifest.get("name", character_id),
            "model_url": "/characters/" + character_id + "/" + model.replace("\\", "/"),
            "character": f"data/characters/{character_id}/character.json",
            "voice": {"enabled": True, "prompt_text": "", "gpt_weights_path": "", **voice}}


def list_profiles():
    profiles = [get_profile("feiyue")]
    folder = DATA / "characters"
    if folder.exists():
        for path in sorted(folder.glob("*/profile.json")):
            try:
                profiles.append(get_profile(path.parent.name))
            except (ValueError, OSError, TypeError):
                continue
    return profiles


def select_profile(character_id):
    get_profile(character_id)
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")) if CONFIG_PATH.exists() else {}
    raw["active_character"] = character_id
    key_store.atomic_write(CONFIG_PATH, json.dumps(raw, ensure_ascii=False, indent=2).encode("utf-8"))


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


def history(characters, limit=16, *, include_time=False):
    if isinstance(characters, str):
        characters = [characters]
    placeholders = ",".join("?" for _ in characters)
    con = _db()
    try:
        rows = con.execute(
            f"SELECT role, content, ts FROM messages WHERE character IN ({placeholders}) ORDER BY id DESC LIMIT ?",
            (*characters, int(limit)),
        ).fetchall()
    finally:
        con.close()
    if include_time:
        return [{"role": r, "content": c, "ts": ts} for r, c, ts in reversed(rows)]
    return [{"role": r, "content": c} for r, c, _ in reversed(rows)]


def clear_history(character):
    con = _db()
    try:
        con.executemany("DELETE FROM messages WHERE character=?",
                        [(providers.memory_id(character, p),) for p in providers.CATALOG])
        con.commit()
    finally:
        con.close()
