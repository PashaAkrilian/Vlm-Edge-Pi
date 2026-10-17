#!/usr/bin/env python3
"""
Konversi model HuggingFace ke format GGUF dengan berbagai level kuantisasi.

Level kuantisasi (desain-penelitian.md §6):
  - fp16   : baseline tanpa kuantisasi (kontrol)
  - q8_0   : 8-bit, hampir lossless
  - q5_km  : 5-bit K-quant medium
  - q4_km  : 4-bit K-quant medium (sweet spot untuk Pi)
  - q4_ks  : 4-bit K-quant small
  - q4_0   : 4-bit, paling agresif

Jalankan di kernel Kaggle CPU-only (tidak makan kuota GPU/TPU).

[DITULIS ULANG 2026-10-06 setelah audit kesiapan Fase B -- versi lama tidak pernah dijalankan dan punya 3 cacat NYATA]:
  1. Konverter llama.cpp asli GAGAL pada Rex-Omni: `AutoTokenizer` cepat menggeser ID token koordinat (Rex-Omni memakai ulang
     1000 ID BPE utk <0>..<999>) -> AssertionError. Kini lewat peluncur `convert_slow_tokenizer.py` (tokenizer lambat), dan
     hasilnya DIVERIFIKASI (verify_gguf_vocab) -- bukan diasumsikan.
  2. Biner kuantisasi bernama `llama-quantize` (bukan `quantize`) di llama.cpp terbaru -> versi lama melempar FileNotFoundError.
  3. `convert_mmproj` mencari berkas `*mmproj*` di folder HF (tidak ada) lalu diam-diam return None -> model teks tanpa encoder
     visual (kegagalan senyap). Kini mmproj SELALU dikonversi (`--mmproj`) dan gagal KERAS bila bermasalah; level f16|q8_0
     (B29-B32 menguji mmproj Q8_0).
  llama.cpp dipin ke commit yang diuji (LLAMA_CPP_REF) supaya hasil konversi dapat direproduksi.

Cara pakai:
    python scripts/gguf/convert.py \\
        --model-path IDEA-Research/Rex-Omni \\
        --output-dir /tmp/gguf_output \\
        --levels q8_0 q5_km q4_km q4_ks q4_0 --mmproj-levels f16 q8_0
"""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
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
MMPROJ_LEVELS = ("f16", "q8_0")          # --outtype konverter utk mmproj

LLAMA_CPP_REPO = "https://github.com/ggml-org/llama.cpp.git"
# Commit yang DIUJI (2026-10-06): konverter + peluncur tokenizer lambat menghasilkan vocab Rex-Omni yang benar.
LLAMA_CPP_REF = os.environ.get("LLAMA_CPP_REF", "d89651a7b205c03c4a0b13cd0646d400dc929f79")
LLAMA_CPP_DIR = os.environ.get("LLAMA_CPP_DIR", "/tmp/llama.cpp")
LAUNCHER = Path(__file__).resolve().parent / "convert_slow_tokenizer.py"

# ID token Rex-Omni di embedding model (config vocab_size 151936): koordinat <0>..<999> = 150643..151642.
COORD_BASE, N_COORD = 150643, 1000
EXPECTED_TOKENS = {151643: "<|endoftext|>", 151644: "<|im_start|>", 151645: "<|im_end|>",
                   151648: "<|box_start|>", 151649: "<|box_end|>", 151655: "<|image_pad|>"}
EXPECTED_VOCAB_SIZE = 151936


def _run(cmd: str, cwd: str | None = None) -> subprocess.CompletedProcess:
    print(f"$ {cmd}", flush=True)
    return subprocess.run(cmd, shell=True, check=True, cwd=cwd)


def bin_path(name: str) -> str:
    return f"{LLAMA_CPP_DIR}/build/bin/{name}"


def _cuda_root() -> str | None:
    """Toolchain CUDA (dir berisi bin/nvcc) utk backend GGML_CUDA; None bila tak ada."""
    for c in (os.environ.get("CUDA_HOME") or os.environ.get("CUDA_PATH") or "",
              "/usr/local/cuda", "/usr/local/cuda-12"):
        if c and os.path.exists(os.path.join(c, "bin", "nvcc")):
            return c
    nvcc = shutil.which("nvcc")
    if nvcc:
        return str(Path(nvcc).parent.parent)
    return None


