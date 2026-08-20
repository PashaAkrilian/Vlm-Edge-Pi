"""
Interface umum dataset loader. Desain sengaja LAZY (gambar tidak di-load sampai
`load_image()` dipanggil) -- supaya run_eval.py bisa cek `checkpoint.is_done(sample_id)`
DULU sebelum buang waktu decode gambar untuk sample yang mau di-skip (penting untuk
dataset besar seperti COCO 27GB di Kaggle, lihat docs/panduan-raspberry-pi.md §4).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from PIL import Image


@dataclass
class SampleRef:
    sample_id: str
    categories: list[str]
    # Ground truth per kategori, format xyxy piksel absolut terhadap gambar ASLI
    # (belum di-resize) -- normalisasi ke skala [0,1000] terjadi di metrics.py.
    ground_truth: dict[str, list[tuple[float, float, float, float]]]
    load_image: Callable[[], Image.Image]


DatasetLoader = Callable[[int], Iterator[SampleRef]]
"""Setiap dataset loader = fungsi (n_samples: int) -> Iterator[SampleRef].
Kenapa fungsi, bukan class: cukup untuk kebutuhan sekarang (baca-saja, sekali jalan
per run), dan gampang ditambah dataset baru tanpa boilerplate class per dataset."""
