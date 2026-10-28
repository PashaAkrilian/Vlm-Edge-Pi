#!/usr/bin/env python3
"""
Gabungkan adapter LoRA (hasil scripts/tuning/qlora_finetune.py) ke bobot dasar Rex-Omni -> folder HF siap dikonversi ke GGUF
(Fase C, `q4_k_m_tuned`). Dibuat 2026-10-24.

Keputusan presisi (kenapa begini): uji ekuivalensi merge lama (K5) menggabungkan ke bf16 dan hanya 7 bit mantissa -> delta LoRA
yang kecil terbulatkan. Di jalur GGUF keluarannya akan F16 (10 bit mantissa) lalu Q4_K_M, jadi di sini: muat dasar dalam FP32,
gabung dalam FP32, BARU turunkan ke FP16 sekali saja (pembulatan tunggal) lalu simpan.

Tokenizer/prosesor/konfigurasi disalin dari model DASAR (bukan dari folder adapter) supaya tokenisasi identik dengan GGUF Fase B
(token koordinat <0>..<999> memakai ID BPE yang dipakai ulang; lihat scripts/gguf/convert_slow_tokenizer.py).

Pakai:  python scripts/tuning/merge_adapter.py --base DIR_HF_DASAR --adapter DIR_ADAPTER --out DIR_KELUARAN [--dtype float16]
Keluaran: DIR_KELUARAN (model HF utuh) + merge_report.json (jumlah modul LoRA, selisih bobot, ukuran).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

WEIGHT_PATTERNS = ("*.safetensors", "*.bin", "*.pt", "model.safetensors.index.json", "pytorch_model.bin.index.json")


def find_adapter_dir(root: str | Path) -> Path:
    """Folder adapter AKHIR = yang punya adapter_config.json + adapter_model.safetensors di tingkat teratas
    (bukan di dalam checkpoint-N). Bila tak ada, pakai checkpoint-N terbesar. Galat KERAS bila tak ketemu."""
    root = Path(root)
    if (root / "adapter_config.json").exists() and (root / "adapter_model.safetensors").exists():
        return root
    cks = sorted((d for d in root.rglob("checkpoint-*") if (d / "adapter_model.safetensors").exists()),
                 key=lambda d: int(d.name.split("-")[1]))
    if cks:
        return cks[-1]
    raise FileNotFoundError(f"adapter LoRA tidak ditemukan di {root}")


def copy_non_weight_files(base: Path, out: Path) -> list[str]:
    """Salin semua berkas non-bobot (config, tokenizer, prosesor, chat template) dari model DASAR."""
    out.mkdir(parents=True, exist_ok=True)
    skip = set()
    for pat in WEIGHT_PATTERNS:
        skip |= {p.name for p in base.glob(pat)}
    copied = []
    for p in base.iterdir():
        if p.is_file() and p.name not in skip:
            shutil.copy2(p, out / p.name)
            copied.append(p.name)
    return sorted(copied)


def merge(base_dir: str, adapter_dir: str, out_dir: str, dtype: str = "float16") -> dict:
    import torch
    import transformers
    from peft import PeftModel

    base, out = Path(base_dir), Path(out_dir)
    adapter = find_adapter_dir(adapter_dir)
    arch = json.loads((base / "config.json").read_text())["architectures"][0]
    cls = getattr(transformers, arch)
    print(f"[merge] dasar={base} arsitektur={arch} adapter={adapter} dtype_akhir={dtype}", flush=True)
    model = cls.from_pretrained(str(base), torch_dtype=torch.float32, low_cpu_mem_usage=True)
    probe_name = next(n for n, _ in model.named_parameters() if n.endswith("layers.0.self_attn.q_proj.weight"))
    before = dict(model.named_parameters())[probe_name].detach().clone()
    pm = PeftModel.from_pretrained(model, str(adapter))
    n_lora = sum(1 for n, _ in pm.named_parameters() if "lora_A" in n)
    merged = pm.merge_and_unload()
    after = dict(merged.named_parameters())[probe_name].detach()
    delta = float((after - before).abs().max())
    left = [n for n, _ in merged.named_parameters() if "lora_" in n]
    if left:
        raise RuntimeError(f"sisa parameter LoRA setelah merge: {left[:3]}")
    if delta == 0.0:
        raise RuntimeError("merge TIDAK mengubah bobot (delta=0) -- adapter tidak terpasang pada modul yang benar")
    merged = merged.to(getattr(torch, dtype))
    copied = copy_non_weight_files(base, out)
    merged.save_pretrained(str(out), safe_serialization=True, max_shard_size="5GB")
    size_mb = round(sum(p.stat().st_size for p in out.glob("*.safetensors")) / 1e6, 1)
    rep = {"base": str(base), "adapter": str(adapter), "arch": arch, "dtype": dtype, "n_lora_modules": n_lora,
           "probe_param": probe_name, "probe_max_abs_delta": delta, "weights_mb": size_mb, "copied_non_weight_files": copied}
    (out / "merge_report.json").write_text(json.dumps(rep, indent=1))
    print("[merge] " + json.dumps({k: rep[k] for k in ("n_lora_modules", "probe_max_abs_delta", "weights_mb")}), flush=True)
    return rep


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dtype", default="float16", choices=["float16", "bfloat16", "float32"])
    a = ap.parse_args()
    merge(a.base, a.adapter, a.out, a.dtype)


if __name__ == "__main__":
    sys.exit(main())
