"""
Cache model dari Hugging Face -> Kaggle Model privat, supaya kernel Kaggle
berikutnya TIDAK perlu download ulang dari HF tiap kali dijalankan. Motivasi:
evaluasi nanti jalan lewat BANYAK kernel terpisah (per level kuantisasi, per
task, per model) -- kalau tiap kernel download ulang model ~3-6GB dari HF, itu
waktu & kuota internet kernel yang terbuang berulang-ulang. Transfer
Kaggle-ke-Kaggle (dataset/model attach) jauh lebih cepat karena sama-sama di
infrastruktur Kaggle, dan tidak makan kuota "internet" kernel sama sekali.

HANYA berguna kalau dijalankan dengan kredensial Kaggle yang valid (di dalam
kernel Kaggle, atau lokal untuk keperluan development/debug -- TAPI jangan
jalankan upload/download sungguhan dari lokal kalau tujuannya menghindari
beban lokal, lihat catatan di README).

Desain fail-soft di semua fungsi: caching HANYA optimisasi, bukan bagian
esensial correctness evaluasi. Kalau caching gagal (kagglehub belum terinstall,
quota, dsb), pipeline tetap harus bisa jalan dengan fallback download HF biasa.
"""

from __future__ import annotations

import json
import os


def _kaggle_username() -> str:
    """Ambil username Kaggle dari env var (otomatis diset di dalam kernel Kaggle)
    atau dari ~/.kaggle/kaggle.json (lokal/development)."""
    username = os.environ.get("KAGGLE_USERNAME")
    if username:
        return username
    kaggle_json = os.path.expanduser("~/.kaggle/kaggle.json")
    if os.path.exists(kaggle_json):
        with open(kaggle_json) as f:
            return json.load(f)["username"]
    raise RuntimeError(
        "Tidak ada kredensial Kaggle (KAGGLE_USERNAME env var atau ~/.kaggle/kaggle.json). "
        "Caching model tidak bisa dipakai tanpa ini."
    )


def cache_handle(model_name: str) -> str:
    """Format handle Kaggle Model: <username>/<model_name>/transformers/default
    -- selalu framework 'transformers' & variation 'default' karena semua model
    di proyek ini (Rex-Omni, Qwen2.5-VL, LocateAnything, InternVL2-2B) dipakai
    lewat HuggingFace Transformers. Kalau nanti ada model non-Transformers
    (mis. YOLO-World lewat Ultralytics), pertimbangkan variation lain."""
    return f"{_kaggle_username()}/{model_name}/transformers/default"


def try_download_cached(model_name: str) -> str | None:
    """Coba ambil model dari cache Kaggle Model privat. Return path lokal folder
    model kalau HIT (sudah pernah di-cache), None kalau MISS (caller harus
    fallback ke download dari HF via huggingface_hub.snapshot_download).

    [2026-10-02] env VLM_EDGE_DISABLE_MODEL_CACHE=1 mematikan cache (kernel tuning seimbang): model Kaggle privat tak bisa
    "di-attach" di sesi non-interaktif, jadi tiap skenario MISS lalu mengunggah ULANG bobot ±7,5 GB ke Kaggle Models
    (membuang menit GPU & menumpuk versi). Default (tanpa env) = perilaku lama, tidak berubah."""
    if os.environ.get("VLM_EDGE_DISABLE_MODEL_CACHE") == "1":
        return None
    try:
        import kagglehub
    except ImportError:
        print("[kaggle_cache] kagglehub belum terinstall -- skip cache lookup, "
              "lanjut download dari HF.")
        return None

    handle = cache_handle(model_name)
    try:
        path = kagglehub.model_download(handle)
        print(f"[kaggle_cache] CACHE HIT: {handle} -> {path}")
        return path
    except Exception as e:
        print(f"[kaggle_cache] CACHE MISS: {handle} belum ada "
              f"({type(e).__name__}: {e}) -- lanjut download dari HF.")
        return None


def save_to_cache(model_name: str, local_model_dir: str, license_name: str | None = None) -> None:
    """Upload model yang baru selesai didownload dari HF ke Kaggle Model privat,
    supaya run berikutnya HIT lewat try_download_cached(). Kegagalan upload
    TIDAK menghentikan evaluasi -- cuma di-log sebagai warning."""
    if os.environ.get("VLM_EDGE_DISABLE_MODEL_CACHE") == "1":
        return
    try:
        import kagglehub
    except ImportError:
        print("[kaggle_cache] kagglehub belum terinstall -- skip upload cache.")
        return

    handle = cache_handle(model_name)
    try:
        kagglehub.model_upload(
            handle,
            local_model_dir,
            version_notes=f"Auto-cache dari Hugging Face (model_name={model_name})",
            license_name=license_name,
        )
        print(f"[kaggle_cache] Berhasil cache ke {handle} -- run berikutnya akan CACHE HIT.")
    except Exception as e:
        print(f"[kaggle_cache] WARNING: gagal upload cache ({type(e).__name__}: {e}), "
              f"lanjut TANPA cache (tidak fatal, cuma lebih lambat run berikutnya).")
