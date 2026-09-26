"""
Kernel Kaggle — Kalibrasi Harness (docs/riset/desain-penelitian.md §8.1)
==================================================================
Tujuan: jalankan Rex-Omni-3B FP16 pada COCO val2017 pakai eval harness yang SAMA
persis dengan yang dites lokal (scripts/eval/run_eval.py) -- BUKAN salinan/fork
logic terpisah. Kernel ini cuma "pembungkus tipis": clone repo proyek ini sendiri
(private) lalu panggil run_eval.py apa adanya.

Kenapa clone repo sendiri (bukan tulis ulang logic di sini): supaya tidak ada
duplikasi kode antara yang dites lokal dan yang jalan di Kaggle -- kalau ada bug
yang diperbaiki di scripts/eval/, otomatis kepakai juga di kernel berikutnya tanpa
perlu sinkronisasi manual dua tempat.

⚠️ STATUS: BELUM PERNAH DIPUSH ke Kaggle (per permintaan user 2026-08-20 -- mau
bertahap). Lihat README.md di folder ini untuk syarat yang harus disiapkan DULU
sebelum kernel ini bisa benar-benar jalan.

⚠️ PRASYARAT sebelum push (lihat README.md untuk detail):
  1. Kaggle Secret "GITHUB_TOKEN" -- Personal Access Token GitHub scope 'repo'
     (read-only cukup), karena repo Vlm-Edge-Pi PRIVATE.
  2. Dataset "awsaf49/coco-2017-dataset" di-attach ke kernel (Add Input).
  3. (Direkomendasikan, dipakai untuk DUA hal) Kaggle Secret "KAGGLE_USERNAME"
     dan "KAGGLE_KEY" -- supaya kernel bisa autentikasi ke Kaggle API-nya sendiri
     (meta: kernel yang jalan di Kaggle, memanggil API Kaggle) untuk:
       a) upload checkpoint berkala ke Kaggle Dataset privat (desain-penelitian.md §8.2)
       b) cache model ke Kaggle Model privat lewat kagglehub (models/kaggle_cache.py)
          -- TANPA ini, model didownload ulang dari HF tiap run kernel (tetap jalan,
          cuma lebih lambat & boros kuota internet kernel).
"""

import os
import subprocess
import sys

REPO_URL_TEMPLATE = "https://{token}@github.com/PashaAkrilian/Vlm-Edge-Pi.git"
REPO_DIR = "/kaggle/tmp/Vlm-Edge-Pi"  # di luar /kaggle/working, lihat catatan di
# rex_omni_baseline.py soal kenapa -- output kernel jangan ikut narik seluruh repo.

CHECKPOINT_DATASET_SLUG = "dimaspashaakrilian/vlm-edge-pi-checkpoints"  # TODO: buat
# dataset Kaggle privat ini SEKALI secara manual dulu (kaggle datasets create),
# sebelum kernel ini pertama kali dijalankan -- `kaggle datasets version` butuh
# dataset yang sudah ada, tidak bisa auto-create dari dalam kernel.


def run(cmd: str, **kwargs) -> None:
    print(f"$ {cmd}", flush=True)
    subprocess.run(cmd, shell=True, check=True, **kwargs)


def clone_project_repo() -> None:
    """Clone repo proyek ini sendiri (private) pakai token dari Kaggle Secrets.
    Token TIDAK di-print/log dalam bentuk apapun -- URL dengan token disisipkan
    disusun terpisah dari yang di-print ke `run()`."""
    from kaggle_secrets import UserSecretsClient

    token = UserSecretsClient().get_secret("GITHUB_TOKEN")
    if os.path.exists(REPO_DIR):
        return
    url = REPO_URL_TEMPLATE.format(token=token)
    print(f"$ git clone --depth 1 https://***@github.com/PashaAkrilian/Vlm-Edge-Pi.git {REPO_DIR}")
    subprocess.run(
        f"git clone --depth 1 {url} {REPO_DIR}", shell=True, check=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )


