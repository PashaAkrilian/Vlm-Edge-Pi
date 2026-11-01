#!/usr/bin/env python3
"""Kernel Kaggle -- Fase C: evaluasi GGUF Q4_K_M tuned (C1-C4) di T4.

Input : dataset `nxtirfan/vlm-edge-gguf-rex-tuned-person` (model-q4_km.gguf +
        mmproj-q8_0.gguf), COCO val2017, TotalText, credentials.
Output: `nxtirfan/vlm-eval-results-fasec` (JSONL per tugas + registry).

Kode `scripts/` divendor inline oleh push.sh (repo privat; kernels push hanya
mengirim code_file). Tidak ada klaim gerbang merge: ini evaluasi deskriptif
model tuned person-only, bukan bukti ekuivalensi merge.
"""

from __future__ import annotations

import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

T0 = time.time()
VEND_B64: str = ""

REPO_URL = "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git"
REPO_BRANCH = os.environ.get("REPO_BRANCH", "afix/validitas-fase-a")
GGUF_DATASET = os.environ.get("GGUF_DATASET", "nxtirfan/vlm-edge-gguf-rex-tuned-person")
GGUF_FILES = os.environ.get("GGUF_FILES", "model-q4_km.gguf mmproj-q8_0.gguf").split()
RESULT_DATASET = os.environ.get("RESULT_DATASET", "nxtirfan/vlm-eval-results-fasec")
TIME_H = float(os.environ.get("TIME_BUDGET_HOURS", "10.5"))


def log(msg: str) -> None:
    print(f"[fase-c-eval {time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ── Auth ──
_kcfg = Path.home() / ".kaggle" / "kaggle.json"
if os.environ.get("KAGGLE_TOKEN"):
    _kcfg.parent.mkdir(parents=True, exist_ok=True)
    _kcfg.write_text(json.dumps({
        "username": os.environ.get("KAGGLE_USERNAME", ""),
        "key": os.environ["KAGGLE_TOKEN"],
    }))
elif not _kcfg.exists():
    for _p in [Path("/kaggle/input/vlm-edge-pi-credentials/credentials.json"),
               *Path("/kaggle/input").glob("*/vlm-edge-pi-credentials/credentials.json")]:
        if _p.is_file():
            _kcfg.parent.mkdir(parents=True, exist_ok=True)
            _kcfg.write_text(_p.read_text())
            log(f"kredensial dari {_p}")
            break

if not os.environ.get("GITHUB_TOKEN"):
    for _cp in [Path("/kaggle/input/vlm-edge-pi-credentials/credentials.json"),
                *Path("/kaggle/input").glob("*/vlm-edge-pi-credentials/credentials.json"),
                _kcfg]:
        if not _cp.is_file():
            continue
        try:
            _tok = json.loads(_cp.read_text()).get("GITHUB_TOKEN") or ""
        except Exception:
            _tok = ""
        if _tok:
            _ap = Path("/tmp/gh-askpass.sh")
            _ap.write_text('#!/bin/sh\ncase "$1" in *sername*) echo x-access-token;; '
                           '*) echo "$GH_TOK";; esac\n')
            _ap.chmod(0o700)
            os.environ.update(GITHUB_TOKEN=_tok, GH_TOK=_tok,
                              GIT_ASKPASS=str(_ap), GIT_TERMINAL_PROMPT="0")
            break

# ── Sumber kode ──
REPO_ROOT = None
if Path("/kaggle/src/scripts/eval/run_fase_c_matrix.py").is_file():
    REPO_ROOT = Path("/kaggle/src")
elif VEND_B64:
    tgt = Path("/tmp/vend")
    tgt.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(VEND_B64))) as zf:
        zf.extractall(tgt)
    if (tgt / "scripts/eval/run_fase_c_matrix.py").exists():
        REPO_ROOT = tgt
if REPO_ROOT is None:
    log("vendor kosong -- klone repo")
    subprocess.run(f"git clone --depth 1 -b {REPO_BRANCH} {REPO_URL} /tmp/repo",
                   shell=True, check=True, timeout=600)
    REPO_ROOT = Path("/tmp/repo")
