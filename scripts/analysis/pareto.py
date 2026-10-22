#!/usr/bin/env python3
"""
Analisis Pareto Frontier untuk trade-off akurasi × latensi × ukuran × RAM.

Metodologi (desain-penelitian.md §9 poin 5):
  Kurva trade-off akurasi vs latensi. Aturan keputusan Pareto optimal
  menggunakan fungsi utilitas ternormalisasi:

  U(x) = w1 * A_bar - w2 * L_bar - w3 * S_bar

  A = akurasi (F1@IoU0.5), L = latensi, S = ukuran model
  Default: w1=0.5, w2=0.3, w3=0.2

  Model/konfigurasi Pareto optimal = yang tidak didominasi oleh yang lain
  (tidak ada model lain yang lebih baik di SEMUA metrik).

Cara pakai:
    python scripts/analysis/pareto.py \\
        --results-dir scripts/eval/results/ \\
        --output results/pareto_analysis.json

    Atau sebagai module:
    from pareto import ParetoAnalyzer
    analyzer = ParetoAnalyzer()
    frontier = analyzer.find_pareto_frontier(data_points)
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ModelPoint:
    """Satu titik dalam ruang Pareto (satu model/konfigurasi)."""
    label: str                    # e.g., "rex-omni_q4_km"
    model: str                    # e.g., "rex-omni-3b"
    quantization: str             # e.g., "q4_km"
    task: str                     # e.g., "detection"
    accuracy: float = 0.0         # F1@IoU0.5
    latency_s: float = 0.0       # rata-rata latensi per inferensi (detik)
    size_mb: float = 0.0          # ukuran model file (MB)
    ram_peak_mb: float = 0.0     # RAM puncak (MB)
    parse_rate: float = 1.0       # proporsi output yang berhasil diparse
    utility: float = 0.0          # fungsi utilitas U(x)
    is_pareto_optimal: bool = False
    details: dict = field(default_factory=dict)


@dataclass
class ParetoResult:
    """Hasil analisis Pareto."""
    frontier: list[ModelPoint]     # titik-titik Pareto optimal
    dominated: list[ModelPoint]    # titik-titik yang didominasi
    all_points: list[ModelPoint]   # semua titik
    weights: dict[str, float]      # bobot utilitas
    normalization: dict[str, dict]  # min/max per metrik (untuk normalisasi)


class ParetoAnalyzer:
    """Analisis Pareto Frontier untuk multi-objective optimization."""

    def __init__(self, w_accuracy: float = 0.5, w_latency: float = 0.3,
                 w_size: float = 0.2, w_ram: float = 0.0):
        self.w_accuracy = w_accuracy
        self.w_latency = w_latency
        self.w_size = w_size
        self.w_ram = w_ram

    def normalize_metrics(self, points: list[ModelPoint]) -> dict[str, dict]:
        """Normalisasi metrik ke [0, 1] menggunakan min-max scaling.

        Akurasi: higher is better (langsung pakai).
        Latensi: lower is better (invert: 1 - normalized).
        Ukuran: lower is better (invert).
        RAM: lower is better (invert).
        """
        if not points:
            return {}

        metrics = {
            "accuracy": [p.accuracy for p in points],
            "latency": [p.latency_s for p in points],
            "size": [p.size_mb for p in points],
            "ram": [p.ram_peak_mb for p in points],
        }

        normalization = {}
        for name, values in metrics.items():
            min_v = min(values)
            max_v = max(values)
            range_v = max_v - min_v
            normalization[name] = {
                "min": min_v,
                "max": max_v,
                "range": range_v,
            }

        return normalization

    def compute_utility(self, point: ModelPoint, normalization: dict[str, dict]) -> float:
        """Hitung fungsi utilitas U(x) = w1*A - w2*L - w3*S - w4*R.

        Semua metrik ternormalisasi ke [0, 1] terlebih dahulu.
        Akurasi: higher better (positif).
        Latensi/size/RAM: lower better (negatif, sudah di-invert).
        """
        def norm(value: float, metric: str) -> float:
            r = normalization[metric]["range"]
            if r == 0:
                return 0.5  # Semua nilai sama
            min_v = normalization[metric]["min"]
            return (value - min_v) / r

        # Akurasi: higher is better
        a = norm(point.accuracy, "accuracy")

        # Latensi: lower is better -> invert
        l = 1 - norm(point.latency_s, "latency")

        # Ukuran: lower is better -> invert
        s = 1 - norm(point.size_mb, "size")

        # RAM: lower is better -> invert
        r = 1 - norm(point.ram_peak_mb, "ram")

        utility = (self.w_accuracy * a +
                   self.w_latency * l +
                   self.w_size * s +
                   self.w_ram * r)

        return utility

    def dominates(self, a: ModelPoint, b: ModelPoint) -> bool:
        """Apakah point a mendominasi point b?

        a mendominasi b jika a >= b di SEMUA metrik DAN a > b di SETIDAKNYA 1 metrik.
        (Akurasi: higher better; Latensi/size/RAM: lower better)
        """
        # Akurasi: a harus >= b
        if a.accuracy < b.accuracy:
            return False

        # Latensi: a harus <= b
        if a.latency_s > b.latency_s:
            return False

        # Ukuran: a harus <= b
        if a.size_mb > b.size_mb:
            return False

        # Harus strict di setidaknya 1 metrik
        strict = (a.accuracy > b.accuracy or
                  a.latency_s < b.latency_s or
                  a.size_mb < b.size_mb)

        return strict

    def find_pareto_frontier(self, points: list[ModelPoint]) -> ParetoResult:
        """Temukan Pareto frontier dari sekumpulan titik.

        Titik Pareto optimal = tidak didominasi oleh titik lain mana pun.
        """
        if not points:
            return ParetoResult([], [], [], {}, {})

        # Normalisasi
        normalization = self.normalize_metrics(points)

        # Hitung utilitas
        for p in points:
            p.utility = self.compute_utility(p, normalization)

        # Temukan Pareto frontier
        frontier = []
        for p in points:
            is_optimal = True
            for q in points:
                if q is not p and self.dominates(q, p):
                    is_optimal = False
                    break
            p.is_pareto_optimal = is_optimal
            if is_optimal:
                frontier.append(p)

        # Sort by utility (descending)
        frontier.sort(key=lambda p: p.utility, reverse=True)
        dominated = [p for p in points if not p.is_pareto_optimal]
        dominated.sort(key=lambda p: p.utility, reverse=True)

        return ParetoResult(
            frontier=frontier,
            dominated=dominated,
            all_points=points,
            weights={
                "accuracy": self.w_accuracy,
                "latency": self.w_latency,
                "size": self.w_size,
                "ram": self.w_ram,
            },
            normalization=normalization,
        )

    def sensitivity_analysis(self, points: list[ModelPoint],
                             n_steps: int = 5) -> list[dict]:
        """Analisis sensitivitas: bagaimana perubahan bobot mempengaruhi ranking.

        Variasi w_accuracy dari 0.2 hingga 0.8, w_latency dan w_size
        proporsional.
        """
        results = []
        for i in range(n_steps):
            w_acc = 0.2 + (0.6 * i / (n_steps - 1))
            w_lat = (1 - w_acc) * 0.6
            w_size = (1 - w_acc) * 0.4

            self.w_accuracy = w_acc
            self.w_latency = w_lat
            self.w_size = w_size

            pareto = self.find_pareto_frontier(points)
            top_3 = [p.label for p in pareto.frontier[:3]]

            results.append({
                "weights": {"accuracy": w_acc, "latency": w_lat, "size": w_size},
                "top_3": top_3,
                "frontier_size": len(pareto.frontier),
            })

        return results

    def to_dict(self, result: ParetoResult) -> dict:
        """Konversi ParetoResult ke dict untuk JSON serialization."""
        def point_dict(p: ModelPoint) -> dict:
            return {
                "label": p.label,
                "model": p.model,
                "quantization": p.quantization,
                "task": p.task,
                "accuracy": p.accuracy,
                "latency_s": p.latency_s,
                "size_mb": p.size_mb,
                "ram_peak_mb": p.ram_peak_mb,
                "parse_rate": p.parse_rate,
                "utility": round(p.utility, 4),
                "is_pareto_optimal": p.is_pareto_optimal,
            }

        return {
            "frontier": [point_dict(p) for p in result.frontier],
            "dominated": [point_dict(p) for p in result.dominated],
            "all_points": [point_dict(p) for p in result.all_points],
            "weights": result.weights,
            "normalization": result.normalization,
        }


# [2026-10-17] Kontrak nama file Fase B (identik stats.py/visualisasi_fase_b.py):
#   fase_b_{level}_{dataset}_{task}[_res640][_mmprojq8].jsonl
FASE_B_RE = re.compile(
    r"^fase_b_(?P<level>.+?)_(?P<dataset>[a-z0-9]+)_"
    r"(?P<task>detection|pointing|visual_prompting|ocr)"
    r"(?P<tag>_res640|_mmprojq8)?\.jsonl$"
)


def _load_resource_map(results_path: Path) -> dict[tuple[str, str], dict]:
    """Peta (level, task) dari fase_b_resource.jsonl -> {size_mb, ram_peak_mb}.

    Sumber angka B1/B1b/B1c kolom Ukuran/RAM Puncak (sebelumnya hardcode 0).
    Hanya baris control=="native"; kalau file belum ada -> peta kosong (fallback 0).
    """
    res_path = results_path / "fase_b_resource.jsonl"
    out: dict[tuple[str, str], dict] = {}
    if not res_path.exists():
        return out
    for line in res_path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("control") != "native":
            continue
        key = (row.get("level"), row.get("task"))
        if not all(key):
            continue
        cur = out.get(key, {})
        cur["ram_peak_mb"] = max(cur.get("ram_peak_mb", 0.0),
                                 (row.get("ram_peak_gb") or 0.0) * 1024)
        if row.get("gguf_size_mb"):
            cur["size_mb"] = max(cur.get("size_mb", 0.0), float(row["gguf_size_mb"]))
        out[key] = cur
    return out


def load_eval_results(results_dir: str, task: str) -> list[ModelPoint]:
    """Load hasil evaluasi dari JSONL files dan konversi ke ModelPoints."""
    results_path = Path(results_dir)
    points = []
    res_map = _load_resource_map(results_path)

    # Load fase_b files (grup native saja; kontrol _res640/_mmprojq8 = tabel lain)
    for jsonl_file in sorted(results_path.glob(f"fase_b_*_{task}.jsonl")):
        m = FASE_B_RE.match(jsonl_file.name)
        if not m or m["tag"]:
            continue
        level, dataset = m["level"], m["dataset"]

        # Read records
        records = []
        with open(jsonl_file) as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))

        if not records:
            continue

        # Aggregate
        tp = sum(r.get("match", {}).get("true_positive", 0) for r in records)
        fp = sum(r.get("match", {}).get("false_positive", 0) for r in records)
        fn = sum(r.get("match", {}).get("false_negative", 0) for r in records)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

        latencies = [r.get("latency_s", 0) for r in records if r.get("latency_s")]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0

        # Parse rate
        parse_failures = sum(
            sum(cat.get("parse_failures", 0) for cat in r.get("match_per_category", {}).values())
            for r in records
        )
        total_predictions = tp + fp + fn
        parse_rate = 1 - (parse_failures / max(total_predictions, 1))

        res = res_map.get((level, task), {})
        label = f"gguf-{level}"
        points.append(ModelPoint(
            label=label,
            model="gguf-model",
            quantization=level,
            task=task,
            accuracy=f1,
            latency_s=avg_latency,
            size_mb=res.get("size_mb", 0.0),
            ram_peak_mb=res.get("ram_peak_mb", 0.0),
            parse_rate=parse_rate,
            details={"dataset": dataset, "n_samples": len(records),
                     "resource_found": bool(res)},
        ))

    if not any(p.size_mb for p in points) and points:
        print("[pareto] ⚠️ size_mb/ram masih 0 — fase_b_resource.jsonl belum "
              "tersedia di results dir (angka akan terisi setelah run Fase B)")

    return points


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", default="scripts/eval/results")
    parser.add_argument("--output", default="scripts/analysis/results/pareto_summary.json")
    parser.add_argument("--task", default="detection")
    parser.add_argument("--w-accuracy", type=float, default=0.5)
    parser.add_argument("--w-latency", type=float, default=0.3)
    parser.add_argument("--w-size", type=float, default=0.2)
    parser.add_argument("--sensitivity", action="store_true",
                        help="Jalankan analisis sensitivitas")
    args = parser.parse_args()

    # Load data
    points = load_eval_results(args.results_dir, args.task)
    if not points:
        print(f"Tidak ada data evaluasi untuk task '{args.task}' di {args.results_dir}")
        return

    print(f"Ditemukan {len(points)} titik evaluasi untuk task '{args.task}'")

    # Run Pareto analysis
    analyzer = ParetoAnalyzer(
        w_accuracy=args.w_accuracy,
        w_latency=args.w_latency,
        w_size=args.w_size,
    )
    result = analyzer.find_pareto_frontier(points)
    output = analyzer.to_dict(result)

    # Sensitivity analysis
    if args.sensitivity:
        output["sensitivity"] = analyzer.sensitivity_analysis(points)

    # Print summary
    print("\n=== PARETO FRONTIER ===")
    print(f"{'Label':<25} {'F1':<10} {'Latency':<12} {'Size(MB)':<12} {'Utility':<10} {'Optimal'}")
    print("-" * 80)
    for p in result.frontier:
        print(f"{p.label:<25} {p.accuracy:<10.4f} {p.latency_s:<12.3f} "
              f"{p.size_mb:<12.1f} {p.utility:<10.4f} ✓")

    print(f"\nDominated: {len(result.dominated)} titik")
    for p in result.dominated[:5]:
        print(f"  {p.label}: F1={p.accuracy:.4f} utility={p.utility:.4f}")

    # Save
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\n[pareto] Summary tersimpan di: {args.output}")


if __name__ == "__main__":
    main()
