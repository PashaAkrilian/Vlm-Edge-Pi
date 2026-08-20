"""
Kernel Kaggle — Kalibrasi Harness (docs/metopen-design.md §8.1)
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
  3. (Opsional, untuk upload checkpoint berkala) Kaggle Secret "KAGGLE_USERNAME"
     dan "KAGGLE_KEY" -- supaya kernel bisa panggil `kaggle datasets version`
     dari dalam dirinya sendiri untuk checkpoint ke Kaggle Dataset privat.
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


def make_checkpoint_uploader(local_path: str):
    """Bangun callback on_batch yang upload checkpoint JSONL ke Kaggle Dataset
    privat (metopen-design.md §8.2). Butuh Kaggle Secret KAGGLE_USERNAME/KAGGLE_KEY
    supaya `kaggle` CLI di dalam kernel ini bisa autentikasi ke Kaggle API-nya
    sendiri (meta -- kernel yang jalan di Kaggle, memanggil API Kaggle)."""
    from kaggle_secrets import UserSecretsClient

    try:
        secrets = UserSecretsClient()
        os.environ["KAGGLE_USERNAME"] = secrets.get_secret("KAGGLE_USERNAME")
        os.environ["KAGGLE_KEY"] = secrets.get_secret("KAGGLE_KEY")
        enabled = True
    except Exception as e:
        print(f"[checkpoint-upload] KAGGLE_USERNAME/KAGGLE_KEY secret tidak ada ({e}) "
              f"-- upload checkpoint berkala DINONAKTIFKAN, checkpoint tetap tersimpan "
              f"lokal di /kaggle/working dan akan ada di output kernel setelah selesai.")
        enabled = False

    def on_batch(n_done: int) -> None:
        print(f"[checkpoint] {n_done} sample selesai.")
        if not enabled:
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
        n_samples=5000,  # COCO val2017 penuh -- lihat metopen-design.md §8.1, kalibrasi
                          # WAJIB pakai dataset penuh, bukan subset, untuk banding ke paper
        seed=42,
        output="/kaggle/working/calibration_rex-omni_coco_detection_fp16.jsonl",
        checkpoint_every=25,
    )
    on_batch = make_checkpoint_uploader(args.output)
    summary = run_eval(args, on_batch=on_batch)

    # TODO (belum diimplementasikan): bandingkan summary["f1_at_iou0.5"] dengan
    # angka resmi di paper Rex-Omni pada COCO val2017, toleransi <=0.5%
    # (metopen-design.md §8.1). Perlu angka rujukan resmi dari paper/README
    # Rex-Omni dulu -- catat di HANDOFF.md begitu ditemukan.
    print("\n[kalibrasi] Bandingkan f1_at_iou0.5 di atas dengan angka resmi paper Rex-Omni.")


if __name__ == "__main__":
    main()
