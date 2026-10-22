#!/usr/bin/env python3
"""
Analisis statistik untuk hasil evaluasi model.

Metodologi (desain-penelitian.md §9):
  1. Uji Normalitas: Shapiro-Wilk
  2. Uji Hipotesis Berpasangan: Wilcoxon signed-rank (non-parametrik)
  3. Konfirmasi: Paired t-test (jika normalitas terpenuhi)
  4. Koreksi: Holm-Bonferroni (untuk perbandingan simultan)
  5. FDR: Benjamini-Hochberg (untuk 5 level kuantisasi)
  6. Effect Size: matched rank-biserial correlation
  7. Confidence Interval: bootstrap 95% (1000 resample)

Cara pakai:
    python scripts/analysis/stats.py \\
        --results-dir scripts/eval/results/ \\
        --output results/statistical_analysis.json

    Atau sebagai module:
    from stats import StatisticalAnalyzer
    analyzer = StatisticalAnalyzer()
    result = analyzer.compare_pairs(data_fp16, data_q4_km)
"""

from __future__ import annotations

import json
import math
import os
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class TestResult:
    """Hasil satu uji statistik."""
    test_name: str
    statistic: float
    p_value: float
    significant_at_005: bool
    effect_size: float | None = None
    effect_size_name: str | None = None
    confidence_interval: tuple[float, float] | None = None
    n_samples: int = 0
    details: dict = field(default_factory=dict)


