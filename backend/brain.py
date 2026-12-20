"""多平台对话与人设提示词。"""
import json
import re
import chat_time
import http_clients
import providers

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
    r"[\[【［]\s*(?:emotion|情绪|心情)\s*[=＝:：]\s*([A-Za-z_\u4e00-\u9fff]+|soft[ -]smile)\s*[\]】］]",
    re.IGNORECASE,
)
# Some models shorten [emotion=neutral] to [neutral]. Only accept known
# emotions at the start, so bracketed terms and quotations remain dialogue.
_SHORT_TAG = re.compile(r"^\s*[\[【［]\s*([A-Za-z_\u4e00-\u9fff]+|soft[ -]smile)\s*[\]】］]", re.I)
_PARTIAL_TAG = re.compile(r"[\[【［]([^\]】］\n]*)\Z")

# Keep dialogue quoted by the speaker intact, including an unfinished quote
# while streaming. Only trim particles at a clear speech boundary.
_PARTICLES = re.compile(
    r'(?P<keep>“[^”]*(?:”|$)|「[^」]*(?:」|$)|『[^』]*(?:』|$)|‘[^’]*(?:’|$)|"[^"]*(?:"|$)|唢呐|吟哦|咿呀)'
    r'|(?:^|(?<=[。！？!?\n]))(?:[ \t]*(?:嗯哼|哎呀|[哦噢嗯唔呃啊呀诶欸]+)(?:[\s，,。.!！?？…、~～]+|$))+'
    r'|(?<=[\u3400-\u9fff])[哦噢啊呀哟呐]+(?=[\s，,。.!！?？…、；;~～]|$)[~～]*'
)


def _restrained_line(text):
    return _PARTICLES.sub(lambda m: m.group("keep") or "", text).strip()


class BrainError(Exception):
    pass


def system_prompt(character):
    name = character.get("name", "桌宠")
    base = (character.get("system_prompt") or "").strip()
    rules = (
        f"\n\n你正在以「{name}」的身份和对方交谈，遵循上述关系设定。\n"
        "1. 用第一人称，保持角色本人的语气和措辞。日常回复一般 1~3 句，"
        "不超过 80 个汉字。对方明确要求详细解释时可以展开。\n"
        "2. 每次回复的第一行必须是情绪标签，格式严格为 [emotion=xxx]，"
        "xxx 只能取：neutral, happy, sad, angry, surprised, focused, soft_smile, wink。\n"
        "3. 情绪标签后换行再写台词。不要写括号里的动作或旁白，"
        "不要用 Markdown 列表、加粗、标题或代码块。"
    )
    return (base + rules).strip()


def _emotion_name(label):
    return EMOTION_ALIASES.get(label.strip().lower().replace("-", "_").replace(" ", "_"))


def _split_emotion(content):
    match = TAG_RE.search(content)
    emotion = None
    if match:
        emotion = _emotion_name(match[1])
        content = TAG_RE.sub("", content)
    while short := _SHORT_TAG.match(content):
        name = _emotion_name(short[1])
        if not name:
            break
        emotion = emotion or name
        content = content[short.end():]
    return emotion or "neutral", content.strip()


def clean_history(rows):
    """Hide old leaked tags from history and model context without changing saved rows."""
    cleaned = []
    for row in rows:
        if row.get("role") == "assistant" and row.get("content"):
            _, text = _split_emotion(row["content"])
            if not text:
                continue
            row = {**row, "content": text}
        cleaned.append(row)
    return cleaned


def parse_reply(content):
    """从模型输出中拆出情绪标签与纯台词。"""
    emotion, text = _split_emotion(content or "")
    text = re.sub(r"[*_`]+", "", text)
    text = re.sub(r"^\s*#+\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{2,}", "\n", text).strip()
    return emotion, text


