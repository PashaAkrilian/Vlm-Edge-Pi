#!/usr/bin/env python3
"""
Kernel Kaggle: PELENGKAP FASE A -- tiga pengukuran kecil yang dibutuhkan agar
tabel komparasi baru (desain-penelitian.md §12.1, metode dua bagian ala
Abdelkader 2026) bisa final. Semuanya ditemukan 2026-09-27.

  1. cek_determinisme.py      -- 30 sampel pertama A21 (InternVL3) diulang di
                                 lingkungan resmi -> apakah Fase A deterministik?
                                 (gap A21: Colab 0,2633 vs Kaggle 0,3684)
  2. yolo_world_threshold_dump.py -- prediksi YOLO-World + skor confidence pada
                                 300 sampel Detection & Pointing yang sama -> ambang
                                 dipilih dgn validasi silang, bukan dipilih bebas.
  3. measure_model_footprint.py -- RAM diukur ulang, SATU PROSES PER MODEL. Di v5
                                 Qwen2.5-VL & LocateAnything tercemar sisa model
                                 sebelumnya (±2x bobot), YOLO-World gagal diukur.

Urutan sengaja: yang cepat dulu, supaya kalau ada yang macet hasil lain sudah
tersimpan. Tiap langkah adalah subprocess terpisah -- satu gagal tidak
menggugurkan yang lain.

Helper auth/clone disalin dari run_footprint_kernel.py (pola terbukti), BUKAN
ditulis ulang.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

CONFIG = {
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    "out_dir": "/kaggle/working",
    "footprint_models": "yolo-world,internvl3,rex-omni,qwen2.5-vl,locateanything,internvl2",
    "determinism_model": "internvl3",
    "determinism_k": int(os.environ.get("DETERMINISM_K", "30")),
    # [v2, 2026-09-27] Hanya dump YOLO-World (per kategori). v1 sudah menuntaskan
    # determinisme (30/30 identik) & RAM terisolasi. Default HARDCODE, bukan env:
    # env var terbukti tidak terbawa `kaggle kernels push`.
    "steps": os.environ.get("PELENGKAP_STEPS", "yolo_tau").split(","),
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
    """Pin SAMA dgn kernel Fase A (torch 2.7.1 wajib utk P100/sm_60). ultralytics
    dipasang dalam satu resolusi pip yang sama agar tidak menggeser pin torch --
    lalu diverifikasi, bukan diasumsikan."""
    pip = f"{sys.executable} -m pip"
    run(f"{pip} install -q "
        "torch==2.7.1 torchvision==0.22.1 transformers accelerate huggingface_hub "
        "peft bitsandbytes datasets kagglehub qwen_vl_utils Pillow==10.4.0 psutil ultralytics")
    out = subprocess.run([sys.executable, "-c", "import torch; print(torch.__version__)"],
                         capture_output=True, text=True).stdout.strip()
    log(f"torch terpasang: {out}")
    if not out.startswith("2.7.1"):
        raise RuntimeError(f"Pin torch bergeser ke {out} -- hasil tidak setara dgn Fase A, hentikan")


def step(name: str, cmd: str) -> int:
    log("=" * 60)
    log(f"▶️  {name}")
    log(f"   {cmd}")
    t = time.time()
    rc = subprocess.run(cmd, shell=True).returncode
    log(f"   selesai rc={rc} dalam {(time.time() - t) / 60:.1f} menit")
    return rc


def main() -> None:
    t0 = time.time()
    log("🧩 Kernel — Pelengkap Fase A (determinisme, ambang YOLO-World, RAM terisolasi)")
    setup_kaggle_auth()   # opsional: hasil diambil dari kernel output + log
    repo = clone_repo()
    install_deps()

    out = CONFIG["out_dir"]
    py = f"cd {repo} && {sys.executable} scripts/analysis"
    plan = {
        "determinisme": ("1/3 Cek determinisme A21",
                         f"{py}/cek_determinisme.py --model {CONFIG['determinism_model']} "
                         f"--k {CONFIG['determinism_k']} --output {out}/determinisme_internvl3.jsonl"),
        "yolo_tau": ("2/3 Skor YOLO-World per ambang",
                     f"{py}/yolo_world_threshold_dump.py --output {out}/yolo_world_tau.jsonl"),
        "footprint": ("3/3 RAM terisolasi per model",
                      f"{py}/measure_model_footprint.py --models {CONFIG['footprint_models']} "
                      f"--n-samples 3 --output {out}/model_footprint.json"),
    }
    rcs = {k: step(*plan[k]) for k in plan if k in CONFIG["steps"]}

    # Cetak hasil ringkas ke STDOUT juga -- log kernel SELALU bisa ditarik walau
    # berkas output gagal tersimpan (pelajaran kehilangan A21, 2026-09-26).
    fp = Path(out) / "model_footprint.json"
    if fp.exists():
        log("HASIL footprint:")
        log(fp.read_text())
    log(f"rc per langkah: {json.dumps(rcs)}")
    log(f"⏱  Total {(time.time() - t0) / 60:.1f} menit")


if __name__ == "__main__":
    main()