def _cuda_driver_lib() -> str | None:
    """libcuda.so utk target `CUDA::cuda_driver`.

    [2026-10-18] Image Kaggle T4: `/usr/local/cuda/lib64/stubs/` KOSONG & tak ada
    libcuda di /usr/lib (yg ada cuma di `/usr/local/nvidia/lib64`, di luar
    pencarian FindCUDAToolkit) -> configure gagal `CUDA::cuda_driver ... target
    was not found` (fail-fast pertama rerun #2). Cache var `CUDA_cuda_driver_
    LIBRARY` diset eksplisit (find_library jadi no-op, imported target dibuat).
    """
    import glob as _glob
    for c in (os.environ.get("LLAMA_CUDA_DRIVER_LIB") or "",
              "/usr/local/nvidia/lib64/libcuda.so"):
        if c and os.path.exists(c):
            return c
    for pat in ("/usr/local/nvidia/lib*/libcuda.so",
                "/usr/local/cuda/lib64/stubs/libcuda.so",
                "/usr/lib/x86_64-linux-gnu/libcuda.so",
                "/usr/lib64/libcuda.so"):
        m = sorted(_glob.glob(pat))
        if m:
            return m[0]
    return None


def ensure_llama_cpp(targets: tuple[str, ...] = ("llama-quantize",),
                     cuda: bool = False) -> None:
    """Ambil llama.cpp pada commit yang dipin + bangun target biner yang diminta. Idempotent.

    [2026-10-18] cuda=True utk eval Fase B (llama-server): TANPA flag ini build
    cuma CPU (insiden run B1-B24 2026-10-17: cmake default tanpa deteksi CUDA ->
    generasi ~1 tok/s, 24 skenario x 500 sampel mustahil). Image Kaggle T4
    punya nvcc 12.8 (diprobe: /usr/local/cuda/bin/nvcc, torch cu128). Gagal
    KERAS bila nvcc absen -- lebih baik mati di setup ~5 menit ketimbang
    membakar 11 jam di CPU. Arsitektur sm_75 = Tesla T4 (Kaggle GPU standar).
    """
    if not os.path.exists(f"{LLAMA_CPP_DIR}/convert_hf_to_gguf.py"):
        print(f"[convert] Ambil llama.cpp @ {LLAMA_CPP_REF[:10]}...")
        os.makedirs(LLAMA_CPP_DIR, exist_ok=True)
        _run(f"git init -q {LLAMA_CPP_DIR}")
        _run(f"git -C {LLAMA_CPP_DIR} remote add origin {LLAMA_CPP_REPO}")
        _run(f"git -C {LLAMA_CPP_DIR} fetch -q --depth 1 origin {LLAMA_CPP_REF}")
        _run(f"git -C {LLAMA_CPP_DIR} checkout -q FETCH_HEAD")
    missing = [t for t in targets if not os.path.exists(bin_path(t))]
    if not missing:
        print("[convert] biner llama.cpp sudah ada, skip build")
        return
    print(f"[convert] Build llama.cpp target: {' '.join(missing)}")
    flags = "-DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DLLAMA_CURL=OFF"
    reconfigure = False
    cache = f"{LLAMA_CPP_DIR}/build/CMakeCache.txt"
    if cuda:
        root = _cuda_root()
        if not root:
            raise RuntimeError(
                "cuda=True tapi nvcc tidak ditemukan (dicek: CUDA_HOME//usr/local/"
                "cuda/PATH) -- build CPU terlalu lambat utk eval Fase B, periksa image GPU")
        arch = os.environ.get("LLAMA_CUDA_ARCH", "75")     # 75 = sm_75 = Tesla T4
        flags += f" -DGGML_CUDA=ON -DCUDAToolkit_ROOT={root} -DCMAKE_CUDA_ARCHITECTURES={arch}"
        dl = _cuda_driver_lib()
        if dl:
            flags += f" -DCUDA_cuda_driver_LIBRARY={dl}"
        else:
            print("[convert] PERINGATAN: libcuda.so tak ditemukan (stubs kosong?) -- "
                  "konfigurasi mungkin gagal di CUDA::cuda_driver", flush=True)
        if os.path.exists(cache):
            try:
                with open(cache, errors="replace") as f:
                    reconfigure = "GGML_CUDA:BOOL=ON" not in f.read()
            except OSError:
                reconfigure = True
    if reconfigure or not os.path.exists(cache):
        _run(f"cmake -B build -S . {flags}", cwd=LLAMA_CPP_DIR)
    _run(f"cmake --build build --config Release -j$(nproc) --target {' '.join(missing)}", cwd=LLAMA_CPP_DIR)
    still = [t for t in missing if not os.path.exists(bin_path(t))]
    if still:
        raise FileNotFoundError(f"biner tidak ditemukan setelah build: {[bin_path(t) for t in still]}")
    print("[convert] llama.cpp build selesai")


