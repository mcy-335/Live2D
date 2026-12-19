#!/usr/bin/env python3
"""多线程分块下载 GPT-SoVITS 所需模型（通过 hf-mirror）。"""
import concurrent.futures
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GPT = ROOT / ".gpt_sovits" / "GPT-SoVITS-main"
PM = GPT / "GPT_SoVITS" / "pretrained_models"
DL = ROOT / ".gpt_sovits" / "downloads"
UA = {"User-Agent": "Mozilla/5.0"}
HUB = "https://hf-mirror.com/lj1995/GPT-SoVITS/resolve/main/"
PRE = HUB

FILES = [
    ("chinese-hubert-base/config.json", PM / "chinese-hubert-base" / "config.json", 1449, HUB),
    ("chinese-hubert-base/preprocessor_config.json", PM / "chinese-hubert-base" / "preprocessor_config.json", 212, HUB),
    ("chinese-hubert-base/pytorch_model.bin", PM / "chinese-hubert-base" / "pytorch_model.bin", 188811417, HUB),
    ("chinese-roberta-wwm-ext-large/config.json", PM / "chinese-roberta-wwm-ext-large" / "config.json", 963, HUB),
    ("chinese-roberta-wwm-ext-large/tokenizer.json", PM / "chinese-roberta-wwm-ext-large" / "tokenizer.json", 268962, HUB),
    ("chinese-roberta-wwm-ext-large/pytorch_model.bin", PM / "chinese-roberta-wwm-ext-large" / "pytorch_model.bin", 651225145, HUB),
    ("s1v3.ckpt", PM / "s1v3.ckpt", 155284856, HUB),
    ("v2Pro/s2Gv2ProPlus.pth", PM / "v2Pro" / "s2Gv2ProPlus.pth", 200125741, HUB),
    ("v2Pro/s2Dv2ProPlus.pth", PM / "v2Pro" / "s2Dv2ProPlus.pth", 126432639, HUB),
    ("sv/pretrained_eres2netv2w24s4ep4.ckpt", PM / "sv" / "pretrained_eres2netv2w24s4ep4.ckpt", 107528697, HUB),
    ("G2PWModel.zip", DL / "G2PWModel.zip", 588856634,
     "https://hf-mirror.com/XXXXRT/GPT-SoVITS-Pretrained/resolve/main/"),
    ("open_jtalk_dic_utf_8-1.11.tar.gz", DL / "open_jtalk_dic_utf_8-1.11.tar.gz", 23646843,
     "https://hf-mirror.com/XXXXRT/GPT-SoVITS-Pretrained/resolve/main/"),
]

CHUNK = 16 * 1024 * 1024
WORKERS = 8


def fetch_chunk(url, start, end, part_path):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={**UA, "Range": f"bytes={start}-{end}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if len(data) != end - start + 1:
                raise IOError(f"short chunk {len(data)}")
            part_path.write_bytes(data)
            return
        except Exception as exc:
            if attempt == 3:
                raise
            print(f"retry {part_path.name}: {exc}", flush=True)


def download(url, dest, expected):
    if dest.exists() and dest.stat().st_size == expected:
        print("skip", dest.name, flush=True)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    ranges = []
    for start in range(0, expected, CHUNK):
        end = min(expected - 1, start + CHUNK - 1)
        part = dest.with_name(dest.name + f".part{start}")
        parts.append(part)
        ranges.append((start, end, part))
    print(f"downloading {dest.name} ({expected/1e6:.1f} MB, {len(parts)} parts)", flush=True)
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(lambda t: fetch_chunk(url, t[0], t[1], t[2]), ranges))
    tmp = dest.with_name(dest.name + ".tmp")
    with open(tmp, "wb") as out:
        for part in parts:
            out.write(part.read_bytes())
            part.unlink()
    os.replace(tmp, dest)
    print("done", dest.name, dest.stat().st_size, flush=True)


def main():
    for name, dest, size, base in FILES:
        download(base + name, dest, size)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
