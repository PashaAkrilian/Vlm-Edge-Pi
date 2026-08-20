"""
Adapter untuk YOLO-World-S (Tencent AI Lab / AILab-CVC). Pembanding
*cost-of-language* (metopen-design.md §2.1, RQ3) -- detector cepat & ringan,
tapi bahasanya terbatas ke daftar kategori (bukan referring expression
kompleks seperti Rex-Omni).

SENGAJA TIDAK lewat Kaggle Models atau mirror HF pihak ketiga -- hasil riset
2026-08-20 (lihat HANDOFF.md): tidak ada yang resmi dari Tencent/AILab-CVC di
Kaggle Models, cuma upload komunitas yang kualitas/versinya tidak terjamin.
Solusinya: paket `ultralytics` resmi sudah native support YOLO-World dan
auto-download checkpoint terverifikasi dari CDN resmi mereka sendiri.

TIDAK pakai kaggle_cache.py (beda dari 3 adapter VLM lain) -- checkpoint
YOLO-World kecil (puluhan MB, bukan GB seperti VLM 3B), jadi manfaat caching
jauh lebih kecil dibanding kompleksitas tambahannya. `ultralytics` sendiri
sudah cache checkpoint di local disk kernel setelah download pertama per sesi.

⚠️ BELUM PERNAH DITES LIVE. Beda paradigma dari 4 model lain: bukan VLM
generatif (tidak ada "raw_output" teks bebas) -- output langsung berupa box +
kelas + confidence terstruktur dari `ultralytics`, tidak perlu parsing regex/JSON.
"""

from __future__ import annotations

import subprocess
import sys
from typing import Any

from PIL import Image

from .base import ModelAdapter

# yolov8s-worldv2.pt = varian Small (S) versi 2 (RepVL-PAN yang lebih baru).
# Lihat docs/pemilihan-model-dan-teknik-kompresi.md §1.1 -- checkpoint persis
# di Kaggle Models/HF wondervictor tidak jelas, ini pakai jalur resmi Ultralytics.
DEFAULT_CHECKPOINT = "yolov8s-worldv2.pt"


def _ensure_installed() -> None:
    pip = f"{sys.executable} -m pip"
    subprocess.run(f"{pip} install -q ultralytics", shell=True, check=True)


class YOLOWorldAdapter(ModelAdapter):
    name = "yolo-world-s"

    def __init__(self, checkpoint: str = DEFAULT_CHECKPOINT, confidence_threshold: float = 0.05):
        self.checkpoint = checkpoint
        # Threshold RENDAH sengaja -- kita mau lihat semua kandidat deteksi model
        # (matching TP/FP/FN di metrics.py yang menentukan mana yang "benar",
        # bukan threshold confidence internal YOLO). Threshold default ultralytics
        # (0.25/0.5) akan menyembunyikan prediksi yang harusnya ikut dihitung FP.
        self.confidence_threshold = confidence_threshold
        self._model = None
        self.accelerator = "n/a (ultralytics auto-detect internal)"

    def load(self) -> None:
        _ensure_installed()
        from ultralytics import YOLOWorld

        print(f"[yolo-world] Load checkpoint: {self.checkpoint} (auto-download dari CDN resmi Ultralytics kalau belum ada)")
        self._model = YOLOWorld(self.checkpoint)

    def predict_detection(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        # set_classes() = "prompt-then-detect" khas YOLO-World -- vocabulary
        # di-embed jadi bobot model SEBELUM inference, bukan dikirim tiap panggilan
        # predict() (lihat artikel/YOLO-World.pdf untuk penjelasan RepVL-PAN).
        self._model.set_classes(categories)
        results = self._model.predict(image, conf=self.confidence_threshold, verbose=False)
        result = results[0]

        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        if result.boxes is not None:
            xyxy = result.boxes.xyxy.tolist()  # pixel absolut, sudah di-rescale ke gambar asli oleh ultralytics
            cls_idx = result.boxes.cls.tolist()
            for box, ci in zip(xyxy, cls_idx):
                cat = categories[int(ci)]
                boxes.setdefault(cat, []).append(tuple(box))

        return {"raw_output": f"<{len(xyxy) if result.boxes is not None else 0} deteksi>", "boxes": boxes}

    def unload(self) -> None:
        self._model = None