def download_model(model_path: str) -> str:
    """Download model dari HuggingFace, return path lokal."""
    from huggingface_hub import snapshot_download

    print(f"[convert] Download model: {model_path}")
    local_dir = snapshot_download(repo_id=model_path)
    print(f"[convert] Model tersimpan di: {local_dir}")
    return local_dir


def _convert_cmd(model_dir: str, outfile: str, outtype: str, extra: str = "") -> str:
    """Konverter llama.cpp lewat peluncur tokenizer lambat (WAJIB utk Rex-Omni, lihat docstring modul)."""
    q = shlex.quote
    return (f"{q(sys.executable)} {q(str(LAUNCHER))} {q(LLAMA_CPP_DIR + '/convert_hf_to_gguf.py')} {q(model_dir)} "
            f"--outfile {q(outfile)} --outtype {outtype} {extra}".strip())


def verify_gguf_vocab(gguf_path: str) -> None:
    """Periksa kosakata GGUF terhadap embedding Rex-Omni; GAGAL KERAS bila ada ID yang bergeser.

    Token koordinat yang salah ID membuat keluaran kotak acak TANPA error (kegagalan senyap), jadi dicek sesudah tiap konversi."""
    sys.path.insert(0, f"{LLAMA_CPP_DIR}/gguf-py")
    from gguf import GGUFReader

    r = GGUFReader(gguf_path)
    f = r.fields["tokenizer.ggml.tokens"]
    toks = [bytes(f.parts[i]).decode("utf-8", "replace") for i in f.data]
    if len(toks) != EXPECTED_VOCAB_SIZE:
        raise RuntimeError(f"{gguf_path}: {len(toks)} token di GGUF != {EXPECTED_VOCAB_SIZE} (vocab_size embedding)")
    bad = {COORD_BASE + k: (toks[COORD_BASE + k], f"<{k}>") for k in range(N_COORD) if toks[COORD_BASE + k] != f"<{k}>"}
    bad |= {i: (toks[i], e) for i, e in EXPECTED_TOKENS.items() if toks[i] != e}
    if bad:
        first = dict(list(bad.items())[:5])
        raise RuntimeError(f"{gguf_path}: {len(bad)} token KOORDINAT/KHUSUS salah ID (contoh: {first}) -- "
                           f"pakai peluncur convert_slow_tokenizer.py (tokenizer cepat menggeser ID)")
    print(f"[convert] ✅ vocab terverifikasi: {len(toks)} token; <0>..<999> di {COORD_BASE}..{COORD_BASE + N_COORD - 1}; "
          f"token khusus sesuai")


def convert_to_gguf_fp16(model_dir: str, output_dir: str) -> str:
    """Konversi model HuggingFace ke GGUF FP16 (format dasar sebelum kuantisasi) + verifikasi vocab. Return path."""
    output_path = os.path.join(output_dir, "model-fp16.gguf")
    if os.path.exists(output_path):
        print(f"[convert] FP16 GGUF sudah ada: {output_path}, skip konversi")
    else:
        _run(_convert_cmd(model_dir, output_path, "f16"))
    verify_gguf_vocab(output_path)
    print(f"[convert] FP16 GGUF: {output_path} ({os.path.getsize(output_path) / 1e9:.2f} GB)")
    return output_path


