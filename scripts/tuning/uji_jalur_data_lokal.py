"""Uji lokal (CPU) jalur data pelatihan QLoRA -- tanpa bobot model.

Memastikan, dengan prosesor & tokenizer ASLI Rex-Omni:
  1. token berlabel (labels != -100) didekode = PERSIS jawaban + "<|im_end|>\n"
  2. prompt (system+user+header asisten) TIDAK ikut dilatih
  3. jumlah token <|image_pad|> = jumlah patch visual setelah merge (grid/4)
  4. teks prompt = teks yang dibangun pembungkus inferensi resmi (template yang sama)
  5. collator: bentuk tensor konsisten utk batch campuran ukuran gambar
"""
import json
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/tuning"))

from huggingface_hub import snapshot_download  # noqa: E402
from transformers import AutoProcessor  # noqa: E402

import qlora_finetune as q  # noqa: E402
# Regresi 2026-09-30: impor Trainer SETELAH skrip dimuat -> gagal bila scripts/eval (paket
# lokal `datasets`) menutupi pustaka HuggingFace `datasets` (wajib terpasang, spt di Kaggle).
import datasets as _hf_datasets  # noqa: E402
assert hasattr(_hf_datasets, 'Dataset'), f'datasets tertutup paket lokal: {_hf_datasets.__file__}'
from transformers import Trainer  # noqa: E402,F401

COCO = Path.home() / ".cache/vlm-edge/coco2017"
proc_dir = snapshot_download("IDEA-Research/Rex-Omni",
                             allow_patterns=["*.json", "*.txt", "*.jinja", "tokenizer*", "merges*", "vocab*"])
proc = q.load_processor(proc_dir)
tok = proc.tokenizer

items = q.coco_index(COCO, "val2017", n_samples=6, seed=42)
for it in items:
    f = Path(it["file"])
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(f"http://images.cocodataset.org/val2017/{f.name}", f)

ds = q.GroundingDataset(items, proc, seed=42, max_length=4096)
fails = []


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if not cond and detail else ""))
    if not cond:
        fails.append(name)


pad_id = tok.convert_tokens_to_ids("<|image_pad|>")
for i, it in enumerate(items):
    x = ds[i]
    head, tail = ds.text_pair(it)
    lab = x["labels"]
    trained = tok.decode(x["input_ids"][lab != q.IGNORE_INDEX], skip_special_tokens=False)
    print(f"\n#{i} id={it['id']} kategori={sorted(it['anns'])} token={len(x['input_ids'])}")
    print(f"   dilatih: {trained[:160]!r}")
    check("token berlabel = jawaban + <|im_end|>\\n PERSIS", trained == tail, f"{trained!r} vs {tail!r}")
    n_label = int((lab != q.IGNORE_INDEX).sum())
    first = int((lab != q.IGNORE_INDEX).nonzero()[0])
    before = tok.decode(x["input_ids"][:first], skip_special_tokens=False)
    check("prompt tidak ikut dilatih (berakhir di header asisten)", before.endswith("<|im_start|>assistant\n"))
    n_pad = int((x["input_ids"] == pad_id).sum())
    expect = int(x["image_grid_thw"].prod()) // (proc.image_processor.merge_size ** 2)
    check("jumlah <|image_pad|> = patch visual / merge^2", n_pad == expect, f"{n_pad} vs {expect}")
    check("jawaban memuat semua kategori", all(q.category_name(c) in tail for c in it["anns"]))
    check("tak ada sampel terpotong", ds.n_truncated == 0)
    check("semua ID token di dalam tabel embedding (< 151936)", int(x["input_ids"].max()) < 151936,
          str(int(x["input_ids"].max())))
    coord_ids = [int(v) for v in x["input_ids"][lab != q.IGNORE_INDEX] if 150643 <= int(v) <= 151642]
    check("token koordinat memakai ID resmi 150643..151642", len(coord_ids) >= 4, str(len(coord_ids)))
    _ = n_label

# pembanding: teks prompt yang dibangun pembungkus inferensi resmi (RexOmniWrapper)
it = items[0]
cats = sorted(it["anns"])
msgs = [{"role": "system", "content": q.SYSTEM_PROMPT},
        {"role": "user", "content": [{"type": "image", "image": "x", "resized_height": 28, "resized_width": 28},
                                     {"type": "text", "text": q.PROMPT_DETECTION.format(categories=", ".join(cats))}]}]
infer_text = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
msgs_train = [{"role": "system", "content": q.SYSTEM_PROMPT},
              {"role": "user", "content": [{"type": "image"},
                                           {"type": "text", "text": q.PROMPT_DETECTION.format(categories=", ".join(cats))}]}]
train_text = proc.apply_chat_template(msgs_train, tokenize=False, add_generation_prompt=True)
check("\nteks prompt latih == teks prompt inferensi resmi", infer_text == train_text,
      f"\n{infer_text!r}\n{train_text!r}")
print("   prompt:", repr(train_text[-170:]))

col = q.Collator(tok.pad_token_id)
b = col([ds[0], ds[1]])
check("collator: input_ids/labels/attention_mask sama bentuk",
      b["input_ids"].shape == b["labels"].shape == b["attention_mask"].shape, str(b["input_ids"].shape))
check("collator: pixel_values = jumlah patch kedua gambar",
      b["pixel_values"].shape[0] == int(b["image_grid_thw"].prod(dim=1).sum()),
      f"{b['pixel_values'].shape} vs {b['image_grid_thw']}")
check("collator: padding dilabel -100", bool((b["labels"][~b["attention_mask"]] == q.IGNORE_INDEX).all()))

print("\nHASIL:", "SEMUA LULUS" if not fails else f"{len(fails)} GAGAL: {fails}")
json.dump({"fails": fails}, open(Path(__file__).with_suffix(".json"), "w"))
