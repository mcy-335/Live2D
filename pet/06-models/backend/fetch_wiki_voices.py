#!/usr/bin/env python3
"""下载 BWiki 阿蕾奇诺中文语音与文本，供 GPT-SoVITS 参考/训练使用（仅个人用途）。"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
META = ROOT / "data" / "voice" / "gpt_sovits" / "wiki_voice_meta.json"
OUT = ROOT / "data" / "voice" / "gpt_sovits" / "raw_zh"
OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def get(url, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def list_images(prefix):
    mapping = {}
    cont = None
    for _ in range(10):
        q = {
            "action": "query", "list": "allimages", "aiprefix": prefix,
            "ailimit": "500", "aiprop": "url", "format": "json",
        }
        if cont:
            q["aicontinue"] = cont
        data = json.loads(get("https://wiki.biligame.com/ys/api.php?" + urllib.parse.urlencode(q)))
        for im in data.get("query", {}).get("allimages", []):
            mapping[im["name"]] = im.get("url", "")
        cont = data.get("continue", {}).get("aicontinue")
        if not cont:
            break
    return mapping


def safe(name):
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    return name[:80]


def main():
    entries = json.loads(META.read_text(encoding="utf-8"))["entries"]
    images = list_images("阿蕾奇诺_")
    print("wiki images:", len(images), flush=True)
    results = []
    for i, e in enumerate(entries, 1):
        f = e.get("file") or ""
        if not f.startswith("player1-"):
            continue
        base = f.split("-", 1)[1]
        mp3 = base + ".mp3"
        url = images.get(mp3)
        if not url:
            print("MISSING", mp3, flush=True)
            continue
        dest = OUT / ("%03d_%s.mp3" % (i, safe(e.get("type") or base)))
        if not dest.exists() or dest.stat().st_size < 1000:
            try:
                raw = get(url, timeout=90)
                dest.write_bytes(raw)
            except Exception as exc:
                print("FAIL", mp3, exc, flush=True)
                continue
            time.sleep(0.15)
        results.append({
            "index": i, "type": e.get("type"), "text": e.get("text"),
            "wiki_file": mp3, "local": dest.name, "url": url,
            "bytes": dest.stat().st_size,
        })
    (OUT / "metadata.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("downloaded:", len(results), "files, total bytes:", sum(r["bytes"] for r in results), flush=True)


if __name__ == "__main__":
    main()
