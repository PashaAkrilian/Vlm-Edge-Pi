"""
Modul injeksi degradasi citra untuk Fase D (docs/riset/desain-penelitian.md §12.5) -- analog
"Degradation Injection Module" di notebook `spatial-spectral-gmm-landcove` (proyek user,
GMM land cover: outlier spektral + missing value MCAR mensimulasikan kerusakan sensor
satelit). Di sini disesuaikan ke domain citra RGB umum + konteks kamera edge (Jetson
Nano + pan-tilt), 4 jenis degradasi mengacu protokol *common corruptions* (Hendrycks &
Dietterich 2019, ImageNet-C -- lihat desain-penelitian.md §13), 2 level tiap jenis
(mild/severe, direduksi dari 5-level ImageNet-C demi ekonomi kuota Kaggle).

Parameter PERSIS harus sinkron dengan scenario_matrix.py::DEGRADATION_PARAMS (SUMBER
KEBENARAN tunggal) dan desain-penelitian.md §12.5 Tabel Parameter Degradasi -- JANGAN ubah
angka di sini tanpa mengubah keduanya juga.

Semua fungsi:
  - Input & output: PIL.Image RGB.
  - Deterministik lewat `seed` eksplisit (konsisten dgn kontrol variabel "seed tetap"
    §6 desain-penelitian.md) -- BEDA dari notebook sumber yang replikasi 30x dgn seed
    berbeda (perlu utk stabilitas statistik GMM yang stokastik konvergen); di sini TIDAK
    perlu replikasi karena F1@IoU0.5 adalah fungsi deterministik dari (gambar
    terdegradasi, model @ temperature=0.0) -- 1 seed tetap per skenario sudah cukup
    reproducible, replikasi 30x cuma buang-buang kuota GPU tanpa menambah informasi.
  - TIDAK butuh dependency baru di luar numpy/scipy/Pillow (sudah ada di
    requirements-local.txt) -- sengaja, supaya testable lokal tanpa GPU/Kaggle.
"""

from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageEnhance
from scipy.ndimage import convolve

from scenario_matrix import DEGRADATION_PARAMS


def motion_blur(image: Image.Image, kernel_size: int, seed: int = 42) -> Image.Image:
    """Blur gerak-linear pada sudut acak (di-seed) -- meniru gerakan servo pan-tilt
    kamera edge saat re-orientasi ketika frame diambil."""
    rng = np.random.default_rng(seed)
    angle_deg = rng.uniform(0, 180)

    # Bangun kernel PSF garis lurus (linear motion blur) via interpolasi titik pada
    # garis melalui pusat kernel, sepanjang sudut acak.
    kernel = np.zeros((kernel_size, kernel_size), dtype=np.float64)
    center = kernel_size // 2
    angle_rad = np.deg2rad(angle_deg)
    for t in np.linspace(-center, center, kernel_size * 4):
        x = int(round(center + t * np.cos(angle_rad)))
        y = int(round(center + t * np.sin(angle_rad)))
        if 0 <= x < kernel_size and 0 <= y < kernel_size:
            kernel[y, x] = 1.0
    if kernel.sum() == 0:
        kernel[center, center] = 1.0
    kernel /= kernel.sum()

    arr = np.asarray(image.convert("RGB"), dtype=np.float64)
    out = np.stack(
        [convolve(arr[:, :, c], kernel, mode="reflect") for c in range(3)], axis=-1
    )
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


def gaussian_noise(image: Image.Image, sigma: float, seed: int = 42) -> Image.Image:
    """Additive Gaussian noise per piksel -- meniru sensor grain kamera murah (mis.
    IMX219) pada kondisi cahaya rendah. `sigma` dalam skala piksel [0,255]."""
    rng = np.random.default_rng(seed)
    arr = np.asarray(image.convert("RGB"), dtype=np.float64)
    noise = rng.normal(0, sigma, arr.shape)
    out = np.clip(arr + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(out, mode="RGB")


def low_light(image: Image.Image, brightness_factor: float) -> Image.Image:
    """Reduksi kecerahan linear -- meniru kondisi pencahayaan redup (luar ruangan
    senja/malam) tanpa perlu sumber acak (deterministik murni, `seed` tidak relevan)."""
    return ImageEnhance.Brightness(image.convert("RGB")).enhance(brightness_factor)


def jpeg_compression(image: Image.Image, quality: int) -> Image.Image:
    """Re-encode JPEG lossy pada kualitas rendah -- meniru kompresi sebelum
    transmisi/penyimpanan lokal di edge device. Deterministik (tidak butuh seed)."""
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


_DISPATCH = {
    "motion_blur": motion_blur,
    "gaussian_noise": gaussian_noise,
    "low_light": low_light,
    "jpeg_compression": jpeg_compression,
}


def apply_degradation(
    image: Image.Image,
    degradation_type: str | None,
    degradation_level: str | None,
    seed: int = 42,
) -> Image.Image:
    """Dispatcher utama dipakai orchestrator Fase D. `degradation_type=None` (skenario
    D1, clean baseline) mengembalikan gambar apa adanya -- TIDAK memanggil fungsi apapun,
    supaya D1 benar-benar representasi "tanpa degradasi", bukan degradasi level nol yang
    diproses ulang (menghindari artefak encode-ulang yang tidak perlu, mis. JPEG re-save
    di quality tinggi masih sedikit lossy)."""
    if degradation_type is None:
        return image.convert("RGB")

    if degradation_type not in DEGRADATION_PARAMS:
        raise ValueError(f"Jenis degradasi tidak dikenal: {degradation_type}")
    if degradation_level not in DEGRADATION_PARAMS[degradation_type]:
        raise ValueError(f"Level tidak dikenal utk {degradation_type}: {degradation_level}")

    params = DEGRADATION_PARAMS[degradation_type][degradation_level]
    fn = _DISPATCH[degradation_type]

    if degradation_type in ("low_light", "jpeg_compression"):
        # Fungsi deterministik, tidak menerima/butuh argumen seed.
        return fn(image, **params)
    return fn(image, seed=seed, **params)
