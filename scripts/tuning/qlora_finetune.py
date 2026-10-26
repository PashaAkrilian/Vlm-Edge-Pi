#!/usr/bin/env python3
"""
Fine-tuning Rex-Omni dengan QLoRA -- Fase C (desain-penelitian.md §4, RQ5).

[DITULIS ULANG 2026-09-28] Versi lama tidak pernah dijalankan dan tidak akan jalan:
  1. memuat model VLM dgn `AutoModelForCausalLM` -> vision tower tidak termuat;
  2. `total_mem` (bukan `total_memory`) -> crash di baris pertama;
  3. bf16 dipaksa -> tidak didukung T4/P100 (compute capability < 8);
  4. FORMAT JAWABAN BERBEDA dari format resmi Rex-Omni (satu blok per kotak,
     bukan satu blok per kategori; tanpa pengurutan x0; pembulatan `round`);
  5. seluruh gambar dimuat ke RAM sekaligus -> mustahil utk data penuh;
  6. unggahan checkpoint pertama gagal diam-diam (dataset Kaggle belum ada).

FORMAT DATA = RESEP RESMI Rex-Omni (github.com/IDEA-Research/Rex-Omni, folder
finetuning/, dibaca langsung 2026-09-28):
  - jawaban : <|object_ref_start|>KAT<|object_ref_end|><|box_start|><x0><y0><x1><y1>,...<|box_end|>
              satu blok per kategori, kotak diurutkan x0, digabung ","; blok digabung ", "
              (finetuning/dataset/task_fns/grounding_task.py::compose_answer)
  - koordinat: int(clip(v/ukuran, 0, 1) * 999)   (convert_boxes_from_absolute_to_normalized_bins)
  - label    : HANYA token jawaban asisten; system & user di-mask (tsv_dataset.py)
  - prompt   : PERSIS prompt inferensi rex_omni/tasks.py (DETECTION) -- bukan template
               acak resep resmi -- agar yang dilatih = yang dievaluasi di Fase C
  - gambar   : min/max pixels = default RexOmniWrapper (16*28*28 / 2560*28*28)
Perbedaan dgn resep resmi yang DISENGAJA: resep resmi = fine-tuning PENUH (vision+
projector+LLM, bf16, 8 GPU, DeepSpeed). Di sini QLoRA: LLM 4-bit NF4 beku + LoRA pada
proyeksi LLM saja; vision tower TIDAK dilatih (sesuai pipeline GGUF: LoRA digabung ke
bagian bahasa, mmproj tetap berkas terpisah).

DATA: COCO **train2017 penuh** (±117 rb gambar berlabel) -- terpisah total dari
val2017 yang dipakai SEMUA evaluasi, jadi tidak ada kebocoran. `--n-samples N` hanya
utk uji asap. Dataset map-style & lazy (gambar dibaca saat dibutuhkan).

CHECKPOINT & LANJUT (pelatihan penuh butuh beberapa sesi Kaggle 12 jam):
  - simpan tiap `--save-steps` langkah (adapter + optimizer + scheduler + RNG +
    posisi data) -> `trainer.train(resume_from_checkpoint=...)` melanjutkan PERSIS
    di langkah yang sama, urutan data sama (sampler ber-seed, dataset terurut).
  - unggah ke Kaggle Dataset privat tiap `--sync-every-min` menit + di akhir, dan
    dipulihkan otomatis di awal run berikutnya.
  - berhenti rapi sebelum batas waktu (`--time-budget-hours`).

[2026-10-01] TUNING SEIMBANG (keputusan K5): skrip yang sama melatih MODEL LAIN dgn data & anggaran SAMA.
  --manifest DIR : data latih dari scripts/tuning/build_tune_dataset.py (campuran 5 domain, bebas kebocoran
                   thd 300 sampel eval; gambar sudah dibatasi 1 MP spt evaluasi) menggantikan COCO penuh
  --format qwen  : Qwen2.5-VL-3B-Instruct dilatih dalam format ASLI-nya = format yang dipakai adaptor evaluasi
                   (scripts/eval/models/qwen25vl.py): prompt "Detect all instances of ...", jawaban JSON
                   bbox_2d piksel-absolut pada gambar ter-resize (_smart_resize kelipatan 28, sisi maks 1280)
  --format rex   : (bawaan) format token Rex-Omni di atas
Gambar & kotak IDENTIK antar-model; yang berbeda hanya format keluaran asli tiap model.

Cara pakai (kernel Kaggle GPU; lihat scripts/kaggle/fase-c-train/):
    python scripts/tuning/qlora_finetune.py --output-dir /kaggle/working/qlora \\
        --kaggle-dataset dimaspashaakrilian/vlm-edge-qlora-ckpt
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

# ⚠️ JANGAN menambahkan scripts/eval ke sys.path di sini: folder itu berisi paket lokal
# `datasets/` (loader evaluasi) yang MENUTUPI pustaka HuggingFace `datasets` yang diimpor
# Trainer -> "module 'datasets' has no attribute 'Dataset'" (tertangkap uji asap Kaggle
# 2026-09-30). Skrip ini tidak butuh apa pun dari scripts/eval.

# ── Konstanta format (sumber: repo resmi Rex-Omni, lihat docstring modul) ────────
PROMPT_DETECTION = ("Detect {categories}. Output the bounding box coordinates in "
                    "[x0, y0, x1, y1] format.")                 # rex_omni/tasks.py
SYSTEM_PROMPT = "You are a helpful assistant"                   # RexOmniWrapper default
MIN_PIXELS, MAX_PIXELS = 16 * 28 * 28, 2560 * 28 * 28           # RexOmniWrapper default
IGNORE_INDEX = -100
# LoRA hanya pada proyeksi LLM; nama modul vision tower mengandung "visual" -> dikecualikan.
LORA_TARGET = r"^(?!.*visual).*layers\.\d+\.(self_attn\.(q|k|v|o)_proj|mlp\.(gate|up|down)_proj)$"

# Format Qwen2.5-VL = SALINAN dari adaptor evaluasi scripts/eval/models/qwen25vl.py (prompt, _smart_resize).
# Dijaga identik oleh uji scripts/tuning/uji_jalur_data_qwen_lokal.py -- ubah di KEDUA tempat atau tidak sama sekali.
QWEN_MODEL = "Qwen/Qwen2.5-VL-3B-Instruct"
QWEN_PROMPT = ("Detect all instances of these categories: {categories}. "
               'Output a JSON list where each item is {{"bbox_2d": [x1, y1, x2, y2], '
               '"label": "<category>"}}.')
QWEN_MAX_SIZE, QWEN_FACTOR = 1280, 28


# ── Format jawaban (murni Python, diuji di test_harness_local.py) ───────────────
def norm_coord(v: float, size: int) -> int:
    """piksel -> bin [0,999] PERSIS resep resmi: int(clip(v/size,0,1) * 999)."""
    n = max(0.0, min(1.0, v / size))
    return max(0, min(999, int(n * 999)))


def category_name(name: str) -> str:
    """grounding_task.py::modify_cateogry_name."""
    if "/" in name:
        name = name.split("/")[0]
    return name.replace("_", " ").replace(",", "")


def build_conversation(
    categories: list[str],
    ground_truth: dict[str, list[tuple[float, float, float, float]]],
    img_w: int,
    img_h: int,
) -> tuple[str, str]:
    """(prompt, jawaban) utk satu gambar. Urutan kategori = urutan `categories`
    (pemanggil yang mengacak, secara deterministik per gambar)."""
    cats = [category_name(c) for c in categories]
    blocks = []
    for raw, cat in zip(categories, cats):
        boxes = ground_truth.get(raw) or []
        if not boxes:
            blocks.append(f"<|object_ref_start|>{cat}<|object_ref_end|><|box_start|>None<|box_end|>")
            continue
        bins = sorted([[norm_coord(x0, img_w), norm_coord(y0, img_h),
                        norm_coord(x1, img_w), norm_coord(y1, img_h)] for x0, y0, x1, y1 in boxes],
                      key=lambda b: b[0])
        body = ",".join("".join(f"<{v}>" for v in b) for b in bins)
        blocks.append(f"<|object_ref_start|>{cat}<|object_ref_end|><|box_start|>{body}<|box_end|>")
    return PROMPT_DETECTION.format(categories=", ".join(cats)), ", ".join(blocks)


def qwen_smart_resize(width: int, height: int, max_size: int = QWEN_MAX_SIZE,
                      factor: int = QWEN_FACTOR) -> tuple[int, int]:
    """Salinan _smart_resize adaptor evaluasi Qwen (qwen25vl.py): sisi terbesar <= max_size, kelipatan factor."""
    if max(width, height) > max_size:
        ratio = max_size / max(width, height)
        width, height = int(width * ratio), int(height * ratio)
    width = max(factor, (width // factor) * factor)
    height = max(factor, (height // factor) * factor)
    return width, height


def qwen_answer(categories: list[str], ground_truth: dict, img_w: int, img_h: int) -> str:
    """Jawaban Qwen2.5-VL dalam gaya aslinya (blok ```json, satu kotak per baris), koordinat piksel-absolut
    pada gambar ter-resize -- skala yang sama dgn yang diharapkan parser evaluasi (dibagi resized_w/h lalu
    dikali ukuran asli). Urutan: kategori seperti di prompt; kotak per kategori menurut (y0, x0)."""
    rw, rh = qwen_smart_resize(img_w, img_h)
    rows = []
    for cat in categories:
        for x0, y0, x1, y1 in sorted(ground_truth.get(cat) or [], key=lambda b: (b[1], b[0])):
            c = [round(x0 / img_w * rw), round(y0 / img_h * rh), round(x1 / img_w * rw), round(y1 / img_h * rh)]
            rows.append(f'\t{{"bbox_2d": {json.dumps(c)}, "label": {json.dumps(cat)}}}')
    return "```json\n[\n" + ",\n".join(rows) + "\n]\n```"


# ── Data COCO (map-style, lazy) ─────────────────────────────────────────────────
def coco_index(root: Path, split: str, n_samples: int, seed: int,
               exclude_crowd: bool = True, only: str | None = None) -> list[dict]:
    """Daftar ringan {file, w, h, anns:{kat:[xyxy]}} utk gambar berlabel, TERURUT id
    (urutan tetap = syarat resume yang benar). n_samples>0 -> subset acak ber-seed."""
    ann = json.loads((root / "annotations" / f"instances_{split}.json").read_text())
    cats = {c["id"]: c["name"] for c in ann["categories"]}
    imgs = {im["id"]: im for im in ann["images"]}
    per: dict[int, dict[str, list]] = {}
    for a in ann["annotations"]:
        if exclude_crowd and a.get("iscrowd"):
            continue
        x, y, w, h = a["bbox"]
        if w <= 1 or h <= 1 or (only and cats[a["category_id"]] != only):
            continue
        per.setdefault(a["image_id"], {}).setdefault(cats[a["category_id"]], []).append(
            (x, y, x + w, y + h))
    ids = sorted(per)
    if n_samples and n_samples < len(ids):
        rnd = random.Random(seed)
        ids = sorted(rnd.sample(ids, n_samples))
    return [{"id": i, "file": str(root / split / imgs[i]["file_name"]),
             "w": imgs[i]["width"], "h": imgs[i]["height"], "anns": per[i]} for i in ids]


def load_manifest(root: str) -> list[dict]:
    """Data latih dari build_tune_dataset.py: {id, domain, src_id, file, w, h, anns}. Urutan tetap (id naik)
    = syarat resume yang benar. `file` dijadikan jalur absolut."""
    root_p = Path(root)
    rows = [json.loads(x) for x in (root_p / "manifest.jsonl").read_text().splitlines() if x.strip()]
    for r in rows:
        r["file"] = str(root_p / r["file"])
        r["anns"] = {c: [tuple(b) for b in bs] for c, bs in r["anns"].items()}
    return sorted(rows, key=lambda r: r["id"])


class GroundingDataset:
    """torch Dataset map-style; gambar dibaca & diproses per item. fmt 'rex' = token <0>..<999> resep resmi
    Rex-Omni; fmt 'qwen' = JSON bbox_2d format asli adaptor evaluasi Qwen."""

    def __init__(self, items: list[dict], processor, seed: int, max_length: int, fmt: str = "rex"):
        self.items, self.proc, self.seed, self.max_length, self.fmt = items, processor, seed, max_length, fmt
        tok = processor.tokenizer
        self.assistant_ids = tok("<|im_start|>assistant\n", add_special_tokens=False)["input_ids"]
        self.n_truncated = 0

    def __len__(self) -> int:
        return len(self.items)

    def prompt_answer(self, it: dict) -> tuple[str, str]:
        cats = sorted(it["anns"])
        if self.fmt == "qwen":                              # evaluasi memberi kategori TERURUT -> tanpa diacak
            return (QWEN_PROMPT.format(categories=", ".join(cats)),
                    qwen_answer(cats, it["anns"], it["w"], it["h"]))
        random.Random(self.seed * 1_000_003 + it["id"]).shuffle(cats)   # deterministik per gambar
        return build_conversation(cats, it["anns"], it["w"], it["h"])

    def text_pair(self, it: dict) -> tuple[str, str]:
        prompt, answer = self.prompt_answer(it)
        content = [{"type": "image"}, {"type": "text", "text": prompt}]
        # Qwen: TANPA pesan system -> template menambah "You are a helpful assistant." persis spt adaptor evaluasi
        messages = ([{"role": "user", "content": content}] if self.fmt == "qwen"
                    else [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": content}])
        head = self.proc.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        return head, answer + "<|im_end|>\n"

    def __getitem__(self, i: int) -> dict:
        import torch
        from PIL import Image
        it = self.items[i]
        img = Image.open(it["file"]).convert("RGB")
        head, tail = self.text_pair(it)
        if self.fmt == "qwen":
            from qwen_vl_utils import process_vision_info      # jalur gambar YANG SAMA dgn adaptor evaluasi
            assert img.size == (it["w"], it["h"]), f"ukuran gambar {img.size} != manifes {(it['w'], it['h'])}"
            rw, rh = qwen_smart_resize(it["w"], it["h"])
            msgs = [{"role": "user", "content": [
                {"type": "image", "image": img, "resized_width": rw, "resized_height": rh},
                {"type": "text", "text": self.prompt_answer(it)[0]}]}]
            image_inputs, video_inputs = process_vision_info(msgs)
            enc = self.proc(text=[head + tail], images=image_inputs, videos=video_inputs, return_tensors="pt")
        else:
            enc = self.proc(text=[head + tail], images=[img], return_tensors="pt")
        ids = enc["input_ids"][0]
        if int(ids.max()) >= 151936:                    # ukuran embedding Rex-Omni
            raise RuntimeError(f"ID token {int(ids.max())} di luar tabel embedding -- tokenizer salah")
        # label = token SETELAH "<|im_start|>assistant\n" terakhir (jawaban + <|im_end|>)
        a, n = self.assistant_ids, len(self.assistant_ids)
        start = next(k + n for k in range(len(ids) - n, -1, -1) if ids[k:k + n].tolist() == a)
        labels = torch.full_like(ids, IGNORE_INDEX)
        labels[start:] = ids[start:]
        if len(ids) > self.max_length:                  # gambar di awal, jadi aman dipotong ekor
            # Dicetak langsung: penghitung atribut tidak berguna krn __getitem__ berjalan
            # di proses worker DataLoader (hitungan tak kembali ke proses utama).
            self.n_truncated += 1
            print(f"[qlora] ⚠️  sampel id={it['id']} dipotong {len(ids)}->{self.max_length} token "
                  f"(jawaban tidak utuh)", flush=True)
            ids, labels = ids[:self.max_length], labels[:self.max_length]
        return {"input_ids": ids, "labels": labels,
                "pixel_values": enc["pixel_values"], "image_grid_thw": enc["image_grid_thw"]}


class Collator:
    def __init__(self, pad_id: int):
        self.pad_id = pad_id

    def __call__(self, batch: list[dict]) -> dict:
        import torch
        from torch.nn.utils.rnn import pad_sequence
        ids = pad_sequence([b["input_ids"] for b in batch], batch_first=True, padding_value=self.pad_id)
        lab = pad_sequence([b["labels"] for b in batch], batch_first=True, padding_value=IGNORE_INDEX)
        return {"input_ids": ids, "labels": lab, "attention_mask": ids.ne(self.pad_id),
                "pixel_values": torch.cat([b["pixel_values"] for b in batch], 0),
                "image_grid_thw": torch.cat([b["image_grid_thw"] for b in batch], 0)}


# ── Model ───────────────────────────────────────────────────────────────────────
def check_gpu() -> tuple[bool, tuple[int, int]]:
    import torch
    if not torch.cuda.is_available():
        print("[qlora] GPU tidak terdeteksi -- QLoRA butuh CUDA (bukan TPU/CPU)")
        return False, (0, 0)
    p = torch.cuda.get_device_properties(0)
    cc = torch.cuda.get_device_capability(0)
    print(f"[qlora] GPU: {p.name} | VRAM {p.total_memory / 1024**3:.1f} GB | compute capability "
          f"{cc[0]}.{cc[1]} | jumlah GPU {torch.cuda.device_count()}")
    return True, cc


# ID token RESMI Rex-Omni (tokenizer_config.json: koordinat <0>..<999> MEMAKAI ULANG 1000
# entri terakhir kosakata BPE 150643..151642; token khusus 151643+). Diverifikasi
# 2026-09-30 dgn tokenizer slow; <|image_pad|> = config.image_token_id.
EXPECTED_TOKEN_IDS = {"<0>": 150643, "<999>": 151642, "<|endoftext|>": 151643,
                      "<|im_start|>": 151644, "<|im_end|>": 151645, "<|image_pad|>": 151655}


def load_processor(model_path: str, fmt: str = "rex"):
    """Prosesor PERSIS seperti pembungkus inferensi resmi & resep fine-tuning resmi:
    `use_fast=False`.

    ⚠️ [2026-09-30] Dgn tokenizer FAST (bawaan), token yang ID-nya dipakai ulang dari
    kosakata tidak bisa dipetakan -> 1022 token dipindah ke UJUNG: <0>=151643,
    <|im_start|>=152644, <|image_pad|>=152655 -- semua bergeser 1000 & sebagian di luar
    tabel embedding (151936). Uji bolak-balik tokenizer TIDAK menangkapnya (encode &
    decode sama-sama bergeser); tertangkap uji model mini lokal (IndexError embedding)."""
    from transformers import AutoProcessor
    if fmt == "qwen":      # prosesor bawaan Qwen2.5-VL, sama dgn adaptor evaluasi (AutoProcessor.from_pretrained)
        proc = AutoProcessor.from_pretrained(model_path)
        ids = {t: proc.tokenizer.convert_tokens_to_ids(t) for t in ("<|im_start|>", "<|im_end|>", "<|image_pad|>")}
        want = {"<|im_start|>": 151644, "<|im_end|>": 151645, "<|image_pad|>": 151655}
        if ids != want:
            raise RuntimeError(f"ID token Qwen2.5-VL tak sesuai: {ids} != {want}")
        return proc
    proc = AutoProcessor.from_pretrained(model_path, min_pixels=MIN_PIXELS, max_pixels=MAX_PIXELS,
                                         use_fast=False)
    tok = proc.tokenizer
    got = {t: tok.convert_tokens_to_ids(t) for t in EXPECTED_TOKEN_IDS}
    bad = {t: (got[t], e) for t, e in EXPECTED_TOKEN_IDS.items() if got[t] != e}
    if bad:
        raise RuntimeError(f"ID token tokenizer TIDAK sesuai Rex-Omni resmi (dapat, harapan): {bad} -- "
                           f"pelatihan dihentikan agar model tidak dilatih pada token yang salah")
    return proc


def patch_vision_for_training(model) -> None:
    """Jalankan vision tower (BEKU, tidak di-LoRA) dalam fp32, tanpa autocast & tanpa
    gradien; ganti Conv3d patch-embedding dgn proyeksi linear yang EKUIVALEN.

    ⚠️ Tertangkap uji asap Kaggle v2 (2026-09-30): di bawah autocast fp16, `F.conv3d`
    patch-embedding Qwen2.5-VL gagal di T4 -- "GET was unable to find an engine to
    execute this computation" (cuDNN). Kernel conv = stride = ukuran patch, jadi tiap
    keluaran hanyalah hasil-kali titik patch dgn bobot = F.linear pada pixel_values yang
    sudah rata (urutan memori C,T,H,W sama dgn tata letak bobot). Diuji float64:
    selisih maks 1e-14. Menghindari cuDNN sepenuhnya; fp32 menghindari overflow fp16."""
    import torch
    import torch.nn.functional as F
    vis = model.visual
    pe = vis.patch_embed

    def pe_forward(hidden_states):
        w = pe.proj.weight
        x = hidden_states.to(w.dtype).reshape(-1, w[0].numel())
        return F.linear(x, w.reshape(w.shape[0], -1), pe.proj.bias).view(-1, pe.embed_dim)

    pe.forward = pe_forward
    orig = vis.forward

    def vis_forward(hidden_states, *args, **kwargs):
        with torch.no_grad(), torch.autocast(device_type="cuda", enabled=False):
            return orig(hidden_states.float(), *args, **kwargs)

    vis.forward = vis_forward


def load_model(model_path: str, precision: str, lora_r: int, lora_alpha: int, fmt: str = "rex"):
    import torch
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration

    dtype = torch.bfloat16 if precision == "bf16" else torch.float16
    bnb = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=dtype,
        # vision tower & lm_head TIDAK dikuantisasi: vision tidak dilatih dan harus
        # berperilaku sama dgn saat inferensi; di pipeline GGUF ia berkas mmproj terpisah.
        llm_int8_skip_modules=["visual", "lm_head"],
    )
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        model_path, quantization_config=bnb, torch_dtype=dtype,
        device_map={"": 0}, attn_implementation="sdpa")
    processor = load_processor(model_path, fmt)
    patch_vision_for_training(model)
    model.config.use_cache = False                     # wajib saat gradient checkpointing
    model = prepare_model_for_kbit_training(
        model, use_gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False})
    cfg = LoraConfig(r=lora_r, lora_alpha=lora_alpha, lora_dropout=0.05, bias="none",
                     target_modules=LORA_TARGET, task_type="CAUSAL_LM")
    model = get_peft_model(model, cfg)
    n_lora = sum(1 for n, _ in model.named_modules() if n.endswith("lora_A"))
    n_vis = sum(1 for n, _ in model.named_modules() if "visual" in n and n.endswith("lora_A"))
    assert n_lora > 0 and n_vis == 0, f"target LoRA salah: {n_lora} modul, {n_vis} di vision tower"
    model.print_trainable_parameters()
    print(f"[qlora] LoRA terpasang di {n_lora} proyeksi LLM (0 di vision tower)")
    return model, processor, cfg


# ── Checkpoint lintas sesi Kaggle ───────────────────────────────────────────────
def find_last_checkpoint(output_dir: str) -> str | None:
    p = Path(output_dir)
    ckpts = [d for d in p.iterdir() if d.is_dir() and re.fullmatch(r"checkpoint-\d+", d.name)] \
        if p.exists() else []
    ok = [d for d in ckpts if (d / "trainer_state.json").exists()]     # hanya yang utuh
    return str(max(ok, key=lambda d: int(d.name.split("-")[1]))) if ok else None


PACK = "qlora_state.pack"     # ekstensi netral: Kaggle TIDAK membongkarnya (lihat di bawah)


def restore_checkpoint_from_kaggle(output_dir: str, slug: str) -> bool:
    """Tarik checkpoint dari Kaggle Dataset privat. Run pertama (dataset belum ada)
    bukan error.

    ⚠️ [2026-09-30, diuji lokal] Kaggle MEMBONGKAR & MERATAKAN folder yang diunggah
    (`-r zip`): isi `checkpoint-10/` muncul di akar dataset TANPA nama foldernya ->
    nomor langkah hilang, dan berkas bernama sama (adapter_model.safetensors di
    checkpoint & di adapter akhir) saling timpa. Karena itu keadaan pelatihan dibungkus
    SENDIRI jadi satu arsip `qlora_state.pack` (tar, ekstensi netral) yang dibongkar
    di sini -> struktur folder kembali utuh."""
    import shutil
    import tarfile
    import zipfile
    dl = Path("/tmp/qlora_ckpt_dl")
    shutil.rmtree(dl, ignore_errors=True)
    dl.mkdir(parents=True)
    exists = subprocess.run(f"kaggle datasets status {slug}", shell=True,
                            capture_output=True, text=True, timeout=300).returncode == 0
    if not exists:
        print(f"[qlora] Dataset {slug} belum ada -- pelatihan dimulai dari nol (sesi pertama)")
        return False
    # ⚠️ [2026-10-26, diuji lokal] `kaggle datasets download -d <slug>` mengembalikan ZIP
    # 22 byte KOSONG utk dataset ini (arsip Kaggle rusak), tetapi unduhan per-berkas
    # (`-f qlora_state.pack`) utuh 181 MB. Jangan bergantung pada arsip dataset.
    # Mulai dari nol di sini BERBAHAYA: sesi itu akan mengunggah checkpoint langkah awal
    # & MENIMPA checkpoint yang jauh lebih maju -> coba ulang, lalu GAGAL KERAS.
    for attempt in range(1, 9):
        shutil.rmtree(dl, ignore_errors=True)
        dl.mkdir(parents=True)
        r = subprocess.run(
            f"kaggle datasets download -d {slug} -f {PACK} -p {dl} --unzip --force --quiet",
            shell=True, capture_output=True, text=True, timeout=1800)
        if r.returncode == 0:
            for z in list(dl.glob("*.zip")):          # CLI lama membungkus berkas
                with zipfile.ZipFile(z) as zf:
                    zf.extractall(dl)
                z.unlink()
            packs = list(dl.rglob(PACK))
            if packs:
                break
            print(f"[qlora] unduhan tidak memuat {PACK} (percobaan {attempt}/8)")
        else:
            print(f"[qlora] unduhan checkpoint gagal (percobaan {attempt}/8): "
                  f"{(r.stderr or r.stdout).strip()[:120]}")
        time.sleep(60)
    else:
        raise RuntimeError(f"Dataset checkpoint {slug} ADA tapi {PACK} gagal diunduh 8x -- "
                           f"sesi dihentikan agar tidak mulai dari nol & menimpa checkpoint")
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    with tarfile.open(packs[0]) as tf:
        try:
            tf.extractall(output_dir, filter="data")
        except TypeError:                            # Python < 3.11.4 / 3.10.12
            tf.extractall(output_dir)
    last = find_last_checkpoint(output_dir)
    print(f"[qlora] 📥 Checkpoint dipulihkan: {last}" if last else "[qlora] ⚠️  arsip tanpa checkpoint utuh")
    return last is not None


def _kaggle_ok(r) -> bool:
    """⚠️ [2026-10-02, kegagalan SENYAP ditemukan di uji asap K5] `kaggle datasets create` mengembalikan kode 0 BAHKAN
    saat gagal ("Dataset creation error: ... already in use") -- memeriksa returncode saja membuat unggahan adapter
    akhir tampak berhasil padahal tidak ada versi baru. Keberhasilan SAH hanya bila keluaran memuat 'being created'."""
    out = (r.stdout + r.stderr).lower()
    return r.returncode == 0 and "being created" in out and "error" not in out


def sync_checkpoint_to_kaggle(output_dir: str, slug: str, verify: bool = False) -> bool:
    """Unggah checkpoint TERAKHIR + berkas akar (adapter akhir, metadata) sebagai SATU
    arsip `qlora_state.pack` + `latest.json`. Membuat dataset bila belum ada.
    `verify=True` (unggahan akhir): tunggu sampai Kaggle benar-benar mendaftarkan arsip itu (ukuran cocok) --
    kalau tidak, GAGAL KERAS (return False + log), bukan diam-diam."""
    import tarfile
    import tempfile
    last = find_last_checkpoint(output_dir)
    root_files = [f for f in Path(output_dir).iterdir() if f.is_file()] if Path(output_dir).exists() else []
    if not last and not root_files:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(Path(tmp) / PACK, "w") as tf:
            if last:
                tf.add(last, arcname=Path(last).name)
            for f in root_files:
                tf.add(f, arcname=f.name)
        tag = Path(last).name if last else "final"
        (Path(tmp) / "latest.json").write_text(json.dumps(
            {"checkpoint": tag, "root_files": [f.name for f in root_files],
             "time": time.strftime("%Y-%m-%d %H:%M:%S")}))
        (Path(tmp) / "dataset-metadata.json").write_text(json.dumps(
            {"id": slug, "title": slug.split("/")[-1], "licenses": [{"name": "other"}]}))
        # ⚠️ Keberadaan dataset dicek lewat `datasets status` (rc 0 = ada). JANGAN menebak
        # dari pesan galat `version`: utk dataset yang belum ada Kaggle membalas
        # "403 Forbidden", BUKAN 404 -- diuji 2026-09-30.
        def _sh(c):
            return subprocess.run(c, shell=True, capture_output=True, text=True, timeout=3600)
        version = f"kaggle datasets version -p {tmp} -m 'qlora {tag}' -r skip -q"
        create = f"kaggle datasets create -p {tmp} -r skip -q"
        r = None
        for attempt in range(1, 4):
            if _sh(f"kaggle datasets status {slug}").returncode == 0:
                r = _sh(version)
            else:
                print(f"[qlora] dataset {slug} belum terdaftar -- dibuat")
                r = _sh(create)
                if not _kaggle_ok(r) and any(k in (r.stdout + r.stderr).lower() for k in ("already in use", "exist")):
                    r = _sh(version)               # status gagal sesaat (dataset baru dibuat), ternyata ada
            if _kaggle_ok(r):
                break
            print(f"[qlora] ⚠️  unggah checkpoint belum berhasil (percobaan {attempt}/3): "
                  f"{(r.stdout + r.stderr).strip()[:200]}")
            time.sleep(30)
        if r is None or not _kaggle_ok(r):
            print("[qlora] ❌ Unggah checkpoint GAGAL setelah 3 percobaan")
            return False
        size = (Path(tmp) / PACK).stat().st_size
        print(f"[qlora] 📤 {tag} diunggah ({size / 1e6:.0f} MB) -> {slug}")
        if verify:                                  # tunggu Kaggle mendaftarkan arsip (ukuran byte cocok)
            for _ in range(45):
                files = _sh(f"kaggle datasets files {slug}").stdout
                if any(PACK in ln and str(size) in ln for ln in files.splitlines()):
                    print(f"[qlora] ✅ terverifikasi di Kaggle: {PACK} {size} byte")
                    return True
                time.sleep(20)
            print(f"[qlora] ❌ {PACK} ({size} byte) TIDAK terdaftar di {slug} setelah 15 menit -- unggahan akhir TIDAK sampai")
            return False
        return True


def make_callbacks(budget_hours: float, slug: str | None, output_dir: str, sync_every_min: float):
    from transformers import TrainerCallback

    class Budget(TrainerCallback):
        def __init__(self):
            self.deadline = time.time() + budget_hours * 3600

        def on_step_end(self, args, state, control, **kw):
            if budget_hours > 0 and time.time() >= self.deadline:
                print(f"\n[qlora] ⏱  batas waktu di langkah {state.global_step} -- simpan & berhenti rapi")
                control.should_save = True
                control.should_training_stop = True
            return control

    class Sync(TrainerCallback):
        def __init__(self):
            self.last = time.time()

        def on_save(self, args, state, control, **kw):
            if slug and (time.time() - self.last) / 60 >= sync_every_min:
                sync_checkpoint_to_kaggle(output_dir, slug)
                self.last = time.time()
            return control

    class NanGuard(TrainerCallback):
        def on_log(self, args, state, control, logs=None, **kw):
            loss = (logs or {}).get("loss")
            if loss is not None and not (loss == loss and abs(loss) != float("inf")):
                print(f"[qlora] ❌ loss {loss} di langkah {state.global_step} -- hentikan "
                      f"(coba --precision bf16 atau lr lebih kecil)")
                control.should_training_stop = True
            return control

    return [Budget(), Sync(), NanGuard()]


# ── Utama ───────────────────────────────────────────────────────────────────────
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--format", choices=["rex", "qwen"], default="rex",
                    help="format keluaran asli model: rex (token <0>..<999>) | qwen (JSON bbox_2d)")
    ap.add_argument("--manifest", default=None,
                    help="folder dari build_tune_dataset.py (manifest.jsonl + images/); menggantikan COCO penuh")
    ap.add_argument("--model-path", default=None,
                    help="bawaan: IDEA-Research/Rex-Omni (--format rex) | Qwen/Qwen2.5-VL-3B-Instruct (--format qwen)")
    ap.add_argument("--coco-root", default=os.environ.get("COCO_ROOT", "/kaggle/input/coco-2017-dataset/coco2017"))
    ap.add_argument("--split", default="train2017",
                    help="WAJIB train2017: val2017 dipakai SEMUA evaluasi (kebocoran data)")
    ap.add_argument("--only-category", default=None,
                    help="[2026-10-25] hanya kategori ini (mis. person) -- gambar tanpa kategori ini dibuang; analisis tambahan, bukan Fase C utama")
    ap.add_argument("--n-samples", type=int, default=0,
                    help="0 = SELURUH train2017 (default). >0 hanya utk uji asap.")
    ap.add_argument("--include-crowd", action="store_true",
                    help="ikutkan kotak iscrowd (default: dibuang, praktik standar pelatihan COCO)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--output-dir", default="/kaggle/working/qlora")
    ap.add_argument("--n-epochs", type=float, default=1.0)
    ap.add_argument("--max-steps", type=int, default=-1, help="batasi langkah (uji asap)")
    ap.add_argument("--batch-size", type=int, default=1)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--lora-alpha", type=int, default=32)
    ap.add_argument("--max-length", type=int, default=4096)
    ap.add_argument("--precision", choices=["auto", "fp16", "bf16"], default="auto",
                    help="auto: bf16 bila compute capability >= 8 (Ampere+), selain itu fp16 (T4/P100)")
    ap.add_argument("--save-steps", type=int, default=200)
    ap.add_argument("--sync-every-min", type=float, default=30.0)
    ap.add_argument("--time-budget-hours", type=float, default=11.0)
    ap.add_argument("--kaggle-dataset", default=None, help="slug dataset privat utk checkpoint")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    args.model_path = args.model_path or ("IDEA-Research/Rex-Omni" if args.format == "rex" else QWEN_MODEL)
    if args.split == "val2017":
        sys.exit("[qlora] ❌ val2017 dipakai evaluasi -- melatih di sana = kebocoran data")
    ok, cc = check_gpu()
    if not ok:
        sys.exit(1)
    precision = args.precision if args.precision != "auto" else ("bf16" if cc[0] >= 8 else "fp16")
    print(f"[qlora] presisi pelatihan: {precision}")

    from transformers import Trainer, TrainingArguments

    model, processor, lora_cfg = load_model(args.model_path, precision, args.lora_r, args.lora_alpha, args.format)
    if args.kaggle_dataset:
        restore_checkpoint_from_kaggle(args.output_dir, args.kaggle_dataset)

    t0 = time.time()
    if args.manifest:
        items = load_manifest(args.manifest)
        if args.n_samples:                                 # uji asap: ambil rata dari tiap domain, bukan hanya domain pertama
            items = items[::max(1, len(items) // args.n_samples)][:args.n_samples]
        by_dom = {d: sum(1 for it in items if it["domain"] == d) for d in sorted({it["domain"] for it in items})}
        print(f"[qlora] data: {len(items)} gambar dari manifes {args.manifest} {by_dom} ({time.time() - t0:.0f} s)")
    else:
        items = coco_index(Path(args.coco_root), args.split, args.n_samples, args.seed,
                           exclude_crowd=not args.include_crowd, only=args.only_category)
        print(f"[qlora] data: {len(items)} gambar {args.split} ({time.time() - t0:.0f} s indeks)")
    ds = GroundingDataset(items, processor, args.seed, args.max_length, args.format)
    h, t = ds.text_pair(items[0])
    print(f"[qlora] contoh prompt : {h[-200:]!r}\n[qlora] contoh jawaban: {t[:200]!r}")

    targs = TrainingArguments(
        output_dir=args.output_dir, num_train_epochs=args.n_epochs, max_steps=args.max_steps,
        per_device_train_batch_size=args.batch_size, gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr, lr_scheduler_type="cosine", warmup_ratio=0.03, weight_decay=0.0,
        max_grad_norm=0.3, optim="paged_adamw_8bit",
        fp16=precision == "fp16", bf16=precision == "bf16",
        gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=10, save_strategy="steps", save_steps=args.save_steps, save_total_limit=2,
        seed=args.seed, data_seed=args.seed, dataloader_num_workers=args.workers,
        remove_unused_columns=False, report_to="none",
    )
    trainer = Trainer(model=model, args=targs, train_dataset=ds,
                      data_collator=Collator(processor.tokenizer.pad_token_id),
                      callbacks=make_callbacks(args.time_budget_hours, args.kaggle_dataset,
                                               args.output_dir, args.sync_every_min))
    resume = find_last_checkpoint(args.output_dir)
    print(f"[qlora] 🔄 LANJUT dari {resume}" if resume else "[qlora] pelatihan BARU")
    t0 = time.time()
    trainer.train(resume_from_checkpoint=resume)
    elapsed = time.time() - t0
    st = trainer.state
    done = st.max_steps > 0 and st.global_step >= st.max_steps
    if done:
        trainer.save_model(args.output_dir)            # adapter akhir di root output_dir
        processor.save_pretrained(args.output_dir)
    try:                                                   # puncak memori GPU (risiko utama: urutan panjang VisDrone/Qwen)
        import torch
        peak_gb = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    except Exception:
        peak_gb = None
    meta = {"model_path": args.model_path, "format": args.format, "manifest": args.manifest, "peak_gpu_gb": peak_gb,
            "split": args.split, "n_images": len(items),
            "precision": precision, "lora": {"r": lora_cfg.r, "alpha": lora_cfg.lora_alpha,
                                             "target": LORA_TARGET},
            "effective_batch": args.batch_size * args.grad_accum, "lr": args.lr,
            "global_step": st.global_step, "max_steps": st.max_steps, "complete": done,
            "resumed_from": resume, "session_seconds": round(elapsed, 1),
            "seconds_per_step": round(elapsed / max(1, st.global_step - (int(resume.rsplit('-', 1)[1]) if resume else 0)), 2),
            "log_tail": st.log_history[-5:]}
    Path(args.output_dir, "training_metadata.json").write_text(json.dumps(meta, indent=2))
    print(f"[qlora] langkah {st.global_step}/{st.max_steps} | {'SELESAI' if done else 'BELUM -- jalankan ulang utk lanjut'}"
          f" | {meta['seconds_per_step']} s/langkah")
    if args.kaggle_dataset:
        ok_final = sync_checkpoint_to_kaggle(args.output_dir, args.kaggle_dataset, verify=done)
        if done and not ok_final:
            sys.exit("[qlora] ❌ adapter akhir TIDAK terverifikasi di Kaggle -- jalankan ulang agar mengunggah lagi")


if __name__ == "__main__":
    main()
