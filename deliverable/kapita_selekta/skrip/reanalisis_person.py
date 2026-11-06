#!/usr/bin/env python3
"""Reanalisis OFFLINE evaluasi person di Jetson Nano (tanpa GPU, tanpa perangkat).

Memakai ulang berkas hasil per gambar yang sudah terbit (`data/per_sample_4096.jsonl`) dan TIDAK mengubah
angka resmi. Semua hasil di sini adalah analisis sekunder (pasca-hoc) dan harus diberi label itu di naskah.

Yang dihitung:
  1. Reproduksi angka resmi (assert) -> skrip berhenti bila tidak cocok dengan naskah.
  2. CI 95% bootstrap (resampling gambar, B=10.000, seed 42) untuk P/R/F1 mikro, F1 per gambar, latensi.
  3. Kepekaan terhadap ambang IoU (0,5 ... 0,9 dan rata-rata 0,5:0,05:0,95).
  4. Kepekaan terhadap penyaringan keluaran: buang duplikat persis, NMS (prioritas = urutan generasi,
     tanpa skor), batas jumlah kotak.
  5. Pencocokan sadar-crowd ala COCO: prediksi tak cocok yang tumpang-tindih dengan wilayah iscrowd
     (IoA >= 0,5) diabaikan, bukan FP. Kotak crowd diambil dari rekaman Fase 0 (berisi SEMUA anotasi orang);
     skrip memverifikasi bahwa tiap GT non-crowd Jetson cocok dengan satu kotak Fase 0 (toleransi 1,5 px).
  6. Rasio jumlah prediksi / GT versus F1, anatomi tiga keluaran degenerat, dan dekomposisi latensi.

Pakai:  python3 deliverable/kapita_selekta/skrip/reanalisis_person.py   (menulis data/reanalisis_person.json)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
FASE0 = HERE.parents[2] / "scripts/eval/results/fase0-v15-maxtok4096-coco-full-20260910.jsonl"  # di luar git (scripts/eval/results/ diabaikan)
META = DATA / "coco_meta_300.json"  # ukuran gambar + wilayah crowd 300 gambar, diturunkan sekali dari FASE0 agar analisis dapat direproduksi tanpanya
B, SEED, THR = 10_000, 42, 0.5
BOX_RE = re.compile(r"<\d+><\d+><\d+><\d+>")


# ───────────────────────── pencocokan (salinan logika eval_person_jetson.match) ─────────────────────────
def iou(a, b):
    ix0, iy0, ix1, iy1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def ioa(p, c):  # intersection over area prediksi (aturan COCO untuk wilayah crowd)
    ix0, iy0, ix1, iy1 = max(p[0], c[0]), max(p[1], c[1]), min(p[2], c[2]), min(p[3], c[3])
    a = (p[2] - p[0]) * (p[3] - p[1])
    return max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0) / a if a > 0 else 0.0


def match(preds, gts, thr=THR):
    """Serakah menurut urutan prediksi. Mengembalikan (tp, fp, fn, himpunan indeks prediksi yang cocok)."""
    used, hit = set(), set()
    for i, p in enumerate(preds):
        best, bj = 0.0, -1
        for j, g in enumerate(gts):
            if j not in used:
                v = iou(p, g)
                if v > best:
                    best, bj = v, j
        if bj >= 0 and best >= thr:
            used.add(bj)
            hit.add(i)
    return len(hit), len(preds) - len(hit), len(gts) - len(hit), hit


def dedupe(preds):
    seen, out = set(), []
    for p in preds:
        k = tuple(round(v, 1) for v in p)
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def nms(preds, thr):
    keep = []
    for p in preds:
        if all(iou(p, k) < thr for k in keep):
            keep.append(p)
    return keep


# ───────────────────────── metrik & bootstrap ─────────────────────────
def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0.0)


def img_f1(tp, fp, fn):
    return 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 1.0


def boot_prf(tp, fp, fn, rng):
    n = len(tp)
    idx = rng.integers(0, n, (B, n))
    T, P, N = tp[idx].sum(1), fp[idx].sum(1), fn[idx].sum(1)
    prec, rec, f1 = T / np.maximum(T + P, 1), T / np.maximum(T + N, 1), 2 * T / np.maximum(2 * T + P + N, 1)
    q = lambda v: [round(float(x), 6) for x in np.percentile(v, [2.5, 97.5])]
    return {"P": q(prec), "R": q(rec), "F1": q(f1)}


def summarize(tp, fp, fn, rng=None, with_ci=True):
    rng = np.random.default_rng(SEED)  # seed tetap per panggilan: besaran sama -> CI sama di mana pun muncul
    t, p, n = int(tp.sum()), int(fp.sum()), int(fn.sum())
    P, R, F = prf(t, p, n)
    out = {"n": len(tp), "TP": t, "FP": p, "FN": n, "P": round(P, 4), "R": round(R, 4), "F1": round(F, 4),
           "F1_per_gambar": round(float(np.mean([img_f1(a, b, c) for a, b, c in zip(tp, fp, fn)])), 4)}
    if with_ci:
        out["ci95"] = boot_prf(tp, fp, fn, rng)
    return out


def evaluate(rows, transform=None, crowd=None, thr=THR):
    tp, fp, fn, ign = [], [], [], 0
    for r in rows:
        preds = [tuple(b) for b in r["pred_boxes"]]
        if transform:
            preds = transform(preds)
        gts = [tuple(b) for b in r["gt_boxes"]]
        t, f, n, hit = match(preds, gts, thr)
        if crowd is not None and crowd.get(r["image_id"]):
            keep = [i for i in range(len(preds)) if i in hit or not any(ioa(preds[i], c) >= 0.5 for c in crowd[r["image_id"]])]
            ign += len(preds) - len(keep)
            f = len(keep) - t
        tp.append(t), fp.append(f), fn.append(n)
    return np.array(tp), np.array(fp), np.array(fn), ign


def load_f0():
    f0 = {}
    for line in open(FASE0):
        r = json.loads(line)
        p = r["match_per_category"].get("person")
        if p:
            f0[int(r["sample_id"].split("_")[-1])] = (r["image_size"], p["gt_boxes"])
    return f0


def crowd_boxes(rows, f0):
    """Wilayah iscrowd per gambar = kotak Fase 0 yang tidak cocok dengan GT non-crowd Jetson (diverifikasi)."""
    out, n_with = {}, 0
    for r in rows:
        (W, H), g0 = f0[r["image_id"]]
        # Fase 0 menyimpan (y0, x0, y1, x1) dinormalisasi ke 0-1000 (terverifikasi pada sampel).
        px = [(a[1] * W / 1000, a[0] * H / 1000, a[3] * W / 1000, a[2] * H / 1000) for a in g0]
        used = set()
        for g in r["gt_boxes"]:
            j = next((k for k, c in enumerate(px) if k not in used and max(abs(c[i] - g[i]) for i in range(4)) <= 1.5), None)
            assert j is not None, f"GT Jetson tak cocok dengan Fase 0 pada gambar {r['image_id']}"
            used.add(j)
        out[r["image_id"]] = [px[k] for k in range(len(px)) if k not in used]
        n_with += bool(out[r["image_id"]])
    return out, n_with


def load_meta(rows):
    """(ukuran gambar, wilayah crowd piksel) per image_id. Memakai coco_meta_300.json bila ada; bila tidak, membangunnya dari rekaman
    Fase 0 (dengan pemeriksaan kecocokan GT) lalu menyimpannya."""
    if META.exists():
        m = json.load(open(META))
        return ({int(k): tuple(v) for k, v in m["image_size"].items()},
                {int(k): [tuple(b) for b in v] for k, v in m["crowd_regions_px"].items()})
    f0 = load_f0()
    crowd, _ = crowd_boxes(rows, f0)
    size = {r["image_id"]: tuple(f0[r["image_id"]][0]) for r in rows}
    META.write_text(json.dumps({
        "keterangan": "Diturunkan dari rekaman Fase 0 (scripts/eval/results/fase0-v15-maxtok4096-coco-full-20260910.jsonl, tidak ada di git): "
                      "image_size = [lebar, tinggi] piksel; crowd_regions_px = kotak iscrowd person [x0,y0,x1,y1] piksel (kotak Fase 0 yang tidak "
                      "cocok dengan GT non-crowd run Jetson, toleransi 1,5 px, diverifikasi untuk 300 gambar).",
        "image_size": {str(k): list(v) for k, v in size.items()},
        "crowd_regions_px": {str(k): [[round(x, 2) for x in b] for b in v] for k, v in crowd.items() if v}}, indent=0))
    return load_meta(rows)


def vis_tokens(W, H):  # token visual Qwen2.5-VL setelah penggabungan 2x2 (gambar COCO jauh di bawah MAX_PIXELS)
    return (max(28, round(H / 28) * 28) // 28) * (max(28, round(W / 28) * 28) // 28)


def main():
    rows = [json.loads(l) for l in open(DATA / "per_sample_4096.jsonl")]
    rng = np.random.default_rng(SEED)
    deg = [r for r in rows if r["n_pred"] >= 300]
    assert len(deg) == 3 and len(rows) == 300 and not any(r["error"] for r in rows)
    clean = [r for r in rows if r["n_pred"] < 300]
    size, crowd = load_meta(rows)
    res = {"B": B, "seed": SEED, "degenerate_ids": [r["image_id"] for r in deg]}

    # 1. reproduksi angka resmi --------------------------------------------------------------
    for name, sub in (("semua", rows), ("tanpa3", clean)):
        s = summarize(*evaluate(sub)[:3], rng)
        res.setdefault("resmi", {})[name] = s
    a, c = res["resmi"]["semua"], res["resmi"]["tanpa3"]
    assert (a["TP"], a["FP"], a["FN"]) == (842, 1418, 438) and (c["TP"], c["FP"], c["FN"]) == (841, 379, 400), "tak cocok naskah"
    assert (a["P"], a["R"], a["F1"]) == (0.373, 0.658, 0.476) or round(a["F1"], 3) == 0.476
    assert round(a["F1_per_gambar"], 3) == 0.810 and round(c["F1_per_gambar"], 3) == 0.818, (a["F1_per_gambar"], c["F1_per_gambar"])

    # 2. latensi -----------------------------------------------------------------------------
    lat = np.array([r["latency_s"] for r in rows])
    first = np.array([r["attempts"] == 1 for r in rows])
    ci = lambda v, f: [round(float(x), 1) for x in np.percentile([f(v[np.random.default_rng(SEED + k).integers(0, len(v), len(v))]) for k in range(2000)], [2.5, 97.5])]
    stat = lambda v: {"n": len(v), "median": round(float(np.median(v)), 1), "mean": round(float(v.mean()), 1),
                      "p95": round(float(np.percentile(v, 95)), 1), "max": round(float(v.max()), 1)}
    clean_mask = np.array([r["n_pred"] < 300 for r in rows])
    res["latensi"] = {
        "median": round(float(np.median(lat)), 1), "median_ci95": ci(lat, np.median),
        "mean": round(float(lat.mean()), 1), "p95": round(float(np.percentile(lat, 95)), 1), "max": round(float(lat.max()), 1),
        "n_attempts2": int((~first).sum()),
        "semua": stat(lat), "tanpa3": stat(lat[clean_mask]), "satu_percobaan": stat(lat[first]),
        "dua_percobaan_latensi": sorted(round(float(x), 1) for x in lat[~first]),
    }
    # Regresi hanya pada gambar bersih dan satu percobaan: tiga keluaran loop (331-356 kotak) bukan titik pengungkit, dan
    # latensi dua gambar dengan percobaan-ulang mencakup percobaan yang dibuang.
    n_pred = np.array([r["n_pred"] for r in rows], float)
    m = first & clean_mask
    b1, b0 = np.polyfit(n_pred[m], lat[m], 1)
    r2 = 1 - np.var(lat[m] - (b0 + b1 * n_pred[m])) / np.var(lat[m])

    def ranks(v):  # peringkat rata-rata untuk nilai kembar (tanpa scipy)
        u, inv, cnt = np.unique(v, return_inverse=True, return_counts=True)
        return (np.cumsum(cnt) - (cnt - 1) / 2.0)[inv]
    rho = float(np.corrcoef(ranks(n_pred[m]), ranks(lat[m]))[0, 1])
    res["latensi"]["regresi_vs_n_pred"] = {"n": int(m.sum()), "maks_n_pred": int(n_pred[m].max()), "intersep_s": round(float(b0), 1),
                                          "kemiringan_s_per_kotak": round(float(b1), 2), "R2": round(float(r2), 3), "spearman_rho": round(rho, 3)}
    vt = np.array([vis_tokens(*size[r["image_id"]]) for r in rows], float)
    X = np.column_stack([np.ones(int(m.sum())), n_pred[m], vt[m]])
    coef = np.linalg.lstsq(X, lat[m], rcond=None)[0]
    res["latensi"]["regresi_dengan_token_visual"] = {"intersep_s": round(float(coef[0]), 1), "s_per_kotak": round(float(coef[1]), 2),
                                                    "s_per_token_visual": round(float(coef[2]), 2),
                                                    "R2": round(float(1 - np.var(lat[m] - X @ coef) / np.var(lat[m])), 3)}
    n_gt_arr = np.array([r["n_gt"] for r in rows])
    res["latensi"]["median_per_kelompok_n_gt"] = {}
    for nm, lo, hi in (("1", 1, 1), ("2-4", 2, 4), ("5-9", 5, 9), ("10-12", 10, 12), (">=13", 13, 99)):
        sel = m & (n_gt_arr >= lo) & (n_gt_arr <= hi)
        res["latensi"]["median_per_kelompok_n_gt"][nm] = {"n": int(sel.sum()), "median_s": round(float(np.median(lat[sel])), 1)}
    loop1 = [r for r in deg if r["attempts"] == 1][0]
    res["latensi"]["loop_satu_percobaan_s_per_kotak"] = round(loop1["latency_s"] / loop1["n_pred"], 2)

    # 3. ambang IoU --------------------------------------------------------------------------
    grid = [0.5, 0.6, 0.7, 0.75, 0.8, 0.9]
    res["iou"] = {}
    for name, sub in (("semua", rows), ("tanpa3", clean)):
        f = {str(t): round(prf(*[int(x.sum()) for x in evaluate(sub, thr=t)[:3]])[2], 4) for t in grid}
        f["rata_0.5:0.95"] = round(float(np.mean([prf(*[int(x.sum()) for x in evaluate(sub, thr=t)[:3]])[2] for t in np.arange(0.5, 0.96, 0.05)])), 4)
        res["iou"][name] = f

    # 4. penyaringan keluaran (pasca-hoc) ------------------------------------------------------
    variants = {"resmi": None, "buang_duplikat_persis": dedupe, "nms_0.7": lambda p: nms(p, 0.7), "nms_0.5": lambda p: nms(p, 0.5),
                "batas_20_kotak": lambda p: p[:20], "batas_50_kotak": lambda p: p[:50]}
    res["penyaringan"] = {}
    for vn, fn_ in variants.items():
        res["penyaringan"][vn] = {nm: summarize(*evaluate(sub, fn_)[:3], rng) for nm, sub in (("semua", rows), ("tanpa3", clean))}
    base_tp = res["penyaringan"]["resmi"]["semua"]["TP"]
    for vn in variants:
        res["penyaringan"][vn]["TP_hilang_semua"] = base_tp - res["penyaringan"][vn]["semua"]["TP"]

    # 5. sadar-crowd -------------------------------------------------------------------------
    crowd = {r["image_id"]: crowd.get(r["image_id"], []) for r in rows}
    n_with = sum(bool(v) for v in crowd.values())
    res["crowd"] = {"gambar_dengan_wilayah_crowd": n_with}
    for nm, sub in (("semua", rows), ("tanpa3", clean)):
        tp, fp, fn, ign = evaluate(sub, crowd=crowd)
        s = summarize(tp, fp, fn, rng)
        s["prediksi_diabaikan"] = ign
        res["crowd"][nm] = s
    ids_c = {i for i, v in crowd.items() if v}
    res["crowd"]["F1_per_gambar_dengan_crowd"] = round(float(np.mean([img_f1(r["tp"], r["fp"], r["fn"]) for r in rows if r["image_id"] in ids_c])), 4)
    res["crowd"]["F1_per_gambar_tanpa_crowd"] = round(float(np.mean([img_f1(r["tp"], r["fp"], r["fn"]) for r in rows if r["image_id"] not in ids_c])), 4)
    res["crowd"]["gambar_13_gt_dengan_crowd"] = sum(1 for r in rows if r["n_gt"] == 13 and r["image_id"] in ids_c)
    res["crowd"]["gambar_13_gt"] = sum(1 for r in rows if r["n_gt"] == 13)

    # 6. rasio prediksi/GT, anatomi degenerat -------------------------------------------------
    bins = [("<=1", 0, 1.0), ("(1,1.5]", 1.0, 1.5), ("(1.5,3]", 1.5, 3), ("(3,10]", 3, 10), (">10", 10, 1e9)]
    res["rasio"] = []
    for nm, lo, hi in bins:
        sel = [r for r in rows if (lo < r["n_pred"] / r["n_gt"] <= hi) or (nm == "<=1" and r["n_pred"] / r["n_gt"] <= 1.0)]
        if sel:
            res["rasio"].append({"rasio": nm, "n": len(sel), "F1_per_gambar": round(float(np.mean([img_f1(r["tp"], r["fp"], r["fn"]) for r in sel])), 3),
                                 "latensi_median": round(float(np.median([r["latency_s"] for r in sel])), 1)})
    res["degenerat"] = [{"image_id": r["image_id"], "n_pred": r["n_pred"], "n_unik": len({tuple(round(v, 1) for v in b) for b in r["pred_boxes"]}),
                         "selesai_im_end": r["raw"].rstrip().endswith("<|im_end|>"), "latensi_s": r["latency_s"], "percobaan": r["attempts"],
                         "kotak_regex_sama_n_pred": len(BOX_RE.findall(r["raw"])) == r["n_pred"],
                         # 2048 - token visual - 5*kotak (1 token per koordinat + 1 koma): ~konstan => generasi berhenti di batas konteks, bukan max_tokens
                         "residu_konteks": 2048 - vis_tokens(*size[r["image_id"]]) - 5 * r["n_pred"]} for r in deg]
    res["keluaran_selesai_im_end"] = sum(r["raw"].rstrip().endswith("<|im_end|>") for r in rows)
    res["jumlah_gt_maks"] = max(r["n_gt"] for r in rows)
    res["distribusi_gt"] = {str(k): sum(1 for r in rows if r["n_gt"] == k) for k in range(1, res["jumlah_gt_maks"] + 1)}

    (DATA / "reanalisis_person.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: res[k] for k in ("resmi", "latensi", "iou", "crowd", "rasio", "degenerat")}, indent=1, ensure_ascii=False)[:9000])
    for vn, v in res["penyaringan"].items():
        a, c = v["semua"], v["tanpa3"]
        print(f"{vn:24s} semua P/R/F1 {a['P']:.3f}/{a['R']:.3f}/{a['F1']:.3f} CI_F1 {a['ci95']['F1']}  tanpa3 {c['P']:.3f}/{c['R']:.3f}/{c['F1']:.3f}  TP hilang {v['TP_hilang_semua']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
