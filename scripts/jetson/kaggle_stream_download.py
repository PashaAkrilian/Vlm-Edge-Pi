"""Unduh satu berkas dari dataset Kaggle secara streaming ke disk.

Kaggle CLI memuat seluruh berkas ke RAM dan di-OOM-kill di Jetson Nano 4 GB.
Skrip ini menulis per potongan langsung ke disk. Kredensial dibaca dari
file kaggle.json tanpa dicetak.

Pakai:
  python3 scripts/jetson/kaggle_stream_download.py \
      --creds ~/.kaggle-nxtirfan/kaggle.json \
      --dataset nxtirfan/vlm-edge-gguf-rex-tuned-person \
      --file model-q4_km.gguf --out ~/deploy/gguf-tuned-person/model-q4_km.gguf
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.parse
import urllib.request

CHUNK = 4 * 1024 * 1024


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--creds", required=True)
    ap.add_argument("--dataset", required=True, help="owner/dataset")
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    with open(os.path.expanduser(a.creds)) as f:
        c = json.load(f)
    token = base64.b64encode(f"{c['username']}:{c['key']}".encode()).decode()

    owner, ds = a.dataset.split("/", 1)
    url = (f"https://www.kaggle.com/api/v1/datasets/download/{owner}/{ds}"
           f"?fileName={urllib.parse.quote(a.file)}")
    req = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})

    out = os.path.expanduser(a.out)
    part = out + ".part"
    done = 0
    with urllib.request.urlopen(req, timeout=120) as r, open(part, "wb") as w:
        total = int(r.headers.get("Content-Length") or 0)
        while True:
            buf = r.read(CHUNK)
            if not buf:
                break
            w.write(buf)
            done += len(buf)
            if total:
                print(f"\r{done / total * 100:6.2f}% {done} / {total}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    os.replace(part, out)
    print(f"OK {out} {done} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
