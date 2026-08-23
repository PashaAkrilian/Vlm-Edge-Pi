#!/usr/bin/env python3
"""
Konversi model HuggingFace ke format GGUF dengan berbagai level kuantisasi.

Level kuantisasi (metopen-design.md §6):
  - fp16   : baseline tanpa kuantisasi (kontrol)
  - q8_0   : 8-bit, hampir lossless
  - q5_km  : 5-bit K-quant medium
  - q4_km  : 4-bit K-quant medium (sweet spot untuk Pi)
  - q4_ks  : 4-bit K-quant small
  - q4_0   : 4-bit, paling agresif

Jalankan di kernel Kaggle CPU-only (tidak makan kuota GPU/TPU).

Cara pakai:
    python scripts/gguf/convert.py \\
        --model-path IDEA-Research/Rex-Omni \\
        --output-dir /tmp/gguf_output \\
        --levels q8_0 q5_km q4_km q4_ks q4_0
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

# llama.cpp quantization levels
# Format: (cli_name, description, expected_size_ratio)
QUANT_LEVELS = {
    "fp16":   ("F16",    "Float16 baseline (no quantization)", 1.0),
    "q8_0":   ("Q8_0",   "8-bit quantization, near-lossless", 0.55),
    "q5_km":  ("Q5_K_M", "5-bit K-quant medium", 0.38),
    "q4_km":  ("Q4_K_M", "4-bit K-quant medium (Pi sweet spot)", 0.30),
    "q4_ks":  ("Q4_K_S", "4-bit K-quant small", 0.28),
    "q4_0":   ("Q4_0",   "4-bit quantization, most aggressive", 0.26),
}

LLAMA_CPP_REPO = "https://github.com/ggerganov/llama.cpp.git"
LLAMA_CPP_DIR = "/tmp/llama.cpp"


def _run(cmd: str, cwd: str | None = None) -> subprocess.CompletedProcess:
    print(f"$ {cmd}", flush=True)
    return subprocess.run(cmd, shell=True, check=True, cwd=cwd)


def ensure_llama_cpp() -> None:
    """Clone + build llama.cpp kalau belum ada. Idempotent."""
    if os.path.exists(LLAMA_CPP_DIR) and os.path.exists(f"{LLAMA_CPP_DIR}/build/bin/quantize"):
        print("[convert] llama.cpp sudah ada, skip build")
        return

    print("[convert] Clone llama.cpp...")
    _run(f"git clone --depth 1 {LLAMA_CPP_REPO} {LLAMA_CPP_DIR}")

    print("[convert] Build llama.cpp (cmake + make)...")
    _run(f"cmake -B {LLAMA_CPP_DIR}/build -S {LLAMA_CPP_DIR} "
         f"-DLLAMA_NATIVE=ON -DGGML_NATIVE=ON", cwd=LLAMA_CPP_DIR)
    _run(f"cmake --build {LLAMA_CPP_DIR}/build --config Release -j$(nproc)", cwd=LLAMA_CPP_DIR)

    quantize_bin = f"{LLAMA_CPP_DIR}/build/bin/quantize"
    if not os.path.exists(quantize_bin):
        # Fallback: some builds put it elsewhere
        alt = f"{LLAMA_CPP_DIR}/build/bin/quantize"
        if not os.path.exists(alt):
            raise FileNotFoundError(f"quantize binary not found after build at {quantize_bin}")
    print("[convert] llama.cpp build selesai")


def download_model(model_path: str) -> str:
    """Download model dari HuggingFace, return path lokal."""
    from huggingface_hub import snapshot_download

    print(f"[convert] Download model: {model_path}")
    local_dir = snapshot_download(repo_id=model_path)
    print(f"[convert] Model tersimpan di: {local_dir}")
    return local_dir


def convert_to_gguf_fp16(model_dir: str, output_dir: str) -> str:
    """Konversi model HuggingFace ke GGUF FP16 (format dasar sebelum kuantisasi).

    Returns: path ke file GGUF FP16.
    """
    convert_script = f"{LLAMA_CPP_DIR}/convert_hf_to_gguf.py"
    output_path = os.path.join(output_dir, "model-fp16.gguf")

    if os.path.exists(output_path):
        print(f"[convert] FP16 GGUF sudah ada: {output_path}, skip")
        return output_path

    _run(f"python3 {convert_script} {model_dir} --outfile {output_path} --outtype f16")
    print(f"[convert] FP16 GGUF: {output_path}")
    return output_path


def quantize_gguf(fp16_path: str, output_dir: str, level: str) -> str:
    """Kuantisasi GGUF FP16 ke level tertentu.

    Returns: path ke file GGUF terkuantisasi.
    """
    if level not in QUANT_LEVELS:
        raise ValueError(f"Level '{level}' tidak dikenal. Pilihan: {list(QUANT_LEVELS.keys())}")

    cli_name, desc, _ = QUANT_LEVELS[level]

    if level == "fp16":
        return fp16_path  # fp16 = baseline, tidak perlu kuantisasi ulang

    output_path = os.path.join(output_dir, f"model-{level}.gguf")

    if os.path.exists(output_path):
        print(f"[convert] {level} sudah ada: {output_path}, skip")
        return output_path

    quantize_bin = f"{LLAMA_CPP_DIR}/build/bin/quantize"
    _run(f"{quantize_bin} {fp16_path} {output_path} {cli_name}")

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"[convert] {level} ({desc}): {output_path} ({size_mb:.1f} MB)")
    return output_path


def convert_mmproj(model_dir: str, output_dir: str) -> str | None:
    """Konversi mmproj (vision encoder projection) ke GGUF FP16.

    mmproj TIDAK dikuantisasi (lihat pemilihan-model-dan-teknik-kompresi.md §3:
    vision encoder tetap F16 supaya tidak rusak). Return path atau None jika
    tidak ditemukan.
    """
    # Check if model has mmproj
    mmproj_files = list(Path(model_dir).glob("*mmproj*"))
    if not mmproj_files:
        print("[convert] Tidak ada mmproj file, skip")
        return None

    convert_script = f"{LLAMA_CPP_DIR}/convert_hf_to_gguf.py"
    output_path = os.path.join(output_dir, "mmproj-f16.gguf")

    if os.path.exists(output_path):
        print(f"[convert] mmproj FP16 sudah ada: {output_path}, skip")
        return output_path

    try:
        _run(f"python3 {convert_script} {model_dir} --outfile {output_path} --outtype f16 "
             f"--mmproj")
    except subprocess.CalledProcessError:
        print("[convert] mmproj conversion gagal (mungkin model tidak punya mmproj terpisah)")
        return None

    print(f"[convert] mmproj FP16: {output_path}")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model-path", required=True, help="HuggingFace model ID atau path lokal")
    parser.add_argument("--output-dir", default="/tmp/gguf_output", help="Output directory untuk file GGUF")
    parser.add_argument("--levels", nargs="+", default=list(QUANT_LEVELS.keys()),
                        choices=list(QUANT_LEVELS.keys()),
                        help="Level kuantisasi (default: semua)")
    parser.add_argument("--skip-download", action="store_true",
                        help="Skip download (kalau model sudah ada di output-dir)")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Step 1: Build llama.cpp
    ensure_llama_cpp()

    # Step 2: Download model
    if args.skip_download and os.path.exists(args.model_path):
        model_dir = args.model_path
    else:
        model_dir = download_model(args.model_path)

    # Step 3: Convert ke FP16 GGUF
    fp16_path = convert_to_gguf_fp16(model_dir, args.output_dir)

    # Step 4: Kuantisasi ke semua level
    results = {}
    for level in args.levels:
        t0 = time.time()
        path = quantize_gguf(fp16_path, args.output_dir, level)
        elapsed = time.time() - t0
        size_mb = os.path.getsize(path) / (1024 * 1024) if os.path.exists(path) else 0
        results[level] = {"path": path, "size_mb": round(size_mb, 1), "elapsed_s": round(elapsed, 1)}

    # Step 5: Convert mmproj (opsional)
    mmproj_path = convert_mmproj(model_dir, args.output_dir)

    # Summary
    print("\n=== RINGKASAN KONVERSI ===")
    print(f"Model: {args.model_path}")
    print(f"Output: {args.output_dir}")
    print(f"mmproj: {mmproj_path or 'N/A'}")
    for level, info in results.items():
        print(f"  {level}: {info['size_mb']:.1f} MB ({info['elapsed_s']:.1f}s) -> {info['path']}")


if __name__ == "__main__":
    main()
