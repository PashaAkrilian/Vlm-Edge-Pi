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
from .coco_pointing import PointingSampleRef
from .coco_visual_prompting import VisualPromptingSampleRef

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


def load_samples_pointing(n_samples: int = 20) -> Iterator[PointingSampleRef]:
    """[BARU 2026-09-12] Analog `load_samples()` tapi utk task Pointing -- mask GT
    = box yg SAMA (`_mock_box`) diubah jadi poligon 4-titik persegi (bukan lingkaran/
    bentuk bebas -- cukup utk uji harness, TIDAK perlu mirip mask nyata). Konsisten
    dgn `MockModelAdapter.predict_pointing()` yg mengembalikan titik TENGAH box yg
    SAMA -- selalu jatuh di dalam mask persegi ini, jadi F1=1.0 sama seperti
    `load_samples()`/`predict_detection()` (lihat docstring modul)."""
    for i in range(n_samples):
        sample_id = f"synthetic_pointing_{i:04d}"
        w, h = 640, 480
        image = _make_image(sample_id, w, h)

        ground_truth_masks: dict[str, list] = {}
        for cat in CATEGORIES:
            x0, y0, x1, y1 = _mock_box(image, cat, w, h)
            polygon = [x0, y0, x1, y0, x1, y1, x0, y1]  # persegi, urutan searah jarum jam
            ground_truth_masks[cat] = [[polygon]]  # list-of-polygons per instance (format COCO)

        yield PointingSampleRef(
            sample_id=sample_id,
            categories=CATEGORIES,
            ground_truth_masks=ground_truth_masks,
            load_image=lambda img=image: img,
        )


def load_samples_visual_prompting(n_samples: int = 20) -> Iterator[VisualPromptingSampleRef]:
    """[BARU 2026-09-13] Analog `load_samples()` utk Visual Prompting. Box CONTOH
    dibuat digeser sedikit dari box GT (biar bukan box yang sama persis -- meniru
    kondisi nyata: contoh = instance LAIN dari kategori yang sama). GT-nya tetap
    `_mock_box` yang SAMA dgn yang dihasilkan MockModelAdapter.predict_visual_
    prompting(), jadi F1=1.0 by design spt loader lain (lihat docstring modul)."""
    for i in range(n_samples):
        sample_id = f"synthetic_vp_{i:04d}"
        w, h = 640, 480
        image = _make_image(sample_id, w, h)

        example_boxes: dict[str, list] = {}
        ground_truth: dict[str, list] = {}
        for cat in CATEGORIES:
            x0, y0, x1, y1 = _mock_box(image, cat, w, h)
            # Contoh: box yang sama digeser 20px (instance "lain" secara sintetis)
            example_boxes[cat] = [(max(0, x0 - 20), max(0, y0 - 20),
                                   max(1, x1 - 20), max(1, y1 - 20))]
            ground_truth[cat] = [(x0, y0, x1, y1)]

        yield VisualPromptingSampleRef(
            sample_id=sample_id,
            categories=CATEGORIES,
            example_boxes=example_boxes,
            ground_truth=ground_truth,
            load_image=lambda img=image: img,
        )


# Kata "terbaca" sintetis untuk task OCR. Ditulis dua versi SENGAJA BEDA
# ejaan/kapitalisasi/tanda-baca-nya:
#   OCR_GT_TEXTS   -> dipakai sebagai ground-truth
#   OCR_PRED_TEXTS -> dipakai MockModelAdapter.predict_ocr() (models/mock.py)
# Keduanya HARUS menghasilkan kunci yang sama setelah metrics.normalize_ocr_text()
# (lowercase + buang non-huruf). Jadi kalau normalisasi teks rusak/ dihapus, tes
# end-to-end dry-run OCR akan turun dari F1=1.0 -- itu justru tujuannya: bikin
# regresi normalisasi KETAHUAN, bukan lolos diam-diam.
OCR_GT_TEXTS = ["STOP", "Cafe!", "Open 24"]
OCR_PRED_TEXTS = ["stop", "cafe", "open"]


def load_samples_ocr(n_samples: int = 20) -> Iterator[SampleRef]:
    """[BARU 2026-09-13] Analog `load_samples()` untuk OCR. Bedanya: "kategori" =
    STRING TEKS, dan model TIDAK diberi daftar teksnya (lihat
    datasets/ocr_totaltext.py). Box GT tetap `_mock_box` yang sama dgn
    MockModelAdapter, jadi F1=1.0 by design ASALKAN normalisasi teks bekerja."""
    for i in range(n_samples):
        sample_id = f"synthetic_ocr_{i:04d}"
        w, h = 640, 480
        image = _make_image(sample_id, w, h)

        ground_truth: dict[str, list] = {}
        for gt_text, pred_text in zip(OCR_GT_TEXTS, OCR_PRED_TEXTS):
            # Box di-seed pakai teks versi PREDIKSI supaya identik dgn box yang
            # dihasilkan mock (mock cuma tahu OCR_PRED_TEXTS, tidak tahu GT).
            ground_truth[gt_text] = [_mock_box(image, pred_text, w, h)]

        yield SampleRef(
            sample_id=sample_id,
            categories=list(OCR_GT_TEXTS),
            ground_truth=ground_truth,
            load_image=lambda img=image: img,
        )
