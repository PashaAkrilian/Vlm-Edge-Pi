"""
Adapter untuk Rex-Omni-3B (IDEA-Research). HANYA bisa jalan di environment dengan
GPU/TPU/CPU + RAM cukup (mis. kernel Kaggle) -- TIDAK bisa dites di laptop lokal
(RAM tidak cukup, lihat docs/panduan/jetson-nano.md). Untuk tes lokal pakai
models/mock.py.

Semua keputusan device/attn_implementation di sini adalah pelajaran dari 2 bugfix
nyata di scripts/kaggle/rex-omni-baseline/rex_omni_baseline.py (lihat .agent/HANDOFF.md
2026-08-20 "lanjutan #2") -- JANGAN dihapus tanpa alasan kuat:
  1. pip install HARUS pakai `sys.executable -m pip`, bukan `pip` polos.
  2. attn_implementation HARUS eksplisit "sdpa" -- default wrapper "flash_attention_2"
     akan gagal karena paket flash-attn sengaja tidak diinstall.

Model di-download lewat huggingface_hub.snapshot_download() (BUKAN lewat
RexOmniWrapper(model_path="IDEA-Research/Rex-Omni") langsung) supaya kita punya
path lokal folder model yang jelas -- dipakai untuk cache ke Kaggle Model privat
(lihat models/kaggle_cache.py) supaya run berikutnya tidak download ulang dari HF.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

from PIL import Image

from .accelerator import detect_accelerator, device_map_for
from .base import ModelAdapter
from .kaggle_cache import save_to_cache, try_download_cached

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

    # ⚠️ [FIX 2026-09-08] Pillow SENGAJA DIHAPUS dari daftar ini -- sudah
    # dipin persis 10.4.0 di run_resume.py::install_deps() (dipanggil SEBELUM
    # fungsi ini). Install ulang Pillow versi lain di sini (dulu ada di baris
    # ini) TERBUKTI menyebabkan Image.open().convert() gagal AssertionError
    # untuk seluruh sampel -- lihat komentar install_deps() & .agent/HANDOFF.md
    # 2026-09-08. JANGAN tambahkan lagi tanpa alasan kuat + tes ulang.
    pip = f"{sys.executable} -m pip"
    _run(
        f"{pip} install -q matplotlib==3.10.6 qwen_vl_utils==0.0.14 "
        "transformers==4.51.3 accelerate==1.10.1 pydantic==2.10.6 kagglehub"
    )
    cwd = os.getcwd()
    try:
        os.chdir(REPO_DIR)
        _run(f"{pip} install -q -e . --no-deps")
    finally:
        os.chdir(cwd)

    if REPO_DIR not in sys.path:
        sys.path.insert(0, REPO_DIR)


class RexOmniAdapter(ModelAdapter):
    name = "rex-omni-3b"

    def __init__(self, model_path: str = "IDEA-Research/Rex-Omni", adapter_path: str | None = None):
        self.model_path = model_path
        # [2026-10-01, tuning seimbang K5] adapter LoRA hasil scripts/tuning/qlora_finetune.py (opsional).
        # Dipasang TANPA merge (PeftModel): merge ke bobot bf16 membulatkan delta LoRA yang kecil.
        self.adapter_path = adapter_path
        if adapter_path:
            self.name = "rex-omni-3b+qlora"
        self._wrapper = None
        self.accelerator: str | None = None

    def load(self) -> None:
        _ensure_installed()
        accel, xla_device = detect_accelerator()
        self.accelerator = accel
        print(f"[rex-omni] Accelerator: {accel}")

        device_map = device_map_for(accel, xla_device)

        local_model_dir = try_download_cached("rex-omni-3b")
        if local_model_dir is None:
            from huggingface_hub import snapshot_download

            print(f"[rex-omni] Cache miss, download dari HF: {self.model_path}")
            local_model_dir = snapshot_download(repo_id=self.model_path)
            # TODO: konfirmasi lisensi Rex-Omni yang persis (belum dicek, lihat
            # docs/riset/pemilihan-model.md §1.1) sebelum isi license_name.
            save_to_cache("rex-omni-3b", local_model_dir)

        from rex_omni import RexOmniWrapper

        # [FIX 2026-09-10] Parameter generation disamakan PERSIS ke default resmi
        # RexOmniWrapper & evaluation/inference_text_prompt.py (dicek langsung dari
        # source GitHub IDEA-Research/Rex-Omni saat investigasi gap presisi kalibrasi
        # -- lihat .agent/HANDOFF.md). Sebelumnya max_tokens=2048 (separuh default resmi
        # 4096, RISIKO NYATA motong output pada gambar dgn banyak kategori/objek)
        # dan top_p=0.05 (BUKAN gap nyata -- wrapper set do_sample=(temperature>0),
        # jadi dgn temperature=0.0 HF generate() pakai greedy & MENGABAIKAN top_p/
        # top_k sepenuhnya; ditulis eksplisit di sini cuma utk kejelasan kode).
        # repetition_penalty TIDAK pernah di-override sebelumnya -- otomatis sudah
        # jatuh ke default wrapper 1.05 (SAMA dgn resmi), ditulis eksplisit di sini
        # supaya tidak bergantung diam-diam ke default upstream yang bisa berubah.
        self._wrapper = RexOmniWrapper(
            model_path=local_model_dir,
            backend="transformers",
            max_tokens=4096,
            temperature=0.0,  # deterministik -- WAJIB, lihat desain-penelitian.md §6 (variabel kontrol)
            top_p=0.8,
            top_k=1,
            repetition_penalty=1.05,
            device_map=device_map,
            attn_implementation="sdpa",
        )
        if self.adapter_path:
            from peft import PeftModel

            print(f"[rex-omni] pasang adapter LoRA: {self.adapter_path}", flush=True)
            pm = PeftModel.from_pretrained(self._wrapper.model, self.adapter_path).eval()
            if os.environ.get("VLM_EDGE_MERGE_ADAPTER") == "1":    # hanya utk uji ekuivalensi merge (K5); bawaan = TANPA merge
                print("[rex-omni] adapter DIGABUNG ke bobot (merge_and_unload) -- uji ekuivalensi", flush=True)
                pm = pm.merge_and_unload()
            self._wrapper.model = pm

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

    def predict_pointing(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        """[BARU 2026-09-12] task="pointing" resmi di RexOmniWrapper (dicek ke
        source rex_omni/tasks.py: prompt "Point to {categories}.", output
        format "points" -- BEDA dari "boxes" format Detection, coords 1 titik
        [x,y] bukan 4 angka). BELUM diverifikasi live -- pola parsing sama
        dgn predict_detection (yg SUDAH 3x tervalidasi live), ganti
        p.get("type")=="box" jadi "point" & panjang coords 2 bukan 4."""
        if self._wrapper is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")
        results = self._wrapper.inference(images=image, task="pointing", categories=categories)
        result = results[0]
        raw_predictions = result.get("extracted_predictions", {})

        points: dict[str, list[tuple[float, float]]] = {}
        for cat, preds in raw_predictions.items():
            cat_points = []
            for p in preds:
                if p.get("type") == "point" and len(p.get("coords", [])) == 2:
                    cat_points.append(tuple(p["coords"]))
            if cat_points:
                points[cat] = cat_points

        return {"raw_output": str(result.get("raw_output", "")), "points": points}

    def predict_visual_prompting(
        self, image: Image.Image, example_boxes: dict[str, list[tuple[float, float, float, float]]]
    ) -> dict[str, Any]:
        """[BARU 2026-09-13] task="visual_prompting" resmi RexOmniWrapper. Dicek ke
        source `rex_omni/wrapper.py::inference()` (WebFetch): parameter
        `visual_prompt_boxes` menerima box PIKSEL (dinormalisasi internal ke bins),
        dan SEMUA box contoh dipetakan ke SATU label implisit "object_1" -- artinya
        1 PANGGILAN PER KATEGORI (tidak bisa multi-kategori sekaligus spt Detection).
        Hasil model berlabel "object_1", dipetakan balik ke nama kategori asli oleh
        caller loop di bawah."""
        if self._wrapper is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        raw_outputs = []
        for cat, examples in example_boxes.items():
            results = self._wrapper.inference(
                images=image,
                task="visual_prompting",
                visual_prompt_boxes=[list(b) for b in examples],
            )
            result = results[0]
            raw_outputs.append(f"[{cat}] {result.get('raw_output', '')}")
            cat_boxes = []
            for preds in result.get("extracted_predictions", {}).values():
                for p in preds:
                    if p.get("type") == "box" and len(p.get("coords", [])) == 4:
                        cat_boxes.append(tuple(p["coords"]))
            if cat_boxes:
                boxes[cat] = cat_boxes

        return {"raw_output": "\n".join(raw_outputs), "boxes": boxes}

    def predict_ocr(self, image: Image.Image) -> dict[str, Any]:
        """[BARU 2026-09-13] task="ocr_box" resmi RexOmniWrapper (dicek
        rex_omni/tasks.py via WebFetch: prompt "Detect all {categories} and
        recognize them.", output format "boxes_with_text"). `categories=["word"]`
        mengikuti anotasi eval RESMI TotalText (`categories: ["word"]`, lihat
        datasets/ocr_totaltext.py) -- bukan tebakan.

        Hasil `extracted_predictions` di-key oleh TEKS yang terbaca (bukan nama
        kelas) -- itu memang yang dibutuhkan matching OCR."""
        if self._wrapper is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")
        results = self._wrapper.inference(images=image, task="ocr_box", categories=["word"])
        result = results[0]

        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        for text, preds in result.get("extracted_predictions", {}).items():
            text_boxes = [tuple(p["coords"]) for p in preds
                          if p.get("type") == "box" and len(p.get("coords", [])) == 4]
            if text_boxes:
                boxes[str(text)] = text_boxes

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
