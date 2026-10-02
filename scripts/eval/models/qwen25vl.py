"""
Adapter untuk Qwen2.5-VL-3B-Instruct (Qwen Team, Alibaba). VLM general-purpose
(BUKAN grounding-specialized seperti Rex-Omni) -- salah satu dari 5 model
komparasi (desain-penelitian.md §2.1), untuk RQ2: apakah model grounding-specialized
(Rex-Omni, fine-tuned dari base yang SAMA) benar-benar lebih baik dari base
model VLM general-purpose biasa untuk tugas grounding?

⚠️ BELUM PERNAH DITES LIVE (beda dari Rex-Omni yang sudah 3x dicoba nyata di
Kaggle, lihat .agent/HANDOFF.md) -- ditulis dari riset dokumentasi resmi (cookbook Qwen,
diskusi komunitas soal rescaling koordinat). Kemungkinan ada bug yang baru
ketahuan pas run pertama -- itu wajar & sudah diekspektasikan, bukan tanda
harness salah (sama seperti pengalaman nyata di Rex-Omni sebelumnya).

Poin teknis penting -- SKALA KOORDINAT OUTPUT:
Qwen2.5-VL mengembalikan box [x1,y1,x2,y2] relatif terhadap ukuran gambar yang
SUDAH DI-RESIZE untuk diproses model (bukan ukuran gambar asli) -- lihat diskusi
resmi https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct/discussions/13. Supaya
tahu persis ukuran resize-nya (bukan menebak/introspeksi image_grid_thw setelah
proses), kita KONTROL SENDIRI resize-nya (_smart_resize, kelipatan 28px sesuai
patch size Qwen) dan kirim resized_width/resized_height eksplisit ke processor
-- baru rescale balik ke ukuran gambar ASLI sebelum dikembalikan dari
predict_detection() (kontrak `boxes`: SELALU pixel absolut relatif gambar asli,
sama seperti adapter lain -- lihat models/base.py).

⚠️ Keterbatasan yang diketahui (belum diselesaikan, "bertahap"): kategori hasil
deteksi dicocokkan ke `sample.categories` lewat STRING MATCHING PERSIS (case-
sensitive). Model general-purpose seperti ini bisa saja mengeluarkan label yang
sedikit beda dari kategori yang diminta (mis. "cats" vs "cat") -- box valid tapi
"hilang" karena key dict tidak cocok. Ini beda dari Rex-Omni yang memang
di-training untuk grounding presisi sesuai kategori yang diberikan. Kalau nanti
terlihat banyak false negative aneh untuk model ini, cek dulu isu ini sebelum
menyalahkan model/kompresi.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from typing import Any

from PIL import Image

from .accelerator import detect_accelerator, device_map_for
from .base import ModelAdapter
from .kaggle_cache import save_to_cache, try_download_cached


def _smart_resize(width: int, height: int, max_size: int = 1280, factor: int = 28) -> tuple[int, int]:
    """Resize supaya dimensi terbesar <= max_size DAN kelipatan `factor` piksel
    (patch size Qwen2.5-VL) -- dilakukan manual (bukan diserahkan ke default
    qwen_vl_utils) supaya kita TAHU PERSIS resized_width/resized_height yang
    dipakai, untuk rescale koordinat output balik ke gambar asli."""
    if max(width, height) > max_size:
        ratio = max_size / max(width, height)
        width, height = int(width * ratio), int(height * ratio)
    width = max(factor, (width // factor) * factor)
    height = max(factor, (height // factor) * factor)
    return width, height


def _ensure_installed() -> None:
    pip = f"{sys.executable} -m pip"
    subprocess.run(
        f"{pip} install -q transformers==4.51.3 accelerate==1.10.1 "
        "qwen_vl_utils==0.0.14 kagglehub",
        shell=True, check=True,
    )


def _parse_qwen_json_boxes(
    text: str, label_key: str | tuple[str, ...] = "label"
) -> list[tuple[float, float, float, float, str]]:
    """Parse output JSON `[{"bbox_2d": [x1,y1,x2,y2], "label": "..."}]`. Model
    kadang membungkus JSON dalam code fence markdown atau menambah teks
    pembuka/penutup -- cari blok `[...]` pertama via regex, BUKAN `json.loads()`
    langsung ke seluruh string (rawan gagal total kalau ada teks di luar JSON).

    `label_key` boleh berupa TUPLE nama field kandidat, dicoba berurutan sampai
    ketemu yang non-kosong. Dipakai OCR (`predict_ocr`): prompt kita minta field
    "text", tapi model generatif sering memilih sinonim sendiri ("text_content",
    "content", atau tetap "label"). Ini BUKAN paranoia berlebihan -- pola kegagalan
    persis itu sudah 2x terjadi nyata di adapter InternVL2 (F1=0.0000 gara2 asumsi
    format output, .agent/HANDOFF.md 2026-09-10/12), dan tiap kali harganya 1 skenario GPU
    penuh terbuang. Untuk Detection, default "label" dipertahankan apa adanya
    (konvensi resmi Qwen), jadi perilaku lama tidak berubah.

    Kegagalan parse TOTAL dikembalikan sebagai list kosong (BUKAN exception) --
    ini berarti 0 prediksi untuk sample tsb, dihitung run_eval.py sebagai FN untuk
    semua GT (bukan error fatal harness). "Gagal menghasilkan format valid"
    adalah temuan yang sah untuk dicatat (lihat metrics.py, desain-penelitian.md §2.3),
    bukan bug harness.

    ⚠️ [FIX 2026-09-13, terverifikasi live Fase A kernel v10] Dua pola kegagalan
    NYATA ditemukan di A8 (qwen2.5-vl/ocr, F1=0.0247 padahal cuma 1 sample error):
      1. **Trailing comma** (250 dari 262 sample 0-prediksi): model konsisten
         mengeluarkan `[..., {...},\n]` -- valid JavaScript, BUKAN JSON standar.
         `json.loads()` gagal TOTAL karenanya, walau isinya benar & lengkap.
         Fix: buang trailing comma sebelum `]`/`}` via regex sebelum parse --
         standard rescue utk output LLM, bukan menerima format longgar sembarangan.
      2. **JSON terpotong** (12 sample, gambar padat teks -- mentok
         `max_new_tokens=2048`): daftar tidak pernah ditutup `]`. INI GENUINE
         over-generation/halusinasi (mirip pola LocateAnything), BUKAN dipaksa
         "selesai" -- tapi objek individual SEBELUM titik potong sudah lengkap.
         Fix: kalau parse array penuh tetap gagal, ekstrak objek `{...}` satu-satu
         via regex dan parse tiap satu -- objek terakhir yang genuinely terpotong
         di tengah akan gagal sendiri (dilewati), TIDAK dipaksa ditebak. Ini
         menyelamatkan hasil yang sudah lengkap, bukan mengarang yang belum ada.
    """
    cleaned = re.sub(r",(\s*[\]}])", r"\1", text)  # buang trailing comma (pola 1)
    match = re.search(r"\[.*\]", cleaned, re.DOTALL)
    items = None
    if match:
        try:
            items = json.loads(match.group(0))
        except json.JSONDecodeError:
            items = None

    if items is None:
        # Fallback pola 2: array penuh gagal (biasanya krn terpotong) -- coba
        # selamatkan objek per-satu. `\{[^{}]*\}` sengaja NON-NESTED (bbox_2d
        # cuma array angka, tidak ada `{}` bersarang di objek yang kita cari).
        items = []
        for obj_match in re.finditer(r"\{[^{}]*\}", cleaned):
            try:
                items.append(json.loads(obj_match.group(0)))
            except json.JSONDecodeError:
                continue  # objek yg genuinely terpotong di tengah -- dilewati, bukan ditebak

    results = []
    for item in items:
        try:
            x1, y1, x2, y2 = item["bbox_2d"]
            keys = (label_key,) if isinstance(label_key, str) else label_key
            label = ""
            for k in keys:
                label = str(item.get(k, "")).strip()
                if label:
                    break
            results.append((float(x1), float(y1), float(x2), float(y2), label))
        except (KeyError, ValueError, TypeError):
            continue
    return results


def _parse_qwen_json_points(text: str) -> list[tuple[float, float, str]]:
    """[BARU 2026-09-12] Analog `_parse_qwen_json_boxes` tapi utk titik --
    `[{"point_2d": [x,y], "label": "..."}]`. Qwen2.5-VL TIDAK punya konvensi
    "point_2d" resmi terdokumentasi (beda dari "bbox_2d" yg memang didukung
    resmi) -- key ini dipilih krn konsisten scr gaya dgn "bbox_2d" & model
    umumnya cukup baik generalisasi format JSON serupa, TAPI BELUM
    diverifikasi live. Kalau nanti hasil live nunjukkan 0 parse sama sekali,
    cek raw_output dulu (lihat run_eval.py -- raw_output disimpan otomatis
    kalau prediksi kosong total) sebelum ganti format, pola yg sama persis
    yang berhasil menyelesaikan kasus serupa di InternVL2 (.agent/HANDOFF.md 2026-09-12)."""
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if not match:
        return []
    try:
        items = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []

    results = []
    for item in items:
        try:
            x, y = item["point_2d"]
            # ⚠️ [2026-10-02] sebelumnya `item.get(label_key, ...)` -- `label_key` TIDAK ada di fungsi ini (sisa refactor OCR
            # 2026-09-13) -> NameError (tak ditangkap `except` di bawah) utk SETIAP respons Pointing yang valid.
            # Angka Fase A (A6) tak terdampak (dihitung sebelum refactor), tapi menjalankan ulang Pointing Qwen rusak.
            label = str(item.get("label", "")).strip()
            results.append((float(x), float(y), label))
        except (KeyError, ValueError, TypeError):
            continue
    return results


class Qwen25VLAdapter(ModelAdapter):
    name = "qwen2.5-vl-3b-instruct"

    def __init__(self, model_path: str = "Qwen/Qwen2.5-VL-3B-Instruct", adapter_path: str | None = None):
        self.model_path = model_path
        # [2026-10-01, tuning seimbang K5] adapter LoRA hasil scripts/tuning/qlora_finetune.py --format qwen.
        # Dipasang TANPA merge (PeftModel): merge ke bobot bf16 membulatkan delta LoRA yang kecil.
        self.adapter_path = adapter_path
        if adapter_path:
            self.name = "qwen2.5-vl-3b-instruct+qlora"
        self._model = None
        self._processor = None
        self.accelerator: str | None = None

    def load(self) -> None:
        _ensure_installed()
        accel, xla_device = detect_accelerator()
        self.accelerator = accel
        print(f"[qwen2.5-vl] Accelerator: {accel}")
        device_map = device_map_for(accel, xla_device)

        local_model_dir = try_download_cached("qwen2.5-vl-3b-instruct")
        if local_model_dir is None:
            from huggingface_hub import snapshot_download

            print(f"[qwen2.5-vl] Cache miss, download dari HF: {self.model_path}")
            local_model_dir = snapshot_download(repo_id=self.model_path)
            # "other" -- Qwen Research License bukan lisensi OSI standar,
            # lihat docs/riset/pemilihan-model.md §1.1.
            save_to_cache("qwen2.5-vl-3b-instruct", local_model_dir, license_name="other")

        from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

        self._model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            local_model_dir,
            torch_dtype="bfloat16" if accel != "cpu" else "float32",
            device_map=device_map,
            attn_implementation="sdpa",  # pelajaran dari Rex-Omni, lihat models/rex_omni.py
        )
        self._processor = AutoProcessor.from_pretrained(local_model_dir)
        if self.adapter_path:
            from peft import PeftModel

            print(f"[qwen2.5-vl] pasang adapter LoRA: {self.adapter_path}", flush=True)
            import os

            self._model = PeftModel.from_pretrained(self._model, self.adapter_path).eval()
            if os.environ.get("VLM_EDGE_MERGE_ADAPTER") == "1":    # hanya utk uji ekuivalensi merge (K5); bawaan = TANPA merge
                print("[qwen2.5-vl] adapter DIGABUNG ke bobot (merge_and_unload) -- uji ekuivalensi", flush=True)
                self._model = self._model.merge_and_unload()

    def predict_detection(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        orig_w, orig_h = image.size
        resized_w, resized_h = _smart_resize(orig_w, orig_h)

        cats_str = ", ".join(categories)
        prompt = (
            f"Detect all instances of these categories: {cats_str}. "
            f'Output a JSON list where each item is {{"bbox_2d": [x1, y1, x2, y2], '
            f'"label": "<category>"}}.'
        )
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "image": image,
                        "resized_width": resized_w,
                        "resized_height": resized_h,
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ]

        from qwen_vl_utils import process_vision_info

        text = self._processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        image_inputs, video_inputs = process_vision_info(messages)
        inputs = self._processor(
            text=[text], images=image_inputs, videos=video_inputs,
            padding=True, return_tensors="pt",
        ).to(self._model.device)

        generated = self._model.generate(
            **inputs, max_new_tokens=2048, do_sample=False  # deterministik, desain-penelitian.md §6
        )
        generated_trimmed = [out[len(inp):] for inp, out in zip(inputs.input_ids, generated)]
        raw_output = self._processor.batch_decode(
            generated_trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
        )[0]

        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        for x1, y1, x2, y2, label in _parse_qwen_json_boxes(raw_output):
            abs_box = (
                x1 / resized_w * orig_w,
                y1 / resized_h * orig_h,
                x2 / resized_w * orig_w,
                y2 / resized_h * orig_h,
            )
            boxes.setdefault(label, []).append(abs_box)

        return {"raw_output": raw_output, "boxes": boxes}

    def predict_pointing(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        """[BARU 2026-09-12] BELUM diverifikasi live -- lihat catatan
        `_parse_qwen_json_points`. Struktur method identik predict_detection,
        cuma prompt & parser diganti box->point."""
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        orig_w, orig_h = image.size
        resized_w, resized_h = _smart_resize(orig_w, orig_h)

        cats_str = ", ".join(categories)
        prompt = (
            f"Point to all instances of these categories: {cats_str}. "
            f'Output a JSON list where each item is {{"point_2d": [x, y], '
            f'"label": "<category>"}}.'
        )
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "image": image,
                        "resized_width": resized_w,
                        "resized_height": resized_h,
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ]

        from qwen_vl_utils import process_vision_info

        text = self._processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        image_inputs, video_inputs = process_vision_info(messages)
        inputs = self._processor(
            text=[text], images=image_inputs, videos=video_inputs,
            padding=True, return_tensors="pt",
        ).to(self._model.device)

        generated = self._model.generate(
            **inputs, max_new_tokens=2048, do_sample=False
        )
        generated_trimmed = [out[len(inp):] for inp, out in zip(inputs.input_ids, generated)]
        raw_output = self._processor.batch_decode(
            generated_trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
        )[0]

        points: dict[str, list[tuple[float, float]]] = {}
        for x, y, label in _parse_qwen_json_points(raw_output):
            abs_point = (x / resized_w * orig_w, y / resized_h * orig_h)
            points.setdefault(label, []).append(abs_point)

        return {"raw_output": raw_output, "points": points}

    def predict_visual_prompting(
        self, image: Image.Image, example_boxes: dict[str, list[tuple[float, float, float, float]]]
    ) -> dict[str, Any]:
        """[BARU 2026-09-13] Qwen2.5-VL tidak punya jalur visual-prompt khusus
        (beda dari Rex-Omni yg punya `visual_prompt_boxes` resmi) -- box contoh
        disampaikan lewat TEKS prompt (koordinat eksplisit), mengikuti pola
        template Schema.md §4.3. Nama kategori SENGAJA TIDAK disebut ke model
        (kalau disebut, ini jadi Detection biasa) -- model harus menyimpulkan
        kategori dari box contoh. 1 panggilan per kategori. BELUM diverifikasi live."""
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        orig_w, orig_h = image.size
        resized_w, resized_h = _smart_resize(orig_w, orig_h)

        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        raw_outputs = []
        for cat, examples in example_boxes.items():
            # Box contoh diskalakan ke ruang koordinat model (gambar ter-resize),
            # konsisten dgn cara output model di-rescale balik (lihat predict_detection).
            ex_scaled = [
                [round(x0 / orig_w * resized_w), round(y0 / orig_h * resized_h),
                 round(x1 / orig_w * resized_w), round(y1 / orig_h * resized_h)]
                for x0, y0, x1, y1 in examples
            ]
            prompt = (
                f"Here are example bounding boxes of one object category in this image: "
                f"{ex_scaled}. Find ALL OTHER objects of the SAME category in the image. "
                f'Output a JSON list where each item is {{"bbox_2d": [x1, y1, x2, y2], '
                f'"label": "object"}}.'
            )
            messages = [{
                "role": "user",
                "content": [
                    {"type": "image", "image": image,
                     "resized_width": resized_w, "resized_height": resized_h},
                    {"type": "text", "text": prompt},
                ],
            }]

            from qwen_vl_utils import process_vision_info

            text = self._processor.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            image_inputs, video_inputs = process_vision_info(messages)
            inputs = self._processor(
                text=[text], images=image_inputs, videos=video_inputs,
                padding=True, return_tensors="pt",
            ).to(self._model.device)
            generated = self._model.generate(**inputs, max_new_tokens=2048, do_sample=False)
            generated_trimmed = [out[len(inp):] for inp, out in zip(inputs.input_ids, generated)]
            raw_output = self._processor.batch_decode(
                generated_trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
            )[0]
            raw_outputs.append(f"[{cat}] {raw_output}")

            cat_boxes = []
            for x1, y1, x2, y2, _label in _parse_qwen_json_boxes(raw_output):
                cat_boxes.append((
                    x1 / resized_w * orig_w, y1 / resized_h * orig_h,
                    x2 / resized_w * orig_w, y2 / resized_h * orig_h,
                ))
            if cat_boxes:
                boxes[cat] = cat_boxes

        return {"raw_output": "\n".join(raw_outputs), "boxes": boxes}

    def predict_ocr(self, image: Image.Image) -> dict[str, Any]:
        """[BARU 2026-09-13] OCR via JSON (pola sama dgn predict_detection yg
        memang konvensi resmi Qwen "bbox_2d") -- ditambah field "text" utk hasil
        bacaan. Kunci hasil = STRING TEKS terbaca (lihat base.py::predict_ocr).
        BELUM diverifikasi live."""
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        orig_w, orig_h = image.size
        resized_w, resized_h = _smart_resize(orig_w, orig_h)
        prompt = (
            "Detect all the text in this image and read it. Output a JSON list "
            'where each item is {"bbox_2d": [x1, y1, x2, y2], "text": "<the text>"}.'
        )
        messages = [{
            "role": "user",
            "content": [
                {"type": "image", "image": image,
                 "resized_width": resized_w, "resized_height": resized_h},
                {"type": "text", "text": prompt},
            ],
        }]

        from qwen_vl_utils import process_vision_info

        text_in = self._processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        image_inputs, video_inputs = process_vision_info(messages)
        inputs = self._processor(
            text=[text_in], images=image_inputs, videos=video_inputs,
            padding=True, return_tensors="pt",
        ).to(self._model.device)
        generated = self._model.generate(**inputs, max_new_tokens=2048, do_sample=False)
        trimmed = [out[len(inp):] for inp, out in zip(inputs.input_ids, generated)]
        raw_output = self._processor.batch_decode(
            trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
        )[0]

        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        for x1, y1, x2, y2, text in _parse_qwen_json_boxes(
            raw_output, label_key=("text", "text_content", "content", "label")
        ):
            if not text:
                continue
            boxes.setdefault(text, []).append((
                x1 / resized_w * orig_w, y1 / resized_h * orig_h,
                x2 / resized_w * orig_w, y2 / resized_h * orig_h,
            ))
        return {"raw_output": raw_output, "boxes": boxes}

    def unload(self) -> None:
        import gc

        self._model = None
        self._processor = None
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass
