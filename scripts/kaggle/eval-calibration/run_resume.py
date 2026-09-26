#!/usr/bin/env python3
"""
Kaggle Kernel — Auto-Resume + Anti-Timeout + Checkpoint Upload
================================================================

Kernel ini didesain untuk MENANGANI batas waktu Kaggle 12 jam:
1. Download checkpoint terakhir dari Kaggle Dataset saat mulai
2. Jalankan evaluasi dengan time budget (stop 30 menit sebelum kill)
3. Upload checkpoint ke Kaggle Dataset setiap N sample
4. Auto-flush saat waktu mepet (<15 menit tersisa)
5. Resume dari sample terakhir saat run berikutnya

Alur multi-run:
  Run 1: download → 500 sample dievaluasi → timeout setelah 350 → upload 350
  Run 2: download 350 → skip 350 → evaluasi 150 sisanya → upload 500
  Run 3: download 500 → semua sudah selesai → selesai

Prasyarat:
  1. Kaggle Dataset checkpoint privat (buat manual sekali):
     mkdir /tmp/ckpt && touch /tmp/ckpt/checkpoint.jsonl
     kaggle datasets create -p /tmp/ckpt -r zip -t "VLM Eval Checkpoints"
  2. Kredensial (GITHUB_TOKEN, KAGGLE_USERNAME, KAGGLE_KEY) via Kaggle Dataset
     privat "vlm-edge-pi-credentials" (BARU 2026-09-07, prioritas utama -- lihat
     CONFIG["credentials_path"] & .agent/HANDOFF.md). Kaggle Secrets attach interaktif
     TERBUKTI tidak terbawa saat push lewat CLI (kaggle kernels push) --
     https://www.kaggle.com/product-feedback/467871 -- jadi Secrets cuma fallback
     untuk run manual via UI, BUKAN jalur utama lagi.
     Dataset ini harus didaftarkan juga di dataset_sources kernel-metadata.json.

Cara push:
    ./scripts/kaggle/push.sh gpu scripts/kaggle/kernel-resume
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

# ═══════════════════════════════════════════════════════════════════
# KONFIGURASI — sesuaikan per experiment
# ═══════════════════════════════════════════════════════════════════
CONFIG = {
    # Model & Task
    "model": os.environ.get("EVAL_MODEL", "rex-omni"),
    "task": os.environ.get("EVAL_TASK", "detection"),
    "dataset": os.environ.get("EVAL_DATASET", "coco"),
    # Default 5000 = COCO val2017 PENUH -- kalibrasi resmi (desain-penelitian.md
    # §8.1) mensyaratkan dataset penuh, bukan subset, untuk dibandingkan ke
    # angka resmi paper Rex-Omni (toleransi ≤0.5%). Override via EVAL_N_SAMPLES
    # kalau memang sengaja mau subset (mis. tes cepat, BUKAN kalibrasi resmi).
    #
    # ⚠️ [VERIFIKASI 2026-09-08] Realisasinya akan berhenti di 4952, BUKAN 5000
    # -- terverifikasi langsung (kernel debug baca instances_val2017.json):
    # dari 5000 gambar val2017, cuma 4952 yang punya minimal 1 anotasi objek
    # (48 gambar tidak punya anotasi objek sama sekali). BUKAN bug --
    # coco_detection.py hanya iterasi image_id yang muncul di `annotations`,
    # jadi 4952 SUDAH mencakup seluruh gambar yang relevan untuk Detection.
    "n_samples": int(os.environ.get("EVAL_N_SAMPLES", "5000")),
    "seed": 42,

    # Time budget (JANGAN ubah kecuali tahu apa yang dilakukan)
    "time_budget_hours": 11.5,    # 12 jam - 30 menit margin
    "flush_margin_minutes": 15,   # Mulai flush 15 menit sebelum habis
    "checkpoint_every": 10,       # Upload tiap 10 sample (lebih sering = lebih aman)

    # Kaggle Dataset untuk checkpoint
    # ⚠️ [2026-09-10 v2] Slug diganti LAGI ke "-maxtok4096" (dataset BARU, kosong) --
    # dataset "-boxlog" sebelumnya sudah berisi 4952/4952 record hasil run v14
    # (max_tokens=2048, SEBELUM fix parity generation config -- lihat rex_omni.py
    # & .agent/HANDOFF.md). Run ini pakai max_tokens=4096 -- prediksi akan BEDA, kalau
    # resume dari "-boxlog" semua sample dianggap selesai & config baru tidak
    # pernah teruji. Riwayat slug checkpoint (JANGAN dipakai resume lagi, cuma
    # arsip): "vlm-edge-pi-checkpoints" (run pertama, tanpa pred_boxes, F1=0.6142
    # micro), "vlm-edge-pi-checkpoints-boxlog" (v14, max_tokens=2048, F1=0.6859
    # macro -- disalin ke scripts/eval/results/fase0-v14-maxtok2048-*.jsonl).
    "checkpoint_dataset": os.environ.get(
        "CHECKPOINT_DATASET",
        "dimaspashaakrilian/vlm-edge-pi-checkpoints-maxtok4096"
    ),

    # Output paths (KAGGLE DIRS)
    "output_jsonl": "/kaggle/working/eval_results.jsonl",
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",

    # Kredensial via Kaggle Dataset privat (BARU 2026-09-07) -- prioritas utama,
    # karena Kaggle Secrets attach interaktif TERBUKTI tidak terbawa saat push lewat
    # CLI (`kaggle kernels push`), lihat https://www.kaggle.com/product-feedback/467871
    # dan .agent/HANDOFF.md 2026-09-07. Dataset attachment (dataset_sources di
    # kernel-metadata.json) TIDAK kena bug ini -- aman dibawa CLI push berulang.
    #
    # BARU 2026-09-08: konvensi mount /kaggle/input TERNYATA beda antar tipe
    # kernel (terverifikasi: path flat kosong di kernel debug CPU, tapi jalan
    # di kernel GPU sungguhan) -- 2 kandidat dicoba berurutan, lihat
    # _dataset_credentials().
    "credentials_path_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
    ],
}


# ═══════════════════════════════════════════════════════════════════
# SETUP — clone repo, install deps, auth
# ═══════════════════════════════════════════════════════════════════

def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def run(cmd: str, **kwargs) -> subprocess.CompletedProcess:
    log(f"$ {cmd}")
    return subprocess.run(cmd, shell=True, check=True, **kwargs)


_DATASET_CREDENTIALS_CACHE: dict | None = None


def _dataset_credentials() -> dict:
    """Baca kredensial dari Kaggle Dataset privat -- coba tiap kandidat path di
    CONFIG['credentials_path_candidates'] berurutan (konvensi mount berbeda
    antar tipe kernel, lihat komentar CONFIG). Fail-soft: return {} kalau semua
    kandidat gagal -- caller fallback ke UserSecretsClient. Di-cache supaya
    file cuma dibaca sekali per run."""
    global _DATASET_CREDENTIALS_CACHE
    if _DATASET_CREDENTIALS_CACHE is not None:
        return _DATASET_CREDENTIALS_CACHE
    for path in CONFIG["credentials_path_candidates"]:
        try:
            with open(path) as f:
                _DATASET_CREDENTIALS_CACHE = json.load(f)
                log(f"✅ Kredensial dibaca dari Dataset: {path}")
                return _DATASET_CREDENTIALS_CACHE
        except Exception:
            continue
    log(f"⚠️  Kredensial Dataset tidak ditemukan di kandidat manapun: {CONFIG['credentials_path_candidates']}")
    _DATASET_CREDENTIALS_CACHE = {}
    return _DATASET_CREDENTIALS_CACHE


def get_credential(name: str) -> str:
    """Ambil 1 kredensial (GITHUB_TOKEN/KAGGLE_USERNAME/KAGGLE_KEY). Urutan coba:
    (1) Kaggle Dataset privat -- tahan bug CLI-push Secrets (lihat CONFIG di atas)
    (2) Kaggle Secrets (UserSecretsClient) -- fallback untuk run manual via UI
    (3) "" -- caller yang tentukan fail-soft/fail-hard-nya."""
    val = _dataset_credentials().get(name)
    if val:
        return val
    try:
        from kaggle_secrets import UserSecretsClient
        return UserSecretsClient().get_secret(name) or ""
    except Exception:
        return ""


def setup_kaggle_auth() -> bool:
    """Setup Kaggle API auth (dataset kredensial dulu, fallback Secrets). Return
    True jika berhasil."""
    username = get_credential("KAGGLE_USERNAME")
    key = get_credential("KAGGLE_KEY")
    if username and key:
        os.environ["KAGGLE_USERNAME"] = username
        os.environ["KAGGLE_KEY"] = key
        log("✅ Kaggle API auth: OK")
        return True
    log("⚠️  KAGGLE_USERNAME/KAGGLE_KEY tidak ditemukan (dataset maupun Secrets) — checkpoint upload DINONAKTIFKAN")
    return False


def clone_repo() -> str:
    """Clone repo proyek ini (private).

    ⚠️ PENTING (ditemukan 2026-09-08 setelah 2x debug sesat): clone TIDAK
    menentukan branch -> selalu ambil branch DEFAULT (`main`) di GitHub.
    Kalau kerja di branch lain (mis. `docs/...`), kode di sini TIDAK berubah
    sampai branch itu di-fast-forward/merge ke `main` (`git push origin
    HEAD:main`). Ini menyebabkan 2 run gagal identik karena fix sudah
    di-commit tapi cuma ke branch kerja, bukan main. SELALU cek
    `git log origin/main` sebelum push kernel kalau baru saja commit fix."""
    repo_dir = CONFIG["repo_dir"]
    if os.path.exists(repo_dir):
        log(f"📦 Repo sudah ada: {repo_dir}")
        return repo_dir

    token = get_credential("GITHUB_TOKEN")

    if token:
        url = f"https://{token}@github.com/PashaAkrilian/Vlm-Edge-Pi.git"
    else:
        url = "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git"

    run(f"git clone --depth 1 {url} {repo_dir}")
    return repo_dir


def install_deps(repo_dir: str) -> None:
    """Install dependencies.

    ⚠️ [FIX 2026-09-08] Pillow di-pin ke 10.4.0 dari SINI langsung (bukan
    "pillow" generik) -- sebelumnya di-install generik dulu di sini (biasanya
    resolve ke 11.x), LALU di-downgrade paksa ke 10.4.0 oleh
    models/rex_omni.py::_ensure_installed() (mengikuti requirement resmi
    Rex-Omni). 2 install Pillow versi berbeda dalam 1 proses TERBUKTI
    menyebabkan Image.open().convert() gagal `AssertionError` kosong untuk
    SEMUA 500/500 sampel (run Fase 0 pertama, 2026-09-08) -- kemungkinan besar
    C-extension (_imaging) yang sudah ke-import dari versi pertama jadi
    tidak konsisten setelah file di disk diganti versi kedua. Install SEKALI
    dengan versi final yang benar menghindari masalah ini sepenuhnya.

    ⚠️ [FIX 2026-09-08 #2] torch dipin `<2.8` -- GPU yang Kaggle alokasikan
    untuk kernel ini ternyata Tesla P100 (arsitektur Pascal, cuda capability
    sm_60), BUKAN selalu T4 (Kaggle pilih otomatis dari pool yang tersedia,
    di luar kendali kita meski `enable_tpu: false` sudah benar sesuai
    keputusan user). PyTorch >=2.8 (build cu128) MENGHAPUS dukungan sm_60 --
    lihat github.com/pytorch/pytorch (changelog 2.8) & isu resmi
    github.com/Kaggle/docker-python/issues/1546. Tanpa pin ini, seluruh
    inferensi gagal `CUDA error: no kernel image is available for execution`
    untuk 500/500 sampel kalau kebetulan dapat P100 (terverifikasi run
    2026-09-08). torch 2.7.x tetap mendukung T4 (sm_75) DAN P100 (sm_60)
    sekaligus, jadi aman untuk kedua kemungkinan alokasi GPU Kaggle.

    ⚠️ [FIX 2026-09-08 #3] torchvision dipin EKSPLISIT ke 0.22.1 (pasangan
    resmi torch 2.7.1, lihat pytorch.org/get-started/previous-versions) --
    sebelumnya `torch<2.8` sendirian TANPA pin torchvision menyebabkan pip
    pasang torchvision terbaru (mengharap torch>=2.8) lewat dependency
    `qwen_vl_utils` -> mismatch -> `RuntimeError: operator
    torchvision::nms does not exist` (terverifikasi run 2026-09-08, gagal
    SETELAH lolos 2 bug sebelumnya -- 0/500 load_error kali ini, jadi
    Pillow & CUDA-arch sudah benar, ini murni version-pairing torch/vision)."""
    pip = f"{sys.executable} -m pip"
    run(f"{pip} install -q "
        "torch==2.7.1 torchvision==0.22.1 transformers accelerate huggingface_hub "
        "peft bitsandbytes datasets "
        "kagglehub qwen_vl_utils Pillow==10.4.0 "
        "llama-cpp-python")


# ═══════════════════════════════════════════════════════════════════
# CHECKPOINT — download, run, upload
# ═══════════════════════════════════════════════════════════════════

def download_checkpoint() -> int:
    """Download JSONL terakhir dari Kaggle Dataset. Return jumlah records."""
    slug = CONFIG["checkpoint_dataset"]
    output = CONFIG["output_jsonl"]

    try:
        dl_dir = "/tmp/kaggle_checkpoint_dl"
        os.makedirs(dl_dir, exist_ok=True)

        result = subprocess.run(
            f"kaggle datasets download -d {slug} --path {dl_dir} --force --quiet",
            shell=True, capture_output=True, text=True, timeout=120,
        )

        if result.returncode != 0:
            log(f"⚠️  Download checkpoint gagal (mungkin belum ada data): {result.stderr[:100]}")
            return 0

        # Unzip
        import glob
        for zf in glob.glob(f"{dl_dir}/*.zip"):
            subprocess.run(f"unzip -o {zf} -d {dl_dir}", shell=True)

        # Cari JSONL
        for jf in glob.glob(f"{dl_dir}/**/*.jsonl", recursive=True):
            if os.path.getsize(jf) > 0:
                import shutil
                shutil.copy2(jf, output)
                n = sum(1 for _ in open(output))
                log(f"📥 Checkpoint downloaded: {n} records")
                return n

        log("📥 Tidak ada checkpoint sebelumnya (run pertama)")
        return 0

    except Exception as e:
        log(f"⚠️  Download checkpoint error: {e}")
        return 0


def upload_checkpoint(jsonl_path: str) -> bool:
    """Upload JSONL ke Kaggle Dataset (overwrite versi terakhir)."""
    if not os.path.exists(jsonl_path) or os.path.getsize(jsonl_path) == 0:
        return False

    slug = CONFIG["checkpoint_dataset"]

    try:
        import tempfile
        import shutil

        with tempfile.TemporaryDirectory() as tmpdir:
            dst = os.path.join(tmpdir, os.path.basename(jsonl_path))
            shutil.copy2(jsonl_path, dst)

            n = sum(1 for _ in open(jsonl_path))
            result = subprocess.run(
                f"kaggle datasets version -p {tmpdir} "
                f"-m 'checkpoint {n} records' "
                f"-r zip --quiet",
                shell=True, capture_output=True, text=True, timeout=300,
            )

            if result.returncode != 0:
                log(f"⚠️  Upload gagal: {result.stderr[:100]}")
                return False

            log(f"📤 Upload checkpoint: {n} records → {slug}")
            return True

    except Exception as e:
        log(f"⚠️  Upload error: {e}")
        return False


# ═══════════════════════════════════════════════════════════════════
# MAIN — pipeline evaluasi dengan time budget
# ═══════════════════════════════════════════════════════════════════

def main() -> None:
    log("=" * 60)
    log("🚀 Kaggle Kernel — Auto-Resume + Anti-Timeout")
    log(f"   Model: {CONFIG['model']}")
    log(f"   Task: {CONFIG['task']}")
    log(f"   Samples: {CONFIG['n_samples']}")
    log(f"   Time budget: {CONFIG['time_budget_hours']} jam")
    log(f"   Checkpoint: {CONFIG['checkpoint_dataset']}")
    log("=" * 60)

    # Setup
    auth_ok = setup_kaggle_auth()
    repo_dir = clone_repo()
    install_deps(repo_dir)

    sys.path.insert(0, f"{repo_dir}/scripts/eval")
    sys.path.insert(0, f"{repo_dir}/scripts/gguf")

    # Download checkpoint
    n_existing = download_checkpoint()

    # Run evaluasi
    from run_eval import run as run_eval
    import argparse

    args = argparse.Namespace(
        dry_run=False,
        model=CONFIG["model"],
        task=CONFIG["task"],
        dataset=CONFIG["dataset"],
        n_samples=CONFIG["n_samples"],
        seed=CONFIG["seed"],
        output=CONFIG["output_jsonl"],
        checkpoint_every=CONFIG["checkpoint_every"],
        time_budget_hours=CONFIG["time_budget_hours"],
        kaggle_dataset=CONFIG["checkpoint_dataset"] if auth_ok else None,
    )

    log("▶️  Mulai evaluasi...")
    t0 = time.time()
    summary = run_eval(args)
    elapsed = time.time() - t0

    # Final upload (jangan sampai hilang)
    log("📤 Final checkpoint upload...")
    upload_checkpoint(CONFIG["output_jsonl"])

    # Ringkasan
    log("=" * 60)
    log("✅ SELESAI")
    log(f"   Waktu: {elapsed / 3600:.1f} jam")
    log(f"   Diproses: {summary.get('n_processed_this_run', 0)} sample")
    log(f"   Total: {summary.get('n_total_in_checkpoint', 0)} records")
    log(f"   F1@IoU0.5: {summary.get('f1_at_iou0.5', 'N/A')}")
    log("=" * 60)

    # Tip untuk run berikutnya
    if summary.get("n_total_in_checkpoint", 0) < CONFIG["n_samples"]:
        remaining = CONFIG["n_samples"] - summary["n_total_in_checkpoint"]
        log(f"\n💡 {remaining} sample lagi — jalankan ulang kernel ini untuk resume")


if __name__ == "__main__":
    main()
