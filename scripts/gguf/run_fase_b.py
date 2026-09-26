#!/usr/bin/env python3
"""
Orchestrator Fase B: Kompresi GGUF untuk semua level kuantisasi.

Menjalankan pipeline lengkap Fase B:
1. Konversi model ke GGUF (convert.py)
2. Evaluasi semua level kuantisasi (eval_quantized.py)
3. Kumpulkan hasil ke satu summary JSON

Fase B = Komparasi kuantisasi GGUF 5 level × 4 task × model pemenang.
Lihat desain-penelitian.md §2.1, §4 (RQ4), §5 (H0_2–H0_5).

Cara pakai (Kaggle CPU-only untuk konversi):
    python scripts/gguf/run_fase_b.py \\
        --model-path IDEA-Research/Rex-Omni \\
        --task detection \\
        --dataset coco \\
        --n-samples 500

Cara pakai (eval level tertentu saja):
    python scripts/gguf/run_fase_b.py \\
        --gguf-dir /tmp/gguf_output \\
        --eval-only \\
        --task detection \\
        --dataset coco \\
        --n-samples 500
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from convert import QUANT_LEVELS, convert_mmproj, convert_to_gguf_fp16, ensure_llama_cpp, quantize_gguf  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parent.parent / "eval" / "results"


def run_conversion(model_path: str, output_dir: str, levels: list[str]) -> dict:
    """Fase B.1: Konversi model ke semua level GGUF."""
    print("=" * 60)
    print("FASE B.1: KONVERSI GGUF")
    print("=" * 60)

    ensure_llama_cpp()

    # Download model
    from huggingface_hub import snapshot_download
    model_dir = snapshot_download(repo_id=model_path)
    print(f"[fase_b] Model tersimpan di: {model_dir}")

    # Convert FP16
    fp16_path = convert_to_gguf_fp16(model_dir, output_dir)

    # Convert mmproj
    mmproj_path = convert_mmproj(model_dir, output_dir)

    # Kuantisasi semua level
    results = {}
    for level in levels:
        t0 = time.time()
        path = quantize_gguf(fp16_path, output_dir, level)
        elapsed = time.time() - t0
        size_mb = os.path.getsize(path) / (1024 * 1024) if os.path.exists(path) else 0
        results[level] = {
            "path": path,
            "size_mb": round(size_mb, 1),
            "elapsed_s": round(elapsed, 1),
        }

    return {
        "model_path": model_path,
        "model_dir": model_dir,
        "fp16_path": fp16_path,
        "mmproj_path": mmproj_path,
        "quantizations": results,
    }


def run_evaluation(gguf_dir: str, task: str, dataset: str,
                   n_samples: int, seed: int, levels: list[str]) -> list[dict]:
    """Fase B.2: Evaluasi semua level kuantisasi."""
    print("\n" + "=" * 60)
    print("FASE B.2: EVALUASI KUANTISASI")
    print("=" * 60)

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
    from eval_quantized import LlamaCppModel, build_dataset, parse_output_boxes
    from checkpoint import ResumableCheckpoint
    from metrics import ParseFailure, aggregate_f1, match_predictions, normalize_box
    from PIL import Image

    results = []
    mmproj_path = os.path.join(gguf_dir, "mmproj-f16.gguf")
    if not os.path.exists(mmproj_path):
        mmproj_path = None

    for level in levels:
        gguf_path = os.path.join(gguf_dir, f"model-{level}.gguf")
        if not os.path.exists(gguf_path):
            print(f"[fase_b] WARNING: {gguf_path} tidak ditemukan, skip")
            continue

        output_path = str(RESULTS_DIR / f"fase_b_{level}_{dataset}_{task}.jsonl")
        checkpoint = ResumableCheckpoint(output_path)

        print(f"\n--- Evaluasi level: {level} ---")
        print(f"    GGUF: {gguf_path}")
        print(f"    Output: {output_path}")
        print(f"    {len(checkpoint.done_ids)} sample sudah selesai (resume)")

        # Load model
        model = LlamaCppModel(gguf_path, mmproj_path, n_ctx=4096, n_threads=4)
        model.load()

        # Load dataset
        dataset_iter = build_dataset(dataset, False, n_samples, seed)

        n_processed = 0
        for sample in dataset_iter:
            if checkpoint.is_done(sample.sample_id):
                continue

            image = sample.load_image()
            w, h = image.size
            prompt = f"Detect {', '.join(sample.categories)} in this image. Return the output in box format."

            t0 = time.time()
            tmp_img = f"/tmp/eval_{sample.sample_id}.jpg"
            image.save(tmp_img)
            raw_text = model.predict(tmp_img, prompt)
            latency_s = time.time() - t0
            os.remove(tmp_img)

            pred_boxes_all = parse_output_boxes(raw_text, sample.categories)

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
                "model": f"gguf-{level}",
                "quantization": level,
                "gguf_file": f"model-{level}.gguf",
                "latency_s": round(latency_s, 4),
                "image_size": [w, h],
                "match": match_totals,
                "match_per_category": per_category,
            })
            n_processed += 1

        model.unload()

        # Aggregate
        all_records = checkpoint.read_all()
        summary = aggregate_f1(all_records)
        summary["quantization"] = level
        summary["n_processed"] = n_processed
        print(f"    F1@IoU0.5 = {summary['f1_at_iou0.5']:.4f}")
        results.append(summary)

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model-path", default="IDEA-Research/Rex-Omni",
                        help="HuggingFace model ID (untuk konversi)")
    parser.add_argument("--gguf-dir", default="/tmp/gguf_output",
                        help="Direktori berisi file GGUF (untuk --eval-only)")
    parser.add_argument("--eval-only", action="store_true",
                        help="Skip konversi, langsung evaluasi")
    parser.add_argument("--task", default="detection", choices=["detection"])
    parser.add_argument("--dataset", default="coco")
    parser.add_argument("--n-samples", type=int, default=500,
                        help="Jumlah sampel per level (Fase B: 500, desain-penelitian.md §7)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--levels", nargs="+",
                        default=["q8_0", "q5_km", "q4_km", "q4_ks", "q4_0"],
                        help="Level kuantisasi (default: semua kecuali fp16)")
    args = parser.parse_args()

    os.makedirs(RESULTS_DIR, exist_ok=True)

    run_id = datetime.now(timezone.utc).strftime("run_%Y%m%d_%H%M%S")
    all_results = {"run_id": run_id, "phase": "B", "results": []}

    # Fase B.1: Konversi
    if not args.eval_only:
        conv_results = run_conversion(args.model_path, args.gguf_dir, args.levels + ["fp16"])
        all_results["conversion"] = conv_results
    else:
        print("[fase_b] --eval-only: skip konversi")

    # Fase B.2: Evaluasi
    eval_results = run_evaluation(
        args.gguf_dir, args.task, args.dataset,
        args.n_samples, args.seed, args.levels + ["fp16"],
    )
    all_results["results"] = eval_results

    # Simpan summary
    summary_path = RESULTS_DIR / f"fase_b_summary_{run_id}.json"
    with open(summary_path, "w") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    print(f"\n[fase_b] Summary tersimpan di: {summary_path}")

    # Print table
    print("\n=== RINGKASAN FASE B ===")
    print(f"{'Level':<10} {'F1@IoU0.5':<12} {'Precision':<12} {'Recall':<12} {'Samples':<10}")
    print("-" * 56)
    for r in eval_results:
        print(f"{r['quantization']:<10} {r['f1_at_iou0.5']:<12.4f} {r['precision']:<12.4f} "
              f"{r['recall']:<12.4f} {r['n_samples']:<10}")


if __name__ == "__main__":
    main()
