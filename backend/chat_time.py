"""给当前轮对话提供设备当地时间和最近记忆的时间线。"""
from datetime import datetime, timezone
from itertools import groupby
from time import time


def _elapsed(seconds):
    minutes = int(seconds // 60)
    if not minutes:
        return "不到1分钟"
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    return "".join(f"{n}{unit}" for n, unit in ((days, "天"), (hours, "小时"), (minutes, "分钟")) if n)


def _relative(days):
    return {0: "今天", 1: "昨天", 2: "前天"}.get(days, f"{days}天前")


def context(timestamps, *, zone=None):
    """按发送给模型的历史顺序计算。zone 留空时使用系统当地时区。"""
    now_ts = time()
    now = datetime.fromtimestamp(now_ts, timezone.utc).astimezone(zone)
    offset = now.strftime("%z")
    weekday = "一二三四五六日"[now.weekday()]
    lines = [
        f"用户设备当地时间为 {now:%Y年%m月%d日} 星期{weekday} {now:%H:%M:%S}"
        f"（UTC{offset[:3]}:{offset[3:]}）。"
    ]
    history = []
    for ts in timestamps:
        try:
            # 时钟回拨或记录损坏时，不能拿更早的一次对话冒充最近一次。
            past = datetime.fromtimestamp(ts, timezone.utc).astimezone(zone) if ts <= now_ts else None
        except (TypeError, ValueError, OverflowError, OSError):
            past = None
        history.append(past)

    if history and history[-1] is not None:
        last = history[-1]
        # 自然日按当地日历计算，实际时长用时间戳相减，跨午夜和夏令时也适用。
        days = (now.date() - last.date()).days
        lines.append(
            f"上次对话在 {last:%Y年%m月%d日 %H:%M:%S}（{_relative(days)}），"
            f"相隔{days}个自然日，实际过去{_elapsed(now_ts - timestamps[-1])}。"
        )
        # 同一天继续追问时，仍能分清哪几句来自前几天。
        dates = [dt.date() if dt else None for dt in history]
        if any(day and day != last.date() for day in dates):
            lines.append("历史消息按顺序编号，不含系统消息和本次输入。")
            for day, group in groupby(enumerate(dates, 1), key=lambda item: item[1]):
                if day is None:
                    continue
                indices = [index for index, _ in group]
                span = f"{indices[0]}至{indices[-1]}" if len(indices) > 1 else str(indices[0])
                lines.append(f"第{span}条在{day}（{_relative((now.date() - day).days)}）。")
    else:
        lines.append("没有可靠的上次对话时间，不要猜测间隔或断定是初次见面。")
    lines.append("用当地时间理解相对日期，区分跨日和满24小时。仅在相关时自然提及，不要例行报时。")
    return "\n".join(lines)
