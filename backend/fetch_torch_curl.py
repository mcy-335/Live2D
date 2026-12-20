#!/usr/bin/env python3
"""用 curl 并行分段下载 PyTorch 轮子（NJU 镜像有 302 跳转，curl 处理更稳）。"""
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DL = ROOT / ".gpt_sovits" / "downloads"
DL.mkdir(parents=True, exist_ok=True)
CHUNK = 32 * 1024 * 1024
WORKERS = 8
JOBS = [
    ("https://mirrors.nju.edu.cn/pytorch/whl/cu118/torch-2.7.1%2Bcu118-cp312-cp312-win_amd64.whl",
     DL / "torch-2.7.1+cu118-cp312-cp312-win_amd64.whl", 2817174610),
    ("https://mirrors.nju.edu.cn/pytorch/whl/cu118/torchaudio-2.7.1%2Bcu118-cp312-cp312-win_amd64.whl",
     DL / "torchaudio-2.7.1+cu118-cp312-cp312-win_amd64.whl", 4089965),
]


def fetch(url, start, end, part):
    want = end - start + 1
    for attempt in range(5):
        if part.exists() and part.stat().st_size == want:
            return
        cmd = ["curl.exe", "-L", "--retry", "3", "--retry-delay", "2", "-s",
               "-r", f"{start}-{end}", "-o", str(part), url]
        r = subprocess.run(cmd)
        if r.returncode == 0 and part.exists() and part.stat().st_size == want:
            return
        print(f"retry part {part.name} rc={r.returncode}", flush=True)
    raise RuntimeError(f"chunk failed {part}")


def download(url, dest, size):
    if dest.exists() and dest.stat().st_size == size:
        print("skip", dest.name, flush=True)
        return
    if dest.exists():
        dest.unlink()
    ranges = [(s, min(size - 1, s + CHUNK - 1)) for s in range(0, size, CHUNK)]
    parts = [dest.with_name(dest.name + f".part{s}") for s, _ in ranges]
    print(f"downloading {dest.name} {size/1e6:.1f}MB {len(ranges)} parts", flush=True)
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
        futs = [ex.submit(fetch, url, s, e, dest.with_name(dest.name + f".part{s}"))
                for s, e in ranges]
        for i, f in enumerate(concurrent.futures.as_completed(futs), 1):
            f.result()
            if i % 8 == 0:
                print(f"  {i}/{len(ranges)} parts", flush=True)
    tmp = dest.with_name(dest.name + ".tmp")
    with open(tmp, "wb") as out:
        for p in parts:
            with open(p, "rb") as f:
                while True:
                    b = f.read(4 * 1024 * 1024)
                    if not b:
                        break
                    out.write(b)
            p.unlink()
    os.replace(tmp, dest)
    print("done", dest.name, dest.stat().st_size, flush=True)


if __name__ == "__main__":
    for j in JOBS:
        download(*j)
    print("ALL DONE", flush=True)
