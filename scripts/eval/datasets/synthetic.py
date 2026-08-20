"""
Dataset sintetis -- gambar & ground-truth dibuat programatik, TANPA file eksternal.
Dipakai HANYA untuk menguji harness (checkpoint/resume, metrics) secara lokal.
JANGAN dipakai untuk hasil evaluasi sungguhan skripsi.

Ground truth-nya dibuat dengan rumus yang SAMA PERSIS dengan box yang dihasilkan
MockModelAdapter (lihat models/mock.py) -- supaya saat harness dites end-to-end,
hasilnya deterministik & bisa diverifikasi (harus dapat TP=100%, F1=1.0, karena
"model" mock dan "ground truth" sintetis memang didesain identik). Kalau F1 yang
keluar BUKAN 1.0, berarti ada bug di pipeline normalisasi/matching -- bukan di
model atau datanya.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator

from PIL import Image, ImageDraw

from .base import SampleRef

CATEGORIES = ["kucing", "orang", "mobil"]


def _make_image(sample_id: str, width: int = 640, height: int = 480) -> Image.Image:
    img = Image.new("RGB", (width, height), color=(200, 200, 200))
    draw = ImageDraw.Draw(img)
    draw.text((10, 10), f"synthetic:{sample_id}", fill=(0, 0, 0))
    return img


def _mock_box(image_id: object, cat: str, w: int, h: int) -> tuple[float, float, float, float]:
    """SENGAJA disalin persis dari models/mock.py::predict_detection agar GT sintetis
    == prediksi mock (lihat docstring modul). Duplikasi ini disengaja, bukan
    kemalasan -- menyalin logika lewat import akan membuat "GT" dan "prediksi model"
    diam-diam selalu identik walau salah satunya diubah, menyembunyikan bug."""
    seed = int(hashlib.sha256(f"{id(image_id)}:{cat}".encode()).hexdigest()[:8], 16)
    rng_frac = (seed % 1000) / 1000.0
    cx, cy = w * (0.3 + 0.4 * rng_frac), h * (0.3 + 0.4 * (1 - rng_frac))
    bw, bh = w * 0.25, h * 0.25
    x0, y0 = max(0, cx - bw / 2), max(0, cy - bh / 2)
    x1, y1 = min(w, cx + bw / 2), min(h, cy + bh / 2)
    return (x0, y0, x1, y1)


def load_samples(n_samples: int = 20) -> Iterator[SampleRef]:
    for i in range(n_samples):
        sample_id = f"synthetic_{i:04d}"
        w, h = 640, 480

        # PENTING: seed box GT harus dihitung dari objek Image YANG SAMA yang nanti
        # dipakai model (id(image) dipakai sebagai bagian seed, meniru cara
        # MockModelAdapter menghitungnya dari objek image yang diterimanya).
        # Karena itu gambar dibuat SEKALI di sini, bukan di load_image() -- kalau
        # load_image() bikin objek Image baru tiap dipanggil, id()-nya beda dan GT
        # tidak akan match prediksi mock lagi.
        image = _make_image(sample_id, w, h)
        ground_truth = {cat: [_mock_box(image, cat, w, h)] for cat in CATEGORIES}

        yield SampleRef(
            sample_id=sample_id,
            categories=CATEGORIES,
            ground_truth=ground_truth,
            load_image=lambda img=image: img,
        )