def quantize_gguf(fp16_path: str, output_dir: str, level: str) -> str:
    """Kuantisasi GGUF FP16 ke level tertentu. Return path file hasil."""
    if level not in QUANT_LEVELS:
        raise ValueError(f"Level '{level}' tidak dikenal. Pilihan: {list(QUANT_LEVELS.keys())}")
    cli_name, desc, _ = QUANT_LEVELS[level]
    if level == "fp16":
        return fp16_path  # fp16 = baseline, tidak perlu kuantisasi ulang

    output_path = os.path.join(output_dir, f"model-{level}.gguf")
    if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
        print(f"[convert] {level} sudah ada: {output_path}, skip")
        return output_path

    _run(f"{shlex.quote(bin_path('llama-quantize'))} {shlex.quote(fp16_path)} {shlex.quote(output_path)} {cli_name}")
    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"llama-quantize tidak menghasilkan {output_path}")
    verify_gguf_vocab(output_path)
    print(f"[convert] {level} ({desc}): {output_path} ({os.path.getsize(output_path) / 1e6:.1f} MB)")
    return output_path


def convert_mmproj(model_dir: str, output_dir: str, level: str = "f16") -> str:
    """Konversi encoder visual + proyektor (mmproj) ke GGUF. level: f16 (bawaan, desain §3.7.2) | q8_0 (B29-B32).

    GAGAL KERAS bila konversi bermasalah: model teks tanpa mmproj tidak bisa membaca gambar dan akan tampak 'berjalan'."""
    if level not in MMPROJ_LEVELS:
        raise ValueError(f"Level mmproj '{level}' tidak dikenal. Pilihan: {MMPROJ_LEVELS}")
    output_path = os.path.join(output_dir, f"mmproj-{level}.gguf")
    if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
        print(f"[convert] mmproj {level} sudah ada: {output_path}, skip")
        return output_path
    _run(_convert_cmd(model_dir, output_path, level, "--mmproj"))
    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"konversi mmproj tidak menghasilkan {output_path}")
    print(f"[convert] mmproj {level}: {output_path} ({os.path.getsize(output_path) / 1e6:.1f} MB)")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model-path", required=True, help="HuggingFace model ID atau path lokal")
    parser.add_argument("--output-dir", default="/tmp/gguf_output", help="Output directory untuk file GGUF")
    parser.add_argument("--levels", nargs="+", default=list(QUANT_LEVELS.keys()),
                        choices=list(QUANT_LEVELS.keys()), help="Level kuantisasi (default: semua)")
    parser.add_argument("--mmproj-levels", nargs="+", default=["f16"], choices=list(MMPROJ_LEVELS),
                        help="Level mmproj (default: f16; B29-B32 butuh juga q8_0)")
    parser.add_argument("--skip-download", action="store_true",
                        help="Skip download (kalau --model-path sudah folder lokal)")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    ensure_llama_cpp()
    model_dir = args.model_path if args.skip_download and os.path.exists(args.model_path) else download_model(args.model_path)

    fp16_path = convert_to_gguf_fp16(model_dir, args.output_dir)
    results = {}
    for level in args.levels:
        t0 = time.time()
        path = quantize_gguf(fp16_path, args.output_dir, level)
        results[level] = {"path": path, "size_mb": round(os.path.getsize(path) / 1e6, 1),
                          "elapsed_s": round(time.time() - t0, 1)}
    mmproj = {lv: convert_mmproj(model_dir, args.output_dir, lv) for lv in args.mmproj_levels}

    print("\n=== RINGKASAN KONVERSI ===")
    print(f"Model: {args.model_path} | llama.cpp @ {LLAMA_CPP_REF[:10]}")
    print(f"Output: {args.output_dir}")
    for lv, p in mmproj.items():
        print(f"  mmproj-{lv}: {os.path.getsize(p) / 1e6:.1f} MB -> {p}")
    for level, info in results.items():
        print(f"  {level}: {info['size_mb']:.1f} MB ({info['elapsed_s']:.1f}s) -> {info['path']}")


if __name__ == "__main__":
    main()
