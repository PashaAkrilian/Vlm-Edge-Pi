#!/usr/bin/env python3
"""
Jalankan ulang K sampel PERTAMA suatu skenario Detection Fase A dan simpan
prediksinya per sampel dalam format run_eval.py, untuk dibandingkan dengan JSONL
asli (mis. A21 InternVL3).

KENAPA (2026-09-27, kelemahan P1): A21 dijalankan dua kali dengan seed & subset
identik -- Colab (torch 2.11) F1 = 0,2633, Kaggle (torch 2.7.1) F1 = 0,3684.
Pertanyaan pertama yang harus dijawab: apakah hasil Fase A deterministik di
lingkungan resmi yang SAMA? Kalau ya, selisihnya berasal dari lingkungan (versi
pustaka / arsitektur GPU), bukan keacakan -- dan semua perbandingan Fase A yang
seluruhnya dijalankan di Kaggle tetap setara. Kalau tidak, ada keacakan
tersembunyi yang harus dibereskan sebelum peringkat model yang berdekatan diklaim.

Output juga mencatat versi pustaka & nama GPU supaya perbedaan lingkungan bisa
ditelusuri.

CARA PAKAI (kernel Kaggle ber-GPU):
    python scripts/analysis/cek_determinisme.py --model internvl3 --k 30 \\
        --output /kaggle/working/determinisme_internvl3.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))


def environment() -> dict:
    env: dict = {}
    for mod in ("torch", "transformers", "accelerate", "ultralytics"):
        try:
            env[mod] = __import__(mod).__version__
        except Exception:
            env[mod] = None
    try:
        import torch
        if torch.cuda.is_available():
            env["gpu"] = [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]
    except Exception:
        pass
    return env


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--k", type=int, default=30)
    ap.add_argument("--output", default="determinisme.jsonl")
    args = ap.parse_args()

    from metrics import ParseFailure, match_predictions, normalize_box
    from run_eval import build_dataset, build_model

    model = build_model(args.model, dry_run=False)
    model.load()
    env = environment()
    print(f"[determinisme] lingkungan: {env}", flush=True)

    with open(args.output, "w") as out_f:
        out_f.write(json.dumps({"_environment": env, "model": args.model, "k": args.k}) + "\n")
        # n=300, seed=42 -> urutan iterasi SAMA dgn skenario Fase A; berhenti di k.
        for i, sample in enumerate(build_dataset("coco", False, 300, 42, 0, "detection")):
            if i >= args.k:
                break
            image = sample.load_image()
            w, h = image.size
            raw = model.predict_detection(image, sample.categories)
            match = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
            per_cat = {}
            for cat in sample.categories:
                gt = [normalize_box(b, w, h, "xyxy_abs") for b in sample.ground_truth.get(cat, [])]
                preds, n_pf = [], 0
                for b in raw["boxes"].get(cat, []):
                    try:
                        preds.append(normalize_box(b, w, h, "xyxy_abs"))
                    except ParseFailure:
                        n_pf += 1
                m = match_predictions(preds, gt, n_parse_failures=n_pf)
                per_cat[cat] = {"true_positive": m.true_positive,
                                "false_positive": m.false_positive,
                                "false_negative": m.false_negative,
                                "pred_boxes": [[round(v, 1) for v in b] for b in preds]}
                for key in match:
                    match[key] += per_cat[cat][key]
            out_f.write(json.dumps({"sample_id": sample.sample_id, "match": match,
                                    "match_per_category": per_cat}) + "\n")
            out_f.flush()
            print(f"[determinisme] {i + 1}/{args.k} {sample.sample_id} {match}", flush=True)
    print(f"[determinisme] selesai -> {args.output}")


if __name__ == "__main__":
    main()
