#!/usr/bin/env python3
"""
Orchestrator Evaluasi Lintas Domain — 5 domain × 4 model × N=200 (detection).
Desain-penelitian.md §12.1 Tabel A3 (diperluas ke 5 domain termasuk COCO).

Penggunaan:
    # Kaggle (real):
    python scripts/eval/run_all_crossdomain.py \
        --output-dir /kaggle/working/crossdomain \
        --n-samples 200 --seed 42 \
        --time-budget-hours 11.5 \
        --kaggle-dataset username/crossdomain-eval

    # Lokal (dry-run):
    python scripts/eval/run_all_crossdomain.py --dry-run --n-samples 20

    # Resume domain tertentu (setelah Kaggle timeout):
    python scripts/eval/run_all_crossdomain.py --only visdrone --output-dir /kaggle/working/crossdomain

    # Penyelesaian (hanya skenario belum selesai):
    python scripts/eval/run_all_crossdomain.py --resume-incomplete --output-dir /kaggle/working/crossdomain
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_fase_a import run_fase_a, N_SAMPLES  # noqa: E402

# 5 domain: COCO (sudah ada, N=200) + 4 domain baru
ALL_DOMAINS = ["coco", "visdrone", "brain_tumor", "carparts", "ham10000"]
# Model yang lolos gerbang (sesuai fase_a_komparasi.py)
DOMAIN_MODELS = ["yolo-world", "internvl3", "rex-omni", "qwen2.5-vl"]


def generate_crossdomain_matrix(n_samples: int = 200) -> list[dict]:
    """Generate semua skenario lintas domain: 5 domain × 4 model × detection."""
    from scenario_matrix import DOMAINS as _DOMAINS, DOMAIN_MODELS as _DOMAIN_MODELS
    # Override: tambah COCO
    all_domains = ["coco"] + _DOMAINS
    rows = [
        {"model": m, "task": "detection", "dataset": d}
        for d in all_domains
        for m in ["yolo-world", "internvl3", "rex-omni", "qwen2.5-vl"]
    ]
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="Mock model + 10 sampel/skenario")
    ap.add_argument("--output-dir", default="scripts/eval/results/crossdomain")
    ap.add_argument("--kaggle-dataset", default=None, help="Kaggle Dataset slug untuk sync progres")
    ap.add_argument("--n-samples", type=int, default=200, help="Jumlah sampel per domain")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--time-budget-hours", type=float, default=11.5)
    ap.add_argument("--force-retry", default="", help="ID skenario dipisah koma (force re-run)")
    ap.add_argument("--only", default="", help="Hanya domain tertentu (mis. 'visdrone')")
    ap.add_argument("--resume-incomplete", action="store_true", help="Lanjutkan skenario belum selesai")
    ap.add_argument("--max-scenario-hours", type=float, default=2.0, help="Batas keras per skenario")
    args = ap.parse_args()
    args.force_retry = [s.strip() for s in args.force_retry.split(",") if s.strip()]
    args.only = [s.strip() for s in args.only.split(",") if s.strip()]

    # Override N_SAMPLES di run_fase_a
    import run_fase_a
    run_fase_a.N_SAMPLES = args.n_samples

    n_total = len(generate_crossdomain_matrix(args.n_samples))
    print(f"=== Cross-Domain Evaluation ===")
    print(f"Domain: {ALL_DOMAINS}")
    print(f"Model: {DOMAIN_MODELS}")
    print(f"Task: detection (saja)")
    print(f"Total skenario: {n_total}")
    print(f"N per skenario: {args.n_samples}")
    print(f"Total inference: {n_total * args.n_samples:,}")
    print(f"=" * 50)

    run_fase_a(args)


if __name__ == "__main__":
    main()