def setup_kaggle_api_auth() -> bool:
    """Set KAGGLE_USERNAME/KAGGLE_KEY dari Kaggle Secrets ke env var, supaya kernel
    ini bisa autentikasi ke Kaggle API-nya sendiri. WAJIB dipanggil SEBELUM
    run_eval() -- dipakai untuk DUA hal sekaligus: upload checkpoint berkala
    (make_checkpoint_uploader di bawah) DAN caching model ke Kaggle Model privat
    (models/kaggle_cache.py, dipanggil dari dalam RexOmniAdapter.load()).

    Return True kalau berhasil (kedua fitur aktif), False kalau secret tidak ada
    (kedua fitur otomatis fallback ke perilaku tanpa cache/upload -- lihat
    docstring masing-masing, TIDAK fatal, evaluasi tetap jalan)."""
    from kaggle_secrets import UserSecretsClient

    try:
        secrets = UserSecretsClient()
        os.environ["KAGGLE_USERNAME"] = secrets.get_secret("KAGGLE_USERNAME")
        os.environ["KAGGLE_KEY"] = secrets.get_secret("KAGGLE_KEY")
        return True
    except Exception as e:
        print(f"[kaggle-api-auth] KAGGLE_USERNAME/KAGGLE_KEY secret tidak ada ({e}) "
              f"-- upload checkpoint berkala DAN caching model ke Kaggle Model privat "
              f"DINONAKTIFKAN. Evaluasi tetap jalan normal, cuma lebih lambat "
              f"(model download ulang dari HF tiap run) & checkpoint cuma tersimpan "
              f"lokal (ambil manual lewat `kaggle kernels output`).")
        return False


def make_checkpoint_uploader(auth_enabled: bool):
    """Bangun callback on_batch yang upload checkpoint JSONL ke Kaggle Dataset
    privat (desain-penelitian.md §8.2). `auth_enabled` dari setup_kaggle_api_auth()."""

    def on_batch(n_done: int) -> None:
        print(f"[checkpoint] {n_done} sample selesai.")
        if not auth_enabled:
            return
        try:
            run(
                f'kaggle datasets version -p /kaggle/working '
                f'-m "checkpoint {n_done} sample" -d {CHECKPOINT_DATASET_SLUG}'
            )
        except subprocess.CalledProcessError as e:
            # Kegagalan upload checkpoint TIDAK BOLEH menghentikan evaluasi --
            # data tetap aman di JSONL lokal, upload cuma nice-to-have (recovery
            # kalau kernel Kaggle-nya sendiri yang mati, bukan cuma proses Python).
            print(f"[checkpoint-upload] WARNING: gagal upload ({e}), lanjut evaluasi.")

    return on_batch


def main() -> None:
    clone_project_repo()
    sys.path.insert(0, f"{REPO_DIR}/scripts/eval")

    import argparse

    from run_eval import run as run_eval  # noqa: E402 -- setelah sys.path diisi di atas

    args = argparse.Namespace(
        dry_run=False,
        model="rex-omni",
        task="detection",
        dataset="coco",
        n_samples=5000,  # COCO val2017 penuh -- lihat desain-penelitian.md §8.1, kalibrasi
                          # WAJIB pakai dataset penuh, bukan subset, untuk banding ke paper
        seed=42,
        output="/kaggle/working/calibration_rex-omni_coco_detection_fp16.jsonl",
        checkpoint_every=25,
    )
    auth_enabled = setup_kaggle_api_auth()  # WAJIB sebelum run_eval() -- lihat docstring
    on_batch = make_checkpoint_uploader(auth_enabled)
    summary = run_eval(args, on_batch=on_batch)

    # TODO (belum diimplementasikan): bandingkan summary["f1_at_iou0.5"] dengan
    # angka resmi di paper Rex-Omni pada COCO val2017, toleransi <=0.5%
    # (desain-penelitian.md §8.1). Perlu angka rujukan resmi dari paper/README
    # Rex-Omni dulu -- catat di .agent/HANDOFF.md begitu ditemukan.
    print("\n[kalibrasi] Bandingkan f1_at_iou0.5 di atas dengan angka resmi paper Rex-Omni.")


if __name__ == "__main__":
    main()
