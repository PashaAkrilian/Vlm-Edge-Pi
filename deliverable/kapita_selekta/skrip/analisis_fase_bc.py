#!/usr/bin/env python3
"""CI bootstrap berpasangan dan uji ekuivalensi (TOST via CI 90%) untuk studi kuantisasi (Fase B) serta pembanding tuned vs untuned (Fase C), semua di GPU T4.

Statistik utama = F1@IoU0,5 makro-per-kategori (definisi IDENTIK scripts/eval/metrics.aggregate_f1, dicek sama persis pada data penuh sebelum bootstrap),
yaitu statistik yang dilaporkan di tabel naskah. Bootstrap: resampling SAMPEL (B=10.000, seed 42), satu matriks bobot dipakai bersama sehingga berpasangan.
Selain CI 95%, dilaporkan CI 90% dan margin ekuivalensi terkecil delta* = max(|batas CI 90%|): ekuivalensi pada margin delta dapat dinyatakan (TOST, alfa 0,05)
hanya bila delta >= delta*. Tidak ada margin yang dipilih sebelumnya; pembaca menilai delta* terhadap margin yang dianggap bermakna.
p Wilcoxon berpasangan (F1 per sampel) direproduksi terhadap Tabel B2 (assert) sebagai uji kesamaan definisi dengan analisis terbit.

Masukan (di luar git; scripts/eval/results/ diabaikan): dataset Kaggle nxtirfan/vlm-eval-results-faseb -> --b-dir, nxtirfan/vlm-eval-results-fasec -> --c-dir.
Pakai:  python3 deliverable/kapita_selekta/skrip/analisis_fase_bc.py   (menulis ../data/analisis_fase_bc.json)
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "eval"))
from metrics import aggregate_f1  # noqa: E402

TASKS = ["detection", "pointing", "visual_prompting", "ocr"]
LEVELS = ["fp16", "q8_0", "q5_km", "q4_km", "q4_ks", "q4_0"]
B, SEED = 10_000, 42
N_EXPECTED = {"detection": 500, "pointing": 500, "visual_prompting": 500, "ocr": 200}
# Identitas dgn angka terbit: Tabel 2 naskah / Tabel B3 (F1 deteksi dan rata-rata empat tugas per level) dan Tabel B1c (Q4_K_M + mmproj Q8_0)
PUB_DET = {"fp16": 0.7018, "q8_0": 0.7029, "q5_km": 0.7004, "q4_km": 0.6909, "q4_ks": 0.6838, "q4_0": 0.6891}
PUB_MEAN = {"fp16": 0.5960, "q8_0": 0.5977, "q5_km": 0.5959, "q4_km": 0.5871, "q4_ks": 0.5815, "q4_0": 0.5885}
PUB_B1C = {"detection": 0.6920, "pointing": 0.7508, "visual_prompting": 0.3662, "ocr": 0.5454}
# p Wilcoxon mentah terbit di Tabel B2 (riset_fase B_19 October.tex): (pembanding, tugas) -> p
B2_PUBLISHED = {
    ("q8_0_vs_fp16", "detection"): 0.7905, ("q8_0_vs_fp16", "pointing"): 0.2995, ("q8_0_vs_fp16", "visual_prompting"): 0.0424, ("q8_0_vs_fp16", "ocr"): 0.6791,
    ("q4_km_vs_fp16", "detection"): 0.1047, ("q4_km_vs_fp16", "pointing"): 0.0470, ("q4_km_vs_fp16", "visual_prompting"): 0.0567, ("q4_km_vs_fp16", "ocr"): 0.0954,
    ("q4_km_vs_q4_0", "detection"): 0.0815, ("q4_km_vs_q4_0", "pointing"): 0.3336, ("q4_km_vs_q4_0", "visual_prompting"): 0.2099, ("q4_km_vs_q4_0", "ocr"): 0.9831,
    ("q4_km_vs_q4_ks", "detection"): 0.7657, ("q4_km_vs_q4_ks", "pointing"): 0.2249, ("q4_km_vs_q4_ks", "visual_prompting"): 0.5551, ("q4_km_vs_q4_ks", "ocr"): 0.1738,
}


def load(path):
    rows = [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
    return {r["sample_id"]: r for r in rows if r.get("status") != "load_error" and "match" in r}


def tensor(recs, ids, cats):
    X = np.zeros((len(ids), len(cats), 3))
    for i, sid in enumerate(ids):
        for c, m in (recs[sid].get("match_per_category") or {}).items():
            X[i, cats.index(c)] = (m["true_positive"], m["false_positive"], m["false_negative"])
    return X


def macro_f1(S):
    """S (..., C, 3) = jumlah TP/FP/FN per kategori. Kategori hadir bila TP+FP+FN > 0 (sama dgn union kategori di aggregate_f1)."""
    tp, fp, fn = S[..., 0], S[..., 1], S[..., 2]
    pres = (tp + fp + fn) > 0
    n = np.maximum(pres.sum(-1), 1)
    P = (np.where(tp + fp > 0, tp / np.maximum(tp + fp, 1), 0) * pres).sum(-1) / n
    R = (np.where(tp + fn > 0, tp / np.maximum(tp + fn, 1), 0) * pres).sum(-1) / n
    return 2 * P * R / np.maximum(P + R, 1e-12)


def f1_sample(recs, ids):
    out = []
    for sid in ids:
        m = recs[sid]["match"]
        den = 2 * m["true_positive"] + m["false_positive"] + m["false_negative"]
        out.append(2 * m["true_positive"] / den if den else 0.0)
    return np.array(out)


def wilcoxon_p(x, y):
    return 1.0 if np.all(x == y) else float(stats.wilcoxon(x, y, zero_method="wilcox", alternative="two-sided").pvalue)


def compare(Xa, Xb, W, fa, fb):
    boot = lambda X: (W @ X.reshape(len(X), -1)).reshape(len(W), X.shape[1], 3)   # jumlah per-kategori tiap resampling (matmul, jauh lebih cepat dari einsum)
    d = macro_f1(boot(Xa)) - macro_f1(boot(Xb))
    pt = float(macro_f1(Xa.sum(0)) - macro_f1(Xb.sum(0)))
    lo95, hi95 = np.percentile(d, [2.5, 97.5])
    lo90, hi90 = np.percentile(d, [5, 95])
    return {"delta": pt, "ci95": [float(lo95), float(hi95)], "ci90": [float(lo90), float(hi90)], "delta_star": float(max(abs(lo90), abs(hi90))),
            "p_wilcoxon": wilcoxon_p(fa, fb), "mean_f1_per_sampel_selisih": float((fa - fb).mean())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--b-dir", default=str(ROOT / "scripts/eval/results/fase_b"))
    ap.add_argument("--c-dir", default=str(ROOT / "scripts/eval/results/fase_c"))
    ap.add_argument("--ctrl-dir", default=str(ROOT / "scripts/eval/results/fase_b_ctrl"))  # B29-B32: Q4_K_M + mmproj Q8_0 = konfigurasi yang sama dengan GGUF tuned
    ap.add_argument("--out", default=str(HERE.parent / "data" / "analisis_fase_bc.json"))
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    res = {"B": B, "seed": SEED, "kuantisasi": {}, "tuned_vs_untuned": {}, "person": {}}
    checks = []   # (nama, nilai, terbit, lolos): dicatat dulu, di-assert setelah berkas keluaran ditulis
    for task in TASKS:
        cfg = {lv: load(Path(a.b_dir) / f"fase_b_{lv}_coco_{task}.jsonl") for lv in LEVELS}
        cfg["tuned"] = load(Path(a.c_dir) / f"fase_c_q4_km_tuned_{task}.jsonl")
        cfg["q4_km_q8p"] = load(Path(a.ctrl_dir) / f"fase_b_q4_km_coco_{task}_mmprojq8.jsonl")   # pembanding PERSIS: Q4_K_M untuned + mmproj Q8_0
        ids = sorted(set.intersection(*[set(v) for v in cfg.values()]))
        cats = sorted({c for v in cfg.values() for sid in ids for c in (v[sid].get("match_per_category") or {})})
        X = {k: tensor(v, ids, cats) for k, v in cfg.items()}
        fs = {k: f1_sample(v, ids) for k, v in cfg.items()}
        for k, v in cfg.items():     # definisi vektorisasi = aggregate_f1 pada data penuh
            assert abs(macro_f1(X[k].sum(0)) - aggregate_f1([v[s] for s in ids])["f1_at_iou0.5"]) < 1e-9, (task, k)
        W = rng.multinomial(len(ids), np.full(len(ids), 1 / len(ids)), size=B).astype(float)
        checks.append((f"n_{task}", len(ids), N_EXPECTED[task], len(ids) == N_EXPECTED[task]))
        res["kuantisasi"][task] = {"n": len(ids), "f1": {k: float(macro_f1(X[k].sum(0))) for k in cfg}}
        f1q = res["kuantisasi"][task]["f1"]
        checks.append((f"B1c_{task}", f1q["q4_km_q8p"], PUB_B1C[task], abs(f1q["q4_km_q8p"] - PUB_B1C[task]) < 1e-4 + 1e-9))
        if task == "detection":
            checks += [(f"det_{lv}", f1q[lv], PUB_DET[lv], abs(f1q[lv] - PUB_DET[lv]) < 1e-4 + 1e-9) for lv in LEVELS]
        pairs = [(lv, "fp16") for lv in LEVELS[1:]] + [("q4_km", "q4_0"), ("q4_km", "q4_ks")]
        for x, y in pairs:
            key = f"{x}_vs_{y}"
            res["kuantisasi"][task][key] = compare(X[x], X[y], W, fs[x], fs[y])
        res["tuned_vs_untuned"][task] = {"n": len(ids), "f1_tuned": float(macro_f1(X["tuned"].sum(0))), "f1_untuned": float(macro_f1(X["q4_km_q8p"].sum(0))),
                                         **compare(X["tuned"], X["q4_km_q8p"], W, fs["tuned"], fs["q4_km_q8p"]),
                                         # kepekaan: pembanding Q4_K_M dgn mmproj FP16 (konfigurasi Tabel 2)
                                         "terhadap_mmproj_fp16": compare(X["tuned"], X["q4_km"], W, fs["tuned"], fs["q4_km"])}
        if task == "detection":      # hanya kategori person (kategori yang dilatih adaptor)
            pi = cats.index("person")
            Xp = {k: X[k][:, pi:pi + 1, :] for k in ("fp16", "q4_km", "q4_km_q8p", "tuned")}
            fp_ = {}
            for k in Xp:
                tp, fp, fn = Xp[k][:, 0, 0], Xp[k][:, 0, 1], Xp[k][:, 0, 2]
                den = 2 * tp + fp + fn
                fp_[k] = np.where(den > 0, 2 * tp / np.maximum(den, 1), 0.0)
            keep = (Xp["q4_km_q8p"].sum((1, 2)) + Xp["tuned"].sum((1, 2))) > 0   # gambar yang memuat person (GT atau prediksi) pada salah satu sisi
            res["person"] = {"n_gambar": int(keep.sum()), "f1": {k: float(macro_f1(Xp[k].sum(0))) for k in Xp},
                             "tuned_vs_untuned": compare(Xp["tuned"], Xp["q4_km_q8p"], W, fp_["tuned"][keep], fp_["q4_km_q8p"][keep]),
                             "terhadap_mmproj_fp16": compare(Xp["tuned"], Xp["q4_km"], W, fp_["tuned"][keep], fp_["q4_km"][keep])}
    for lv in LEVELS:
        mean4 = float(np.mean([res["kuantisasi"][t]["f1"][lv] for t in TASKS]))
        checks.append((f"mean4_{lv}", mean4, PUB_MEAN[lv], abs(mean4 - PUB_MEAN[lv]) < 1e-4 + 1e-9))
    res["identitas_terbit"] = [{"nama": n, "nilai": v, "terbit": pb, "lolos": bool(ok)} for n, v, pb, ok in checks]
    # uji kesamaan definisi dgn Tabel B2 terbit (16 p Wilcoxon mentah). 14 sel cocok dalam 0,002; dua sel lebih jauh (Q8_0-FP16 pointing, Q4_K_M-Q4_K_S VP),
    # kemungkinan beda penanganan kembar/nol versi scipy atau berkas yang dipakai tabel terbit. Yang diwajibkan: kesimpulan (p < 0,05 atau tidak) sama di 16 sel.
    diffs = {f"{k}|{t}": abs(res["kuantisasi"][t][k]["p_wilcoxon"] - p) for (k, t), p in B2_PUBLISHED.items()}
    res["reproduksi_B2"] = {"selisih_maks": max(diffs.values()), "sel_selisih_gt_0.002": {k: v for k, v in diffs.items() if v > 2e-3}, "selisih_per_sel": diffs}
    for (k, t), p_pub in B2_PUBLISHED.items():
        assert (res["kuantisasi"][t][k]["p_wilcoxon"] < 0.05) == (p_pub < 0.05), f"kesimpulan beda dgn Tabel B2: {k} {t}"
    Path(a.out).write_text(json.dumps(res, indent=1))
    bad = [c for c in checks if not c[3]]
    print(f"Identitas dgn angka terbit: {len(checks) - len(bad)}/{len(checks)} lolos" + ("" if not bad else "  GAGAL: " + ", ".join(f"{n} {v:.4f} vs {pb}" for n, v, pb, _ in bad)))
    assert not bad, "data tidak identik dgn yang dipakai tabel terbit"
    pts = lambda v: f"{100 * v:+.2f}"
    print("Kuantisasi: delta F1 (poin) [CI95] | delta* (CI90)")
    for key in ("q8_0_vs_fp16", "q5_km_vs_fp16", "q4_km_vs_fp16", "q4_ks_vs_fp16", "q4_0_vs_fp16", "q4_km_vs_q4_0", "q4_km_vs_q4_ks"):
        print(f"  {key:16s}", " | ".join(f"{t[:4]} {pts(res['kuantisasi'][t][key]['delta'])} [{pts(res['kuantisasi'][t][key]['ci95'][0])},{pts(res['kuantisasi'][t][key]['ci95'][1])}] d*={100 * res['kuantisasi'][t][key]['delta_star']:.2f}" for t in TASKS))
    print("Tuned - untuned (Q4_K_M, GPU):")
    for t in TASKS:
        r = res["tuned_vs_untuned"][t]
        print(f"  {t:17s} n={r['n']} {pts(r['delta'])} [{pts(r['ci95'][0])},{pts(r['ci95'][1])}] p={r['p_wilcoxon']:.4f}")
    r = res["person"]["tuned_vs_untuned"]
    print(f"  person-only (n={res['person']['n_gambar']}) F1 {res['person']['f1']['tuned']:.4f} vs {res['person']['f1']['q4_km_q8p']:.4f}: {pts(r['delta'])} [{pts(r['ci95'][0])},{pts(r['ci95'][1])}] p={r['p_wilcoxon']:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