def _request(cfg, character, text, history_rows, stream):
    try:
        provider = providers.active(cfg)
        settings = cfg[provider]
        url = providers.url(provider, settings)
        model = providers.model_id(provider, settings["model"])
    except ValueError as exc:
        raise BrainError(str(exc)) from exc
    key = (settings.get("api_key") or "").strip()
    if not key and provider != "ollama":
        return provider, url, {}, None

    messages = [{"role": "system", "content": system_prompt(character)}]
    history_times = []
    limit = int(character.get("history_limit", 16))
    for row in clean_history(history_rows[-limit:] if limit > 0 else []):
        role, content = row.get("role"), row.get("content")
        if role == "assistant" and content and character.get("restrained_speech"):
            # Don't teach the model its old verbal tics. Never rewrite the DB.
            content = _restrained_line(content)
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
            history_times.append(row.get("ts"))
    messages[0]["content"] += "\n\n" + chat_time.context(history_times)
    messages.append({"role": "user", "content": text})

    temperature = float(character.get("temperature", settings.get("temperature", 0.9)))
    maximum = int(settings.get("max_tokens", 600))
    payload = {"model": model, "messages": messages, "stream": stream}
    headers = {"Content-Type": "application/json"}
    if provider == "ollama":
        payload["options"] = {"temperature": temperature, "num_predict": maximum}
        if model.startswith(("qwen3", "deepseek-r1")):
            payload["think"] = False
    else:
        headers["Authorization"] = f"Bearer {key}"
        payload.update(temperature=temperature, max_tokens=maximum)
        # Keep roleplay responsive. Do not add vendor-specific flags to other models.
        if (provider == "deepseek" and model in ("deepseek-flash", "deepseek-v4-pro", "deepseek-v4-flash")
                or provider == "doubao" and model == "doubao-seed-character-260628"):
            payload["thinking"] = {"type": "disabled"}
        if provider == "qwen" and model == "qwen-plus":
            payload["enable_thinking"] = False
    return provider, url, headers, payload


def _failure(name, status):
    advice = {
        400: "请检查模型 ID 和参数",
        401: "请检查该平台的 API Key",
        402: "请检查账户余额",
        403: "请检查模型权限或业务空间",
        404: "请检查模型或接入点 ID",
        429: "请检查额度或稍后重试",
    }
    return BrainError(f"{name} 返回 {status}，{advice.get(status, '请稍后重试')}")


async def _stream_content(response, local):
    """Normalize OpenAI SSE and Ollama NDJSON. Skip internal reasoning and usage."""
    async for line in response.aiter_lines():
        if not local and not line.startswith("data:"):
            continue
        data = (line if local else line[5:]).strip()
        if not data:
            continue
        if data == "[DONE]":
            return
        event = json.loads(data)
        if event.get("error"):
            raise BrainError("模型返回错误，请检查当前平台配置")
        if local:
            delta = (event.get("message") or {}).get("content")
            if delta:
                yield delta
            if event.get("done"):
                return
            continue
        if not event.get("choices"):
            continue
        choice = event["choices"][0]
        delta = (choice.get("delta") or {}).get("content")
        if delta:
            yield delta
        if choice.get("finish_reason"):
            if choice["finish_reason"] not in ("stop", "length"):
                raise BrainError("模型未完成回复")
            return
    raise BrainError("模型回复连接中断")


async def _generate(cfg, character, text, history_rows, stream):
    provider, url, headers, payload = _request(cfg, character, text, history_rows, stream)
    name = providers.CATALOG[provider]["name"]
    if payload is None:
        yield f"[emotion=neutral]\n请先在设置中填写{name}的 API Key。"
        return
    local = provider == "ollama"
    try:
        client = await (http_clients.local if local else http_clients.cloud).get()
        async with client.stream("POST", url, headers=headers, json=payload) as response:
            if not 200 <= response.status_code < 300:
                if local and response.status_code == 404:
                    raise BrainError("Ollama 找不到这个模型，请检查已安装的模型名称")
                raise _failure(name, response.status_code)
            content_type = response.headers.get("content-type", "")
            if not stream or (not local and "application/json" in content_type):
                data = json.loads(await response.aread())
                message = data["message"] if local else data["choices"][0]["message"]
                if not message.get("content"):
                    raise BrainError("模型没有返回台词，请检查模型配置")
                yield message["content"]
                return
            received = False
            async for delta in _stream_content(response, local):
                received = True
                yield delta
            if not received:
                raise BrainError("模型没有返回台词，请检查模型配置")
    except BrainError:
        raise
    except Exception as exc:
        if local:
            raise BrainError("无法读取本机模型回复，请检查 Ollama 是否正在运行") from exc
        raise BrainError(f"{name} 请求失败，请检查网络或模型配置") from exc


async def chat(cfg, character, text, history_rows):
    content = "".join([s async for s in _generate(cfg, character, text, history_rows, False)])
    provider = providers.active(cfg)
    return content, {"mock": provider != "ollama" and not cfg[provider].get("api_key")}


def stream_chat(cfg, character, text, history_rows):
    return _generate(cfg, character, text, history_rows, True)


def visible_reply(content, final=False, *, character=None):
    # Hold incomplete bracketed tags even when split across many SSE events.
    partial = _PARTIAL_TAG.search(content)
    if partial:
        label = partial[1].strip().lower()
        before = content[:partial.start()]
        if (not final or label.startswith(("emotion", "情绪", "心情"))
                or (not before.strip() and _emotion_name(label))):
            content = before
    emotion, text = parse_reply(content)
    if character and character.get("restrained_speech"):
        text = _restrained_line(text)
    if final and not text:
        text = "我在听。"
    return emotion, text
