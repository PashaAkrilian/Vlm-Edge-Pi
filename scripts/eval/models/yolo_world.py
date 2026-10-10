"""
Adapter untuk YOLO-World-S (Tencent AI Lab / AILab-CVC). Pembanding
*cost-of-language* (desain-penelitian.md §2.1, RQ3) -- detector cepat & ringan,
tapi bahasanya terbatas ke daftar kategori (bukan referring expression
kompleks seperti Rex-Omni).

SENGAJA TIDAK lewat Kaggle Models atau mirror HF pihak ketiga -- hasil riset
2026-08-20 (lihat .agent/HANDOFF.md): tidak ada yang resmi dari Tencent/AILab-CVC di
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

from .base import ModelAdapter, TaskUnsupportedByModelError

# yolov8s-worldv2.pt = varian Small (S) versi 2 (RepVL-PAN yang lebih baru).
# Lihat docs/riset/pemilihan-model.md §1.1 -- checkpoint persis
# di Kaggle Models/HF wondervictor tidak jelas, ini pakai jalur resmi Ultralytics.
DEFAULT_CHECKPOINT = "yolov8s-worldv2.pt"


def _ensure_installed() -> None:
    pip = f"{sys.executable} -m pip"
    # ⚠️ [Catatan 2026-09-10, BELUM diverifikasi live] `ultralytics` TIDAK dipin --
    # requirements internalnya bisa menarik versi torch/torchvision berbeda dari yang
    # sudah dipin run_resume.py (torch==2.7.1+torchvision==0.22.1, wajib utk GPU P100
    # -- lihat komentar di situ). pip SEHARUSNYA tidak reinstall dependency yg sudah
    # terpenuhi tanpa constraint eksplisit dari ultralytics, tapi ini BELUM pernah
    # dites nyata di Kaggle. Kalau load() adapter ini gagal dgn gejala mirip bug
    # torch/torchvision sebelumnya (.agent/HANDOFF.md 2026-09-08 -- "operator ... does not
    # exist" atau sejenisnya), cek dulu versi torch/torchvision SETELAH baris ini
    # jalan sebelum asumsi penyebab lain. yolo-world kebetulan MODEL TERAKHIR di
    # MODEL_REGISTRY (run_eval.py) -- kalau baris ini benar2 corrupt environment,
    # dampaknya tidak menjalar ke skenario model lain SELAMA urutan registry tidak
    # diubah (lihat run_fase_a.py, tiap skenario diisolasi try/except, TAPI environment
    # pip-nya dibagi 1 kernel yang sama).
    subprocess.run(f"{pip} install -q ultralytics", shell=True, check=True)


class YOLOWorldAdapter(ModelAdapter):
    name = "yolo-world-s"

    def __init__(self, checkpoint: str = DEFAULT_CHECKPOINT, confidence_threshold: float = 0.05,
                 adapter_path: str | None = None):
        # [2026-10-01, tuning seimbang K5] `adapter_path` = bobot YOLO-World hasil fine-tuning (.pt utuh; YOLO
        # tidak memakai LoRA) menggantikan checkpoint bawaan. Ambang tetap 0,05 = konfigurasi Fase A.
        self.checkpoint = adapter_path or checkpoint
        if adapter_path:
            self.name = "yolo-world-s+tuned"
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
        scores: dict[str, list[float]] = {}
        if result.boxes is not None:
            xyxy = result.boxes.xyxy.tolist()  # pixel absolut, sudah di-rescale ke gambar asli oleh ultralytics
            cls_idx = result.boxes.cls.tolist()
            confs = result.boxes.conf.tolist()
            for box, ci, sc in zip(xyxy, cls_idx, confs):
                cat = categories[int(ci)]
                boxes.setdefault(cat, []).append(tuple(box))
                scores.setdefault(cat, []).append(float(sc))

        # [BARU 2026-10-08, A-fix] "scores" (selaras urutan "boxes") dipakai run_eval bila save_scores -> ambang τ dapat
        # dipilih lewat validasi OFFLINE tanpa inferensi ulang. Kunci tambahan ini tidak mengubah kontrak lama.
        return {"raw_output": f"<{len(xyxy) if result.boxes is not None else 0} deteksi>", "boxes": boxes, "scores": scores}

    def predict_pointing(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        """[BARU 2026-09-12] YOLO-World BUKAN model generatif -- tidak punya
        konsep "pointing" native sama sekali (output selalu box). Adaptasi wajar
        & umum dipakai di literatur pointing-dari-detector: titik = TITIK TENGAH
        tiap box terdeteksi. Ini valid secara metodologis (jawab RQ3
        cost-of-language: seberapa jauh detector box-only bisa "meniru" pointing
        tanpa pemahaman bahasa/titik eksplisit), BUKAN trik menghindari
        implementasi asli -- tidak ada "asli"-nya utk model non-generatif."""
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        self._model.set_classes(categories)
        results = self._model.predict(image, conf=self.confidence_threshold, verbose=False)
        result = results[0]

        points: dict[str, list[tuple[float, float]]] = {}
        if result.boxes is not None:
            xyxy = result.boxes.xyxy.tolist()
            cls_idx = result.boxes.cls.tolist()
            for (x1, y1, x2, y2), ci in zip(xyxy, cls_idx):
                cat = categories[int(ci)]
                points.setdefault(cat, []).append(((x1 + x2) / 2, (y1 + y2) / 2))

        return {"raw_output": f"<{len(xyxy) if result.boxes is not None else 0} deteksi (titik tengah)>",
                "points": points}

    def predict_visual_prompting(self, image: Image.Image, example_boxes) -> dict[str, Any]:
        """[BARU 2026-09-13] YOLO-World **TIDAK MAMPU** visual prompting secara
        arsitektur: satu-satunya jalur input vocabulary adalah `set_classes()`
        yang menerima **nama kelas TEKS**; tidak ada jalur untuk memberi box
        contoh (image/box exemplar) sama sekali di API `ultralytics.YOLOWorld`.
        Ini **temuan Task Coverage yang SAH** (RQ3 cost-of-language: detector
        prompt-teks tidak bisa prompt-by-example), BUKAN gap engineering --
        karena itu `TaskUnsupportedByModelError`, bukan `TaskNotImplementedError`.

        Catatan: ada riset YOLO-World varian image-prompt, TAPI checkpoint resmi
        `yolov8s-worldv2.pt` lewat ultralytics (yang dipakai proyek ini, lihat
        docstring modul) tidak mengeksposnya."""
        raise TaskUnsupportedByModelError(
            "YOLO-World hanya menerima prompt TEKS (set_classes), tidak ada jalur "
            "box-contoh untuk visual prompting -- keterbatasan arsitektur model, "
            "dicatat sbg Task Coverage (desain-penelitian.md §12.1)"
        )

    def predict_ocr(self, image: Image.Image) -> dict[str, Any]:
        """[BARU 2026-09-13] YOLO-World **TIDAK MAMPU** OCR: ia detector
        box murni tanpa kemampuan MEMBACA teks sama sekali (tidak ada decoder
        teks/bahasa di arsitekturnya -- output cuma box + indeks kelas dari
        vocabulary yang kita berikan). Bahkan kalau diberi kelas "text", ia
        cuma bisa menandai LOKASI, tidak bisa menghasilkan string bacaannya --
        padahal matching OCR mencocokkan per STRING TEKS (lihat
        datasets/ocr_totaltext.py). Temuan Task Coverage yang SAH (RQ3), BUKAN
        gap engineering -> TaskUnsupportedByModelError."""
        raise TaskUnsupportedByModelError(
            "YOLO-World tidak punya kemampuan membaca teks (tidak ada decoder "
            "teks di arsitekturnya) -- OCR mustahil, dicatat sbg Task Coverage "
            "(desain-penelitian.md §12.1)"
        )

    def unload(self) -> None:
        self._model = None
