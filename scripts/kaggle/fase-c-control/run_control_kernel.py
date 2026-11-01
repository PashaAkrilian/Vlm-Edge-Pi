#!/usr/bin/env python3
"""C-5 -- konversi KONTROL tanpa adapter (Rex-Omni base) untuk menjelaskan
selisih ukuran Q4_K_M: Fase C tuned 1.930 MB vs Fase B 2.10 GB.

CPU-only, tanpa kuota GPU. Jalankan di akun 3 (tidak butuh adapter/GGUF tuned).
Keluaran kecil `control_report.json` di /kaggle/working; tidak mengunggah dataset.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

T0 = time.time()
MODEL = "IDEA-Research/Rex-Omni"
REPO_URL = "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git"
REPO_BRANCH = "afix/validitas-fase-a"
REPO = Path("/kaggle/tmp/Vlm-Edge-Pi")
WORK = Path("/kaggle/tmp/gguf-control")
REPORT = Path("/kaggle/working/control_report.json")


def log(msg: str) -> None:
    print(f"[control {datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def creds() -> dict:
    for p in [Path("/kaggle/input/vlm-edge-pi-credentials/credentials.json"),
              *Path("/kaggle/input").glob("*/vlm-edge-pi-credentials/credentials.json"),
              *Path("/kaggle/input/datasets").glob("*/vlm-edge-pi-credentials/credentials.json"),
              *Path("/kaggle/input/datasets").glob("*/*/vlm-edge-pi-credentials/credentials.json")]:
        try:
            return json.loads(p.read_text())
        except Exception:
            continue
    return {}


def run(cmd: str) -> None:
    log(f"$ {cmd}")
    subprocess.run(cmd, shell=True, check=True)


cred = creds()
tok = cred.get("GITHUB_TOKEN", "")
if not REPO.exists():
    url = f"https://{tok}@github.com/PashaAkrilian/Vlm-Edge-Pi.git" if tok else REPO_URL
    run(f"git clone -q --depth 1 -b {REPO_BRANCH} {url} {REPO}")
run(f"git -C {REPO} log --oneline -1")

os.environ["HF_HOME"] = "/kaggle/tmp/hf"
os.environ["LLAMA_CPP_DIR"] = "/kaggle/tmp/llama.cpp"
run(f"{sys.executable} -m pip install -q transformers==4.51.3 sentencepiece protobuf "
    f"safetensors huggingface_hub numpy")
sys.path.insert(0, str(REPO / "scripts/gguf"))
import convert as c  # noqa: E402

WORK.mkdir(parents=True, exist_ok=True)
rep: dict = {"started": datetime.now(timezone.utc).isoformat(),
             "llama_cpp_ref": c.LLAMA_CPP_REF, "adapter": None, "steps": {}}


def step(name, fn):
    t = time.time()
    r = fn()
    rep["steps"][name] = round(time.time() - t, 1)
    REPORT.write_text(json.dumps(rep, indent=1))
    log(f"{name}: {rep['steps'][name]} s")
    return r


step("build_llama_quantize", lambda: c.ensure_llama_cpp())
base = step("download_model", lambda: c.download_model(MODEL))
fp16 = step("convert_fp16_verify_vocab", lambda: c.convert_to_gguf_fp16(base, str(WORK)))
q4 = step("quantize_q4_km", lambda: c.quantize_gguf(fp16, str(WORK), "q4_km"))
mm = step("mmproj_q8_0", lambda: c.convert_mmproj(base, str(WORK), "q8_0"))

names = [fp16, q4, mm]
rep["sizes_mb"] = {Path(p).name: round(os.path.getsize(p) / 1e6, 1) for p in names}
rep["total_seconds"] = round(time.time() - T0, 1)
REPORT.write_text(json.dumps(rep, indent=1))
log("HASIL: " + json.dumps(rep["sizes_mb"]))
