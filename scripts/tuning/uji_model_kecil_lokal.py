"""Uji lokal (CPU) jalur MODEL pelatihan QLoRA dgn Qwen2.5-VL MINI berbobot acak.

Konfigurasi = config.json ASLI Rex-Omni dgn ukuran diperkecil (arsitektur & nama modul
identik). Tanpa GPU/bitsandbytes -- yang diuji adalah logika yang tak tercakup uji data:
  1. patch_vision_for_training: keluaran vision tower SAMA dgn jalur asli (Conv3d)
  2. forward dgn label -> loss berhingga
  3. backward: gradien HANYA ke parameter LoRA; vision tower tanpa gradien
  4. LORA_TARGET cocok dgn penamaan modul transformers 4.51.3 (LLM saja)
Jalankan: python scripts/tuning/uji_model_kecil_lokal.py   (butuh torch, transformers, peft)
[2026-10-01] --format qwen --manifest DIR : sama utk Qwen2.5-VL (konfigurasi ASLI Qwen2.5-VL-3B-Instruct
diperkecil, prosesor Qwen, item dari manifes tuning seimbang); bawaan --format rex = perilaku lama (COCO val).
"""
import argparse
import copy
import json
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/tuning"))

import torch  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402
from peft import LoraConfig, get_peft_model  # noqa: E402
from transformers import AutoProcessor, Qwen2_5_VLConfig, Qwen2_5_VLForConditionalGeneration  # noqa: E402

import qlora_finetune as q  # noqa: E402

fails = []


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if not cond and detail else ""))
    if not cond:
        fails.append(name)


ap = argparse.ArgumentParser()
ap.add_argument("--format", choices=["rex", "qwen"], default="rex")
ap.add_argument("--manifest", default=None)
args = ap.parse_args()

d = snapshot_download("IDEA-Research/Rex-Omni" if args.format == "rex" else q.QWEN_MODEL,
                      allow_patterns=["*.json", "*.txt", "*.jinja", "tokenizer*", "merges*", "vocab*"])
cfg = json.loads(Path(d, "config.json").read_text())
cfg["vision_config"].update(depth=2, hidden_size=64, intermediate_size=128, num_heads=4,
                            out_hidden_size=64, fullatt_block_indexes=[1])
cfg.update(hidden_size=64, intermediate_size=128, num_hidden_layers=2, num_attention_heads=4,
           num_key_value_heads=2, max_window_layers=2)
cfg["rope_scaling"]["mrope_section"] = [2, 3, 3]          # jumlah = head_dim/2 = 16/2
config = Qwen2_5_VLConfig(**{k: v for k, v in cfg.items() if k not in ("architectures",)})
torch.manual_seed(0)
model = Qwen2_5_VLForConditionalGeneration(config).float().eval()
proc = q.load_processor(d, args.format)

if args.manifest:
    allit = q.load_manifest(args.manifest)
    doms = sorted({it["domain"] for it in allit})
    items = [next(it for it in allit if it["domain"] == dm) for dm in doms[:2]] if len(doms) > 1 else allit[:2]
else:
    coco = Path.home() / ".cache/vlm-edge/coco2017"
    items = q.coco_index(coco, "val2017", n_samples=2, seed=7)
    for it in items:
        f = Path(it["file"])
        if not f.exists():
            urllib.request.urlretrieve(f"http://images.cocodataset.org/val2017/{f.name}", f)
ds = q.GroundingDataset(items, proc, seed=42, max_length=8192, fmt=args.format)
batch = q.Collator(proc.tokenizer.pad_token_id)([ds[0], ds[1]])

print("== vision tower: tambalan vs asli ==")
with torch.no_grad():
    ref = model.visual(batch["pixel_values"], grid_thw=batch["image_grid_thw"])
patched = copy.deepcopy(model)
q.patch_vision_for_training(patched)
out = patched.visual(batch["pixel_values"], grid_thw=batch["image_grid_thw"])
check("keluaran vision tower identik (fp32)", torch.allclose(ref, out, atol=1e-5),
      f"selisih maks {(ref - out).abs().max().item():.2e}")
check("keluaran vision tower tanpa gradien", not out.requires_grad)

print("== LoRA + maju-mundur ==")
patched.config.use_cache = False
peft = get_peft_model(patched, LoraConfig(r=4, lora_alpha=8, target_modules=q.LORA_TARGET,
                                          task_type="CAUSAL_LM"))
names = [n for n, _ in peft.named_modules() if n.endswith("lora_A")]
check("LoRA terpasang di 2 lapisan x 7 proyeksi = 14 modul", len(names) == 14, str(len(names)))
check("tak ada LoRA di vision tower", not any("visual" in n for n in names))
peft.train()
res = peft(**batch)
check("loss berhingga", bool(torch.isfinite(res.loss)), str(res.loss))
res.loss.backward()
lora_g = [p.grad for n, p in peft.named_parameters() if "lora_" in n]
vis_g = [p.grad for n, p in peft.named_parameters() if "visual" in n]
check("semua parameter LoRA menerima gradien", all(g is not None and torch.isfinite(g).all() for g in lora_g))
check("vision tower tanpa gradien", all(g is None for g in vis_g))
other = [n for n, p in peft.named_parameters() if p.requires_grad and "lora_" not in n]
check("hanya parameter LoRA yang dilatih", not other, str(other[:3]))
print(f"   loss={res.loss.item():.3f} | token berlabel={(batch['labels'] != q.IGNORE_INDEX).sum().item()}")
print("\nHASIL:", "SEMUA LULUS" if not fails else f"{len(fails)} GAGAL: {fails}")
sys.exit(1 if fails else 0)
