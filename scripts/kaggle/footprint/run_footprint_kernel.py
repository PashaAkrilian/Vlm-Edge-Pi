#!/usr/bin/env python3
"""
Kernel Kaggle: ukur UKURAN MODEL & RAM PUNCAK keenam model Fase A.

Menjalankan scripts/analysis/measure_model_footprint.py di mesin ber-GPU.
Hasilnya mengisi dua kolom Tabel A2a yang selama ini `?` -- prasyarat menghitung
U(x) (Tabel A2b) -> menetapkan pemenang Fase A -> memulai Fase B.

Helper auth/clone disalin dari run_fase_a_kernel.py (pola yang sudah terbukti),
BUKAN ditulis ulang.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone  # dipakai log() yg disalin dari kernel Fase A
from pathlib import Path

CONFIG = {
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    "output": "/kaggle/working/model_footprint.json",
    # Urutan SENGAJA: yang kecil & cepat dulu, supaya kalau kehabisan waktu/disk,
    # yang sudah terukur tetap tersimpan (script menulis inkremental).
    "models": os.environ.get(
        "FOOTPRINT_MODELS",
        "yolo-world,internvl2,internvl3,rex-omni,qwen2.5-vl,locateanything"),
    "n_samples": int(os.environ.get("FOOTPRINT_N_SAMPLES", "3")),
    # Dipakai _dataset_credentials() yang disalin dari kernel Fase A --
    # tanpa kunci ini: KeyError saat jalan (tertangkap saat evaluasi pra-push).
    "credentials_path_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
    ],
}


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def run(cmd: str, **kwargs) -> subprocess.CompletedProcess:
    log(f"$ {cmd}")
    return subprocess.run(cmd, shell=True, check=True, **kwargs)


# ── Kredensial & clone repo -- SAMA PERSIS dgn run_resume.py (proven, jangan diubah
# tanpa alasan kuat -- lihat komentar lengkap di file itu) ──

_DATASET_CREDENTIALS_CACHE: dict | None = None


def _dataset_credentials() -> dict:
    global _DATASET_CREDENTIALS_CACHE
    if _DATASET_CREDENTIALS_CACHE is not None:
        return _DATASET_CREDENTIALS_CACHE
    import json
    for path in CONFIG["credentials_path_candidates"]:
        try:
            with open(path) as f:
                _DATASET_CREDENTIALS_CACHE = json.load(f)
                log(f"✅ Kredensial dibaca dari Dataset: {path}")
                return _DATASET_CREDENTIALS_CACHE
        except Exception:
            continue
    log(f"⚠️  Kredensial Dataset tidak ditemukan: {CONFIG['credentials_path_candidates']}")
    _DATASET_CREDENTIALS_CACHE = {}
    return _DATASET_CREDENTIALS_CACHE


def get_credential(name: str) -> str:
    val = _dataset_credentials().get(name)
    if val:
        return val
    try:
        from kaggle_secrets import UserSecretsClient
        return UserSecretsClient().get_secret(name) or ""
    except Exception:
        return ""


def setup_kaggle_auth() -> bool:
    username = get_credential("KAGGLE_USERNAME")
    key = get_credential("KAGGLE_KEY")
    if username and key:
        os.environ["KAGGLE_USERNAME"] = username
        os.environ["KAGGLE_KEY"] = key
        log("✅ Kaggle API auth: OK")
        return True
    log("⚠️  KAGGLE_USERNAME/KAGGLE_KEY tidak ditemukan — sync progres DINONAKTIFKAN")
    return False


def clone_repo() -> str:
    """⚠️ PENTING: clone TIDAK menentukan branch -> selalu ambil `main`. SELALU
    `git push origin HEAD:main` sebelum push kernel kalau baru commit fix -- lihat
    catatan lengkap di run_resume.py::clone_repo()."""
    repo_dir = CONFIG["repo_dir"]
    if os.path.exists(repo_dir):
        log(f"📦 Repo sudah ada: {repo_dir}")
        return repo_dir
    token = get_credential("GITHUB_TOKEN")
    url = (f"https://{token}@github.com/PashaAkrilian/Vlm-Edge-Pi.git" if token
           else "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git")
    run(f"git clone --depth 1 {url} {repo_dir}")
    return repo_dir



def install_deps() -> None:
    pip = f"{sys.executable} -m pip"
    run(f"{pip} install -q "
        "torch==2.7.1 torchvision==0.22.1 transformers accelerate huggingface_hub "
        "peft bitsandbytes datasets kagglehub qwen_vl_utils Pillow==10.4.0 psutil")


def main() -> None:
    t0 = time.time()
    log("=" * 60)
    log("📏 Kernel — Ukur Ukuran Model & RAM Puncak (Tabel A2a)")
    log(f"   Model : {CONFIG['models']}")
    log(f"   Sampel: {CONFIG['n_samples']} inferensi/model")
    log("=" * 60)

    setup_kaggle_auth()   # opsional di sini: hasil diambil dari log + kernel output
    repo_dir = clone_repo()
    install_deps()

    cmd = (f"cd {repo_dir} && python scripts/analysis/measure_model_footprint.py "
           f"--models {CONFIG['models']} --n-samples {CONFIG['n_samples']} "
           f"--output {CONFIG['output']}")
    log(f"▶️  {cmd}")
    rc = subprocess.run(cmd, shell=True).returncode

    # Cetak hasil ke STDOUT juga -- log kernel SELALU bisa ditarik walau berkas
    # output gagal tersimpan (pelajaran kehilangan A21, 2026-09-26).
    out = Path(CONFIG["output"])
    if out.exists():
        log("=" * 60)
        log("HASIL (juga tersimpan di /kaggle/working):")
        log(out.read_text())
    else:
        log("⚠️  Berkas hasil TIDAK ADA — periksa log di atas")

    log(f"⏱  Selesai dalam {(time.time()-t0)/60:.1f} menit, rc={rc}")


if __name__ == "__main__":
    main()
