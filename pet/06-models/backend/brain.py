"""DeepSeek 对话与人设提示词。"""
import json
import re
import http_clients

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
        f"\n\n你正在以「{name}」的身份和对方交谈，遵循上述关系设定。\n"
        "1. 用第一人称，自然口语化。日常回复一般 1~3 句，"
        "不超过 80 个汉字。对方明确要求详细解释时可以展开。\n"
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
        content = TAG_RE.sub("", content)
    text = content.strip()
    text = re.sub(r"[*_`]+", "", text)
    text = re.sub(r"^\s*#+\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{2,}", "\n", text).strip()
    return emotion, text


MOCK_REPLY = ("[emotion=neutral]\n（我还没有接上大脑……请在设置里填入 DeepSeek API Key，"
              "然后再和我说话。）")
URL = "https://api.deepseek.com/chat/completions"


def _request(cfg, character, text, history_rows, stream):
    ds = cfg["deepseek"]
    key = (ds.get("api_key") or "").strip()
    if not key:
        return None, None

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
        "stream": stream,
    }
    if (ds.get("base_url") or "https://api.deepseek.com").rstrip("/") != "https://api.deepseek.com":
        raise BrainError("未向非官方接口发送 DeepSeek 密钥")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, payload


async def chat(cfg, character, text, history_rows):
    headers, payload = _request(cfg, character, text, history_rows, False)
    if not headers:
        return MOCK_REPLY, {"mock": True}
    try:
        client = await http_clients.cloud.get()
        response = await client.post(URL, headers=headers, json=payload)
        if response.status_code >= 400:
            raise BrainError(f"DeepSeek 返回 HTTP {response.status_code}")
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return content, {"mock": False}
    except BrainError:
        raise
    except Exception as exc:
        raise BrainError(f"调用 DeepSeek 失败: {type(exc).__name__}")


async def stream_chat(cfg, character, text, history_rows):
    """Only public content deltas. Never speak reasoning, usage or SSE comments."""
    headers, payload = _request(cfg, character, text, history_rows, True)
    if not headers:
        yield MOCK_REPLY
        return
    try:
        client = await http_clients.cloud.get()
        async with client.stream("POST", URL, headers=headers, json=payload) as response:
            if response.status_code >= 400:
                raise BrainError(f"DeepSeek 返回 HTTP {response.status_code}")
            if "application/json" in response.headers.get("content-type", ""):
                data = json.loads(await response.aread())
                yield data["choices"][0]["message"]["content"]
                return
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                if not data:
                    continue
                event = json.loads(data)
                if "error" in event:
                    raise BrainError("DeepSeek 回复中断")
                if not event.get("choices"):
                    continue
                choice = event["choices"][0]
                delta = (choice.get("delta") or {}).get("content")
                if delta:
                    yield delta
                if choice.get("finish_reason"):
                    if choice["finish_reason"] not in ("stop", "length"):
                        raise BrainError("DeepSeek 未完成回复")
                    return
            raise BrainError("DeepSeek 回复连接中断")
    except BrainError:
        raise
    except Exception as exc:
        raise BrainError(f"读取 DeepSeek 回复失败: {type(exc).__name__}") from exc


def visible_reply(content, final=False):
    # Hold incomplete bracketed tags even when split across many SSE events.
    partial = re.search(r"[\[【][^\]】\n]*$", content)
    if partial and (not final or re.match(r"[\[【]\s*(?:emotion|情绪|心情)", partial[0], re.I)):
        content = content[:partial.start()]
    return parse_reply(content)
