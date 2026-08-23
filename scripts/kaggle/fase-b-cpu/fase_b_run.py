#!/usr/bin/env python3
"""
Kaggle kernel: Fase B — Kompresi GGUF.

CPU-only untuk konversi (TIDAK makan kuota GPU/TPU).
GPU untuk evaluasi (opsional).

Cara push:
    ./scripts/kaggle/push.sh gpu scripts/kaggle/fase-b-gpu
    ./scripts/kaggle/push.sh cpu scripts/kaggle/fase-b-cpu
"""

import os
import subprocess
import sys

# Setup auth
if os.environ.get("KAGGLE_TOKEN"):
    os.makedirs(os.path.expanduser("~/.kaggle"), exist_ok=True)
    with open(os.path.expanduser("~/.kaggle/kaggle.json"), "w") as f:
        f.write(f'{{"username":"{os.environ.get("KAGGLE_USERNAME","")}",'
                f'"{key}":"{os.environ.get("KAGGLE_TOKEN","")}"}}')

# Clone repo
REPO_URL = "https://github.com/<YOUR_USERNAME>/Vlm-Edge-Pi.git"  # TODO: ganti
TOKEN = os.environ.get("GITHUB_TOKEN", "")
if TOKEN:
    REPO_URL = REPO_URL.replace("https://", f"https://{TOKEN}@")

subprocess.run(f"git clone --depth 1 {REPO_URL} /tmp/repo", shell=True, check=True)
sys.path.insert(0, "/tmp/repo")

# Install deps
subprocess.run(f"{sys.executable} -m pip install -q "
               "transformers accelerate huggingface_hub "
               "llama-cpp-python pillow", shell=True, check=True)

# Run Fase B
subprocess.run([
    sys.executable,
    "/tmp/repo/scripts/gguf/run_fase_b.py",
    "--model-path", "IDEA-Research/Rex-Omni",
    "--task", "detection",
    "--dataset", "coco",
    "--n-samples", "500",
    "--seed", "42",
    "--gguf-dir", "/tmp/gguf_output",
], check=True)
