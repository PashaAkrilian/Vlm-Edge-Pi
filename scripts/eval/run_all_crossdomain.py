#!/usr/bin/env python3
"""
Orchestrator Evaluasi Lintas Domain — 5 domain × 4 model × semua sampel (detection).
Desain-penelitian.md §12.1 Tabel A3 (diperluas ke 5 domain termasuk COCO).

Mode ALL sampel: n_samples=-1 → gunakan seluruh populasi dataset per domain.
Populasi: COCO=4,952 | VisDrone=548 | Brain Tumor=1,101 | Carparts=401 | HAM10000=7,470

Penggunaan:
    # SEMUA sampel (mode ALL):
    python scripts/eval/run_all_crossdomain.py \\
        --output-dir /kaggle/working/crossdomain \\
        --n-samples -1 \\
        --time-budget-hours 11.5 \\
        --kaggle-dataset username/crossdomain-all

    # N=300 (lama):
    python scripts/eval/run_all_crossdomain.py \\
        --output-dir /kaggle/working/crossdomain \\
        --n-samples 300 \\
        --time-budget-hours 11.5

    # Dry-run:
    python scripts/eval/run_all_crossdomain.py --dry-run --n-samples 10

    # Resume domain tertentu:
    python scripts/eval/run_all_crossdomain.py --only visdrone --output-dir /kaggle/working/crossdomain

    # Penyelesaian:
    python scripts/eval/run_all_crossdomain.py --resume-incomplete --output-dir /kaggle/working/crossdomain
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_fase_a import run_fase_a  # noqa: E402

# 5 domain: COCO + 4 domain baru
ALL_DOMAINS = ["coco", "visdrone", "brain_tumor", "carparts", "ham10000"]
DOMAIN_MODELS = ["yolo-world", "internvl3", "rex-omni", "qwen2.5-vl"]

# Populasi aktual per domain (sesuai loader)
DOMAIN_POPULATIONS = {
    "coco": 4952,
    "visdrone": 548,
    "brain_tumor": 1101,
    "carparts": 401,
    "ham10000": 7470,
}


def generate_crossdomain_matrix() -> list[dict]:
    """Generate semua skenario lintas domain: 5 domain × 4 model × detection."""
    all_domains = ["coco"] + ["visdrone", "brain_tumor", "carparts", "ham10000"]
    rows = [
        {"model": m, "task": "detection", "dataset": d}
        for d in all_domains
        for m in DOMAIN_MODELS
    ]
    return rows


def get_n_samples(n_samples_arg: int, dataset: str) -> int:
    """Resolve n_samples: -1 = semua populasi domain."""
    if n_samples_arg == -1:
        return DOMAIN_POPULATIONS.get(dataset, 300)
    return n_samples_arg


def print_summary(n_samples_arg: int) -> None:
    total_scenarios = len(generate_crossdomain_matrix())
    total_inferences = 0
    print("=== Cross-Domain Evaluation ===")
    print(f"Domain: {ALL_DOMAINS}")
    print(f"Model: {DOMAIN_MODELS}")
    print(f"Task: detection (saja)")
    print(f"Total skenario: {total_scenarios}")
    if n_samples_arg == -1:
        print("Mode: SEMUA sampel per domain")
        for d, pop in DOMAIN_POPULATIONS.items():
            inf = pop * len(DOMAIN_MODELS)
            total_inferences += inf
            print(f"  {d}: {pop:,} sampel × {len(DOMAIN_MODELS)} model = {inf:,} inference")
        print(f"\nTotal inference: {total_inferences:,}")
        print(f"Estimasi waktu (@~4s/img): {total_inferences*4/3600:.1f} jam GPU")
        print(f"  Kaggle Pro (12hr/minggu): {total_inferences*4/3600/12:.1f} minggu")
        print(f"  Colab Pro (12hr/hari): {total_inferences*4/3600/12:.1f} hari")
        print(f"  runPod ($0.10/jam): ${total_inferences*4*0.10/3600:.2f}")
    else:
        total_inferences = total_scenarios * n_samples_arg
        print(f"N per skenario: {n_samples_arg}")
        print(f"Total inference: {total_inferences:,}")
    print("=" * 50)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="Mock model + 10 sampel/skenario")
    ap.add_argument("--output-dir", default="scripts/eval/results/crossdomain")
    ap.add_argument("--kaggle-dataset", default=None, help="Kaggle Dataset slug untuk sync progres")
    ap.add_argument("--n-samples", type=int, default=200, help="Jumlah sampel per domain. -1 = semua sampel")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--time-budget-hours", type=float, default=11.5, help="Total budget waktu seluruh run")
    ap.add_argument("--force-retry", default="", help="ID skenario dipisah koma (force re-run)")
    ap.add_argument("--only", default="", help="Hanya domain tertentu (mis. 'visdrone')")
    ap.add_argument("--resume-incomplete", action="store_true", help="Lanjutkan skenario belum selesai")
    ap.add_argument("--max-scenario-hours", type=float, default=2.0, help="Batas keras per skenario")
    ap.add_argument("--fair-share", action="store_true", default=True, help="Bagi budget adil per skenario")
    args = ap.parse_args()
    args.force_retry = [s.strip() for s in args.force_retry.split(",") if s.strip()]
    args.only = [s.strip() for s in args.only.split(",") if s.strip()]

    # Override N_SAMPLES di run_fase_a
    import run_fase_a
    run_fase_a.N_SAMPLES = args.n_samples

    # Print summary
    print_summary(args.n_samples)

    # Run
    run_fase_a.run_fase_a(args)


if __name__ == "__main__":
    main()