class StatisticalAnalyzer:
    """Analisis statistik untuk evaluasi berpasangan."""

    def __init__(self, alpha: float = 0.05, n_bootstrap: int = 1000, seed: int = 42):
        self.alpha = alpha
        self.n_bootstrap = n_bootstrap
        self.seed = seed
        random.seed(seed)

    # --- Uji Normalitas ---

    def shapiro_wilk(self, data: list[float]) -> tuple[float, float]:
        """Shapiro-Wilk test untuk normalitas.

        Returns: (W statistic, p-value)
        """
        n = len(data)
        if n < 3:
            return 1.0, 1.0  # Tidak cukup data
        if n > 5000:
            # Shapiro-Wilk tidak reliable untuk n > 5000
            # Gunakan moderate sample
            data = data[:5000]
            n = 5000

        # Simplified implementation using scipy if available
        try:
            from scipy import stats
            w, p = stats.shapiro(data)
            return float(w), float(p)
        except ImportError:
            # Fallback: Anderson-Darling approximation
            return self._anderson_darling(data)

    def _anderson_darling(self, data: list[float]) -> tuple[float, float]:
        """Anderson-Darling approximation untuk normalitas (scipy fallback)."""
        n = len(data)
        sorted_data = sorted(data)
        mean = sum(sorted_data) / n
        std = math.sqrt(sum((x - mean) ** 2 for x in sorted_data) / (n - 1))

        if std == 0:
            return 1.0, 1.0

        # Standardize
        z = [(x - mean) / std for x in sorted_data]

        # Anderson-Darling statistic
        ad = 0
        for i, zi in enumerate(z):
            ad += (2 * (i + 1) - 1) * (math.log(max(0.0001, 0.5 * (1 + math.erf(zi / math.sqrt(2))))) +
                                         math.log(max(0.0001, 1 - 0.5 * (1 + math.erf(z[n - 1 - i] / math.sqrt(2))))))
        ad = -n - ad / n

        # Approximate p-value (simplified)
        if ad < 0.6:
            p = 0.75
        elif ad < 0.8:
            p = 0.25
        elif ad < 1.0:
            p = 0.10
        elif ad < 1.2:
            p = 0.05
        else:
            p = 0.01

        return ad, p

    # --- Uji Wilcoxon Signed-Rank ---

    def wilcoxon_signed_rank(self, x: list[float], y: list[float]) -> tuple[float, float]:
        """Wilcoxon signed-rank test untuk data berpasangan.

        H0: tidak ada perbedaan median antara x dan y.
        Returns: (T statistic, p-value two-tailed)
        """
        n = len(x)
        if n == 0:
            return 0.0, 1.0

        # Hitung selisih
        diffs = [x[i] - y[i] for i in range(n)]

        # Buang difference = 0
        nonzero = [(abs(d), i) for i, d in enumerate(diffs) if d != 0]
        if not nonzero:
            return 0.0, 1.0

        nonzero.sort(key=lambda t: t[0])

        # Rank
        ranks = [0] * len(nonzero)
        i = 0
        while i < len(nonzero):
            j = i
            while j < len(nonzero) - 1 and nonzero[j + 1][0] == nonzero[i][0]:
                j += 1
            avg_rank = (i + j) / 2 + 1  # 1-indexed
            for k in range(i, j + 1):
                ranks[k] = avg_rank
            i = j + 1

        # T+ and T-
        T_pos = 0
        T_neg = 0
        for k, (abs_d, orig_idx) in enumerate(nonzero):
            if diffs[orig_idx] > 0:
                T_pos += ranks[k]
            else:
                T_neg += ranks[k]

        T = min(T_pos, T_neg)
        n_nonzero = len(nonzero)

        # Normal approximation untuk n >= 10
        if n_nonzero >= 10:
            mu = n_nonzero * (n_nonzero + 1) / 4
            sigma = math.sqrt(n_nonzero * (n_nonzero + 1) * (2 * n_nonzero + 1) / 24)
            z = (T - mu) / sigma if sigma > 0 else 0
            p = 2 * (1 - self._norm_cdf(abs(z)))
        else:
            # Exact p-value untuk n kecil (approximation)
            p = self._wilcoxon_exact_p(T, n_nonzero)

        return T, p

    def _norm_cdf(self, x: float) -> float:
        """CDF normal distribution (approximation)."""
        return 0.5 * (1 + math.erf(x / math.sqrt(2)))

    def _wilcoxon_exact_p(self, T: float, n: int) -> float:
        """Approximate p-value untuk Wilcoxon exact test (n kecil)."""
        # Simplified: gunakan table critical values
        if n <= 5:
            critical = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        elif n <= 10:
            critical = {6: 0, 7: 2, 8: 3, 9: 5, 10: 8}
        else:
            return 0.05  # fallback

        cv = critical.get(n, 0)
        if T <= cv:
            return 0.01  # Significant
        return 0.10  # Not significant

    # --- Paired t-test ---

    def paired_t_test(self, x: list[float], y: list[float]) -> tuple[float, float]:
        """Paired t-test (untuk konfirmasi jika normalitas terpenuhi).

        Returns: (t statistic, p-value two-tailed)
        """
        n = len(x)
        if n < 2:
            return 0.0, 1.0

        diffs = [x[i] - y[i] for i in range(n)]
        mean_d = sum(diffs) / n
        var_d = sum((d - mean_d) ** 2 for d in diffs) / (n - 1)
        std_d = math.sqrt(var_d)

        if std_d == 0:
            return 0.0, 1.0

        t_stat = mean_d / (std_d / math.sqrt(n))

        # p-value from t-distribution (approximation)
        try:
            from scipy import stats
            p = 2 * stats.t.sf(abs(t_stat), df=n - 1)
        except ImportError:
            # Approximation for large n
            p = 2 * (1 - self._norm_cdf(abs(t_stat)))

        return t_stat, p

    # --- Koreksi Holm-Bonferroni ---

    def holm_bonferroni(self, p_values: list[float], alpha: float = 0.05) -> list[bool]:
        """Koreksi Holm-Bonferroni untuk perbandingan simultan.

        Returns: list of boolean (True = significant setelah koreksi)
        """
        n = len(p_values)
        indexed = sorted(enumerate(p_values), key=lambda t: t[1])
        results = [False] * n

        for rank, (orig_idx, p) in enumerate(indexed):
            threshold = alpha / (n - rank)
            if p <= threshold:
                results[orig_idx] = True
            else:
                # Semua setelah ini juga tidak significant
                break

        return results

    # --- FDR Benjamini-Hochberg ---

    def benjamini_hochberg(self, p_values: list[float], alpha: float = 0.05) -> list[bool]:
        """False Discovery Rate (Benjamini-Hochberg) untuk 5 level kuantisasi.

        Returns: list of boolean (True = significant setelah FDR)
        """
        n = len(p_values)
        indexed = sorted(enumerate(p_values), key=lambda t: t[1])
        results = [False] * n

        max_significant_idx = -1
        for rank, (orig_idx, p) in enumerate(indexed):
            threshold = alpha * (rank + 1) / n
            if p <= threshold:
                max_significant_idx = rank

        if max_significant_idx >= 0:
            for rank in range(max_significant_idx + 1):
                orig_idx = indexed[rank][0]
                results[orig_idx] = True

        return results

    # --- Effect Size ---

    def matched_rank_biserial(self, x: list[float], y: list[float]) -> float:
        """Matched rank-biserial correlation (effect size untuk Wilcoxon).

        Returns: r value in [-1, 1]. Interpretation: small=0.1, medium=0.3, large=0.5.
        """
        n = len(x)
        if n == 0:
            return 0.0

        diffs = [x[i] - y[i] for i in range(n)]
        nonzero = [(abs(d), i) for i, d in enumerate(diffs) if d != 0]
        if not nonzero:
            return 0.0

        nonzero.sort(key=lambda t: t[0])

        # Rank
        ranks = [0] * len(nonzero)
        i = 0
        while i < len(nonzero):
            j = i
            while j < len(nonzero) - 1 and nonzero[j + 1][0] == nonzero[i][0]:
                j += 1
            avg_rank = (i + j) / 2 + 1
            for k in range(i, j + 1):
                ranks[k] = avg_rank
            i = j + 1

        T_pos = sum(ranks[k] for k, (_, orig_idx) in enumerate(nonzero) if diffs[orig_idx] > 0)
        T_neg = sum(ranks[k] for k, (_, orig_idx) in enumerate(nonzero) if diffs[orig_idx] < 0)
        n_nonzero = len(nonzero)

        if n_nonzero == 0:
            return 0.0

        # r = 1 - (2T / (n*(n+1)/2))
        max_T = n_nonzero * (n_nonzero + 1) / 2
        r = 1 - (2 * min(T_pos, T_neg) / max_T)
        return r

    # --- Bootstrap CI ---

    def bootstrap_ci(self, data: list[float], confidence: float = 0.95) -> tuple[float, float]:
        """Confidence interval via bootstrap (1000 resample).

        Returns: (lower, upper) bounds.
        """
        if not data:
            return (0.0, 0.0)

        n = len(data)
        means = []
        for _ in range(self.n_bootstrap):
            sample = random.choices(data, k=n)
            means.append(sum(sample) / len(sample))

        means.sort()
        lower_idx = int((1 - confidence) / 2 * self.n_bootstrap)
        upper_idx = int((1 + confidence) / 2 * self.n_bootstrap) - 1

        return (means[lower_idx], means[upper_idx])

    # --- Convenience Methods ---

    def compare_pairs(self, x: list[float], y: list[float],
                      label: str = "") -> dict[str, TestResult]:
        """Jalankan semua uji statistik untuk dua set data berpasangan.

        x = baseline (FP16), y = treatment (GGUF level).
        """
        results = {}

        # 1. Normalitas
        w_stat, w_p = self.shapiro_wilk(x)
        w_stat_y, w_p_y = self.shapiro_wilk(y)
        is_normal = w_p > self.alpha and w_p_y > self.alpha

        results["normality_x"] = TestResult(
            test_name="Shapiro-Wilk (baseline)",
            statistic=w_stat, p_value=w_p,
            significant_at_005=w_p < self.alpha,
        )
        results["normality_y"] = TestResult(
            test_name="Shapiro-Wilk (treatment)",
            statistic=w_stat_y, p_value=w_p_y,
            significant_at_005=w_p_y < self.alpha,
        )

        # 2. Uji hipotesis
        if is_normal:
            t_stat, t_p = self.paired_t_test(x, y)
            results["paired_t_test"] = TestResult(
                test_name="Paired t-test",
                statistic=t_stat, p_value=t_p,
                significant_at_005=t_p < self.alpha,
                n_samples=len(x),
            )
        else:
            T, wp = self.wilcoxon_signed_rank(x, y)
            r = self.matched_rank_biserial(x, y)
            results["wilcoxon"] = TestResult(
                test_name="Wilcoxon signed-rank",
                statistic=T, p_value=wp,
                significant_at_005=wp < self.alpha,
                effect_size=r,
                effect_size_name="matched rank-biserial r",
                n_samples=len(x),
            )

        # 3. Effect size (selalu hitung)
        if "wilcoxon" not in results:
            r = self.matched_rank_biserial(x, y)
            results["effect_size"] = TestResult(
                test_name="Matched rank-biserial r",
                statistic=r, p_value=0.0,
                significant_at_005=False,
                effect_size=r,
                effect_size_name="matched rank-biserial r",
            )

        # 4. Bootstrap CI
        diffs = [x[i] - y[i] for i in range(len(x))]
        ci_lower, ci_upper = self.bootstrap_ci(diffs)
        results["bootstrap_ci"] = TestResult(
            test_name="Bootstrap CI (mean difference)",
            statistic=sum(diffs) / len(diffs) if diffs else 0,
            p_value=0.0,
            significant_at_005=False,
            confidence_interval=(ci_lower, ci_upper),
            n_samples=len(x),
        )

        return results

    def multi_comparison_fdr(self, comparisons: list[dict]) -> dict:
        """FDR Benjamini-Hochberg untuk multiple komparasi.

        comparisons: list of {"label": str, "x": list, "y": list}
        """
        p_values = []
        test_results = []

        for comp in comparisons:
            result = self.compare_pairs(comp["x"], comp["y"], comp["label"])
            # Get primary test p-value
            for key in ["wilcoxon", "paired_t_test"]:
                if key in result:
                    p_values.append(result[key].p_value)
                    test_results.append(result)
                    break
            else:
                p_values.append(1.0)
                test_results.append(result)

        # Apply FDR
        significant = self.benjamini_hochberg(p_values, self.alpha)

        # Apply Holm-Bonferroni
        significant_holm = self.holm_bonferroni(p_values, self.alpha)

        return {
            "comparisons": [
                {
                    "label": comparisons[i]["label"],
                    "p_value": p_values[i],
                    "significant_fdr": significant[i],
                    "significant_holm": significant_holm[i],
                    "results": {k: v.__dict__ for k, v in test_results[i].items()},
                }
                for i in range(len(comparisons))
            ],
            "alpha": self.alpha,
            "method_fdr": "Benjamini-Hochberg",
            "method_holm": "Holm-Bonferroni",
        }


