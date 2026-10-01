"""Uji lokal (CPU) jalur data tuning seimbang -- tanpa bobot model (K5, 2026-10-01).

Memakai prosesor & tokenizer ASLI (Qwen2.5-VL-3B-Instruct dan Rex-Omni) dan item dari manifes
(build_tune_dataset.py). Yang dibuktikan, per format:

QWEN
  1. token berlabel (labels != -100) didekode == jawaban + "<|im_end|>\\n" PERSIS; prompt tidak dilatih
  2. token prompt latih == token prompt yang dibuat ADAPTOR EVALUASI SUNGGUHAN (Qwen25VLAdapter.
     predict_detection dgn model tiruan yang menangkap input): identik token demi token
  3. UJI MENYELURUH: model tiruan "menjawab" PERSIS target latih -> adaptor evaluasi menguraikannya &
     menskalakan balik ke gambar asli -> kotak hasil == GT (toleransi pembulatan). Artinya bila model
     mereproduksi data latihnya sempurna, harness evaluasi memberi F1 = 1,0 (jalur latih & uji konsisten)
  4. qwen_smart_resize == _smart_resize adaptor; jumlah <|image_pad|> = grid/4
REX
  5. nomor 1 untuk format token Rex-Omni pada item manifes (jalur manifes tidak merusak jalur lama)
KEDUANYA
  6. collator: bentuk tensor konsisten; padding berlabel -100
  7. sebaran panjang token per domain (menentukan --max-length yang aman)

Jalankan: python scripts/tuning/uji_jalur_data_qwen_lokal.py --manifest ~/.cache/vlm-edge/tune-data
(butuh torch, transformers==4.51.3, qwen-vl-utils, huggingface_hub)
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/tuning"))
sys.path.append(str(REPO / "scripts/eval"))        # DIAKHIRKAN: tidak boleh menutupi pustaka HF `datasets`

import torch  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402

import qlora_finetune as q  # noqa: E402
from models.qwen25vl import Qwen25VLAdapter, _smart_resize  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--manifest", default=str(Path.home() / ".cache/vlm-edge/tune-data"))
ap.add_argument("--per-domain", type=int, default=3, help="item diuji ketat per domain")
ap.add_argument("--len-sample", type=int, default=12, help="item per domain utk sebaran panjang")
args = ap.parse_args()

fails = []


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if not cond and detail else ""))
    if not cond:
        fails.append(name)


items = q.load_manifest(args.manifest)
by_dom = defaultdict(list)
for it in items:
    by_dom[it["domain"]].append(it)
print(f"manifes: {len(items)} item, domain: { {d: len(v) for d, v in by_dom.items()} }")

pat = ["*.json", "*.txt", "*.jinja", "tokenizer*", "merges*", "vocab*"]
qdir = snapshot_download(q.QWEN_MODEL, allow_patterns=pat)
rdir = snapshot_download("IDEA-Research/Rex-Omni", allow_patterns=pat)
qproc = q.load_processor(qdir, "qwen")
rproc = q.load_processor(rdir, "rex")
tok = qproc.tokenizer

# ── 4a. salinan _smart_resize identik ──
print("\n== qwen_smart_resize == adaptor ==")
sizes = [(640, 480), (512, 512), (600, 450), (640, 640), (1333, 750), (2000, 1500), (100, 3000), (28, 28), (1280, 1280)]
check("qwen_smart_resize identik utk 9 ukuran", all(q.qwen_smart_resize(w, h) == _smart_resize(w, h) for w, h in sizes))


# ── adaptor evaluasi sungguhan dgn model tiruan ──
class Capture:
    """Model tiruan: menangkap input yang diberikan adaptor ke .generate() dan 'menjawab' sesuai skrip."""
    device = "cpu"

    def __init__(self):
        self.captured, self.reply_ids = None, None

    def generate(self, **kw):
        self.captured = {k: v.clone() for k, v in kw.items() if hasattr(v, "clone")}
        return torch.cat([kw["input_ids"], self.reply_ids.unsqueeze(0)], dim=1)


def adapter_run(image, categories, reply_text):
    ad = Qwen25VLAdapter()
    cap = Capture()
    cap.reply_ids = torch.tensor(tok(reply_text, add_special_tokens=False)["input_ids"])
    ad._model, ad._processor = cap, qproc
    out = ad.predict_detection(image, categories)
    return out, cap.captured


from PIL import Image  # noqa: E402

print("\n== QWEN: item manifes (ketat) ==")
ds_q = q.GroundingDataset(items, qproc, seed=42, max_length=16384, fmt="qwen")
pad_id = tok.convert_tokens_to_ids("<|image_pad|>")
for dom, rows in by_dom.items():
    for it in rows[:args.per_domain]:
        x = ds_q[items.index(it)]
        head, tail = ds_q.text_pair(it)
        lab, ids = x["labels"], x["input_ids"]
        trained = tok.decode(ids[lab != q.IGNORE_INDEX], skip_special_tokens=False)
        first = int((lab != q.IGNORE_INDEX).nonzero()[0])
        print(f"\n#{it['id']} {dom} {it['src_id'][:48]} kat={sorted(it['anns'])[:3]} kotak={sum(len(b) for b in it['anns'].values())} token={len(ids)}")
        check("1. token berlabel = jawaban + <|im_end|>\\n PERSIS", trained == tail, f"{trained[:80]!r} vs {tail[:80]!r}")
        check("1b. prompt tidak ikut dilatih (berakhir di header asisten)",
              tok.decode(ids[:first], skip_special_tokens=False).endswith("<|im_start|>assistant\n"))
        n_pad = int((ids == pad_id).sum())
        check("4b. jumlah <|image_pad|> = grid/4", n_pad == int(x["image_grid_thw"].prod()) // 4, f"{n_pad}")
        # 2 & 3: adaptor evaluasi sungguhan
        image = Image.open(it["file"]).convert("RGB")
        reply = tail[: -len("<|im_end|>\n")]
        out, cap = adapter_run(image, sorted(it["anns"]), reply)
        check("2. token prompt latih == token prompt adaptor evaluasi",
              torch.equal(ids[:first], cap["input_ids"][0]) and torch.equal(x["pixel_values"], cap["pixel_values"])
              and torch.equal(x["image_grid_thw"], cap["image_grid_thw"]),
              f"len {first} vs {cap['input_ids'].shape[1]}")
        # 3: kotak hasil adaptor == GT
        ok = set(out["boxes"]) == set(it["anns"])
        worst = 0.0
        if ok:
            for cat, gts in it["anns"].items():
                pr = sorted(out["boxes"][cat], key=lambda b: (b[1], b[0]))
                gs = sorted(gts, key=lambda b: (b[1], b[0]))
                if len(pr) != len(gs):
                    ok = False
                    break
                rw, rh = q.qwen_smart_resize(it["w"], it["h"])
                tol = max(it["w"] / rw, it["h"] / rh) / 2 + 1e-6       # setengah piksel ter-resize (pembulatan integer)
                for p, g in zip(pr, gs):
                    worst = max(worst, max(abs(a - b) for a, b in zip(p, g)))
                ok &= worst <= tol + 1e-3
        check(f"3. adaptor evaluasi menguraikan target latih == GT (selisih maks {worst:.2f}px)", ok)

print("\n== REX: item manifes ==")
ds_r = q.GroundingDataset(items, rproc, seed=42, max_length=16384, fmt="rex")
for dom, rows in by_dom.items():
    for it in rows[:args.per_domain]:
        x = ds_r[items.index(it)]
        head, tail = ds_r.text_pair(it)
        lab, ids = x["labels"], x["input_ids"]
        trained = tok_r = rproc.tokenizer.decode(ids[lab != q.IGNORE_INDEX], skip_special_tokens=False)
        check(f"5. Rex {dom}#{it['id']}: token berlabel = jawaban + <|im_end|>\\n PERSIS", trained == tail, f"{trained[:60]!r}")
        check("   <|image_pad|> = grid/4", int((ids == rproc.tokenizer.convert_tokens_to_ids("<|image_pad|>")).sum())
              == int(x["image_grid_thw"].prod()) // 4)

print("\n== collator ==")
b = q.Collator(tok.pad_token_id)([ds_q[0], ds_q[len(items) - 1]])
check("6. bentuk input_ids/labels/attention_mask sama", b["input_ids"].shape == b["labels"].shape == b["attention_mask"].shape)
check("6. padding berlabel -100", bool((b["labels"][~b["attention_mask"]] == q.IGNORE_INDEX).all()))
check("6. pixel_values = jumlah patch kedua gambar", b["pixel_values"].shape[0] == int(b["image_grid_thw"].prod(dim=1).sum()))

print("\n== 7. sebaran panjang token per domain (n per domain = %d) ==" % args.len_sample)
lens = {}
for dom, rows in by_dom.items():
    step = max(1, len(rows) // args.len_sample)
    sel = rows[::step][:args.len_sample]
    lq = [len(ds_q[items.index(it)]["input_ids"]) for it in sel]
    lr = [len(ds_r[items.index(it)]["input_ids"]) for it in sel]
    lens[dom] = {"qwen": lq, "rex": lr}
    print(f"  {dom:12s} Qwen median={int(np.median(lq)):5d} maks={max(lq):5d} | Rex median={int(np.median(lr)):5d} maks={max(lr):5d}")
Path(__file__).with_suffix(".json").write_text(json.dumps({"fails": fails, "lens": lens}, indent=1))
print("\nHASIL:", "SEMUA LULUS" if not fails else f"{len(fails)} GAGAL: {fails}")
sys.exit(1 if fails else 0)
