"""Buat figur artikel SMDS dari hasil evaluasi Jetson (per_sample_4096.jsonl)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data" / "per_sample_4096.jsonl"
OUT = ROOT / "figs"
OUT.mkdir(exist_ok=True)
DEGENERATE = {331280, 261097, 427997}

BLUE, ORANGE, GREEN, VERMILLION, GREY = "#0072B2", "#E69F00", "#009E73", "#D55E00", "#7F7F7F"
plt.rcParams.update({
    "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5,
    "pdf.fonttype": 42, "figure.dpi": 150,
})


def f1(row):
    tp, fp, fn = row["tp"], row["fp"], row["fn"]
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


rows = [json.loads(line) for line in DATA.read_text().splitlines() if line.strip()]
assert len(rows) == 300, len(rows)
tp = sum(r["tp"] for r in rows)
fp = sum(r["fp"] for r in rows)
fn = sum(r["fn"] for r in rows)
pooled = 2 * (tp / (tp + fp)) * (tp / (tp + fn)) / (tp / (tp + fp) + tp / (tp + fn))
assert abs(pooled - 0.4757) < 0.001, pooled

clean = [r for r in rows if r["image_id"] not in DEGENERATE]
tp_c = sum(r["tp"] for r in clean)
fp_c = sum(r["fp"] for r in clean)
fn_c = sum(r["fn"] for r in clean)
p_c, r_c = tp_c / (tp_c + fp_c), tp_c / (tp_c + fn_c)
pooled_c = 2 * p_c * r_c / (p_c + r_c)
assert abs(pooled_c - 0.6835) < 0.001, pooled_c

# Figur 2: F1 per gambar vs jumlah orang ground truth
fig, ax = plt.subplots(figsize=(4.6, 3.0))
counts = sorted({r["n_gt"] for r in rows})
means = [np.mean([f1(r) for r in rows if r["n_gt"] == n]) for n in counts]
ns = [sum(1 for r in rows if r["n_gt"] == n) for n in counts]
rng = np.random.default_rng(42)
for n in counts:
    vals = [f1(r) for r in rows if r["n_gt"] == n]
    xs = n + rng.uniform(-0.18, 0.18, len(vals))
    ax.scatter(xs, vals, s=10, color=GREY, alpha=0.45, linewidths=0, zorder=2)
for i, r in enumerate([r for r in rows if r["image_id"] in DEGENERATE]):
    ax.scatter(r["n_gt"] + (-0.12, 0.0, 0.12)[i], f1(r), s=42, marker="x",
               color=VERMILLION, zorder=4)
ax.plot(counts, means, color=BLUE, marker="o", ms=3.5, lw=1.4, zorder=3, label="mean per image")
ax.set_xlabel("Number of ground-truth persons in the image")
ax.set_ylabel("Per-image F1 @ IoU 0.5")
ax.set_ylim(-0.05, 1.05)
ax.set_xticks(counts)
ax.tick_params(axis="x", labelsize=7)
ax.legend(frameon=False, loc="lower left", fontsize=8)
ax.text(0.98, 0.96, "red x: 3 degenerate cases", transform=ax.transAxes,
        ha="right", va="top", fontsize=7, color=VERMILLION)
fig.tight_layout()
fig.savefig(OUT / "fig2_f1_vs_crowd.pdf")
fig.savefig(OUT / "fig2_f1_vs_crowd.png")
plt.close(fig)

# Figur 3: ECDF latensi, semua vs tanpa 3 gambar degenerat
def ecdf(vals):
    x = np.sort(np.asarray(vals, dtype=float))
    y = np.arange(1, len(x) + 1) / len(x)
    return x, y

fig, ax = plt.subplots(figsize=(4.6, 3.0))
x_all, y_all = ecdf([r["latency_s"] for r in rows])
x_clean, y_clean = ecdf([r["latency_s"] for r in clean])
ax.step(x_all, y_all, where="post", color=VERMILLION, lw=1.4, label=f"all 300 (median {np.median([r['latency_s'] for r in rows]):.0f} s)")
ax.step(x_clean, y_clean, where="post", color=BLUE, lw=1.4, label=f"without 3 degenerate (median {np.median([r['latency_s'] for r in clean]):.0f} s)")
ax.axhline(0.5, color=GREY, lw=0.6, ls=":")
ax.set_xscale("log")
ax.set_xlabel("Wall-clock latency per image (s, log scale)")
ax.set_ylabel("Cumulative fraction of images")
ax.set_ylim(0, 1.02)
ax.legend(frameon=False, loc="lower right", fontsize=7)
fig.tight_layout()
fig.savefig(OUT / "fig3_latency_ecdf.pdf")
fig.savefig(OUT / "fig3_latency_ecdf.png")
plt.close(fig)

print(f"pooled all={pooled:.4f} clean={pooled_c:.4f} TP/FP/FN all={tp}/{fp}/{fn} clean={tp_c}/{fp_c}/{fn_c}")
print("per-image mean F1 all=%.4f clean=%.4f" % (np.mean([f1(r) for r in rows]), np.mean([f1(r) for r in clean])))
print("figures:", [p.name for p in sorted(OUT.glob("*.pdf"))])