def load_results_from_jsonl(path: str) -> list[dict]:
    """Load JSONL results file."""
    records = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


# [2026-10-17] Parser nama file Fase B — VERIFIED kontrak:
#   fase_b_{level}_{dataset}_{task}[_res640][_mmprojq8].jsonl
# (level = ejaan file GGUF: fp16/q8_0/q5_km/q4_km/q4_ks/q4_0; BUKAN pola lama
# parts[1] yang selalu "b"; regex identik dgn visualisasi_fase_b.py::FNAME_RE)
FASE_B_RE = re.compile(
    r"^fase_b_(?P<level>.+?)_(?P<dataset>[a-z0-9]+)_"
    r"(?P<task>detection|pointing|visual_prompting|ocr)"
    r"(?P<tag>_res640|_mmprojq8)?\.jsonl$"
)

# Pasangan aditif (audit 2026-10-16): q4_km sbg referensi kelas rendah-bandwidth
# dibanding level terendah & penengah terendah; dilaporkan TERPISAH dari FDR
# baseline-vs-level (FDR H01-H03 tidak boleh berubah jumlah komparasinya).
EXTRA_PAIRS = {
    "H04_q4_km_vs_q4_0": ("q4_km", "q4_0"),
    "H05_q4_km_vs_q4_ks": ("q4_km", "q4_ks"),
}


