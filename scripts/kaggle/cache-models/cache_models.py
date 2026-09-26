"""
Kernel Kaggle — Download & cache model ke Kaggle Model privat
================================================================
Tujuan: bootstrap 4 model (Rex-Omni, Qwen2.5-VL-3B, LocateAnything-3B,
InternVL2-2B) ke Kaggle Models (muncul di kaggle.com/<username>/models sebagai
Model privat) supaya bisa dipakai kapan saja tanpa download ulang dari HF --
termasuk nanti untuk fine-tuning/QLoRA sesuai rencana di docs/riset/desain-penelitian.md.

SENGAJA CPU-ONLY & TIDAK load model penuh ke memori (tidak import torch/
transformers sama sekali) -- cuma download file mentah (snapshot_download) lalu
upload (kagglehub.model_upload). Dipilih CPU karena kuota GPU habis & TPU
sedang dipakai notebook lain (2026-08-20) -- proses download+upload murni
network I/O, tidak butuh GPU/TPU sama sekali.

Standalone (TIDAK clone repo proyek via GITHUB_TOKEN seperti kernel
eval-calibration/) -- logic kaggle_cache.py yang kecil disalin inline di sini
supaya bisa langsung push tanpa perlu setup Kaggle Secret GITHUB_TOKEN dulu.
Kalau ada bugfix di scripts/eval/models/kaggle_cache.py, terapkan juga di sini
secara manual (duplikasi kecil yang disengaja, lihat catatan serupa di
scripts/kaggle/eval-calibration/run_calibration.py soal trade-off ini).

⚠️ PRASYARAT: Kaggle Secret `KAGGLE_USERNAME` + `KAGGLE_KEY` HARUS diisi (kernel
butuh autentikasi ke Kaggle API-nya sendiri untuk upload ke Kaggle Models) --
tanpa ini, download dari HF tetap jalan tapi upload ke Kaggle Models GAGAL
(model cuma tersimpan di /kaggle/working, ambil manual lewat `kaggle kernels
output` kalau ini terjadi).
"""

import os
import subprocess
import sys

MODELS_TO_CACHE = [
    # (model_name untuk Kaggle Model handle, HF repo_id, license_name)
    ("rex-omni-3b", "IDEA-Research/Rex-Omni", None),
    ("qwen2.5-vl-3b-instruct", "Qwen/Qwen2.5-VL-3B-Instruct", "other"),
    ("locateanything-3b", "nvidia/LocateAnything-3B", "other"),
    ("internvl2-2b", "OpenGVLab/InternVL2-2B", "MIT"),
]


def run(cmd: str) -> None:
    print(f"$ {cmd}", flush=True)
    subprocess.run(cmd, shell=True, check=True)


def setup_kaggle_api_auth() -> bool:
    """Sama seperti scripts/kaggle/eval-calibration/run_calibration.py -- lihat
    di sana untuk penjelasan lengkap kenapa ini perlu."""
    try:
        from kaggle_secrets import UserSecretsClient

        secrets = UserSecretsClient()
        os.environ["KAGGLE_USERNAME"] = secrets.get_secret("KAGGLE_USERNAME")
        os.environ["KAGGLE_KEY"] = secrets.get_secret("KAGGLE_KEY")
        return True
    except Exception as e:
        print(f"[auth] KAGGLE_USERNAME/KAGGLE_KEY secret tidak ada ({e}) -- "
              f"upload ke Kaggle Models akan GAGAL. Model tetap didownload ke "
              f"/kaggle/working, bisa diambil manual lewat `kaggle kernels output`.")
        return False


def cache_handle(model_name: str) -> str:
    username = os.environ["KAGGLE_USERNAME"]
    return f"{username}/{model_name}/transformers/default"


def try_download_cached(model_name: str) -> str | None:
    try:
        import kagglehub

        path = kagglehub.model_download(cache_handle(model_name))
        print(f"[cache] HIT (sudah pernah di-cache sebelumnya): {path}")
        return path
    except Exception as e:
        print(f"[cache] MISS ({type(e).__name__}: {e}) -- lanjut download dari HF.")
        return None


def save_to_cache(model_name: str, local_dir: str, license_name: str | None, auth_ok: bool) -> None:
    if not auth_ok:
        print(f"[cache] Skip upload ({model_name}): auth Kaggle API tidak tersedia.")
        return
    try:
        import kagglehub

        kagglehub.model_upload(
            cache_handle(model_name), local_dir,
            version_notes=f"Auto-cache dari HF (model_name={model_name})",
            license_name=license_name,
        )
        print(f"[cache] Berhasil upload ke Kaggle Models: {cache_handle(model_name)}")
    except Exception as e:
        print(f"[cache] WARNING: gagal upload ({type(e).__name__}: {e}). "
              f"Model tetap ada lokal di {local_dir}, coba lagi manual kalau perlu.")


def main() -> None:
    pip = f"{sys.executable} -m pip"
    run(f"{pip} install -q huggingface_hub kagglehub")

    auth_ok = setup_kaggle_api_auth()

    from huggingface_hub import snapshot_download

    results = []
    for model_name, repo_id, license_name in MODELS_TO_CACHE:
        print(f"\n{'=' * 60}\n{model_name}  ({repo_id})\n{'=' * 60}")
        try:
            cached = try_download_cached(model_name) if auth_ok else None
            if cached:
                results.append((model_name, "CACHE_HIT", cached))
                continue

            print(f"[download] Mulai download dari HF: {repo_id}")
            local_dir = snapshot_download(repo_id=repo_id)
            print(f"[download] Selesai: {local_dir}")

            save_to_cache(model_name, local_dir, license_name, auth_ok)
            results.append((model_name, "DOWNLOADED", local_dir))
        except Exception as e:
            # Satu model gagal TIDAK BOLEH menghentikan model lain -- catat &
            # lanjut, supaya kalau mis. LocateAnything gagal (arsitektur custom,
            # belum pernah dites), Rex-Omni/Qwen2.5-VL/InternVL2 tetap ke-cache.
            print(f"[ERROR] {model_name} gagal: {type(e).__name__}: {e}")
            results.append((model_name, "FAILED", str(e)))

    print(f"\n{'=' * 60}\nRINGKASAN\n{'=' * 60}")
    for model_name, status, detail in results:
        print(f"  {model_name:30s} {status:12s} {detail}")


if __name__ == "__main__":
    main()
