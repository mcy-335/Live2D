"""Supported chat providers. User-entered model IDs never select a network host."""
import re


CATALOG = {
    "deepseek": {
        "name": "DeepSeek",
        "models": {
            "deepseek-flash": "Flash · 日常对话",
            "deepseek-v4-pro": "V4 Pro · 复杂问题",
            "deepseek-chat": "Chat · 原有配置",
        },
    },
    "qwen": {
        "name": "千问 · 阿里云百炼",
        "models": {
            "qwen-plus-character": "Plus Character · 角色陪伴",
            "qwen-flash-character": "Flash Character · 轻量陪伴",
            "qwen-plus": "Plus · 综合问答",
        },
    },
    "doubao": {
        "name": "豆包 · 火山方舟",
        "models": {
            "doubao-seed-character-260628": "Seed Character · 角色陪伴",
            "doubao-seed-character-251128": "Seed Character · 251128",
        },
    },
    "ollama": {
        "name": "Ollama · 本机",
        "models": {"qwen3.5:4b": "Qwen 3.5 4B · 本机运行"},
    },
}
ENV_KEYS = {"deepseek": "DEEPSEEK_API_KEY", "qwen": "DASHSCOPE_API_KEY", "doubao": "ARK_API_KEY"}
DEEPSEEK_BASE = "https://api.deepseek.com"


def active(cfg):
    provider = cfg.get("active_provider", "deepseek")
    if provider not in CATALOG:
        raise ValueError("未知对话平台，请在设置中重新选择")
    return provider


def model_id(provider, value):
    model = value.strip()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}", model) or "://" in model:
        raise ValueError("请填写有效的模型 ID")
    if model.lower().startswith(("sk-", "bearer-")):
        raise ValueError("请将密钥填入 API Key 栏")
    if provider == "ollama" and model.lower().endswith(("-cloud", ":cloud")):
        raise ValueError("本机模式请选择已安装的本地模型")
    return model


def url(provider, settings):
    if provider == "deepseek":
        if (settings.get("base_url") or DEEPSEEK_BASE).rstrip("/") != DEEPSEEK_BASE:
            raise ValueError("请使用 DeepSeek 官方接口")
        return DEEPSEEK_BASE + "/chat/completions"
    if provider == "qwen":
        workspace = (settings.get("workspace_id") or "").strip()
        if workspace and (workspace.lower().startswith("sk-") or
                          not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}", workspace)):
            raise ValueError("请填写百炼业务空间 ID，无需填写网址")
        host = f"{workspace}.cn-beijing.maas.aliyuncs.com" if workspace else "dashscope.aliyuncs.com"
        return f"https://{host}/compatible-mode/v1/chat/completions"
    if provider == "doubao":
        return "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
    if provider == "ollama":
        return "http://127.0.0.1:11434/api/chat"
    raise ValueError("未知对话平台")


def public_catalog(cfg):
    return {
        p: {**item, "model": cfg[p]["model"], "api_key_set": bool(cfg[p].get("api_key")),
            "custom_model": cfg[p].get("custom_model", ""),
            "share_history": bool(cfg[p].get("share_history")),
            "workspace_id": cfg[p].get("workspace_id", "") if p == "qwen" else ""}
        for p, item in CATALOG.items()
    }


def memory_id(cid, provider):
    # Keep existing DeepSeek conversations in their original SQLite namespace.
    return cid if provider == "deepseek" else f"{cid}::{provider}"


def memory_scope(cfg, cid):
    p = active(cfg)
    own = memory_id(cid, p)
    if cfg.get(p, {}).get("share_history"):
        return own, [memory_id(cid, key) for key in CATALOG]
    return own, [own]
