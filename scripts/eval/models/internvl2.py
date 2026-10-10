"""
Adapter untuk InternVL2-2B (OpenGVLab). Model pembanding batas bawah ukuran VLM
(desain-penelitian.md §2.1, RQ6: apakah <3B sudah cukup untuk grounding di edge?).

⚠️ BELUM PERNAH DITES LIVE -- ditulis dari riset dokumentasi resmi (model card
+ diskusi GitHub soal prompt grounding). Lihat catatan serupa di models/qwen25vl.py.

⚠️ Preprocessing gambar di sini SENGAJA DISEDERHANAKAN (resize tunggal 448x448),
BUKAN "dynamic tiling" penuh yang direkomendasikan resmi InternVL (multi-tile
adaptif sesuai aspect ratio, biasanya menghasilkan akurasi lebih tinggi tapi
kodenya jauh lebih kompleks). Trade-off sadar untuk implementasi tahap pertama
("bertahap") -- kalau InternVL2-2B ternyata kandidat kuat di Fase A, pertimbangkan
upgrade ke dynamic tiling resmi sebelum dipakai sebagai angka final skripsi.

Poin teknis -- SKALA KOORDINAT OUTPUT: InternVL menggunakan skema grounding
`<ref>label</ref><box>[[x1,y1,x2,y2]]</box>` dengan koordinat integer 1000-scale
relatif gambar ASLI (bukan gambar ter-resize seperti Qwen2.5-VL) -- lihat riset
2026-08-20 (GitHub issue OpenGVLab/InternVL). Satu `<ref>` bisa punya lebih dari
satu box (multi-instance): `<box>[[x1,y1,x2,y2],[x1,y1,x2,y2]]</box>`.

⚠️ `use_flash_attn` di model card resmi default True -- KONSISTEN dengan
kebijakan proyek ini (Rex-Omni, models/rex_omni.py), di sini di-set False secara
eksplisit karena paket flash-attn sengaja tidak diinstall.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from typing import Any

from PIL import Image

# torch/torchvision SENGAJA di-import di dalam fungsi (bukan di sini, level modul)
# -- supaya file ini tetap bisa di-import di lokal (torch tidak terinstall di
# laptop, lihat kebijakan "jangan bebani lokal" di .agent/MEMORY.md) mis. untuk
# syntax-check/tooling, walau load()/predict tetap hanya bisa dieksekusi di Kaggle.

from .accelerator import detect_accelerator
from .base import ModelAdapter
from .kaggle_cache import save_to_cache, try_download_cached

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)

# [BARU 2026-10-08, A-fix] Opsi konfigurasi adaptor (semua bawaan = perilaku Fase A LAMA, jadi A13-A16/A21-A24/A26/A30/A34/A38
# tetap dapat direproduksi): `max_tiles` (1 = satu ubin 448x448 spt dulu; >1 = ubin dinamis RESMI InternVL + thumbnail),
# `num_beams`, `dtype`, `wording` (frasa prompt grounding). Alasan: keluaran koordinat rusak/terpotong (COCO 39/300, Carparts 57/300,
# VisDrone 83/300 gambar) -- penyebabnya didiagnosis lewat kernel diagnostik sebelum konfigurasi diperbaiki dipakai.
_DTYPE_NAMES = {"bfloat16": "bfloat16", "bf16": "bfloat16", "float16": "float16", "fp16": "float16",
                "float32": "float32", "fp32": "float32"}


def find_closest_aspect_ratio(aspect_ratio, target_ratios, width, height, image_size):
    """Salinan setia kode resmi InternVL (dynamic_preprocess)."""
    best_ratio_diff = float("inf")
    best_ratio = (1, 1)
    area = width * height
    for ratio in target_ratios:
        target_aspect_ratio = ratio[0] / ratio[1]
        ratio_diff = abs(aspect_ratio - target_aspect_ratio)
        if ratio_diff < best_ratio_diff:
            best_ratio_diff = ratio_diff
            best_ratio = ratio
        elif ratio_diff == best_ratio_diff:
            if area > 0.5 * image_size * image_size * ratio[0] * ratio[1]:
                best_ratio = ratio
    return best_ratio


def dynamic_preprocess(image, min_num=1, max_num=12, image_size=448, use_thumbnail=False):
    """Salinan setia `dynamic_preprocess` resmi InternVL: bagi gambar menjadi ubin 448x448 menurut rasio aspek."""
    orig_width, orig_height = image.size
    aspect_ratio = orig_width / orig_height
    target_ratios = set(
        (i, j) for n in range(min_num, max_num + 1) for i in range(1, n + 1) for j in range(1, n + 1)
        if min_num <= i * j <= max_num)
    target_ratios = sorted(target_ratios, key=lambda x: x[0] * x[1])
    target_aspect_ratio = find_closest_aspect_ratio(aspect_ratio, target_ratios, orig_width, orig_height, image_size)
    target_width = image_size * target_aspect_ratio[0]
    target_height = image_size * target_aspect_ratio[1]
    blocks = target_aspect_ratio[0] * target_aspect_ratio[1]
    resized_img = image.resize((target_width, target_height))
    processed = []
    for i in range(blocks):
        box = ((i % (target_width // image_size)) * image_size,
               (i // (target_width // image_size)) * image_size,
               ((i % (target_width // image_size)) + 1) * image_size,
               ((i // (target_width // image_size)) + 1) * image_size)
        processed.append(resized_img.crop(box))
    assert len(processed) == blocks
    if use_thumbnail and len(processed) != 1:
        processed.append(image.resize((image_size, image_size)))
    return processed


def _ensure_installed() -> None:
    pip = f"{sys.executable} -m pip"
    # ⚠️ [FIX 2026-09-10] torchvision DIPIN persis 0.22.1 (bukan dibiarkan tanpa
    # versi) -- run_resume.py::install_deps() sudah pin torch==2.7.1+
    # torchvision==0.22.1 (pasangan wajib, lihat komentar di sana soal P100/sm_60 &
    # bug 'operator torchvision::nms does not exist'). Instalasi tanpa pin di sini
    # SEHARUSNYA aman (pip default tidak reinstall dependency yg sudah terpenuhi
    # tanpa constraint), tapi dipin eksplisit tetap lebih aman drpd bergantung ke
    # perilaku implisit itu -- terutama krn Pillow di project ini PERNAH corrupt
    # gara2 pola serupa (versi beda diinstall 2x, .agent/HANDOFF.md 2026-09-08).
    # ⚠️ [FIX 2026-09-26] Pin `torchvision==0.22.1` itu pasangan torch 2.7.1 yang
    # WAJIB di Kaggle (GPU P100/sm_60, lihat catatan di atas) -- tapi MERUSAK di
    # lingkungan lain yang torch-nya lebih baru & sudah berpasangan benar (mis.
    # Colab T4: torch 2.11+cu128). Memaksa pin di sana akan men-downgrade torch
    # atau membuat mismatch CUDA. Karena itu pin hanya diterapkan di Kaggle.
    on_kaggle = os.path.exists("/kaggle")
    tv = "torchvision==0.22.1 " if on_kaggle else ""
    subprocess.run(
        f"{pip} install -q transformers==4.51.3 accelerate==1.10.1 "
        f"{tv}einops timm kagglehub",
        shell=True, check=True,
    )


def _build_transform(input_size: int = 448):
    import torchvision.transforms as T
    from torchvision.transforms.functional import InterpolationMode

    return T.Compose(
        [
            T.Lambda(lambda img: img.convert("RGB")),
            T.Resize((input_size, input_size), interpolation=InterpolationMode.BICUBIC),
            T.ToTensor(),
            T.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )


def _parse_internvl_boxes(
    text: str, orig_w: int, orig_h: int
) -> dict[str, list[tuple[float, float, float, float]]]:
    """Parse output InternVL grounding -> pixel absolut relatif gambar asli.

    ⚠️ [FIX 2026-09-10, terverifikasi via raw_output live] Dokumentasi umum
    InternVL bilang formatnya `<ref>label</ref><box>[[x1,y1,x2,y2]]</box>` --
    TAPI checkpoint InternVL2-2B spesifik ini (raw_output ditangkap Fase A kernel
    v4 setelah 2x gagal F1=0.0000) ternyata TIDAK PERNAH menghasilkan tag
    `<ref>`/`<box>` sama sekali. Format ASLI yang teramati: `label[[x1,y1,x2,y2]]`
    langsung tanpa tag apapun, mis. `'cake[[185, 0, 916, 600]]'`. Parser SEKARANG
    coba pola tag dulu (siapa tahu checkpoint/prompt lain memang pakai tag resmi),
    fallback ke pola tanpa-tag kalau pola tag tidak ketemu sama sekali di teks.
    Karena predict_detection() SEKARANG query 1 kategori per call (fix sebelumnya),
    box hasil fallback (tanpa label eksplisit di teks) diberi label generik
    `"_query"` -- caller (predict_detection) yang tahu kategori mana yang sedang
    ditanyakan, bukan parser ini."""
    boxes: dict[str, list[tuple[float, float, float, float]]] = {}
    has_tagged = False
    for ref_match in re.finditer(r"<ref>(.*?)</ref>\s*<box>(.*?)</box>", text, re.DOTALL):
        has_tagged = True
        label = ref_match.group(1).strip()
        box_block = ref_match.group(2)
        for coord_match in re.finditer(
            r"\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]", box_block
        ):
            x1, y1, x2, y2 = (int(g) for g in coord_match.groups())
            abs_box = (
                x1 / 1000 * orig_w,
                y1 / 1000 * orig_h,
                x2 / 1000 * orig_w,
                y2 / 1000 * orig_h,
            )
            boxes.setdefault(label, []).append(abs_box)

    if not has_tagged:
        # Fallback: format tanpa tag `label[[x1,y1,x2,y2], ...]`. Cari SEMUA blok
        # [[...]] di teks (biasanya cuma 1 utk single-category query), lalu tiap
        # grup 4-angka di dalamnya jadi 1 box (mendukung multi-instance dalam 1
        # blok, mis. `cat[[1,2,3,4],[5,6,7,8]]`).
        for bracket_match in re.finditer(r"\[\[(.*?)\]\]", text, re.DOTALL):
            for coord_match in re.finditer(
                r"(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", bracket_match.group(1)
            ):
                x1, y1, x2, y2 = (int(g) for g in coord_match.groups())
                abs_box = (
                    x1 / 1000 * orig_w,
                    y1 / 1000 * orig_h,
                    x2 / 1000 * orig_w,
                    y2 / 1000 * orig_h,
                )
                boxes.setdefault("_query", []).append(abs_box)
    return boxes


def _parse_internvl_points(text: str, orig_w: int, orig_h: int) -> list[tuple[float, float]]:
    """[FIX 2026-09-13, terverifikasi live] Fase A kernel v7 (A14): checkpoint
    InternVL2-2B ini TERBUKTI SELALU menjawab dgn format BOX 4-angka
    (`label[[x1,y1,x2,y2]]`, SAMA PERSIS format Detection-nya) WALAU prompt
    eksplisit minta "point coordinates" -- raw_output nyata:
    'cake[[168, 0, 900, 600]]'. Model ini kemungkinan tidak punya mode
    grounding titik-saja yg genuinely berbeda dari box, cuma "tahu" format box.
    F1=0.0000 sebelumnya BUKAN bug parser (parser SUDAH BENAR menolak
    menafsirkan box 4-angka sbg 2 titik palsu, sesuai desain) -- akar
    masalahnya model tidak pernah mengeluarkan format titik asli sama sekali.

    Fix: SAMA seperti adaptasi YOLO-World (base.py) -- kalau tidak ada
    output titik asli (tag ATAU 2-angka), pakai TITIK TENGAH box 4-angka yg
    memang dihasilkan model, sbg estimasi titik yg valid secara metodologis
    (bukan trik menghindari -- kalau model tidak pernah punya "titik asli",
    titik tengah dari lokalisasi box-nya adalah proxy yang wajar)."""
    points: list[tuple[float, float]] = []
    has_tagged = False
    for ref_match in re.finditer(r"<ref>.*?</ref>\s*<point>(.*?)</point>", text, re.DOTALL):
        has_tagged = True
        for coord_match in re.finditer(r"\[\s*(\d+)\s*,\s*(\d+)\s*\]", ref_match.group(1)):
            x, y = (int(g) for g in coord_match.groups())
            points.append((x / 1000 * orig_w, y / 1000 * orig_h))
    if has_tagged:
        return points

    # Fallback #1: pola 2-angka polos `[x,y]`, KECUALI yang match pola 4-angka
    # box (hindari salah-tangkap [x1,y1,x2,y2] sbg 2 titik terpisah).
    for coord_match in re.finditer(r"\[\s*(\d+)\s*,\s*(\d+)\s*\]", text):
        end = coord_match.end()
        if re.match(r"\s*,\s*\d+\s*,\s*\d+", text[end:end + 20]):
            continue
        x, y = (int(g) for g in coord_match.groups())
        points.append((x / 1000 * orig_w, y / 1000 * orig_h))
    if points:
        return points

    # Fallback #2 [BARU]: model menjawab box 4-angka murni (format Detection-nya)
    # -- pakai titik tengah tiap box sbg estimasi titik.
    for box_match in re.finditer(r"\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]", text):
        x1, y1, x2, y2 = (int(g) for g in box_match.groups())
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        points.append((cx / 1000 * orig_w, cy / 1000 * orig_h))
    return points


class InternVL2Adapter(ModelAdapter):
    name = "internvl2-2b"
    # ⚠️ Kunci cache Kaggle -- WAJIB beda per model, kalau tidak subclass (mis.
    # InternVL3Adapter di internvl3.py) akan diam-diam memuat bobot InternVL2 dari
    # cache dan hasil evaluasinya jadi salah TANPA error apa pun. Dibaca lewat
    # self.cache_key (bukan literal) supaya subclass cukup menimpa atribut ini.
    cache_key = "internvl2-2b"
    log_tag = "internvl2"

    def __init__(self, model_path: str = "OpenGVLab/InternVL2-2B", max_tiles: int = 1, num_beams: int = 1,
                 dtype: str = "bfloat16", wording: str = "coordinates"):
        self.model_path = model_path
        # Bawaan = konfigurasi Fase A (1 ubin, greedy, bf16, "coordinates"). Lihat catatan [BARU 2026-10-08] di atas.
        if dtype not in _DTYPE_NAMES:
            raise ValueError(f"dtype tidak dikenal: {dtype} (pilihan: {sorted(_DTYPE_NAMES)})")
        self.max_tiles = int(max_tiles)
        self.num_beams = int(num_beams)
        self.dtype_name = _DTYPE_NAMES[dtype]
        self.wording = wording
        self._model = None
        self._tokenizer = None
        self.accelerator: str | None = None

    def _torch_dtype(self):
        import torch

        return getattr(torch, self.dtype_name)

    def _pixel_values(self, image: Image.Image):
        """Tensor piksel (n_ubin,3,448,448) pada dtype & device model. max_tiles=1 -> jalur LAMA persis (resize 448x448)."""
        import torch

        if self.max_tiles <= 1:
            pv = self._transform(image).unsqueeze(0)
        else:
            tiles = dynamic_preprocess(image, max_num=self.max_tiles, image_size=448, use_thumbnail=True)
            pv = torch.stack([self._transform(t) for t in tiles])
        return pv.to(self._torch_dtype()).to(self._model.device)

    def _generation_config(self, max_new_tokens: int) -> dict:
        cfg = dict(max_new_tokens=max_new_tokens, do_sample=False)   # deterministik, desain-penelitian.md §6
        if self.num_beams > 1:
            cfg["num_beams"] = self.num_beams
        return cfg

    def load(self) -> None:
        _ensure_installed()
        import torch

        accel, xla_device = detect_accelerator()
        self.accelerator = accel
        print(f"[{self.log_tag}] Accelerator: {accel}")

        local_model_dir = try_download_cached(self.cache_key)
        if local_model_dir is None:
            from huggingface_hub import snapshot_download

            print(f"[{self.log_tag}] Cache miss, download dari HF: {self.model_path}")
            local_model_dir = snapshot_download(repo_id=self.model_path)
            save_to_cache(self.cache_key, local_model_dir, license_name="MIT")

        from transformers import AutoModel, AutoTokenizer

        self._model = AutoModel.from_pretrained(
            local_model_dir,
            torch_dtype=self._torch_dtype(),
            low_cpu_mem_usage=True,
            use_flash_attn=False,  # lihat catatan modul soal ini
            trust_remote_code=True,
        ).eval()
        # AutoModel + trust_remote_code custom class -- pakai .to() manual (BUKAN
        # device_map di from_pretrained), konsisten dengan contoh resmi InternVL.
        device = "cuda" if accel == "cuda" else (xla_device if accel == "tpu" else "cpu")
        self._model = self._model.to(device)

        self._tokenizer = AutoTokenizer.from_pretrained(
            local_model_dir, trust_remote_code=True, use_fast=False
        )
        self._transform = _build_transform()

    def predict_detection(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        import torch

        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        orig_w, orig_h = image.size
        pixel_values = self._pixel_values(image)

        # ⚠️ [FIX 2026-09-10, terverifikasi live GAGAL sebelum fix ini] Prompt resmi
        # grounding InternVL: SATU kategori per query -- "Please provide the bounding
        # box coordinates of the region this sentence describes: <ref>{}</ref>"
        # (dicek via WebSearch ke dokumentasi/paper resmi OpenGVLab/InternVL). Versi
        # SEBELUMNYA di sini menggabung semua kategori jadi 1 kalimat pakai koma
        # ("...bounding box of <ref>cat1</ref>,<ref>cat2</ref>... in the following
        # image.") -- BUKAN format resmi, hasilnya di Fase A kernel v1 (A13):
        # **F1=0.0000, 0 pred_boxes DAN 0 parse_failures di 300/300 sampel** --
        # model tidak pernah menghasilkan tag <ref>/<box> sama sekali karena prompt
        # tidak match distribusi training resminya (bukan model gagal, kita yang
        # salah prompt).
        #
        # Konsekuensi fix: N panggilan model.chat() per gambar (N=jumlah kategori
        # di gambar itu), BUKAN 1 -- lebih lambat drpd sebelumnya (mirip "strategi
        # single-category" yang dipakai kebanyakan MLLM lain kecuali Rex-Omni/
        # SEED1.5-VL, lihat Rex-Omni paper §5.1 Evaluation Settings), tapi itu yang
        # resmi didukung InternVL. BELUM diverifikasi live setelah fix ini --
        # dicoba lagi run Kaggle berikutnya.
        all_boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        raw_outputs = []
        for cat in categories:
            question = (f"<image>\nPlease provide the bounding box {self.wording} of "
                        f"the region this sentence describes: <ref>{cat}</ref>")
            raw_output = self._model.chat(
                self._tokenizer,
                pixel_values,
                question,
                generation_config=self._generation_config(1024),
            )
            raw_outputs.append(raw_output)
            cat_boxes = _parse_internvl_boxes(raw_output, orig_w, orig_h)
            for label, boxes in cat_boxes.items():
                # "_query" = box dari fallback tanpa-tag (lihat _parse_internvl_boxes)
                # -- parser tidak tahu nama kategorinya dari teks, TAPI kita tahu
                # dari `cat` (loop ini query 1 kategori per iterasi) -- petakan
                # ke situ, bukan simpan label generik yang tidak berguna utk metrik
                # per-kategori.
                real_label = cat if label == "_query" else label
                all_boxes.setdefault(real_label, []).extend(boxes)

        return {"raw_output": "\n---\n".join(raw_outputs), "boxes": all_boxes}

    def predict_pointing(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        """[BARU 2026-09-12] BELUM diverifikasi live -- lihat catatan
        `_parse_internvl_points`. Query 1 kategori per call (pola yg TERBUKTI
        benar utk predict_detection setelah 3 percobaan)."""
        import torch

        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        orig_w, orig_h = image.size
        pixel_values = self._pixel_values(image)

        all_points: dict[str, list[tuple[float, float]]] = {}
        raw_outputs = []
        for cat in categories:
            question = (f"<image>\nPlease provide the point coordinates of "
                        f"the region this sentence describes: <ref>{cat}</ref>")
            raw_output = self._model.chat(
                self._tokenizer,
                pixel_values,
                question,
                generation_config=self._generation_config(512),
            )
            raw_outputs.append(raw_output)
            cat_points = _parse_internvl_points(raw_output, orig_w, orig_h)
            if cat_points:
                all_points.setdefault(cat, []).extend(cat_points)

        return {"raw_output": "\n---\n".join(raw_outputs), "points": all_points}

    def predict_visual_prompting(
        self, image: Image.Image, example_boxes: dict[str, list[tuple[float, float, float, float]]]
    ) -> dict[str, Any]:
        """⚠️ HASIL LIVE (Fase A kernel v9, A15): F1=0.0001 dari 150 sampel --
        dan ini BUKAN bug parser, JANGAN "diperbaiki" dengan menambah parser prosa.
        Bukti dari raw_output yang tersimpan (141 dari 150 sampel menghasilkan 0
        prediksi terparse):
          - 104/141 menjawab PROSA, mis. "Sure, here are the bounding box
            coordinates: 1. **Orange Luggage:** - Top-left corner: (150, 80)
            - Bottom-right corner: (250, 260)"
          - 34/141 tidak menyebut koordinat sama sekali
          - dan yang menentukan: SKALA koordinatnya TIDAK KONSISTEN antar sampel.
            Rasio koordinat-maksimum terhadap dimensi gambar terbesar berkisar
            0.00 s/d 10.16 (median 1.41) -- ada yang 6500, ada 240, ada persis
            1000, ada 1100, untuk gambar yang ukurannya sebanding.
        Karena tidak ada satu skala pun yang benar, parser prosa TIDAK akan
        "menyelamatkan" angka ini; ia cuma akan MENGARANG box dengan menebak
        skala yang tidak dianut modelnya sendiri. Kegagalan menghasilkan output
        terstruktur berskala konsisten adalah temuan yang SAH untuk dilaporkan
        (desain-penelitian.md §2.3), bukan utang teknis.

        Bandingkan dengan 2 fallback InternVL2 yang MEMANG dibenarkan sebelumnya
        (box tanpa tag utk Detection, box->titik-tengah utk Pointing): di kedua
        kasus itu model konsisten mengeluarkan struktur 1000-scale yang jelas,
        cuma formatnya beda dari dokumentasi. Di sini strukturnya sendiri yang
        tidak ada. Itu garis pemisahnya.

        [BARU 2026-09-13] InternVL2 tidak punya jalur visual-prompt khusus --
        box contoh disampaikan lewat TEKS (koordinat skala 1000, konsisten dgn
        konvensi koordinat model ini). Nama kategori SENGAJA tidak disebut.
        1 panggilan per kategori. BELUM diverifikasi live -- parser box reuse
        `_parse_internvl_boxes` (yg SUDAH terbukti benar utk Detection)."""
        import torch

        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        orig_w, orig_h = image.size
        pixel_values = self._pixel_values(image)

        all_boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        raw_outputs = []
        for cat, examples in example_boxes.items():
            ex_1000 = [
                [round(x0 / orig_w * 1000), round(y0 / orig_h * 1000),
                 round(x1 / orig_w * 1000), round(y1 / orig_h * 1000)]
                for x0, y0, x1, y1 in examples
            ]
            question = (
                f"<image>\nHere are example bounding boxes of one object category: "
                f"{ex_1000}. Please provide the bounding box coordinates of ALL OTHER "
                f"objects of the SAME category in this image."
            )
            raw_output = self._model.chat(
                self._tokenizer, pixel_values, question,
                generation_config=self._generation_config(1024),
            )
            raw_outputs.append(f"[{cat}] {raw_output}")
            parsed = _parse_internvl_boxes(raw_output, orig_w, orig_h)
            cat_boxes = [b for boxes_list in parsed.values() for b in boxes_list]
            if cat_boxes:
                all_boxes[cat] = cat_boxes

        return {"raw_output": "\n---\n".join(raw_outputs), "boxes": all_boxes}

    def predict_ocr(self, image: Image.Image) -> dict[str, Any]:
        """[BARU 2026-09-13] OCR: minta model membaca + melokalisasi teks. Output
        model ini TERBUKTI selalu berformat box `label[[x1,y1,x2,y2]]` (lihat
        _parse_internvl_boxes) -- label di situ diharapkan berisi teks terbaca.
        BELUM diverifikasi live."""
        import torch

        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        orig_w, orig_h = image.size
        pixel_values = self._pixel_values(image)
        question = ("<image>\nDetect all the text in this image, read each one, and "
                    "provide the bounding box coordinates for every text instance.")
        raw_output = self._model.chat(
            self._tokenizer, pixel_values, question,
            generation_config=self._generation_config(1024),
        )
        parsed = _parse_internvl_boxes(raw_output, orig_w, orig_h)
        # Buang key "_query" (fallback tanpa-label) -- utk OCR, box tanpa teks
        # terbaca TIDAK berguna (matching OCR per STRING teks, lihat base.py).
        boxes = {k: v for k, v in parsed.items() if k != "_query"}
        return {"raw_output": raw_output, "boxes": boxes}

    def unload(self) -> None:
        import gc

        import torch

        self._model = None
        self._tokenizer = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