log(f"kode: {REPO_ROOT}")

# ── Deps ──
subprocess.run(f"{sys.executable} -m pip install -q Pillow==10.4.0 psutil cmake",
               shell=True, check=True, timeout=900)

# ── llama-server (GPU) ──
sys.path.insert(0, str(REPO_ROOT / "scripts/gguf"))
import convert as gguf_convert  # noqa: E402

_err: list = []


def _build() -> None:
    try:
        gguf_convert.ensure_llama_cpp(targets=("llama-server",), cuda=True)
    except Exception as e:  # noqa: BLE001
        _err.append(e)


_th = threading.Thread(target=_build, daemon=True)
_th.start()
_th.join(3600)
if _th.is_alive():
    raise SystemExit("[fase-c-eval] build llama.cpp >3600s")
if _err:
    raise SystemExit(f"[fase-c-eval] build gagal: {_err[0]!r}")

# ── GGUF: mount dulu; unduh per-file bila tidak ada ──
GGUF_DIR = Path("/tmp/gguf_output")
_mounted = None
for _c in [Path("/kaggle/input/vlm-edge-gguf-rex-tuned-person"),
           *Path("/kaggle/input").glob("*/vlm-edge-gguf-rex-tuned-person")]:
    if (_c / "model-q4_km.gguf").is_file() and (_c / "mmproj-q8_0.gguf").is_file():
        _mounted = _c
        break
if _mounted:
    GGUF_DIR = _mounted
    log(f"GGUF dari mount {GGUF_DIR}")
else:
    GGUF_DIR.mkdir(parents=True, exist_ok=True)
    for _f in GGUF_FILES:
        subprocess.run(f"kaggle datasets download -d {GGUF_DATASET} -f {_f} "
                       f"-p {GGUF_DIR} --force -q", shell=True, check=True, timeout=3600)
    for _z in GGUF_DIR.glob("*.zip"):
        with zipfile.ZipFile(_z) as zf:
            zf.extractall(GGUF_DIR)
        _z.unlink()
    log(f"GGUF diunduh ke {GGUF_DIR}")

if not (GGUF_DIR / "model-q4_km.gguf").is_file():
    raise SystemExit(f"[fase-c-eval] model-q4_km.gguf tidak ada di {GGUF_DIR}")

# ── Runner ──
os.environ.setdefault("LLAMA_SERVER_NGL", "99")
os.environ.setdefault("LLAMA_SERVER_THREADS", "4")
os.environ.setdefault("LLAMA_SERVER_BIN", "/tmp/llama.cpp/build/bin/llama-server")

BUDGET = max(0.5, TIME_H - (time.time() - T0) / 3600 - 0.25)
OUT_DIR = REPO_ROOT / "scripts/eval/results/fase_c"
cmd = [sys.executable, str(REPO_ROOT / "scripts/eval/run_fase_c_matrix.py"),
       "--output-dir", str(OUT_DIR),
       "--gguf-dir", str(GGUF_DIR),
       "--time-budget-hours", f"{BUDGET}",
       "--n-samples", os.environ.get("N_SAMPLES", "500"),
       "--n-ocr", os.environ.get("N_OCR", "200"),
       "--kaggle-dataset", RESULT_DATASET]
if os.environ.get("ONLY_IDS"):
    cmd += ["--only", os.environ["ONLY_IDS"]]
if os.environ.get("FORCE_RETRY_IDS"):
    cmd += ["--force-retry", os.environ["FORCE_RETRY_IDS"]]
if os.environ.get("RESUME_INCOMPLETE", "1") not in ("0", "", "false", "False"):
    cmd += ["--resume-incomplete"]

log(f"setup {(time.time() - T0) / 60:.1f} mnt, budget eval {BUDGET:.2f} j")
log("$ " + " ".join(cmd))
subprocess.run(cmd, check=True)
