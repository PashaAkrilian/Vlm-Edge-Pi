"""
Adapter model palsu (deterministik, tanpa GPU/download apapun) -- HANYA untuk
menguji harness (checkpoint/resume, metrics, run_eval.py) secara lokal tanpa
perlu model asli. JANGAN dipakai untuk hasil evaluasi sungguhan.

Perilakunya deterministik berdasarkan hash nama file gambar, supaya hasil re-run
bisa dibandingkan (penting untuk menguji logika resume: sample yang di-skip harus
menghasilkan angka akhir yang SAMA dengan kalau dijalankan sekaligus tanpa resume).
"""

from __future__ import annotations

import hashlib
from typing import Any

from PIL import Image

from .base import ModelAdapter


class MockModelAdapter(ModelAdapter):
    name = "mock"

    def __init__(self, noise_level: float = 0.15):
        """noise_level: seberapa besar box prediksi digeser dari GT (0 = sempurna,
        dipakai untuk simulasi model yang "cukup bagus tapi tidak sempurna" --
        supaya test harness juga menguji jalur TP/FP/FN campuran, bukan cuma
        TP semua atau FP semua)."""
        self.noise_level = noise_level
        self.loaded = False

    def load(self) -> None:
        self.loaded = True

    def predict_detection(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        if not self.loaded:
            raise RuntimeError("Panggil .load() dulu sebelum predict")
        w, h = image.size
        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        for cat in categories:
            seed = int(hashlib.sha256(f"{id(image)}:{cat}".encode()).hexdigest()[:8], 16)
            # Deterministik tapi "acak" -- box kira-kira di tengah gambar, ukuran &
            # posisi bervariasi per kategori supaya tidak semua kategori tumpang tindih.
            rng_frac = (seed % 1000) / 1000.0
            cx, cy = w * (0.3 + 0.4 * rng_frac), h * (0.3 + 0.4 * (1 - rng_frac))
            bw, bh = w * 0.25, h * 0.25
            x0, y0 = max(0, cx - bw / 2), max(0, cy - bh / 2)
            x1, y1 = min(w, cx + bw / 2), min(h, cy + bh / 2)
            boxes[cat] = [(x0, y0, x1, y1)]
        return {"raw_output": f"<mock output untuk {len(categories)} kategori>", "boxes": boxes}

    def predict_pointing(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        """[BARU 2026-09-12] Titik = TENGAH box yg sama dgn predict_detection --
        selalu jatuh di dalam mask persegi sintetis (lihat
        datasets/synthetic.py::load_samples_pointing), jadi F1=1.0 spt
        predict_detection saat dites lokal dgn GT yg didesain identik."""
        if not self.loaded:
            raise RuntimeError("Panggil .load() dulu sebelum predict")
        w, h = image.size
        points: dict[str, list[tuple[float, float]]] = {}
        for cat in categories:
            seed = int(hashlib.sha256(f"{id(image)}:{cat}".encode()).hexdigest()[:8], 16)
            rng_frac = (seed % 1000) / 1000.0
            cx, cy = w * (0.3 + 0.4 * rng_frac), h * (0.3 + 0.4 * (1 - rng_frac))
            points[cat] = [(cx, cy)]
        return {"raw_output": f"<mock pointing output untuk {len(categories)} kategori>", "points": points}

    def predict_visual_prompting(self, image: Image.Image, example_boxes) -> dict[str, Any]:
        """[BARU 2026-09-13] Kembalikan box `_mock_box` yg SAMA dgn predict_detection
        (bukan box contoh yg dikirim) -- cocok dgn GT di
        datasets/synthetic.py::load_samples_visual_prompting, jadi F1=1.0 by design."""
        if not self.loaded:
            raise RuntimeError("Panggil .load() dulu sebelum predict")
        w, h = image.size
        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        for cat in example_boxes:
            seed = int(hashlib.sha256(f"{id(image)}:{cat}".encode()).hexdigest()[:8], 16)
            rng_frac = (seed % 1000) / 1000.0
            cx, cy = w * (0.3 + 0.4 * rng_frac), h * (0.3 + 0.4 * (1 - rng_frac))
            bw, bh = w * 0.25, h * 0.25
            boxes[cat] = [(max(0, cx - bw / 2), max(0, cy - bh / 2),
                           min(w, cx + bw / 2), min(h, cy + bh / 2))]
        return {"raw_output": f"<mock VP output untuk {len(example_boxes)} kategori>", "boxes": boxes}

    def predict_ocr(self, image: Image.Image) -> dict[str, Any]:
        """[BARU 2026-09-13] OCR: TIDAK menerima daftar kategori (model memang
        tidak diberi tahu teks apa yang ada -- itu yang harus dibaca). Teks yang
        "terbaca" diambil dari konstanta OCR_PRED_TEXTS di datasets/synthetic.py,
        SENGAJA beda kapitalisasi/tanda baca dari versi ground-truth-nya supaya
        jalur normalisasi teks (metrics.normalize_ocr_text) ikut teruji."""
        if not self.loaded:
            raise RuntimeError("Panggil .load() dulu sebelum predict")
        from datasets.synthetic import OCR_PRED_TEXTS

        w, h = image.size
        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        for text in OCR_PRED_TEXTS:
            seed = int(hashlib.sha256(f"{id(image)}:{text}".encode()).hexdigest()[:8], 16)
            rng_frac = (seed % 1000) / 1000.0
            cx, cy = w * (0.3 + 0.4 * rng_frac), h * (0.3 + 0.4 * (1 - rng_frac))
            bw, bh = w * 0.25, h * 0.25
            boxes[text] = [(max(0, cx - bw / 2), max(0, cy - bh / 2),
                            min(w, cx + bw / 2), min(h, cy + bh / 2))]
        return {"raw_output": f"<mock OCR output: {len(boxes)} teks>", "boxes": boxes}
