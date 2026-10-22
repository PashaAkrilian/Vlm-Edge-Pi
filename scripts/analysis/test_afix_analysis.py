#!/usr/bin/env python3
"""
Uji LOKAL untuk scripts/analysis/afix_analysis.py (tanpa GPU/Kaggle). Data sintetis + (opsional) integrasi dgn hasil Fase A nyata.

Jalankan: python3 scripts/analysis/test_afix_analysis.py [--fase-a-dir <dir A1-A40 lengkap>]
Uji integrasi dilewati bila direktori Fase A tidak diberikan/ada.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "eval"))

import afix_analysis as AA  # noqa: E402
import fase_a_komparasi as K  # noqa: E402
from metrics import match_predictions  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  -- {detail}" if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)


def rand_box(rng: random.Random) -> tuple:
    y0, x0 = rng.uniform(0, 800), rng.uniform(0, 800)
    return (y0, x0, y0 + rng.uniform(20, 200), x0 + rng.uniform(20, 200))


def test_match_pairs() -> None:
    print("\n== match_pairs == metrics.match_predictions ==")
    rng = random.Random(0)
    ok = True
    for _ in range(300):
        g = [rand_box(rng) for _ in range(rng.randint(0, 6))]
        p = [tuple(min(1000, max(0, v + rng.uniform(-30, 30))) for v in b) for b in g] + [rand_box(rng) for _ in range(rng.randint(0, 4))]
        p = [b for b in p if b[2] > b[0] and b[3] > b[1]]
        pairs, _ = AA.match_pairs(p, g)
        m = match_predictions(p, g)
        ok &= (len(pairs) == m.true_positive and len(p) - len(pairs) == m.false_positive and len(g) - len(pairs) == m.false_negative)
    check("300 kasus acak: TP/FP/FN identik dgn match_predictions", ok)


def rec_from(pred: dict, gt: dict, scores: dict | None = None, sid: str = "s") -> dict:
    per, tot = {}, {"true_positive": 0, "false_positive": 0, "false_negative": 0}
    for c in set(pred) | set(gt):
        m = match_predictions(pred.get(c, []), gt.get(c, []))
        per[c] = {"true_positive": m.true_positive, "false_positive": m.false_positive, "false_negative": m.false_negative,
                  "parse_failures": 0, "pred_boxes": [list(b) for b in pred.get(c, [])], "gt_boxes": [list(b) for b in gt.get(c, [])]}
        if scores is not None:
            per[c]["pred_scores"] = list(scores.get(c, []))
        for k in tot:
            tot[k] += per[c][k]
    return {"sample_id": sid, "match": tot, "match_per_category": per, "latency_s": 1.0}


def test_tau() -> None:
    print("\n== YOLO τ ==")
    gt = {"a": [(100.0, 100.0, 200.0, 200.0)]}
    # satu prediksi benar (skor 0,08) dan satu halusinasi (skor 0,5), satu FP lemah (skor 0,002)
    pred = {"a": [(100.0, 100.0, 200.0, 200.0), (500.0, 500.0, 600.0, 600.0), (700.0, 100.0, 800.0, 200.0)]}
    sc = {"a": [0.08, 0.5, 0.002]}
    recs = [rec_from(pred, gt, sc, f"s{i}") for i in range(5)]
    f_001, f_005, f_03 = (AA.f1_at_tau(recs, t) for t in (0.001, 0.05, 0.3))
    check("τ=0,001: TP=1,FP=2 → P=1/3,R=1 → F1=0,5", abs(f_001 - 0.5) < 1e-9, str(f_001))
    check("τ=0,05: halusinasi 0,5 tetap → P=1/2, R=1 → F1=2/3", abs(f_005 - 2 / 3) < 1e-9, str(f_005))
    check("τ=0,3: hanya halusinasi tersisa → F1=0", abs(f_03) < 1e-12)
    tau, curve = AA.select_tau(recs)
    check("select_tau: maksimum F1 (τ=0,05 s/d 0,3 sama? → pilih yang F1 terbesar; seri → τ lebih besar)",
          curve[tau] == max(curve.values()) and tau == max(t for t, v in curve.items() if abs(v - max(curve.values())) < 1e-12), f"{tau} {curve}")
    # pred_scores tak ada → tak ada penyaringan (perilaku kompatibel dgn catatan lama)
    r0 = rec_from(pred, gt)
    check("tanpa pred_scores: tak ada penyaringan", abs(AA.f1_at_tau([r0], 0.9) - AA.f1_at_tau([r0], 0.001)) < 1e-12)


def test_variants_and_labels() -> None:
    print("\n== varian label & laporan ==")
    gt = {"car": [(100.0, 100.0, 200.0, 200.0)]}
    r = rec_from({"car": []}, gt, sid="s0")
    r["unmatched_boxes"] = {"Cars": [[100.0, 100.0, 200.0, 200.0]]}
    r["match_norm"] = {
        "official": {"match": dict(r["match"]), "match_per_category": {"car": {"true_positive": 0, "false_positive": 0, "false_negative": 1, "parse_failures": 0}}},
        "plural": {"match": {"true_positive": 1, "false_positive": 0, "false_negative": 0},
                   "match_per_category": {"car": {"true_positive": 1, "false_positive": 0, "false_negative": 0, "parse_failures": 0}}}}
    recs = [dict(r, sample_id=f"s{i}") for i in range(12)]
    vp = AA.variant_records(recs, "plural")
    check("variant plural: match_per_category memakai hitungan ternormalisasi", vp[0]["match_per_category"]["car"]["true_positive"] == 1)
    check("variant plural: pred_boxes/gt_boxes ketat dipertahankan (konsumen K.* tak patah)", "gt_boxes" in vp[0]["match_per_category"]["car"])
    check("variant strict: apa adanya", AA.variant_records(recs, "strict") is recs)
    scen = [{"sid": "F13", "params": {"model": "qwen2.5-vl", "task": "detection", "dataset": "coco", "split": "test"},
             "status": "done", "records": recs, "n_error": 0, "dir": "."}]
    rep = AA.labels_report(scen)
    r13 = rep["F13"]
    check("labels: F1 ketat 0 → jamak 1", r13["f1_strict"] == 0.0 and abs(r13["f1_plural"] - 1.0) < 1e-12)
    check("labels: CI selisih jamak memuat ≥ 0 dan tak patah", r13["delta_plural_ci"][0] <= r13["delta_plural"] <= r13["delta_plural_ci"][1] + 1e-9)
    check("labels: kosakata tak-cocok tercatat (Cars)", r13["top_unmatched_labels"][0][0] == "Cars" and r13["images_no_prediction"]["strict"] == 12)
    cells = AA.cells_from(scen, variant="plural")
    check("cells_from: kunci (model, task, dataset)", ("qwen2.5-vl", "detection", "coco") in cells)
    new, replaced = AA.substitute({}, cells, {"qwen2.5-vl"})
    check("substitute: sel N<300 TIDAK menggantikan (hanya sel penuh)", replaced == [] and new == {})


def test_taxonomy() -> None:
    print("\n== taksonomi galat ==")
    G = (100.0, 100.0, 200.0, 200.0)
    rec = {"sample_id": "t", "match_per_category": {
        "car": {"pred_boxes": [list(G), [100.0, 100.0, 200.0, 200.0], [105.0, 105.0, 250.0, 250.0]],   # TP, duplikat, (lokasi, utk GT ke-2)
                "gt_boxes": [list(G), [105.0, 105.0, 330.0, 330.0], [800.0, 800.0, 900.0, 900.0]], "parse_failures": 2},   # GT2 besar: IoU(pred3,GT2)=0,41
        "bus": {"pred_boxes": [[500.0, 500.0, 600.0, 600.0], [10.0, 10.0, 40.0, 40.0]],                # (salah label), halusinasi
                "gt_boxes": [], "parse_failures": 0},
        "person": {"pred_boxes": [], "gt_boxes": [[500.0, 500.0, 600.0, 600.0]], "parse_failures": 0},  # GT yang tertutup prediksi 'bus' → salah label
    }}
    c = AA.taxonomy_record(rec)
    check("TP=1", c["TP"] == 1, str(dict(c)))
    check("duplikat=1 (prediksi kedua pada GT yang sama)", c["duplikat"] == 1, str(dict(c)))
    check("terlewat=1 (GT jauh dari semua prediksi)", c["terlewat"] == 1, str(dict(c)))
    check("salah_lokasi=1 & fp_lokasi=1 (IoU 0,41 < 0,5 tetapi ≥ 0,1)", c["salah_lokasi"] == 1 and c["fp_lokasi"] == 1, str(dict(c)))
    check("salah_label=1 (GT person tertutup prediksi kategori lain)", c["salah_label"] == 1, str(dict(c)))
    check("halusinasi=1 (kotak 'bus' kecil tanpa GT)", c["halusinasi"] == 1, str(dict(c)))
    check("gagal_parse dijumlahkan (2)", c["gagal_parse"] == 2, str(dict(c)))
    check("FP salah-label dihitung (bus 500..600 menutup GT person)", c["fp_salah_label"] == 1, str(dict(c)))


def test_bdd() -> None:
    print("\n== BDD per strata ==")
    rng = random.Random(3)
    scen = []
    for model, skill in (("rex-omni", 0.9), ("qwen2.5-vl", 0.5)):
        recs = []
        for code in AA.BDD_CODES:
            adj = 0.0 if code == "clear_day" else 0.15       # strata sulit → lebih buruk
            for i in range(50):
                g = {"car": [rand_box(rng)], "traffic sign": [rand_box(rng)]}
                pred = {c: ([b] if rng.random() < max(0.0, skill - adj) else []) for c, bs in g.items() for b in bs}
                recs.append(rec_from(pred, g, sid=f"bdd100k_{code}_val_{model}{i}"))
        scen.append({"sid": "F1" if model == "rex-omni" else "F2", "params": {"model": model, "task": "detection", "dataset": "bdd100k", "split": "test"},
                     "status": "done", "records": recs, "n_error": 0, "dir": "."})
    rep = AA.bdd_report(scen)
    rx = rep["models"]["rex-omni"]
    check("6 strata × 50 gambar per model", set(rx["strata"]) == set(AA.BDD_CODES) and all(s["n"] == 50 for s in rx["strata"].values()))
    check("CI memuat estimasi titik", all(s["ci"][0] <= s["f1"] <= s["ci"][1] for s in rx["strata"].values()))
    check("selisih vs clear_day tersedia & negatif utk strata sulit", rx["strata"]["foggy_any"]["delta_vs_clear_day"] < 0)
    check("pemenang per strata = model yang lebih terampil", all(v == "rex-omni" for v in rep["best_per_stratum"].values()))
    st = rx["strata"]["clear_day"]
    check("metrik navigasi: F1 mikro & recall pengguna jalan tersedia (car masuk, traffic sign tidak)",
          0.0 <= st["f1_micro"] <= 1.0 and st["recall_road_users"] is not None)
    check("stratum_of mengurai id", AA.stratum_of("bdd100k_rainy_day_train_abc") == "rainy_day" and AA.stratum_of("coco_1") is None)


def test_integration(fase_a_dir: Path | None) -> None:
    print("\n== Integrasi dgn hasil Fase A nyata ==")
    if not fase_a_dir or not (fase_a_dir / "scenario_registry.jsonl").exists():
        print("   (dilewati: direktori Fase A tidak diberikan)")
        return
    orig = K.load(fase_a_dir)
    base = AA.summarize(K.analyse(orig, None), [])
    rex = base["rows"]["rex-omni"]
    check("V0 mereproduksi terbitan: Rex-Omni QC tugas 0,6671 / gabungan 0,5944",
          abs(rex["qc_tugas"] - 0.6671) < 5e-4 and abs(rex["gabungan"] - 0.5944) < 5e-4, str(rex))
    check("V0: Rex-Omni memimpin 21/21 titik λ", base["leader_counts"].get("rex-omni") == 21, str(base["leader_counts"]))
    # "Hasil A-fix" palsu = salinan Qwen/InternVL3 asli diberi ID F dan split=test → semua varian HARUS identik dgn V0
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        reg_rows = []
        n = 0
        for key, cell in orig.items():
            model, task, ds = key
            if model not in ("qwen2.5-vl", "internvl3") or ds not in K.DOMAINS or cell["unsupported"]:
                continue
            n += 1
            sid = f"F{n}"
            src = fase_a_dir / f"{cell['sid']}_{model}_{task}.jsonl"
            shutil.copy(src, d / f"{sid}_{model}_{task}.jsonl")
            reg_rows.append({"scenario_id": sid, "phase": "F", "status": "done", "output_path": "", "summary": {},
                             "params": {"model": model, "task": task, "dataset": ds, "split": "test"}})
        (d / "scenario_registry.jsonl").write_text("\n".join(json.dumps(r) for r in reg_rows) + "\n")
        scen = AA.load_dirs([d])
        check(f"load_dirs memuat {n} skenario palsu", len(scen) == n and all(len(s["records"]) >= 300 for s in scen))
        res = AA.sensitivity(orig, scen, None)
        v0 = res["V0 Fase A asli"]
        same = all(abs(r["rows"][m]["gabungan"] - v0["rows"][m]["gabungan"]) < 1e-9
                   for name, r in res.items() for m in ("rex-omni", "qwen2.5-vl", "internvl3"))
        check("semua varian sama dgn V0 bila 'hasil baru' = data lama (substitusi sel benar)", same)
        check("varian V1 mengganti sel (replaced > 0)", len(res["V1 Qwen ulang, skor ketat (uji reproduksi)"]["replaced"]) > 0)
        md = AA.render_sensitivity(res)
        check("render_sensitivity menghasilkan tabel", md.count("\n|") >= 6)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fase-a-dir", default=None)
    a = ap.parse_args()
    test_match_pairs()
    test_tau()
    test_variants_and_labels()
    test_taxonomy()
    test_bdd()
    test_integration(Path(a.fase_a_dir) if a.fase_a_dir else None)
    print("\n" + "=" * 50)
    if FAILS:
        print(f"HASIL: {len(FAILS)} TEST GAGAL:", *FAILS, sep="\n  - ")
        return 1
    print("HASIL: SEMUA TEST analisis A-fix LULUS.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
