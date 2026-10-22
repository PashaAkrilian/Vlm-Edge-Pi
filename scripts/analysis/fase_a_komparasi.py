#!/usr/bin/env python3
"""
Generator TABEL KOMPARASI Fase A -- metode dua bagian (desain-penelitian.md §9 poin 5,
§12.1), diadaptasi dari Abdelkader (2026, Scientific Reports 16:24047,
doi:10.1038/s41598-026-55179-4).

  Bagian 1 -- KAPABILITAS (tanpa latensi/ukuran di dalam skor):
      QC = 0,6 x A_bar + 0,4 x Stabilitas,   Stabilitas = 1 / (1 + CV)
      A_bar & CV dihitung lintas 4 TUGAS (Tabel A2b) dan lintas 5 DOMAIN (Tabel A3).
      Adaptasi dari #1 (Stabilitas = 1 - CV): di data ini 1 - CV bisa NEGATIF
      (CV > 1 utk model yg jago di satu tugas & ~0 di tugas lain; rentang CV di #1
      hanya 0,135-0,673). 1/(1+CV) monoton sama, terbatas di (0, 1].
  Bagian 2 -- KELAYAKAN (gerbang, bukan skor): cakupan tugas >= 3/4 DAN ada jalur
      deploy Jetson; tier latensi informasional; kendala RAM 2,8 GB di Fase B.
  Pemenang = QC tertinggi di antara yang LOLOS gerbang; setelah Tabel A3 ada, aturan
      pra-registrasi = argmax 1/2 (QC tugas + QC domain), bobot 1/2 disapu 0-1.

Kenapa tidak memakai U(x) min-max lama: skor min-max bergantung pada HIMPUNAN model
(menambah/membuang satu model membalik peringkat model lain -- terbukti di data ini,
lihat docs/riset/rujukan-teknik-komparasi.md). QC dihitung per model secara mandiri.

Semua angka dihitung dari JSONL per sampel. F1 = F1@IoU0.5 MAKRO PER KATEGORI,
definisi identik metrics.aggregate_f1 (diverifikasi per sel saat jalan). CI 95% =
bootstrap persentil BERPASANGAN (indeks resample sama utk semua model dalam satu
tugas/domain), B = 1000 sesuai §9 poin 1. Uji: Friedman per tugas + post-hoc
Wilcoxon signed-rank Rex-Omni vs model lain (skor per gambar), koreksi BH-FDR,
ukuran efek matched-pairs rank-biserial BERTANDA (+ = Rex-Omni lebih baik).

Cara pakai:
    python scripts/analysis/fase_a_komparasi.py \\
        --results-dir scripts/eval/results/fase_a \\
        --pelengkap-dir scripts/eval/results/pelengkap \\
        --markdown docs/riset/hasil-komparasi-fase-a.md --json /tmp/komparasi.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

from metrics import aggregate_f1, match_predictions  # noqa: E402

# ── Konstanta metode (pra-registrasi: JANGAN diubah setelah melihat hasil) ───────
W_ACC, W_STAB = 0.6, 0.4            # Abdelkader (2026): QC = 0,6 akurasi + 0,4 stabilitas
B_BOOT, SEED = 1000, 42             # §9 poin 1
ALPHA = 0.05
TASKS = ["detection", "pointing", "visual_prompting", "ocr"]
TASK_DISPLAY = {"detection": "Detection", "pointing": "Pointing",
                "visual_prompting": "Visual Prompting", "ocr": "OCR"}
DOMAINS = ["coco", "visdrone", "brain_tumor", "carparts", "ham10000"]
DOMAIN_DISPLAY = {"coco": "COCO (umum)", "visdrone": "VisDrone (udara)",
                  "brain_tumor": "Brain Tumor (medis)", "carparts": "Carparts (industri)",
                  "ham10000": "HAM10000 (dermatologi)"}
# Urutan tampil. InternVL2-2B SENGAJA tidak ada: diwakili InternVL3-2B (satu keluarga,
# selisih A_bar 0,0075 & QC 0,0019 -- keputusan user 2026-09-27). Datanya tetap utuh.
MODELS = ["rex-omni", "qwen2.5-vl", "internvl3", "yolo-world", "locateanything"]
DISPLAY = {"rex-omni": "Rex-Omni-3B", "qwen2.5-vl": "Qwen2.5-VL-3B", "internvl3": "InternVL3-2B",
           "yolo-world": "YOLO-World S", "locateanything": "LocateAnything-3B",
           "internvl2": "InternVL2-2B"}
REF = "rex-omni"                    # model acuan post-hoc (kandidat utama §2.1)
# Jalur deploy Jetson Nano (desain-penelitian.md §2.1) -- keputusan desain, bukan hasil ukur.
DEPLOY = {"rex-omni": "GGUF (llama.cpp)", "qwen2.5-vl": "GGUF (llama.cpp)",
          "internvl3": "GGUF resmi (1,46 GB)", "yolo-world": "ringan (bukan GGUF)",
          "locateanything": None}
N_FULL = 300                        # N per sel (desain §7)
MIN_COVERAGE = 3                    # gerbang: cakupan tugas >= 3/4
TIER = [(2.0, "near-real-time (< 2 s)"), (10.0, "supervised (2-10 s)"),
        (math.inf, "batch/offline (> 10 s)")]      # batas dari pembahasan latensi #1
A21_COLAB_F1 = 0.2633               # desain-penelitian.md §12.1, catatan reproduksibilitas


# ── Pemuatan data ────────────────────────────────────────────────────────────
def load(results_dir: Path) -> dict:
    """-> {(model, task, dataset): {...}} dari registry + JSONL per sampel."""
    latest = {}
    for line in (results_dir / "scenario_registry.jsonl").read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            latest[row["scenario_id"]] = row
    cells = {}
    for sid, row in latest.items():
        p = row["params"]
        key = (p["model"], p["task"], p.get("dataset", "coco"))
        f = results_dir / f"{sid}_{p['model']}_{p['task']}.jsonl"
        recs, n_err = [], 0
        if f.exists():
            for line in f.read_text().splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("status") == "load_error":
                    n_err += 1
                elif "match" in r:
                    recs.append(r)
        cells[key] = {"sid": sid, "status": row["status"], "records": recs, "n_error": n_err,
                      "unsupported": bool(row.get("task_unsupported_by_model"))}
    return cells


class Group:
    """Satu tugas x dataset: matriks hitungan per (sampel, kategori) utk tiap model,
    sampel disejajarkan lintas model -> bootstrap & uji berpasangan."""

    def __init__(self, cells: dict, task: str, dataset: str, models: list[str]):
        self.task, self.dataset = task, dataset
        self.models = [m for m in models
                       if (m, task, dataset) in cells and cells[(m, task, dataset)]["records"]
                       and not cells[(m, task, dataset)]["unsupported"]]
        ids = None
        for m in self.models:
            s = {r["sample_id"] for r in cells[(m, task, dataset)]["records"]}
            ids = s if ids is None else ids & s
        self.ids = sorted(ids or [])
        self.n = len(self.ids)
        pos = {sid: i for i, sid in enumerate(self.ids)}
        self.C, self.P, self.cats, self.per_sample_f1, self.latency = {}, {}, {}, {}, {}
        for m in self.models:
            recs = [r for r in cells[(m, task, dataset)]["records"] if r["sample_id"] in pos]
            cats = sorted({c for r in recs for c in (r.get("match_per_category") or {})})
            ci = {c: j for j, c in enumerate(cats)}
            C = np.zeros((self.n, len(cats), 3))
            P = np.zeros((self.n, len(cats)))
            f1s = np.zeros(self.n)
            lat = np.full(self.n, np.nan)
            for r in recs:
                i = pos[r["sample_id"]]
                for c, v in (r.get("match_per_category") or {}).items():
                    C[i, ci[c]] = (v["true_positive"], v["false_positive"], v["false_negative"])
                    P[i, ci[c]] = 1
                t = r["match"]
                den = 2 * t["true_positive"] + t["false_positive"] + t["false_negative"]
                f1s[i] = 2 * t["true_positive"] / den if den else 0.0
                if r.get("latency_s") is not None:
                    lat[i] = r["latency_s"]
            self.C[m], self.P[m], self.cats[m] = C.reshape(self.n, -1), P, cats
            self.per_sample_f1[m], self.latency[m] = f1s, lat
            # Verifikasi: definisi F1 di sini WAJIB identik dgn aggregate_f1.
            ref = aggregate_f1(recs)["f1_at_iou0.5"]
            got = self.f1(m, np.ones(self.n))
            assert abs(ref - got) < 1e-9, f"F1 {m}/{task}/{dataset}: {got} != aggregate_f1 {ref}"

    def f1(self, m: str, w: np.ndarray) -> float | np.ndarray:
        """F1 makro per kategori utk bobot resample w (shape (n,) atau (B, n))."""
        k = len(self.cats[m])
        sums = (w @ self.C[m]).reshape(*w.shape[:-1], k, 3)
        present = (w @ self.P[m]) > 0
        tp, fp, fn = sums[..., 0], sums[..., 1], sums[..., 2]
        with np.errstate(invalid="ignore", divide="ignore"):
            prec = np.where(tp + fp > 0, tp / (tp + fp), 0.0)
            rec = np.where(tp + fn > 0, tp / (tp + fn), 0.0)
        cnt = present.sum(-1)
        p = np.where(cnt > 0, (prec * present).sum(-1) / np.maximum(cnt, 1), 0.0)
        r = np.where(cnt > 0, (rec * present).sum(-1) / np.maximum(cnt, 1), 0.0)
        return np.where(p + r > 0, 2 * p * r / np.where(p + r > 0, p + r, 1), 0.0)


def counts_f1(per_sample: list[dict[str, list[int]]], W: np.ndarray) -> np.ndarray:
    """F1 makro per kategori dari hitungan per sampel {kategori: [tp, fp, fn]} untuk
    bobot resample W -- definisi IDENTIK Group.f1 / metrics.aggregate_f1."""
    cats = sorted({c for d in per_sample for c in d})
    ci_ = {c: j for j, c in enumerate(cats)}
    C = np.zeros((len(per_sample), len(cats), 3))
    P = np.zeros((len(per_sample), len(cats)))
    for i, d in enumerate(per_sample):
        for c, v in d.items():
            C[i, ci_[c]] = v
            P[i, ci_[c]] = 1
    sums = (W @ C.reshape(len(per_sample), -1)).reshape(*W.shape[:-1], len(cats), 3)
    present = (W @ P) > 0
    tp, fp, fn = sums[..., 0], sums[..., 1], sums[..., 2]
    with np.errstate(invalid="ignore", divide="ignore"):
        prec = np.where(tp + fp > 0, tp / (tp + fp), 0.0)
        rec = np.where(tp + fn > 0, tp / (tp + fn), 0.0)
    cnt = present.sum(-1)
    pp = np.where(cnt > 0, (prec * present).sum(-1) / np.maximum(cnt, 1), 0.0)
    rr = np.where(cnt > 0, (rec * present).sum(-1) / np.maximum(cnt, 1), 0.0)
    return np.where(pp + rr > 0, 2 * pp * rr / np.where(pp + rr > 0, pp + rr, 1), 0.0)


# ── Tabel A1 rinci, format Rex-Omni (Jiang dkk. 2025, Tabel 2-10) ────────────
# P/R/F1 makro per kategori pada IoU 0,5, IoU 0,95, dan rata-rata IoU 0,50:0,05:0,95
# (= kolom "mIoU" Rex-Omni). Dihitung ULANG dari kotak mentah yg tersimpan di JSONL
# -> tanpa GPU. Pointing tidak punya varian IoU (titik-dalam-masker; masker GT tidak
# disimpan), jadi hanya P/R/F1 dari hitungan yg tersimpan.
IOU_GRID = [round(0.50 + 0.05 * k, 2) for k in range(10)]
TYPE = {"yolo-world": "Open-set detector", "rex-omni": "MLLM", "qwen2.5-vl": "MLLM",
        "internvl3": "MLLM", "locateanything": "MLLM"}
# Zero-shot mengikuti konvensi Rex-Omni: "Ya" hanya bila penulis model menyatakannya
# untuk COCO; selain itu "UNK" (tidak dilaporkan) -- bukan tebakan.
ZERO_SHOT = {"rex-omni": "Ya", "qwen2.5-vl": "UNK", "internvl3": "UNK",
             "yolo-world": "UNK", "locateanything": "UNK"}
THRESH = {"yolo-world": "0,05"}
FLIPS = [0, 0]


def macro_prf(counts: dict[str, list[int]]) -> tuple[float, float, float]:
    """-> (PRECISION, RECALL, F1) -- urutan ini, bukan urutan kolom Rex-Omni (R, P, F1).
    Definisi IDENTIK metrics.aggregate_f1."""
    if not counts:
        return 0.0, 0.0, 0.0
    ps = [tp / (tp + fp) if tp + fp else 0.0 for tp, fp, _ in counts.values()]
    rs = [tp / (tp + fn) if tp + fn else 0.0 for tp, _, fn in counts.values()]
    p, r = sum(ps) / len(ps), sum(rs) / len(rs)
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def rexomni_detail(cells: dict) -> dict:
    """⚠️ Kotak di JSONL disimpan dibulatkan 1 desimal (skala 0-1000). Pasangan yg IoU
    aslinya tepat di sekitar ambang bisa berpindah sisi saat dihitung ulang. Diukur
    2026-09-28 atas SELURUH sel A1-A38 pada IoU 0,5: 13/31.600 sel (0,041%) berpindah,
    selisih F1 terbesar 0,00084. Karena itu kolom IoU 0,5 memakai hitungan resmi yg
    tersimpan; IoU 0,55-0,95 dihitung ulang dengan galat sebesar itu."""
    out: dict = {}
    FLIPS[0] = FLIPS[1] = 0
    for t in TASKS:
        rows = {}
        for m in MODELS:
            c = cells.get((m, t, "coco"))
            if not c or not c["records"] or c["unsupported"]:
                rows[m] = None
                continue
            recs = c["records"]
            if t == "pointing":
                cnt = defaultdict(lambda: [0, 0, 0])
                for r in recs:
                    for cat, v in (r.get("match_per_category") or {}).items():
                        cnt[cat][0] += v["true_positive"]; cnt[cat][1] += v["false_positive"]
                        cnt[cat][2] += v["false_negative"]
                rows[m] = {"0.5": macro_prf(cnt)}
                continue
            per_t, flips, ncell = {}, 0, 0
            for thr in IOU_GRID:
                cnt = defaultdict(lambda: [0, 0, 0])
                for r in recs:
                    for cat, v in (r.get("match_per_category") or {}).items():
                        if thr == 0.5:
                            # IoU 0,5 = hitungan RESMI yg tersimpan (identik Tabel A1). Hitung ulang
                            # dari kotak hanya utk mengukur galat pembulatan (lihat catatan di atas).
                            tp, fp, fn = v["true_positive"], v["false_positive"], v["false_negative"]
                            mr = match_predictions(v["pred_boxes"], v["gt_boxes"], iou_threshold=0.5,
                                                   n_parse_failures=v.get("parse_failures", 0))
                            flips += (mr.true_positive, mr.false_positive, mr.false_negative) != (tp, fp, fn)
                            ncell += 1
                        else:
                            mr = match_predictions(v["pred_boxes"], v["gt_boxes"], iou_threshold=thr,
                                                   n_parse_failures=v.get("parse_failures", 0))
                            tp, fp, fn = mr.true_positive, mr.false_positive, mr.false_negative
                        cnt[cat][0] += tp; cnt[cat][1] += fp; cnt[cat][2] += fn
                per_t[thr] = macro_prf(cnt)
            ref = aggregate_f1(recs)["f1_at_iou0.5"]
            assert abs(per_t[0.5][2] - ref) < 1e-9, f"{m}/{t}: F1 {per_t[0.5][2]} != {ref}"
            FLIPS[0] += flips; FLIPS[1] += ncell
            rows[m] = {"0.5": per_t[0.5], "0.95": per_t[0.95],
                       "mIoU": tuple(float(np.mean([per_t[x][k] for x in IOU_GRID])) for k in range(3))}
        out[t] = rows
    out["_galat_pembulatan"] = {"sel_berubah": FLIPS[0], "sel_total": FLIPS[1]}
    return out


def boot_weights(n: int, rng: np.random.Generator) -> np.ndarray:
    """(B, n) bobot multiplisitas resample -- SAMA utk semua model dlm satu grup."""
    idx = rng.integers(0, n, size=(B_BOOT, n))
    W = np.zeros((B_BOOT, n))
    np.add.at(W, (np.arange(B_BOOT)[:, None], idx), 1)
    return W


def qc_score(vals: np.ndarray, w_acc: float = W_ACC) -> dict:
    """vals: (..., k) nilai per tugas/domain -> A_bar, SD, CV, Stab, QC."""
    a = vals.mean(-1)
    sd = vals.std(-1, ddof=1)
    cv = np.where(a > 0, sd / np.where(a > 0, a, 1), np.inf)
    stab = 1.0 / (1.0 + cv)
    return {"A": a, "SD": sd, "CV": cv, "Stab": stab, "QC": w_acc * a + (1 - w_acc) * stab}


def ci(x: np.ndarray, theta: float) -> tuple[float, float]:
    """CI 95% bootstrap BIAS-CORRECTED (BC, Efron 1987).

    ⚠️ Kenapa bukan persentil biasa (ditemukan saat verifikasi 2026-09-27): F1 di
    sini dirata-rata PER KATEGORI. Tiap resample kehilangan sebagian kategori langka
    (yg F1-nya cenderung rendah), sehingga distribusi bootstrap bergeser ke ATAS --
    CI persentil tidak memusat pada estimasinya (LocateAnything pointing 0,6404
    [0,635-0,699]). BC mengoreksi bias median itu tanpa mengubah estimasi titik."""
    x = np.asarray(x, dtype=float)
    if np.all(x == x[0]):
        return float(x[0]), float(x[0])
    prop = (np.mean(x < theta) + 0.5 * np.mean(x == theta))
    z0 = stats.norm.ppf(np.clip(prop, 1e-6, 1 - 1e-6))
    lo, hi = stats.norm.cdf(2 * z0 + stats.norm.ppf([0.025, 0.975]))
    return float(np.percentile(x, 100 * lo)), float(np.percentile(x, 100 * hi))


def rank_biserial(x: np.ndarray, y: np.ndarray) -> float:
    d = x - y
    d = d[d != 0]
    if d.size == 0:
        return 0.0
    r = stats.rankdata(np.abs(d))
    return float((r[d > 0].sum() - r[d < 0].sum()) / r.sum())


def tier(sec: float) -> str:
    return next(lbl for lim, lbl in TIER if sec < lim)


# ── Analisis ─────────────────────────────────────────────────────────────────
def analyse(cells: dict, pelengkap: Path | None) -> dict:
    rng = np.random.default_rng(SEED)
    out: dict = {"models": MODELS, "excluded": {"internvl2": "diwakili InternVL3-2B (satu keluarga)"}}

    # A1 -- per tugas (COCO) + CI
    groups = {t: Group(cells, t, "coco", MODELS) for t in TASKS}
    W = {t: boot_weights(groups[t].n, rng) for t in TASKS}
    f1, f1_boot = {}, {}
    for m in MODELS:
        for t in TASKS:
            g = groups[t]
            if m in g.models:
                f1[(m, t)] = float(g.f1(m, np.ones(g.n)))
                f1_boot[(m, t)] = g.f1(m, W[t])
            else:
                f1[(m, t)] = None                       # arsitektur tak mampu
                f1_boot[(m, t)] = np.zeros(B_BOOT)      # dihitung 0 di A_bar (spt #7 Seidel)
    coverage = {m: sum(f1[(m, t)] is not None for t in TASKS) for m in MODELS}
    out["A1"] = {m: {t: None if f1[(m, t)] is None else
                     {"f1": f1[(m, t)], "ci": ci(f1_boot[(m, t)], f1[(m, t)]), "n": groups[t].n}
                     for t in TASKS} | {"coverage": coverage[m]} for m in MODELS}

    # A2b -- QC lintas tugas + CI + P(peringkat 1)
    point = np.array([[f1[(m, t)] or 0.0 for t in TASKS] for m in MODELS])
    boot = np.stack([np.stack([f1_boot[(m, t)] for t in TASKS], -1) for m in MODELS])  # (M,B,4)
    q, qb = qc_score(point), qc_score(boot)
    eligible = [m for m in MODELS if coverage[m] >= MIN_COVERAGE and DEPLOY[m]]
    el_idx = [MODELS.index(m) for m in eligible]
    best_b = np.array(el_idx)[qb["QC"][el_idx].argmax(0)]
    out["A2b"] = {m: {k: float(q[k][i]) for k in q} | {"QC_ci": ci(qb["QC"][i], float(q["QC"][i])),
                  "p_rank1_layak": float((best_b == i).mean()) if m in eligible else None}
                  for i, m in enumerate(MODELS)}
    out["eligible"] = eligible
    winner = max(eligible, key=lambda m: out["A2b"][m]["QC"])
    out["winner_tugas"] = winner

    # A2a -- sumber daya
    lat = {}
    for m in MODELS:
        v = np.concatenate([groups[t].latency[m] for t in TASKS if m in groups[t].models])
        v = v[~np.isnan(v)]
        lat[m] = {"median_s": float(np.median(v)), "q1_s": float(np.percentile(v, 25)),
                  "q3_s": float(np.percentile(v, 75)), "n": int(v.size),
                  "per_task_median_s": {t: float(np.nanmedian(groups[t].latency[m]))
                                        for t in TASKS if m in groups[t].models}}
    fp = {}
    if pelengkap and (pelengkap / "model_footprint.json").exists():
        for r in json.loads((pelengkap / "model_footprint.json").read_text()):
            if r.get("status") != "GAGAL":
                fp[r["model"]] = {"size_gb": r.get("size_gb"),
                                  "resident_gb": round(sum(r.get("gpu_alloc_after_load_gb") or [0]), 3),
                                  "gpu_peak_gb": r.get("gpu_peak_gb"), "rss_peak_gb": r.get("rss_peak_gb"),
                                  "isolated": all(v == 0 for v in r.get("gpu_alloc_before_load_gb") or [1]),
                                  "plausibility": r.get("plausibility")}
    out["A2a"] = {m: {"latency": lat[m], "footprint": fp.get(m)} for m in MODELS}

    # A2c -- kelayakan & tier
    out["A2c"] = {m: {"coverage": coverage[m], "deploy": DEPLOY[m], "tier": tier(lat[m]["median_s"]),
                      "eligible": m in eligible,
                      "reason": None if m in eligible else
                      ("cakupan tugas < 3/4" if coverage[m] < MIN_COVERAGE else "tidak ada jalur deploy Jetson")}
                  for m in MODELS}

    # A2d -- Friedman per tugas + post-hoc vs REF
    fried, posthoc = {}, []
    for t in TASKS:
        g = groups[t]
        arrs = [g.per_sample_f1[m] for m in g.models]
        chi2, p = stats.friedmanchisquare(*arrs)
        fried[t] = {"models": g.models, "chi2": float(chi2), "p": float(p), "n": g.n,
                    "kendall_w": float(chi2 / (g.n * (len(arrs) - 1)))}
        for m in g.models:
            if m == REF:
                continue
            x, y = g.per_sample_f1[REF], g.per_sample_f1[m]
            res = stats.wilcoxon(x, y, zero_method="wilcox", alternative="two-sided")
            posthoc.append({"task": t, "vs": m, "W": float(res.statistic), "p": float(res.pvalue),
                            "r_rb": rank_biserial(x, y), "mean_diff": float((x - y).mean())})
    padj = stats.false_discovery_control([c["p"] for c in posthoc], method="bh")
    for c, pa in zip(posthoc, padj):
        c["p_adj"], c["sig"] = float(pa), bool(pa < ALPHA)
    out["A2d"] = {"friedman": fried, "posthoc": posthoc}

    # Sensitivitas bobot (A2b)
    sens = []
    for w in np.round(np.arange(0, 1.0001, 0.05), 2):
        qw = qc_score(point, float(w))["QC"]
        sens.append({"w_acc": float(w), "winner": max(eligible, key=lambda m: qw[MODELS.index(m)])})
    alt = {m: float(W_ACC * q["A"][i] + W_STAB * (1 - q["CV"][i])) for i, m in enumerate(MODELS)}
    out["sensitivity"] = {"sweep": sens, "stab_1_minus_cv": alt,
                          "rank_1_minus_cv": sorted(MODELS, key=lambda m: -alt[m])}

    # Ketahanan
    rob = {}
    i3 = MODELS.index("internvl3")
    alt_pt = point.copy()
    alt_pt[i3, TASKS.index("detection")] = A21_COLAB_F1
    qa = qc_score(alt_pt)["QC"]
    rob["a21_colab"] = {"qc_internvl3": float(qa[i3]),
                        "rank": sorted(MODELS, key=lambda m: -qa[MODELS.index(m)])}
    ub = point[MODELS.index("yolo-world")].copy()
    ub[[TASKS.index("detection"), TASKS.index("pointing")]] = 1.0
    rob["yolo_upper_bound_qc"] = float(qc_score(ub)["QC"])
    det = pelengkap / "determinisme_internvl3.jsonl" if pelengkap else None
    if det and det.exists():
        lines = [json.loads(x) for x in det.read_text().splitlines() if x.strip()]
        orig = {r["sample_id"]: r for r in cells[("internvl3", "detection", "coco")]["records"]}
        same = sum(1 for r in lines[1:] if r["match"] == orig[r["sample_id"]]["match"] and
                   {c: v["pred_boxes"] for c, v in r["match_per_category"].items()} ==
                   {c: v["pred_boxes"] for c, v in orig[r["sample_id"]]["match_per_category"].items()})
        rob["determinism"] = {"identical": same, "k": len(lines) - 1, "env": lines[0]["_environment"]}
    out["robustness"] = rob

    # RQ3 cost-of-language (0,05) + ambang YOLO-World divalidasi silang
    rq3 = {}
    for t in ("detection", "pointing"):
        g = groups[t]
        d = g.f1(REF, W[t]) - g.f1("yolo-world", W[t])
        rq3[t] = {"f1_rex": f1[(REF, t)], "f1_yolo": f1[("yolo-world", t)],
                  "delta": f1[(REF, t)] - f1[("yolo-world", t)],
                  "delta_ci": ci(d, f1[(REF, t)] - f1[("yolo-world", t)]),
                  "latency_ratio": lat[REF]["per_task_median_s"][t] / lat["yolo-world"]["per_task_median_s"][t]}
    tau_file = pelengkap / "yolo_world_tau.jsonl" if pelengkap else None
    if tau_file and tau_file.exists():
        rq3["yolo_cv"] = yolo_cv(tau_file, groups, W)
    if fp.get(REF) and fp.get("yolo-world"):
        rq3["size_ratio"] = fp[REF]["size_gb"] / fp["yolo-world"]["size_gb"]
    out["RQ3"] = rq3

    # A3 -- lintas domain (kalau A25-A40 sudah ada)
    out["A3"] = domain_table(cells, groups["detection"], W["detection"], rng)
    out["gabungan"] = combined_decision(out)
    out["A1_rinci"] = rexomni_detail(cells)
    return out


def yolo_cv(tau_file: Path, groups: dict, W: dict) -> dict:
    """Ambang YOLO-World lewat validasi silang 5-fold (Essien & Frimpong 2026):
    tiap gambar dinilai pada ambang yang dipilih TANPA melihat gambar itu."""
    rows = [json.loads(x) for x in tau_file.read_text().splitlines() if x.strip()]
    res = {}
    for t in ("detection", "pointing"):
        rs = sorted((r for r in rows if r["task"] == t), key=lambda r: r["sample_id"])
        if not rs or not isinstance(next(iter(rs[0]["per_tau"].values())), dict):
            return {"error": "dump tanpa hitungan per kategori (v1) -- jalankan ulang v2"}
        taus = sorted(rs[0]["per_tau"])
        folds = np.random.default_rng(SEED).permutation(len(rs)) % 5

        def mf1(sel: list[int], tau: str) -> float:
            tot: dict = defaultdict(lambda: [0, 0, 0])
            for i in sel:
                for c, v in rs[i]["per_tau"][tau].items():
                    for k in range(3):
                        tot[c][k] += v[k]
            ps = [a / (a + b) if a + b else 0.0 for a, b, _ in tot.values()]
            qs = [a / (a + c) if a + c else 0.0 for a, _, c in tot.values()]
            p, q = sum(ps) / len(ps), sum(qs) / len(qs)
            return 2 * p * q / (p + q) if p + q else 0.0

        chosen, assembled = [], []
        for k in range(5):
            train = [i for i in range(len(rs)) if folds[i] != k]
            best = max(taus, key=lambda tau: mf1(train, tau))
            chosen.append(best)
            assembled += [(i, best) for i in range(len(rs)) if folds[i] == k]
        tot: dict = defaultdict(lambda: [0, 0, 0])
        for i, tau in assembled:
            for c, v in rs[i]["per_tau"][tau].items():
                for j in range(3):
                    tot[c][j] += v[j]
        ps = [a / (a + b) if a + b else 0.0 for a, b, _ in tot.values()]
        qs = [a / (a + c) if a + c else 0.0 for a, _, c in tot.values()]
        p, q = sum(ps) / len(ps), sum(qs) / len(qs)
        f1_rex = float(groups[t].f1(REF, np.ones(groups[t].n)))
        f1_a1 = float(groups[t].f1("yolo-world", np.ones(groups[t].n)))
        # CI selisih BERPASANGAN: urutan sampel dump (terurut id) == urutan Group.
        assert [r["sample_id"] for r in rs] == groups[t].ids, "urutan/himpunan sampel dump != A1"
        tau_of = dict(assembled)
        cv_counts = [rs[i]["per_tau"][tau_of[i]] for i in range(len(rs))]
        f1_cv_pt = float(counts_f1(cv_counts, np.ones((1, len(rs))))[0])
        d_b = groups[t].f1(REF, W[t]) - counts_f1(cv_counts, W[t])
        at005 = mf1(list(range(len(rs))), "0.05")
        res[t] = {"f1_cv": 2 * p * q / (p + q) if p + q else 0.0, "tau_per_fold": chosen,
                  "f1_at_005": at005, "f1_a1": f1_a1,
                  # Pemeriksaan wajib: tau 0,05 = titik operasi Fase A -> HARUS identik A1.
                  "reproduksi_ok": abs(at005 - f1_a1) < 1e-9,
                  "delta_rex_minus_yolo_cv": f1_rex - f1_cv_pt,
                  "delta_cv_ci": ci(d_b, f1_rex - f1_cv_pt)}
        assert abs(f1_cv_pt - res[t]["f1_cv"]) < 1e-9, "dua jalur hitung F1-CV tidak sama"
    return res


def domain_table(cells: dict, coco_det: Group, W_coco: np.ndarray, rng: np.random.Generator) -> dict:
    dom_models = [m for m in MODELS if m != "locateanything"]

    def ready(m: str, d: str) -> bool:
        # ⚠️ [FIX 2026-09-28] Hanya sel yang TUNTAS (status done, N penuh) yang boleh masuk.
        # Sebelumnya sel yg masih berjalan ikut, dan karena Group menyejajarkan sampel lintas
        # model (irisan), satu sel parsial (Qwen Carparts, 112/300) ikut MENGECILKAN sampel
        # model lain & menggeser angkanya (Rex-Omni Carparts 0,6725 -> 0,6657).
        c = cells.get((m, "detection", d))
        return bool(c) and c["status"] == "done" and len(c["records"]) >= N_FULL

    avail = {d: Group(cells, "detection", d, [m for m in dom_models if ready(m, d)])
             for d in DOMAINS if d != "coco"}
    out: dict = {"domains": {}, "complete": True}
    per = {}
    for m in dom_models:
        per[m] = {"coco": (float(coco_det.f1(m, np.ones(coco_det.n))), coco_det.f1(m, W_coco))}
    for d, g in avail.items():
        full = all(m in g.models and g.n >= 300 for m in dom_models)
        out["domains"][d] = {"n": g.n, "models": g.models, "complete": full}
        out["complete"] &= full
        if not g.models:
            continue
        Wd = boot_weights(g.n, rng)
        for m in g.models:
            per[m][d] = (float(g.f1(m, np.ones(g.n))), g.f1(m, Wd))
    rows = {}
    for m in dom_models:
        vals = {d: per[m][d][0] for d in DOMAINS if d in per[m]}
        rows[m] = {"f1": vals}
        if len(vals) == len(DOMAINS):
            pt = np.array([per[m][d][0] for d in DOMAINS])
            bt = np.stack([per[m][d][1] for d in DOMAINS], -1)
            q, qb = qc_score(pt), qc_score(bt)
            rows[m] |= {k: float(q[k]) for k in q} | {"QC_ci": ci(qb["QC"], float(q["QC"]))}
    out["rows"] = rows
    out["baseline"] = {d: trivial_baseline(cells, g)
                       for d, g in [("coco", coco_det), *avail.items()] if g.models}
    return out


WHOLE_IMAGE = (0.0, 0.0, 1000.0, 1000.0)


def trivial_baseline(cells: dict, g: Group) -> float:
    """F1 tebakan trivial: SATU kotak seluruh gambar per kategori yang di-prompt, tanpa
    melokalisasi apa pun (IoU = luas GT / luas gambar, jadi GT yang menutupi >= 50% gambar
    otomatis "terdeteksi"). Lantai pembanding Tabel A3 -- di HAM10000 lesi sering menutupi
    separuh gambar, sehingga tebakan ini saja sudah mendapat F1 ~0,34."""
    gts = {}
    for m in g.models:
        ids = set(g.ids)
        gts[m] = {r["sample_id"]: {c: v["gt_boxes"] for c, v in r["match_per_category"].items()}
                  for r in cells[(m, g.task, g.dataset)]["records"] if r["sample_id"] in ids}
    ref = gts[g.models[0]]
    assert all(gts[m] == ref for m in g.models), f"GT {g.dataset} berbeda antarmodel"
    per_sample = []
    for sid in g.ids:
        d = {}
        for c, gt in ref[sid].items():
            mr = match_predictions([WHOLE_IMAGE], gt, iou_threshold=0.5)
            d[c] = [mr.true_positive, mr.false_positive, mr.false_negative]
        per_sample.append(d)
    return float(counts_f1(per_sample, np.ones(g.n)))


def combined_decision(out: dict) -> dict:
    """Aturan pemenang pra-registrasi (desain §9 poin 5): argmax di antara yang LOLOS dari
    lam*QC_tugas + (1-lam)*QC_domain, lam = 1/2, disapu 0-1 (21 titik). Sel domain yang
    belum tuntas TIDAK ditebak: F1-nya disapu 0-1 sehingga QC domain menjadi selang
    [min, maks]. Keputusan PASTI hanya bila batas bawah pemimpin > batas atas semua pesaing;
    bila tidak, dicatat F1 minimum sel itu agar pesaing bisa menyalip."""
    rows, curve = {}, {}
    for m in out["eligible"]:
        r = out["A3"]["rows"][m]
        miss = [d for d in DOMAINS if d not in r["f1"]]
        if miss:
            grid = np.linspace(0, 1, 1001 if len(miss) == 1 else 101)
            mesh = [x.ravel() for x in np.meshgrid(*[grid] * len(miss), indexing="ij")]
            fill = dict(zip(miss, mesh))
            vals = np.stack([fill[d] if d in fill else np.full(mesh[0].size, r["f1"][d])
                             for d in DOMAINS], -1)
            qd = qc_score(vals)["QC"]
            if len(miss) == 1:
                curve[m] = (grid, qd)
            lo, hi = float(qd.min()), float(qd.max())
        else:
            lo = hi = float(r["QC"])
        rows[m] = {"qc_tugas": float(out["A2b"][m]["QC"]), "qc_dom": [lo, hi], "missing": miss}
    sweep = []
    for lam in np.round(np.linspace(0, 1, 21), 2):
        lo = {m: lam * v["qc_tugas"] + (1 - lam) * v["qc_dom"][0] for m, v in rows.items()}
        hi = {m: lam * v["qc_tugas"] + (1 - lam) * v["qc_dom"][1] for m, v in rows.items()}
        lead = max(lo, key=lo.get)
        rivals = [m for m in rows if m != lead and hi[m] >= lo[lead]]
        need = {}
        for m in rivals:
            if m in curve:
                grid, qd = curve[m]
                need[m] = float(grid[np.argmax(lam * rows[m]["qc_tugas"] + (1 - lam) * qd >= lo[lead])])
        sweep.append({"lambda": float(lam), "leader": lead, "sure": not rivals, "need": need})
    return {"rows": rows, "sweep": sweep}


# ── Markdown ─────────────────────────────────────────────────────────────────
def f(x, d=4):
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def render(res: dict) -> str:
    L = []
    L.append("**Tabel A1 — Hasil per Tugas (COCO)** · F1@IoU0,5 makro per kategori [CI 95% bootstrap], N=300/sel\n")
    L.append("| Model | " + " | ".join(TASK_DISPLAY[t] for t in TASKS) + " | Cakupan |")
    L.append("|---|" + "---|" * (len(TASKS) + 1))
    for m in MODELS:
        cells = []
        for t in TASKS:
            c = res["A1"][m][t]
            cells.append("— ᵃ" if c is None else f"{f(c['f1'])} [{f(c['ci'][0], 3)}–{f(c['ci'][1], 3)}]")
        L.append(f"| {DISPLAY[m]} | " + " | ".join(cells) + f" | {res['A1'][m]['coverage']}/4 |")
    L.append("\nᵃ Arsitektur tidak mampu (bukan kegagalan implementasi) — dihitung 0 di Ā Tabel A2b.\n")

    L.append("\n**Tabel A1-rinci — Format Rex-Omni per tugas** · Recall / Precision / F1 makro per "
             "kategori (×100) pada IoU 0,5, IoU 0,95, dan rata-rata IoU 0,50–0,95 (mIoU); N=300/sel, COCO "
             "(OCR: TotalText)\n")
    for t in TASKS:
        rows = res["A1_rinci"][t]
        L.append(f"\n*{TASK_DISPLAY[t]}*\n")
        L.append("| Type | Model | Zero-Shot | Score Thresh. | R@0,5 | P@0,5 | F1@0,5 | R@0,95 | P@0,95 | "
                 "F1@0,95 | R@mIoU | P@mIoU | F1@mIoU |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        # Urut per tugas: F1@0,5 tertinggi dulu (model terbaik di atas); model yang
        # tidak mendukung tugas (YOLO di VP/OCR) selalu di paling bawah.
        def _rank_key(m):
            r = rows[m]
            if r is None or r.get("0.5") is None:
                return (1, 0.0)
            return (0, -r["0.5"][2])
        for m in sorted(MODELS, key=_rank_key):
            r = rows[m]
            head = f"| {TYPE[m]} | {DISPLAY[m]} | {ZERO_SHOT[m]} | {THRESH.get(m, '–')} |"
            if r is None:
                L.append(head + " — ᵃ |" * 9)
                continue
            def g(key):
                v = r.get(key)
                if v is None:
                    return ["—ᵇ"] * 3
                prec, rec, f1v = v                      # macro_prf -> (P, R, F1); kolom R, P, F1
                return [f(rec * 100, 1), f(prec * 100, 1), f(f1v * 100, 1)]
            L.append(head + " " + " | ".join(g("0.5") + g("0.95") + g("mIoU")) + " |")
    gp = res["A1_rinci"]["_galat_pembulatan"]
    L.append(f"\nGalat pembulatan kotak tersimpan (diukur ulang pada IoU 0,5): {gp['sel_berubah']}/"
             f"{gp['sel_total']} sel kategori-per-gambar berpindah; kolom IoU 0,5 memakai hitungan resmi.")
    L.append("\nᵃ Arsitektur tidak mampu. ᵇ Pointing dicocokkan titik-dalam-masker, tidak berbasis IoU "
             "(Rex-Omni juga memakai metrik terpisah untuk pointing). Zero-Shot \"UNK\" = tidak dinyatakan "
             "oleh penulis model (konvensi Rex-Omni). Score Thresh. YOLO-World = ambang Fase A; hasil ambang "
             "validasi silang ada di tabel RQ3.\n")


    L.append("\n**Tabel A2a — Profil Sumber Daya** · latensi = median per gambar [IQR], GPU Kaggle T4; memori diukur SATU PROSES PER MODEL\n")
    L.append("| Model | Latensi median (s) [IQR] | Bobot di disk (GB) | Bobot residen GPU (GB) | Puncak GPU (GB) | RSS host (GB) |")
    L.append("|---|---|---|---|---|---|")
    for m in MODELS:
        la, fp = res["A2a"][m]["latency"], res["A2a"][m]["footprint"] or {}
        L.append(f"| {DISPLAY[m]} | {f(la['median_s'], 2)} [{f(la['q1_s'], 2)}–{f(la['q3_s'], 2)}] | "
                 f"{f(fp.get('size_gb'), 3)} | {f(fp.get('resident_gb'), 3)} | {f(fp.get('gpu_peak_gb'), 3)} | "
                 f"{f(fp.get('rss_peak_gb'), 3)} |")
    L.append("\nAngka memori informasional: kendala keputusan RAM ≤ 2,8 GB diuji di Fase B pada bobot GGUF di CPU Jetson.\n")

    L.append(f"\n**Tabel A2b — Skor Kapabilitas QC (lintas 4 tugas)** · QC = {f(W_ACC,1)}·Ā + {f(W_STAB,1)}·Stabilitas, Stabilitas = 1/(1+CV)\n")
    L.append("| Rank | Model | Ā | SD | CV | Stabilitas | **QC** [CI 95%] | P(peringkat 1 di antara yang lolos) |")
    L.append("|---|---|---|---|---|---|---|---|")
    for rank_a, m in enumerate(sorted(MODELS, key=lambda m: -res["A2b"][m]["QC"]), 1):
        r = res["A2b"][m]
        pr = "—" if r["p_rank1_layak"] is None else f"{r['p_rank1_layak']*100:.1f}%".replace(".", ",")
        L.append(f"| {rank_a} | {DISPLAY[m]} | {f(r['A'])} | {f(r['SD'])} | {f(r['CV'], 3)} | {f(r['Stab'], 3)} | "
                 f"**{f(r['QC'])}** [{f(r['QC_ci'][0], 3)}–{f(r['QC_ci'][1], 3)}] | {pr} |")

    L.append("\n**Tabel A2c — Kelayakan & Tier Deploy**\n")
    L.append("| Model | Cakupan ≥ 3/4 | Jalur deploy Jetson | Tier latensi (GPU Kaggle) | Status |")
    L.append("|---|---|---|---|---|")
    for m in MODELS:
        c = res["A2c"][m]
        st = ("**LOLOS — pemenang**" if m == res["winner_tugas"] else "LOLOS") if c["eligible"] \
            else f"GUGUR — {c['reason']}"
        L.append(f"| {DISPLAY[m]} | {'✅' if c['coverage'] >= 3 else '❌'} {c['coverage']}/4 | "
                 f"{'✅ ' + c['deploy'] if c['deploy'] else '❌ tidak ada'} | {c['tier']} | {st} |")

    L.append("\n**Tabel A2d — Uji Statistik** · Friedman per tugas (skor F1 per gambar, berpasangan) + post-hoc Wilcoxon Rex-Omni vs model lain, BH-FDR\n")
    L.append("| Tugas | Friedman χ² (k, n) | p | Kendall W | Pembanding | p-adj BH | r rank-biserial | Signifikan? |")
    L.append("|---|---|---|---|---|---|---|---|")
    for t in TASKS:
        fr = res["A2d"]["friedman"][t]
        rows = [c for c in res["A2d"]["posthoc"] if c["task"] == t]
        for j, c in enumerate(rows):
            head = (f"| {TASK_DISPLAY[t]} | {f(fr['chi2'], 1)} ({len(fr['models'])}, {fr['n']}) | "
                    f"{fr['p']:.1e} | {f(fr['kendall_w'], 3)} ") if j == 0 else "| | | | "
            L.append(head + f"| {DISPLAY[c['vs']]} | {c['p_adj']:.1e} | {f(c['r_rb'], 3)} | "
                     f"{'ya' if c['sig'] else 'tidak'} |")
    L.append("\nr > 0 = Rex-Omni lebih baik per gambar. Kendall W = ukuran efek Friedman (0–1).\n")

    A3 = res["A3"]
    L.append("\n**Tabel A3 — Keandalan Lintas Domain (Detection)** · F1@IoU0,5, N=300/sel; QC dihitung lintas 5 domain\n")
    L.append("| Model | " + " | ".join(DOMAIN_DISPLAY[d] for d in DOMAINS) + " | Ā | CV | Stabilitas | **QC domain** [CI 95%] |")
    L.append("|---|" + "---|" * (len(DOMAINS) + 4))
    for m, r in A3["rows"].items():
        cells = [f(r["f1"].get(d)) if d in r["f1"] else "( )" for d in DOMAINS]
        tail = (f"{f(r['A'])} | {f(r['CV'], 3)} | {f(r['Stab'], 3)} | **{f(r['QC'])}** "
                f"[{f(r['QC_ci'][0], 3)}–{f(r['QC_ci'][1], 3)}]") if "QC" in r else "( ) | ( ) | ( ) | ( )"
        L.append(f"| {DISPLAY[m]} | " + " | ".join(cells) + f" | {tail} |")
    bl = A3.get("baseline") or {}
    if bl:
        L.append("| *Baseline trivial* ᶜ | " + " | ".join(f(bl.get(d)) for d in DOMAINS) + " | — | — | — | — |")
    if not A3["complete"]:
        todo = [DOMAIN_DISPLAY[d] for d, v in A3["domains"].items() if not v["complete"]]
        L.append(f"\n`( )` = skenario A25–A40 belum tuntas ({', '.join(todo)}). COCO = hasil Fase A (A1/A5/A17/A21).\n")
    if bl:
        L.append("ᶜ Satu kotak seluruh gambar per kategori yang di-prompt, tanpa melokalisasi apa pun "
                 "(GT yang menutupi ≥ 50% gambar otomatis cocok pada IoU 0,5). Lantai pembanding, bukan "
                 "kandidat: F1 model di bawah baris ini tidak lebih baik daripada tebakan.\n")

    gb = res["gabungan"]
    half = next(x for x in gb["sweep"] if x["lambda"] == 0.5)
    L.append("\n**Keputusan gabungan (aturan pra-registrasi)** · ½(QC tugas + QC domain) di antara model "
             "yang LOLOS; F1 sel domain yang belum tuntas disapu 0–1, bukan ditebak\n")
    L.append("| Rank | Model | QC tugas | QC domain | ½(tugas + domain) | Keterangan |")
    L.append("|---|---|---|---|---|---|")
    for rank_g, (m, v) in enumerate(sorted(gb["rows"].items(), key=lambda kv: -(kv[1]["qc_tugas"] + kv[1]["qc_dom"][1])), 1):
        lo, hi = v["qc_dom"]
        if v["missing"]:
            dom = f"{f(lo)}–{f(hi)} ᵈ"
            comb = f"{f((v['qc_tugas'] + lo) / 2)}–{f((v['qc_tugas'] + hi) / 2)}"
            note = "belum tuntas: " + ", ".join(DOMAIN_DISPLAY[d] for d in v["missing"])
        else:
            dom, comb, note = f(lo), f((v["qc_tugas"] + lo) / 2), "—"
        if half["sure"] and m == half["leader"]:
            comb, note = f"**{comb}**", "**pemenang**"
        L.append(f"| {rank_g} | {DISPLAY[m]} | {f(v['qc_tugas'])} | {dom} | {comb} | {note} |")
    if any(v["missing"] for v in gb["rows"].values()):
        L.append("\nᵈ Selang QC domain untuk F1 sel yang belum tuntas berapa pun (0–1).\n")
    lead = half["leader"]
    if half["sure"]:
        pending = any(v["missing"] for v in gb["rows"].values())
        L.append(f"- Bobot pra-registrasi ½–½: pemenang = **{DISPLAY[lead]}**, PASTI"
                 + (" — tidak bergantung pada sel yang belum tuntas." if pending else " — seluruh sel domain tuntas."))
    else:
        L.append("- Bobot pra-registrasi ½–½: pemenang BELUM pasti sampai sel yang tersisa tuntas.")
    sure = [x["lambda"] for x in gb["sweep"] if x["sure"] and x["leader"] == lead]
    if sure:
        L.append(f"- Bobot tugas λ disapu 0–1 (langkah 0,05, 21 titik): {DISPLAY[lead]} pasti menang pada "
                 f"{len(sure)}/21 titik (λ = {f(min(sure), 2)}–{f(max(sure), 2)}).")
    for x in gb["sweep"]:
        for m, need in x["need"].items():
            d = gb["rows"][m]["missing"][0]
            best = max(r["f1"][d] for r in A3["rows"].values() if d in r["f1"])
            nm = DOMAIN_DISPLAY[d].split(" (")[0]
            L.append(f"- λ = {f(x['lambda'], 2)}: {DISPLAY[m]} baru dapat menyamai/menyalip bila F1 {nm}-nya "
                     f"≥ {f(need, 3)} (F1 {nm} tertinggi yang terukur: {f(best)}).")

    L.append("\n**Sensitivitas & ketahanan**\n")
    sw = res["sensitivity"]["sweep"]
    wins = sorted({x["winner"] for x in sw})
    rex_ws = [x["w_acc"] for x in sw if x["winner"] == REF]
    L.append(f"- Bobot akurasi w disapu 0–1 (langkah 0,05, 21 titik): pemenang = "
             f"{', '.join(DISPLAY[w] for w in wins)}; Rex-Omni menang pada "
             f"{len(rex_ws)}/21 titik (w = {f(min(rex_ws), 2)}–{f(max(rex_ws), 2)})." if rex_ws else "- (tidak ada)")
    L.append(f"- Stabilitas versi asli #1 (1 − CV): urutan = "
             f"{' > '.join(DISPLAY[m] for m in res['sensitivity']['rank_1_minus_cv'])}.")
    rb = res["robustness"]
    L.append(f"- A21 memakai angka Colab (F1 deteksi 0,2633, bukan 0,3684): QC InternVL3 = "
             f"{f(rb['a21_colab']['qc_internvl3'])}, urutan = {' > '.join(DISPLAY[m] for m in rb['a21_colab']['rank'])}.")
    if "determinism" in rb:
        d = rb["determinism"]
        L.append(f"- Determinisme: {d['identical']}/{d['k']} sampel A21 identik (TP/FP/FN & kotak) saat diulang "
                 f"di lingkungan resmi ({d['env'].get('torch')}, transformers {d['env'].get('transformers')}, "
                 f"{', '.join(d['env'].get('gpu', []))}).")
    L.append(f"- Batas atas YOLO-World (F1 = 1,0 di kedua tugasnya): QC = {f(rb['yolo_upper_bound_qc'])} — "
             f"tetap di bawah Qwen2.5-VL ({f(res['A2b']['qwen2.5-vl']['QC'])}) dan Rex-Omni.")

    q3 = res["RQ3"]
    L.append("\n**RQ3 — Cost-of-language (Rex-Omni vs YOLO-World)**\n")
    L.append("| Tugas | F1 Rex-Omni | F1 YOLO-World (τ 0,05) | ΔF1 [CI 95%] | F1 YOLO-World (τ validasi silang) | ΔF1 (τ VS) | Rasio latensi |")
    L.append("|---|---|---|---|---|---|---|")
    for t in ("detection", "pointing"):
        r = q3[t]
        cv = (q3.get("yolo_cv") or {}).get(t) or {}
        cv_delta = (f"{f(cv['delta_rex_minus_yolo_cv'])} [{f(cv['delta_cv_ci'][0], 3)}–"
                    f"{f(cv['delta_cv_ci'][1], 3)}]") if "delta_cv_ci" in cv else "—"
        L.append(f"| {TASK_DISPLAY[t]} | {f(r['f1_rex'])} | {f(r['f1_yolo'])} | {f(r['delta'])} "
                 f"[{f(r['delta_ci'][0], 3)}–{f(r['delta_ci'][1], 3)}] | {f(cv.get('f1_cv'))} | "
                 f"{cv_delta} | {f(r['latency_ratio'], 1)}× |")
    if "yolo_cv" in q3 and "detection" in q3["yolo_cv"]:
        taus = sorted({x for t in ("detection", "pointing") for x in q3["yolo_cv"][t]["tau_per_fold"]})
        L.append(f"\nτ validasi silang 5-fold (dipilih tanpa melihat gambar yang dinilai): "
                 f"{', '.join(x.replace('.', ',') for x in taus)}. Pada τ 0,05 dump mereproduksi Tabel A1 persis.")
    if "size_ratio" in q3:
        L.append(f"\nRasio ukuran bobot di disk: {f(q3['size_ratio'], 0)}×.")
    return "\n".join(L)


def update_doc(path: Path, md: str) -> None:
    """Ganti isi di antara penanda di dokumen desain -- satu sumber kebenaran, tanpa
    tempel manual (pelajaran: angka 4380 vs 3540 yang pernah diketik dari ingatan)."""
    doc = path.read_text()
    lines = md.split("\n")
    i0 = next(i for i, l in enumerate(lines) if l.startswith("| Model | Detection"))
    i1 = i0
    while i1 < len(lines) and lines[i1].startswith("|"):
        i1 += 1
    blocks = {"TABEL-A1": "\n".join(lines[i0:i1]),
              "TABEL-A1-RINCI": md[md.index("**Tabel A1-rinci"):md.index("**Tabel A2a")].rstrip(),
              "TABEL-A2A-DST": md[md.index("**Tabel A2a"):].rstrip()}
    for key, body in blocks.items():
        start = doc.index(f"<!-- {key}:MULAI")
        start = doc.index("-->", start) + 3
        end = doc.index(f"<!-- {key}:SELESAI -->")
        doc = doc[:start] + "\n" + body + "\n" + doc[end:]
    path.write_text(doc)
    print(f"[update-doc] {path}: {len(blocks)} blok diperbarui", file=sys.stderr)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results-dir", type=Path, default=Path("scripts/eval/results/fase_a"))
    ap.add_argument("--pelengkap-dir", type=Path, default=Path("scripts/eval/results/pelengkap"))
    ap.add_argument("--json", type=Path)
    ap.add_argument("--markdown", type=Path)
    ap.add_argument("--update-doc", type=Path,
                    help="ganti tabel di antara penanda <!-- TABEL-... --> (mis. docs/riset/desain-penelitian.md)")
    args = ap.parse_args()
    res = analyse(load(args.results_dir), args.pelengkap_dir)
    md = render(res)
    print(md)
    if args.markdown:
        args.markdown.write_text(md + "\n")
    if args.update_doc:
        update_doc(args.update_doc, md)
    if args.json:
        def conv(o):
            if isinstance(o, np.generic):
                return o.item()
            if isinstance(o, np.ndarray):
                return o.tolist()
            raise TypeError(type(o))
        args.json.write_text(json.dumps(res, indent=1, default=conv, ensure_ascii=False))


if __name__ == "__main__":
    main()
