#!/usr/bin/env python3
"""
Master Runner — menjalankan pipeline penelitian secara berurutan.

Pipeline (desain-penelitian.md):
  FASE 0: Kalibrasi (validasi eval-harness)
  FASE A: Seleksi Model (5 model × 4 task)
  FASE B: Kompresi GGUF (5 level × 4 task)
  FASE C: Interaksi Tuning × Kuantisasi (2×2)
  ANALISIS: Statistik + Pareto

Cara pakai:
    # Dry-run (lokal, tanpa GPU, mock model)
    python scripts/run_all.py --dry-run --phases 0 A B C

    # Fase A saja (di Kaggle GPU)
    python scripts/run_all.py --phases A --model rex-omni --task detection --dataset coco --n-samples 300

    # Fase B saja (konversi + evaluasi GGUF)
    python scripts/run_all.py --phases B --task detection --dataset coco --n-samples 500

    # Analisis saja (lokal, dari JSONL yang sudah ada)
    python scripts/run_all.py --phases ANALYSIS

    # Pipeline lengkap
    python scripts/run_all.py --phases 0 A B C ANALYSIS --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Add all script dirs to path
EVAL_DIR = Path(__file__).resolve().parent / "eval"
GGUF_DIR = Path(__file__).resolve().parent / "gguf"
ANALYSIS_DIR = Path(__file__).resolve().parent / "analysis"
TUNING_DIR = Path(__file__).resolve().parent / "tuning"

for d in [EVAL_DIR, GGUF_DIR, ANALYSIS_DIR, TUNING_DIR]:
    sys.path.insert(0, str(d))


def run_fase_0(args) -> dict:
    """Fase 0: Kalibrasi — validasi eval-harness dengan Rex-Omni FP16 di COCO penuh.

    Tujuan: pastikan angka akurasi mendekati angka paper (toleransi ≤0.5%).
    """
    print("=" * 60)
    print("FASE 0: KALIBRASI")
    print("=" * 60)

    if args.dry_run:
        print("[fase_0] Dry-run: pakai mock model + synthetic data")
        cmd = f"python {EVAL_DIR}/run_eval.py --dry-run --n-samples 20"
    else:
        print("[fase_0] Real: Rex-Omni-3B FP16 di COCO val2017 (5000 sampel)")
        cmd = (f"python {EVAL_DIR}/run_eval.py --model rex-omni --task detection "
               f"--dataset coco --n-samples 5000 --seed 42 "
               f"--output scripts/eval/results/fase_0_calibration.jsonl")

    print(f"$ {cmd}")
    os.system(cmd)

    return {"phase": 0, "status": "completed"}


def run_fase_a(args) -> dict:
    """Fase A: Seleksi Model — evaluasi 5 model × 4 task.

    Output: matriks akurasi + Pareto Frontier.
    """
    print("=" * 60)
    print("FASE A: SELEKSI MODEL")
    print("=" * 60)

    models = ["rex-omni", "qwen2.5-vl", "locateanything", "internvl2", "yolo-world"]
    tasks = ["detection"]  # Mulai dengan detection dulu

    results = []
    for model in models:
        for task in tasks:
            if args.dry_run:
                output = f"scripts/eval/results/fase_a_{model}_{args.dataset}_{task}.jsonl"
                cmd = (f"python {EVAL_DIR}/run_eval.py --dry-run "
                       f"--n-samples {args.n_samples} --output {output}")
            else:
                output = f"scripts/eval/results/fase_a_{model}_{args.dataset}_{task}.jsonl"
                cmd = (f"python {EVAL_DIR}/run_eval.py --model {model} --task {task} "
                       f"--dataset {args.dataset} --n-samples {args.n_samples} --seed {args.seed} "
                       f"--output {output}")

            print(f"\n--- {model} × {task} ---")
            print(f"$ {cmd}")
            os.system(cmd)
            results.append({"model": model, "task": task, "output": output})

    return {"phase": "A", "status": "completed", "results": results}


def run_fase_b(args) -> dict:
    """Fase B: Kompresi GGUF — konversi + evaluasi semua level kuantisasi."""
    print("=" * 60)
    print("FASE B: KOMPRESI GGUF")
    print("=" * 60)

    if args.eval_only:
        cmd = (f"python {GGUF_DIR}/run_fase_b.py --eval-only "
               f"--gguf-dir {args.gguf_dir} "
               f"--task {args.task} --dataset {args.dataset} "
               f"--n-samples {args.n_samples} --seed {args.seed}")
    else:
        cmd = (f"python {GGUF_DIR}/run_fase_b.py "
               f"--model-path {args.model_path} "
               f"--task {args.task} --dataset {args.dataset} "
               f"--n-samples {args.n_samples} --seed {args.seed} "
               f"--gguf-dir {args.gguf_dir}")

    print(f"$ {cmd}")
    os.system(cmd)

    return {"phase": "B", "status": "completed"}


def run_fase_c(args) -> dict:
    """Fase C: Interaksi Tuning × Kuantisasi."""
    print("=" * 60)
    print("FASE C: INTERAKSI TUNING × KUANTISASI")
    print("=" * 60)

    cmd = (f"python {TUNING_DIR}/run_fase_c.py "
           f"--model-path {args.model_path} "
           f"--gguf-dir {args.gguf_dir} "
           f"--task {args.task} --dataset {args.dataset} "
           f"--n-samples {args.n_samples} --seed {args.seed}")

    print(f"$ {cmd}")
    os.system(cmd)

    return {"phase": "C", "status": "completed"}


def run_analysis(args) -> dict:
    """Analisis statistik + Pareto."""
    print("=" * 60)
    print("ANALISIS STATISTIK + PARETO")
    print("=" * 60)

    # Stats
    stats_cmd = (f"python {ANALYSIS_DIR}/stats.py "
                 f"--results-dir scripts/eval/results "
                 f"--output scripts/analysis/results/stats_summary.json")
    print(f"$ {stats_cmd}")
    os.system(stats_cmd)

    # Pareto
    pareto_cmd = (f"python {ANALYSIS_DIR}/pareto.py "
                  f"--results-dir scripts/eval/results "
                  f"--output scripts/analysis/results/pareto_summary.json "
                  f"--task {args.task} --sensitivity")
    print(f"$ {pareto_cmd}")
    os.system(pareto_cmd)

    return {"phase": "ANALYSIS", "status": "completed"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true",
                        help="Pakai mock model + synthetic data (lokal)")
    parser.add_argument("--phases", nargs="+", default=["0", "A", "B", "C", "ANALYSIS"],
                        choices=["0", "A", "B", "C", "ANALYSIS"],
                        help="Fase yang ingin dijalankan")
    parser.add_argument("--model-path", default="IDEA-Research/Rex-Omni")
    parser.add_argument("--gguf-dir", default="/tmp/gguf_output")
    parser.add_argument("--eval-only", action="store_true",
                        help="Fase B: skip konversi, langsung evaluasi")
    parser.add_argument("--task", default="detection")
    parser.add_argument("--dataset", default="coco")
    parser.add_argument("--n-samples", type=int, default=20,
                        help="Jumlah sampel (default: 20 untuk dry-run)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    # Override n_samples untuk dry-run
    if args.dry_run:
        args.n_samples = min(args.n_samples, 20)

    run_id = datetime.now(timezone.utc).strftime("run_%Y%m%d_%H%M%S")
    print(f"{'='*60}")
    print(f"MASTER RUNNER — Run ID: {run_id}")
    print(f"Fases: {args.phases}")
    print(f"Dry-run: {args.dry_run}")
    print(f"{'='*60}")

    results = {"run_id": run_id, "phases": []}
    t_start = time.time()

    for phase in args.phases:
        if phase == "0":
            r = run_fase_0(args)
        elif phase == "A":
            r = run_fase_a(args)
        elif phase == "B":
            r = run_fase_b(args)
        elif phase == "C":
            r = run_fase_c(args)
        elif phase == "ANALYSIS":
            r = run_analysis(args)
        results["phases"].append(r)

    elapsed = time.time() - t_start
    results["total_time_s"] = round(elapsed, 1)

    # Save
    output_path = f"scripts/analysis/results/master_run_{run_id}.json"
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"\n{'='*60}")
    print(f"SELESAI dalam {elapsed:.1f}s")
    print(f"Hasil: {output_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
