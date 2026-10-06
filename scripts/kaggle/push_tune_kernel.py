#!/usr/bin/env python3
"""Dorong kernel tuning seimbang (K5) untuk SATU model & mode lewat salinan sementara dengan slug berbeda per model,
sehingga beberapa model bisa berjalan BERSAMAAN (kuota GPU terpakai sama; hanya waktu tunggu yang lebih singkat).
Skrip kernel di repo tidak diubah -- CONFIG disetel pada salinan (env var terbukti tak andal lewat CLI push).

  python scripts/kaggle/push_tune_kernel.py --kind train --model rex  --mode full
  python scripts/kaggle/push_tune_kernel.py --kind train --model qwen --mode full
  python scripts/kaggle/push_tune_kernel.py --kind eval  --model rex-omni --mode full
Slug: dimaspashaakrilian/tuning-seimbang-train-<model>  |  dimaspashaakrilian/fase-t-tuned-eval-<model>

PRASYARAT: `git push origin HEAD:main` DULU (kernel meng-clone `main`).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWNER = "dimaspashaakrilian"
KINDS = {"train": ("tune-train", "run_tune_train_kernel.py", "tuning-seimbang-train", ["rex", "qwen", "yolo"]),
         "eval": ("fase-t", "run_fase_t_kernel.py", "fase-t-tuned-eval", ["yolo-world", "rex-omni", "qwen2.5-vl"])}


def configure(text: str, kind: str, model: str, mode: str, only: list[str] | None = None, accel: str = "cuda",
              limit: int | None = None, budget: float | None = None) -> str:
    """Setel CONFIG["mode"] (+ model) pada salinan skrip; gagal keras bila pola tak ditemukan tepat sekali."""
    def sub(pattern: str, repl: str, s: str) -> str:
        new, n = re.subn(pattern, repl, s, count=1, flags=re.M)
        if n != 1:
            sys.exit(f"❌ pola CONFIG tak ditemukan: {pattern}")
        return new
    text = sub(r'^(\s*"mode": )"[a-z_]+"', rf'\1"{mode}"', text)
    if kind == "train":
        text = sub(r'^(\s*"model": )"[a-z]+"', rf'\1"{model}"', text)
    else:
        text = sub(r'^(\s*"models": )\[[^\]]*\]', rf'\1{json.dumps(model.split(","))}', text)
        if only:                                           # batasi ke scenario_id tertentu (mis. T11,T12)
            key = "smoke_only" if mode == "smoke" else "full_only"
            text = sub(rf'^(\s*"{key}": )(None|\[[^\]]*\])', rf'\1{json.dumps(only)}', text)
        if limit is not None:
            text = sub(r'^(\s*"smoke_limit": )\d+', rf'\g<1>{limit}', text)
        if budget is not None:                             # batas waktu keras (jam) -- mis. uji TPU agar tak menghabiskan kuota
            text = sub(r'^(\s*"time_budget_hours": )[\d.]+', rf'\g<1>{budget}', text)
        if accel != "cuda":
            text = sub(r'^(\s*"accel": )"[a-z]+"', rf'\1"{accel}"', text)
            # uji TPU TIDAK memakai dataset hasil GPU (registri berisi skenario "done" yang akan dilewati diam-diam):
            text = sub(r'^(\s*"results_smoke": )"[^"]*"', r'\1None', text)
    return text


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", choices=list(KINDS), required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--mode", choices=["smoke", "full", "merge_check"], required=True)
    ap.add_argument("--only", help="(eval) scenario_id dipisah koma, mis. T11,T12,T13,T14 -- membagi evaluasi ke beberapa sesi")
    ap.add_argument("--suffix", default="", help="akhiran slug TANPA tanda minus (mis. a, zero) agar beberapa sesi model yang sama bisa berjalan bersamaan")
    ap.add_argument("--accel", choices=["cuda", "tpu"], default="cuda",
                    help="(eval) tpu = uji kelayakan TPU (metadata enable_tpu, tanpa pin torch)")
    ap.add_argument("--limit", type=int, help="(eval smoke) maks sampel per skenario")
    ap.add_argument("--budget", type=float, help="(eval) batas waktu kernel dalam jam (bawaan 11,5)")
    ap.add_argument("--dry-run", action="store_true", help="tulis salinan & tampilkan, tanpa push")
    a = ap.parse_args()
    folder, script, slug_base, models = KINDS[a.kind]
    if not all(m in models for m in a.model.split(",")) or (a.kind == "train" and "," in a.model):
        sys.exit(f"❌ --model untuk {a.kind} harus salah satu {models}" + (" (koma-terpisah hanya utk eval)" if a.kind == "eval" else ""))
    src = HERE / folder
    meta = json.loads((src / "kernel-metadata.json").read_text())
    slug = f"{slug_base}-{a.model.replace(',', '-')}" + (f"-{a.suffix}" if a.suffix else "")
    slug = slug.replace(".", "-")
    meta["id"] = f"{OWNER}/{slug}"
    meta["title"] = slug.replace("-", " ").title()
    if a.accel == "tpu":
        if a.kind != "eval":
            sys.exit("❌ TPU hanya utk evaluasi: QLoRA (bitsandbytes NF4) & ultralytics-latih khusus CUDA")
        meta["enable_gpu"], meta["enable_tpu"] = "false", "true"
        meta["id"] += "-tpu"
        meta["title"] += " Tpu"
    out = Path(tempfile.mkdtemp(prefix="tunekernel_"))
    (out / script).write_text(configure((src / script).read_text(), a.kind, a.model, a.mode,
                                                  [s.strip() for s in a.only.split(",")] if a.only else None,
                                                  a.accel, a.limit, a.budget))
    (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
    print(f"[push] {meta['id']} | {a.kind}/{a.mode}/{a.model} | salinan di {out}")
    if a.dry_run:
        for ln in (out / script).read_text().splitlines():
            if re.match(r'\s*"(mode|model|models|full_only|smoke_only|smoke_limit|accel|time_budget_hours)":', ln):
                print("   ", ln.strip())
        return
    r = subprocess.run(["kaggle", "kernels", "push", "-p", str(out)], capture_output=True, text=True)
    print((r.stdout + r.stderr).strip())
    shutil.rmtree(out, ignore_errors=True)
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