def extract_f1_scores(records: list[dict]) -> list[float]:
    """Extract per-sample F1 scores from JSONL records."""
    scores = []
    for r in records:
        m = r.get("match", {})
        tp = m.get("true_positive", 0)
        fp = m.get("false_positive", 0)
        fn = m.get("false_negative", 0)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        scores.append(f1)
    return scores


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", default="scripts/eval/results",
                        help="Direktori berisi JSONL hasil evaluasi")
    parser.add_argument("--output", default="scripts/analysis/results/stats_summary.json",
                        help="Output JSON summary")
    parser.add_argument("--baseline", default="fp16",
                        help="Level kuantisasi baseline (untuk perbandingan)")
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--n-bootstrap", type=int, default=1000)
    args = parser.parse_args()

    analyzer = StatisticalAnalyzer(alpha=args.alpha, n_bootstrap=args.n_bootstrap)

    # Cari semua JSONL files
    results_dir = Path(args.results_dir)
    jsonl_files = sorted(results_dir.glob("fase_b_*.jsonl"))

    if not jsonl_files:
        print(f"Tidak ada file fase_b_*.jsonl di {results_dir}")
        return

    print(f"Ditemukan {len(jsonl_files)} file hasil evaluasi")

    # [2026-10-17] Group per (task, kontrol): tag _res640 (B25-B28) & _mmprojq8
    # (B29-B32) = tabel terpisah B1b/B1c — baseline dibandingkan HANYA dalam grup
    # yang sama (sebelumnya parts[1] selalu "b" & tag ikut terbaca sbg task).
    groups: dict[tuple[str, str], dict[str, Path]] = {}
    for f in jsonl_files:
        m = FASE_B_RE.match(f.name)
        if not m:
            continue  # fase_b_resource.jsonl / nama di luar kontrak
        groups.setdefault((m["task"], m["tag"] or ""), {})[m["level"]] = f

    if not groups:
        print("Tidak ada file fase_b dengan format kontrak yang dikenal")
        return

    all_results = {}
    for (task, tag), level_map in sorted(groups.items()):
        group = f"{task}{tag}"
        print(f"\n{'='*60}")
        print(f"TASK: {group} ({len(level_map)} level)")
        print(f"{'='*60}")

        level_scores: dict[str, list[float]] = {}
        comparisons: list[dict] = []
        if tag:
            # [B1b/B1c] Grup kontrol TIDAK punya baseline fp16 sendiri (B25-B32
            # hanya level terpilih @res640 / mmprojQ8). Pasangan = level SAMA di
            # grup native -> degradasi murni efek resolusi / mmproj (§12.2).
            native_map = groups.get((task, ""), {})
            for level, f in sorted(level_map.items()):
                y = extract_f1_scores(load_results_from_jsonl(str(f)))
                level_scores[level] = y
                if level not in native_map:
                    print(f"  ⚠️ {group}: {level} tanpa pasangan native -- dilewati")
                    continue
                x = extract_f1_scores(load_results_from_jsonl(str(native_map[level])))
                n = min(len(x), len(y))
                comparisons.append({
                    "label": f"native_vs_{tag[1:]}_{level}",
                    "x": x[:n], "y": y[:n],
                })
        else:
            if args.baseline not in level_map:
                print(f"  Tidak ada baseline ({args.baseline}) utk {group}")
                continue

            baseline_f1 = extract_f1_scores(
                load_results_from_jsonl(str(level_map[args.baseline])))
            level_scores[args.baseline] = baseline_f1
            for level, f in sorted(level_map.items()):
                if level == args.baseline:
                    continue
                f1_scores = extract_f1_scores(load_results_from_jsonl(str(f)))
                level_scores[level] = f1_scores
                # Panjang N bisa beda bila checkpoint parsial -> potong ke min (pasangan)
                n = min(len(baseline_f1), len(f1_scores))
                comparisons.append({
                    "label": f"{args.baseline}_vs_{level}",
                    "x": baseline_f1[:n],
                    "y": f1_scores[:n],
                })

        if not comparisons:
            print("  Tidak ada level lain untuk dibandingkan")
            continue

        # FDR multi-comparison (baseline vs 5 level; jumlah komparasi TIDAK
        # ditambah pasangan aditif -- koreksi berlaku utk H01-H03 saja)
        fdr_results = analyzer.multi_comparison_fdr(comparisons)

        detailed = {}
        for comp in comparisons:
            pair_result = analyzer.compare_pairs(comp["x"], comp["y"], comp["label"])
            detailed[comp["label"]] = {k: v.__dict__ for k, v in pair_result.items()}

        # Pasangan aditif H04/H05 (hanya grup native; dilaporkan terpisah, tanpa
        # koreksi FDR ganda -- 2 uji tunggal): q4_km sbg referensi dgn q4_0/q4_ks
        extra: dict[str, dict] = {}
        if tag == "":
            for label, (x_lv, y_lv) in EXTRA_PAIRS.items():
                if x_lv in level_scores and y_lv in level_scores:
                    n = min(len(level_scores[x_lv]), len(level_scores[y_lv]))
                    r = analyzer.compare_pairs(
                        level_scores[x_lv][:n], level_scores[y_lv][:n], label)
                    extra[label] = {k: v.__dict__ for k, v in r.items()}

        all_results[group] = {
            "n_per_level": {lv: len(sc) for lv, sc in sorted(level_scores.items())},
            "fdr_analysis": fdr_results,
            "detailed_pairs": detailed,
            "extra_pairs": extra,
        }

        # Print summary
        for item in fdr_results["comparisons"]:
            sig_fdr = "✓" if item["significant_fdr"] else "✗"
            sig_holm = "✓" if item["significant_holm"] else "✗"
            print(f"  {item['label']}: p={item['p_value']:.4f} "
                  f"FDR={sig_fdr} Holm={sig_holm}")
        for label, res in extra.items():
            prim = res.get("wilcoxon") or res.get("paired_t_test") or {}
            sig = "✓" if prim.get("significant_at_005") else "✗"
            print(f"  {label}: p={prim.get('p_value', float('nan')):.4f} signifikan={sig} (aditif, tanpa FDR)")

    # Save
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    print(f"\n[stats] Summary tersimpan di: {args.output}")


if __name__ == "__main__":
    main()
