"""DeepSeek 对话与人设提示词。"""
import re
import httpx

EMOTION_ALIASES = {
    "neutral": "neutral", "calm": "neutral", "default": "neutral", "normal": "neutral",
    "平静": "neutral", "默认": "neutral", "一般": "neutral",
    "happy": "happy", "joy": "happy", "smile": "happy", "开心": "happy", "高兴": "happy", "欣喜": "happy",
    "sad": "sad", "sorrow": "sad", "低落": "sad", "难过": "sad", "伤心": "sad",
    "angry": "angry", "anger": "angry", "生气": "angry", "愤怒": "angry",
    "surprised": "surprised", "surprise": "surprised", "惊讶": "surprised", "吃惊": "surprised",
    "focused": "focused", "focus": "focused", "凝视": "focused", "认真": "focused",
    "soft_smile": "soft_smile", "softsmile": "soft_smile", "微笑": "soft_smile", "浅笑": "soft_smile",
    "wink": "wink", "眨眼": "wink", "眨单眼": "wink",
}

TAG_RE = re.compile(
    r"[\[【]\s*(?:emotion|情绪|心情)\s*[=:：]\s*([A-Za-z_\u4e00-\u9fff]+)\s*[\]】]",
    re.IGNORECASE,
)


class BrainError(Exception):
    pass


def system_prompt(character):
    name = character.get("name", "桌宠")
    base = (character.get("system_prompt") or "").strip()
    rules = (
        f"\n\n你正在以「{name}」的身份和主人对话。规则：\n"
        "1. 始终用第一人称，自然口语化，像真人在桌面上聊天。回复要简短，一般 1~3 句、"
        "不超过 80 个汉字；除非主人明确要求详细解释。\n"
        "2. 每次回复的第一行必须是情绪标签，格式严格为 [emotion=xxx]，"
        "xxx 只能取：neutral, happy, sad, angry, surprised, focused, soft_smile, wink。\n"
        "3. 情绪标签后换行再写台词。不要写括号里的动作或旁白，"
        "不要用 Markdown 列表、加粗、标题或代码块。"
    )
    return (base + rules).strip()


def parse_reply(content):
    """从模型输出中拆出情绪标签与纯台词。"""
    content = content or ""
    match = TAG_RE.search(content)
    emotion = "neutral"
    if match:
        raw = match.group(1).strip()
        emotion = EMOTION_ALIASES.get(raw.lower(), EMOTION_ALIASES.get(raw, "neutral"))
        content = TAG_RE.sub("", content, count=1)
    text = content.strip()
    text = re.sub(r"[*_`]+", "", text)
    text = re.sub(r"^\s*#+\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{2,}", "\n", text).strip()
    return emotion, text


async def chat(cfg, character, text, history_rows):
    ds = cfg["deepseek"]
    key = (ds.get("api_key") or "").strip()
    if not key:
        return (
            "[emotion=neutral]\n（我还没有接上大脑……请在设置里填入 DeepSeek API Key，"
            "然后再和我说话。）",
            {"mock": True},
        )

    messages = [{"role": "system", "content": system_prompt(character)}]
    for row in history_rows[-int(character.get("history_limit", 16)):]:
        role, content = row.get("role"), row.get("content")
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": text})

    payload = {
        "model": ds.get("model") or "deepseek-chat",
        "messages": messages,
        "temperature": float(character.get("temperature", ds.get("temperature", 0.9))),
        "max_tokens": int(ds.get("max_tokens", 600)),
        "stream": False,
    }
    if (ds.get("base_url") or "https://api.deepseek.com").rstrip("/") != "https://api.deepseek.com":
        raise BrainError("未向非官方接口发送 DeepSeek 密钥")
    url = "https://api.deepseek.com/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                url,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
            )
        if response.status_code >= 400:
            raise BrainError(f"DeepSeek 返回 HTTP {response.status_code}")
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return content, {"mock": False}
    except BrainError:
        raise
    except Exception as exc:
        raise BrainError(f"调用 DeepSeek 失败: {type(exc).__name__}")
