"""
Adapter untuk Rex-Omni-3B (IDEA-Research). HANYA bisa jalan di environment dengan
GPU/TPU/CPU + RAM cukup (mis. kernel Kaggle) -- TIDAK bisa dites di laptop lokal
(RAM tidak cukup, lihat docs/panduan-raspberry-pi.md §4). Untuk tes lokal pakai
models/mock.py.

Semua keputusan device/attn_implementation di sini adalah pelajaran dari 2 bugfix
nyata di scripts/kaggle/rex-omni-baseline/rex_omni_baseline.py (lihat HANDOFF.md
2026-08-20 "lanjutan #2") -- JANGAN dihapus tanpa alasan kuat:
  1. pip install HARUS pakai `sys.executable -m pip`, bukan `pip` polos.
  2. attn_implementation HARUS eksplisit "sdpa" -- default wrapper "flash_attention_2"
     akan gagal karena paket flash-attn sengaja tidak diinstall.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

from PIL import Image

from .base import ModelAdapter

REPO_DIR = "/tmp/Rex-Omni"
REPO_URL = "https://github.com/IDEA-Research/Rex-Omni.git"


def _run(cmd: str) -> None:
    print(f"$ {cmd}", flush=True)
    subprocess.run(cmd, shell=True, check=True)


def _ensure_installed() -> None:
    """Clone + install Rex-Omni kalau belum ada. Idempotent -- aman dipanggil
    berkali-kali (mis. tiap kali kernel Kaggle di-restart untuk resume)."""
    if not os.path.exists(REPO_DIR):
        _run(f"git clone --depth 1 {REPO_URL} {REPO_DIR}")

    pip = f"{sys.executable} -m pip"
    _run(
        f"{pip} install -q matplotlib==3.10.6 Pillow==10.4.0 qwen_vl_utils==0.0.14 "
        "transformers==4.51.3 accelerate==1.10.1 pydantic==2.10.6"
    )
    cwd = os.getcwd()
    try:
        os.chdir(REPO_DIR)
        _run(f"{pip} install -q -e . --no-deps")
    finally:
        os.chdir(cwd)

    if REPO_DIR not in sys.path:
        sys.path.insert(0, REPO_DIR)


def detect_accelerator() -> tuple[str, Any]:
    """Sama seperti scripts/kaggle/rex-omni-baseline/rex_omni_baseline.py:
    GPU -> TPU -> CPU. Dikembalikan terpisah (bukan langsung di __init__) supaya
    bisa dites/dipanggil independen dan hasilnya dicatat di record JSONL (kolom
    'accelerator') untuk keperluan analisis nanti (mis. kalau ada anomali metrik,
    bisa dicek apakah berkorelasi dengan accelerator)."""
    import torch

    if torch.cuda.is_available():
        return "cuda", None
    try:
        import torch_xla.core.xla_model as xm

        return "tpu", xm.xla_device()
    except ImportError:
        return "cpu", None


class RexOmniAdapter(ModelAdapter):
    name = "rex-omni-3b"

    def __init__(self, model_path: str = "IDEA-Research/Rex-Omni"):
        self.model_path = model_path
        self._wrapper = None
        self.accelerator: str | None = None

    def load(self) -> None:
        _ensure_installed()
        accel, xla_device = detect_accelerator()
        self.accelerator = accel
        print(f"[rex-omni] Accelerator: {accel}")

        device_map = "auto" if accel == "cuda" else {"": xla_device if accel == "tpu" else "cpu"}

        from rex_omni import RexOmniWrapper

        self._wrapper = RexOmniWrapper(
            model_path=self.model_path,
            backend="transformers",
            max_tokens=2048,
            temperature=0.0,  # deterministik -- WAJIB, lihat metopen-design.md §6 (variabel kontrol)
            top_p=0.05,
            device_map=device_map,
            attn_implementation="sdpa",
        )

    def predict_detection(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        if self._wrapper is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")
        results = self._wrapper.inference(images=image, task="detection", categories=categories)
        result = results[0]
        raw_predictions = result.get("extracted_predictions", {})

        # Format Rex-Omni: {category: [{"type": "box", "coords": [x0,y0,x1,y1]}, ...]}
        # -> disederhanakan ke {category: [(x0,y0,x1,y1), ...]} untuk konsumsi metrics.py.
        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        for cat, preds in raw_predictions.items():
            cat_boxes = []
            for p in preds:
                if p.get("type") == "box" and len(p.get("coords", [])) == 4:
                    cat_boxes.append(tuple(p["coords"]))
            if cat_boxes:
                boxes[cat] = cat_boxes

        return {"raw_output": str(result.get("raw_output", "")), "boxes": boxes}

    def unload(self) -> None:
        import gc

        self._wrapper = None
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass
