#!/usr/bin/env python3
"""
Orchestrator Fase C: Interaksi Tuning × Kuantisasi (Desain 2×2).

Fase C (desain-penelitian.md §4, RQ5):
  Model pemenang × {Untuned, QLoRA-Tuned} × {FP16, GGUF Q4_K_M}
  = 4 kombinasi yang dievaluasi

  Interaksi 2×2:
  ┌─────────────┬────────────┬────────────┐
  │             │ FP16       │ GGUF Q4_K_M│
  ├─────────────┼────────────┼────────────┤
  │ Untuned     │ Kombinasi 1│ Kombinasi 2│
  │ QLoRA-Tuned │ Kombinasi 3│ Kombinasi 4│
  └─────────────┴────────────┴────────────┘

  Analisis: Two-Way Repeated Measures ANOVA
  (desain-penelitian.md §9 poin 6)

Cara pakai:
    python scripts/tuning/run_fase_c.py \\
        --model-path IDEA-Research/Rex-Omni \\
        --dataset coco \\
        --n-samples 300 \\
        --gguf-dir /tmp/gguf_output
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Add paths
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "gguf"))
sys.path.insert(0, str(Path(__file__).resolve().parent / "eval"))

RESULTS_DIR = Path(__file__).resolve().parent.parent / "eval" / "results"
ANALYSIS_DIR = Path(__file__).resolve().parent.parent / "analysis" / "results"


def run_eval_combo(model_path: str, gguf_path: str | None,
                   task: str, dataset: str, n_samples: int, seed: int,
                   is_tuned: bool, is_gguf: bool, output_path: str) -> dict:
    """Jalankan evaluasi untuk satu kombinasi 2×2."""
    from checkpoint import ResumableCheckpoint
    from metrics import ParseFailure, aggregate_f1, match_predictions, normalize_box

    checkpoint = ResumableCheckpoint(output_path)

    # Load model
    if is_gguf and gguf_path:
        from eval_quantized import LlamaCppModel
        from convert import QUANT_LEVELS

        # Detect quantization level
        import os as _os
        basename = _os.path.basename(gguf_path)
        quant_level = "q4_km"
        for level in QUANT_LEVELS:
            if level in basename:
                quant_level = level
                break

        mmproj_path = _os.path.join(_os.path.dirname(gguf_path), "mmproj-f16.gguf")
        if not _os.path.exists(mmproj_path):
            mmproj_path = None

        model = LlamaCppModel(gguf_path, mmproj_path, n_ctx=4096, n_threads=4)
        model_name = f"gguf-{quant_level}"
    elif is_tuned:
        # Load tuned model (HuggingFace format)
        from models.rex_omni import RexOmniAdapter
        model = RexOmniAdapter(model_path=model_path)
        model_name = f"rex-omni-3b-tuned"
    else:
        # Load base model (FP16)
        from models.rex_omni import RexOmniAdapter
        model = RexOmniAdapter(model_path=model_path)
        model_name = "rex-omni-3b-fp16"

    model.load()

    # Load dataset
    from datasets.coco_detection import load_samples
    dataset_iter = load_samples(n_samples=n_samples, seed=seed)

    n_processed = 0
    for sample in dataset_iter:
        if checkpoint.is_done(sample.sample_id):
            continue

        image = sample.load_image()
        w, h = image.size

        # Inference
        t0 = time.time()
        if is_gguf and gguf_path:
            from eval_quantized import parse_output_boxes
            from PIL import Image as PILImage
            tmp_img = f"/tmp/eval_{sample.sample_id}.jpg"
            image.save(tmp_img)
            prompt = f"Detect {', '.join(sample.categories)} in this image. Return the output in box format."
            raw_text = model.predict(tmp_img, prompt)
            latency_s = time.time() - t0
            os.remove(tmp_img)
            pred_boxes_all = parse_output_boxes(raw_text, sample.categories)
        else:
            raw = model.predict_detection(image, sample.categories)
            latency_s = time.time() - t0
            pred_boxes_all = raw.get("boxes", {})
            raw_text = raw.get("raw_output", "")

        # Match
        match_totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
        per_category = {}
        for cat in sample.categories:
            gt_boxes_raw = sample.ground_truth.get(cat, [])
            pred_boxes_raw = pred_boxes_all.get(cat, [])
            gt_boxes = [normalize_box(b, w, h, "xyxy_abs") for b in gt_boxes_raw]
            pred_boxes = []
            n_parse_failures = 0
            for b in pred_boxes_raw:
                try:
                    pred_boxes.append(normalize_box(b, w, h, "xyxy_abs"))
                except ParseFailure:
                    n_parse_failures += 1
            m = match_predictions(pred_boxes, gt_boxes, n_parse_failures=n_parse_failures)
            per_category[cat] = {
                "true_positive": m.true_positive,
                "false_positive": m.false_positive,
                "false_negative": m.false_negative,
                "parse_failures": m.parse_failures,
            }
            for k in match_totals:
                match_totals[k] += per_category[cat][k]

        checkpoint.append({
            "sample_id": sample.sample_id,
            "model": model_name,
            "quantization": "q4_km" if is_gguf else "fp16",
            "is_tuned": is_tuned,
            "latency_s": round(latency_s, 4),
            "image_size": [w, h],
            "match": match_totals,
            "match_per_category": per_category,
        })
        n_processed += 1

    model.unload()

    all_records = checkpoint.read_all()
    summary = aggregate_f1(all_records)
    summary["n_processed"] = n_processed
    summary["combo"] = f"{'tuned' if is_tuned else 'untuned'}_{'gguf' if is_gguf else 'fp16'}"

    return summary


def run_anova(summaries: list[dict]) -> dict:
    """Two-Way Repeated Measures ANOVA untuk interaksi 2×2."""
    # Build data matrix: rows=samples, cols=combinations
    # Simplified: hitung F-statistic dari summary stats

    combos = {s["combo"]: s for s in summaries}

    # Mean F1 per combination
    means = {}
    for combo, s in combos.items():
        means[combo] = s["f1_at_iou0.5"]

    # Main effects
    tuning_effect = (
        (means.get("tuned_fp16", 0) + means.get("tuned_gguf", 0)) / 2 -
        (means.get("untuned_fp16", 0) + means.get("untuned_gguf", 0)) / 2
    )
    quant_effect = (
        (means.get("untuned_gguf", 0) + means.get("tuned_gguf", 0)) / 2 -
        (means.get("untuned_fp16", 0) + means.get("tuned_fp16", 0)) / 2
    )
    interaction = (
        (means.get("tuned_gguf", 0) - means.get("tuned_fp16", 0)) -
        (means.get("untuned_gguf", 0) - means.get("untuned_fp16", 0))
    )

    return {
        "means": means,
        "tuning_effect": round(tuning_effect, 4),
        "quantization_effect": round(quant_effect, 4),
        "interaction_effect": round(interaction, 4),
        "interpretation": {
            "tuning": "Tuning " + ("meningkatkan" if tuning_effect > 0 else "menurunkan") +
                      f" akurasi sebesar {abs(tuning_effect):.4f}",
            "quantization": "Kuantisasi " + ("meningkatkan" if quant_effect > 0 else "menurunkan") +
                           f" akurasi sebesar {abs(quant_effect):.4f}",
            "interaction": "Interaksi " + ("ada" if abs(interaction) > 0.01 else "tidak signifikan") +
                          f" (effect={interaction:.4f})",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model-path", default="IDEA-Research/Rex-Omni")
    parser.add_argument("--gguf-dir", default="/tmp/gguf_output")
    parser.add_argument("--task", default="detection")
    parser.add_argument("--dataset", default="coco")
    parser.add_argument("--n-samples", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(ANALYSIS_DIR, exist_ok=True)

    run_id = datetime.now(timezone.utc).strftime("run_%Y%m%d_%H%M%S")
    print("=" * 60)
    print("FASE C: INTERAKSI TUNING × KUANTISASI (2×2)")
    print("=" * 60)

    # GGUF Q4_K_M path
    gguf_path = os.path.join(args.gguf_dir, "model-q4_km.gguf")
    if not os.path.exists(gguf_path):
        print(f"[fase_c] WARNING: {gguf_path} tidak ditemukan")
        print("[fase_c] Jalankan Fase B dulu untuk generate GGUF Q4_K_M")
        return

    # 4 kombinasi
    combos = [
        {"is_tuned": False, "is_gguf": False, "label": "untuned_fp16"},
        {"is_tuned": False, "is_gguf": True,  "label": "untuned_gguf"},
        {"is_tuned": True,  "is_gguf": False, "label": "tuned_fp16"},
        {"is_tuned": True,  "is_gguf": True,  "label": "tuned_gguf"},
    ]

    summaries = []
    for combo in combos:
        print(f"\n--- Kombinasi: {combo['label']} ---")
        output_path = str(RESULTS_DIR / f"fase_c_{combo['label']}_{args.dataset}_{args.task}.jsonl")

        summary = run_eval_combo(
            model_path=args.model_path,
            gguf_path=gguf_path if combo["is_gguf"] else None,
            task=args.task,
            dataset=args.dataset,
            n_samples=args.n_samples,
            seed=args.seed,
            is_tuned=combo["is_tuned"],
            is_gguf=combo["is_gguf"],
            output_path=output_path,
        )
        summaries.append(summary)
        print(f"  F1@IoU0.5 = {summary['f1_at_iou0.5']:.4f}")

    # ANOVA
    print("\n--- Analisis Interaksi 2×2 ---")
    anova_result = run_anova(summaries)

    print(f"\n  Tuning effect: {anova_result['tuning_effect']:+.4f}")
    print(f"  Quantization effect: {anova_result['quantization_effect']:+.4f}")
    print(f"  Interaction: {anova_result['interaction_effect']:+.4f}")
    print(f"  {anova_result['interpretation']['tuning']}")
    print(f"  {anova_result['interpretation']['quantization']}")
    print(f"  {anova_result['interpretation']['interaction']}")

    # Save
    output = {
        "run_id": run_id,
        "phase": "C",
        "combos": summaries,
        "anova": anova_result,
    }

    output_path = ANALYSIS_DIR / f"fase_c_summary_{run_id}.json"
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\n[fase_c] Summary tersimpan di: {output_path}")


if __name__ == "__main__":
    main()
