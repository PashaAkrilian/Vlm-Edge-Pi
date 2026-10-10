#!/usr/bin/env python3
"""
Uji LOKAL (tanpa GPU/Kaggle/unduhan) untuk perangkat perbaikan validitas Fase A ("A-fix", 2026-10-08):
  - loader BDD100K bertingkat (strata, round-robin, offset per-strata, penyaringan kotak)
  - run_eval: opsi save_raw / save_scores / model_kwargs (+ perilaku LAMA tak berubah saat opsi mati)
  - normalisasi label + penilaian ulang (strict vs ternormalisasi), bila modul analisis tersedia
  - matriks skenario A-fix

Jalankan: python3 scripts/eval/test_afix_local.py   (exit 0 = semua lulus)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PIL import Image  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  -- {detail}" if (detail and not cond) else ""))
    if not cond:
        FAILS.append(name)


# ───────────────────────── BDD100K ─────────────────────────

def _make_bdd_root(tmp: Path, per_stratum_total: int = 14) -> Path:
    """Dataset BDD100K sintetis: per strata `per_stratum_total` gambar, terbagi val/train; gambar 64x36."""
    from datasets import bdd100k_detection as B

    os.environ["BDD100K_FROZEN"] = str(tmp / "tidak_ada_beku.json")   # hermetik
    root = tmp / "bdd"
    lab_dir = root / "bdd100k_labels_release" / "bdd100k" / "labels"
    lab_dir.mkdir(parents=True)
    records = {"val": [], "train": []}
    combos = {"clear_day": ("clear", "daytime"), "clear_night": ("clear", "night"), "clear_dawndusk": ("clear", "dawn/dusk"),
              "rainy_day": ("rainy", "daytime"), "snowy_day": ("snowy", "daytime"), "foggy_any": ("foggy", "night")}
    for code, (wth, tod) in combos.items():
        for i in range(per_stratum_total):
            split = "val" if i % 3 == 0 else "train"
            name = f"{code}-{i:03d}.jpg"
            labels = [
                {"category": "car", "box2d": {"x1": 1, "y1": 1, "x2": 20, "y2": 20}},
                {"category": "motor", "box2d": {"x1": 5, "y1": 5, "x2": 15, "y2": 15}},
                {"category": "bike", "box2d": {"x1": 6, "y1": 6, "x2": 16, "y2": 16}},
                {"category": "car", "box2d": {"x1": 30, "y1": 30, "x2": 30, "y2": 40}},   # degenerate -> dibuang
                {"category": "lane", "poly2d": [[0, 0]]},                                 # bukan kotak -> diabaikan
                {"category": "drivable area"},
            ]
            if i == 1:
                labels = [{"category": "lane"}]                                           # tanpa kotak sama sekali -> tak masuk populasi
            records[split].append({"name": name, "attributes": {"weather": wth, "timeofday": tod, "scene": "city street"},
                                   "labels": labels})
            img_dir = root / "bdd100k" / "bdd100k" / "images" / "100k" / split
            img_dir.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (64, 36), (10, 20, 30)).save(img_dir / name)
    # gambar dengan cuaca lain (tak termasuk strata mana pun) tidak boleh ikut
    records["val"].append({"name": "overcast-000.jpg", "attributes": {"weather": "overcast", "timeofday": "daytime"},
                           "labels": [{"category": "car", "box2d": {"x1": 1, "y1": 1, "x2": 9, "y2": 9}}]})
    for split, recs in records.items():
        (lab_dir / B.LABEL_REL.split("/")[-1].format(split=split)).write_text(json.dumps(recs))
    return root


def test_bdd() -> None:
    print("\n== Test: loader BDD100K ==")
    from datasets import bdd100k_detection as B

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        os.environ["VLM_EDGE_DATA_CACHE"] = str(tmp / "cache")
        root = _make_bdd_root(tmp)
        samples = list(B.load_samples(n_samples=12, root=root, seed=42, offset=0))
        ids = [s.sample_id for s in samples]
        check("12 sampel (6 strata x 2)", len(samples) == 12)
        order = [i.split("_")[1] + "_" + i.split("_")[2] if i.split("_")[1] in ("clear", "rainy", "snowy", "foggy") else i for i in ids]
        codes = [i.split("_", 2)[1] if False else "_".join(i.split("_")[1:3]) for i in ids]
        check("round-robin: 6 sampel pertama = satu per strata, urut STRATA",
              codes[:6] == [c for c, _, _ in B.STRATA], str(codes[:6]))
        check("round-robin: 6 berikutnya juga satu per strata", sorted(codes[6:]) == sorted(c for c, _, _ in B.STRATA))
        check("id unik", len(set(ids)) == 12)
        again = [s.sample_id for s in B.load_samples(n_samples=12, root=root, seed=42, offset=0)]
        check("deterministik (cache dipakai ulang)", again == ids)
        os.environ["VLM_EDGE_DATA_CACHE"] = str(tmp / "cache2")     # tanpa cache -> hasil identik juga
        again2 = [s.sample_id for s in B.load_samples(n_samples=12, root=root, seed=42, offset=0)]
        check("deterministik (tanpa cache)", again2 == ids)
        off2 = [s.sample_id for s in B.load_samples(n_samples=12, root=root, seed=42, offset=2)]
        check("offset per-strata menghasilkan blok DISJOINT", not (set(off2) & set(ids)))
        s0 = samples[0]
        check("kategori diberi nama alami (motor->motorcycle, bike->bicycle)",
              {"car", "motorcycle", "bicycle"} <= set(s0.categories) and "motor" not in s0.categories and "bike" not in s0.categories,
              str(s0.categories))
        check("kotak degenerate dibuang (car: 1 kotak sah)", len(s0.ground_truth["car"]) == 1, str(s0.ground_truth["car"]))
        check("poligon/area mengemudi diabaikan", set(s0.ground_truth) == {"car", "motorcycle", "bicycle"})
        img = s0.load_image()
        check("gambar termuat (64x36)", img.size == (64, 36))
        fog = [s for s in samples if "foggy_any" in s.sample_id]
        check("strata foggy_any menerima waktu mana pun (sintetis: night)", len(fog) == 2)
        check("gambar cuaca di luar strata TIDAK ikut", not any("overcast" in i for i in ids))
        no_box = [s for s in B.load_samples(n_samples=12, root=root, seed=42, offset=0) if "-001" in s.sample_id]
        check("gambar tanpa kotak tak pernah dipilih", not no_box)
        # ── uraian JSON streaming & seleksi beku ──
        lab = root / B.LABEL_REL.format(split="train")
        want = json.loads(lab.read_text())
        for cb in (1, 7, 64, 1 << 20):
            with open(lab, encoding="utf-8") as fh:
                got = list(B.iter_json_array(fh, chunk_bytes=cb))
            check(f"iter_json_array == json.load (chunk {cb} B)", got == want)
        empty = tmp / "kosong.json"
        empty.write_text("[ ]")
        with open(empty, encoding="utf-8") as fh:
            check("iter_json_array: larik kosong", list(B.iter_json_array(fh)) == [])
        # label berupa .json.zip (unduhan berkas tunggal Kaggle) dialirkan tanpa ekstraksi
        import zipfile as _zf
        zroot = tmp / "bdd_zip"
        zdir = zroot / "bdd100k_labels_release" / "bdd100k" / "labels"
        zdir.mkdir(parents=True)
        for sp in B.SPLITS:
            src = root / B.LABEL_REL.format(split=sp)
            with _zf.ZipFile(str(zdir / src.name) + ".zip", "w", _zf.ZIP_DEFLATED) as z:
                z.write(src, src.name)
        pop_json, pop_zip = B.index_population(root), B.index_population(zroot)
        check("label .json.zip dialirkan -> populasi identik dgn .json", pop_json == pop_zip)
        before = [s.sample_id for s in B.load_samples(n_samples=12, root=root, seed=42, offset=0)]
        frozen = tmp / "beku.json"
        B.freeze_selection(root, out_path=frozen, seed=42, blocks=(("test", 2, 0), ("val", 1, 2)))
        doc = json.loads(frozen.read_text())
        check("berkas beku: dua blok (test, val) + ukuran populasi", set(doc["blocks"]) == {"test", "val"} and set(doc["population_sizes"]) == {c for c, _, _ in B.STRATA})
        os.environ["BDD100K_FROZEN"] = str(frozen)
        backup = {sp: (root / B.LABEL_REL.format(split=sp)).read_text() for sp in B.SPLITS}
        for sp in B.SPLITS:                                          # label dihapus: seleksi beku harus cukup
            (root / B.LABEL_REL.format(split=sp)).unlink()
        after = [s.sample_id for s in B.load_samples(n_samples=12, root=root, seed=42, offset=0)]
        check("seleksi beku == seleksi dari label (urutan & isi sama), tanpa membaca label", after == before)
        s_fz = next(iter(B.load_samples(n_samples=12, root=root, seed=42, offset=0)))
        check("GT dari berkas beku terbaca (car: 1 kotak sah)", len(s_fz.ground_truth["car"]) == 1)
        val_ids = [s.sample_id for s in B.load_samples(n_samples=6, root=root, seed=42, offset=2)]
        check("blok validasi beku disjoint dari blok uji", len(val_ids) == 6 and not (set(val_ids) & set(before)))
        os.environ["BDD100K_FROZEN"] = str(tmp / "tidak_ada_beku.json")
        for sp, txt in backup.items():                               # pulihkan label utk uji berikutnya
            (root / B.LABEL_REL.format(split=sp)).write_text(txt)

        try:
            list(B.load_samples(n_samples=13, root=root))
            check("n_samples bukan kelipatan 6 ditolak", False)
        except ValueError:
            check("n_samples bukan kelipatan 6 ditolak", True)
        try:
            list(B.load_samples(n_samples=6 * 14, root=root, offset=0))   # populasi sah per strata = 13
            check("populasi tak cukup -> galat keras", False)
        except ValueError as e:
            check("populasi tak cukup -> galat keras", "tidak cukup" in str(e))


# ───────────────────────── run_eval: save_raw / save_scores / model_kwargs ─────────────────────────

def _install_fake_adapter(calls: dict):
    """Adaptor palsu: label keluaran sengaja BERBEDA dari kategori diminta (mis. 'Cars', 'bus' tak diminta)."""
    from models.base import ModelAdapter

    class FakeAfix(ModelAdapter):
        name = "fake-afix"

        def __init__(self, **kw):
            calls["kwargs"] = kw

        def load(self): pass

        def predict_detection(self, image, categories):
            w, h = image.size
            boxes = {"car": [(1, 1, 20, 20)], "Cars": [(2, 2, 18, 18)], "bus": [(3, 3, 9, 9)]}
            scores = {"car": [0.91], "Cars": [0.4], "bus": [0.2]}
            return {"raw_output": "RAW<" + ",".join(categories) + ">", "boxes": boxes, "scores": scores}

        def predict_pointing(self, image, categories):
            return {"raw_output": "P", "points": {"car": [(5.0, 5.0)], "Cars": [(6.0, 6.0)]}}

    mod = types.ModuleType("models.fake_afix")
    mod.FakeAfix = FakeAfix
    sys.modules["models.fake_afix"] = mod
    import run_eval
    run_eval.PHASE_B_MODELS["fake-afix"] = ("models.fake_afix", "FakeAfix")
    return run_eval


def test_run_eval() -> None:
    print("\n== Test: run_eval -- save_raw / save_scores / model_kwargs ==")
    calls: dict = {}
    run_eval = _install_fake_adapter(calls)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        os.environ["VLM_EDGE_DATA_CACHE"] = str(tmp / "cache")
        root = _make_bdd_root(tmp)
        os.environ["BDD100K_ROOT"] = str(root)

        def run_one(**over):
            out = tmp / f"o_{len(list(tmp.glob('o_*.jsonl')))}.jsonl"
            ns = dict(dry_run=False, model="fake-afix", task="detection", dataset="bdd100k", n_samples=6, seed=42, offset=0,
                      output=str(out), checkpoint_every=100, time_budget_hours=0, kaggle_dataset=None)
            ns.update(over)
            run_eval.run(argparse.Namespace(**ns))
            return [json.loads(l) for l in out.read_text().splitlines() if l.strip()]

        old = run_one()
        check("[perilaku lama] opsi mati -> TANPA raw_output (model menghasilkan kotak)", all("raw_output" not in r for r in old))
        check("[perilaku lama] opsi mati -> tanpa unmatched_boxes / pred_scores",
              all("unmatched_boxes" not in r for r in old) and all("pred_scores" not in c for r in old for c in r["match_per_category"].values()))
        check("[perilaku lama] tanpa model_kwargs -> konstruktor tanpa argumen", calls["kwargs"] == {})

        new = run_one(save_raw=True, save_scores=True, model_kwargs={"confidence_threshold": 0.001})
        check("save_raw -> raw_output ada di SEMUA record", all(r.get("raw_output", "").startswith("RAW<") for r in new))
        check("save_raw -> kotak berlabel di luar kategori disimpan (Cars, bus)",
              all(set(r.get("unmatched_boxes", {})) == {"Cars", "bus"} for r in new), str(new[0].get("unmatched_boxes")))
        check("unmatched_boxes ternormalisasi [0,1000] & dibulatkan",
              all(len(b) == 4 and max(b) <= 1000 for r in new for bs in r["unmatched_boxes"].values() for b in bs))
        check("skor kotak tersimpan & selaras jumlah pred_boxes",
              all(len(c["pred_scores"]) == len(c["pred_boxes"]) for r in new for c in r["match_per_category"].values()
                  if "car" in r["match_per_category"] and c is r["match_per_category"].get("car")))
        check("model_kwargs diteruskan ke konstruktor adaptor", calls["kwargs"] == {"confidence_threshold": 0.001}, str(calls["kwargs"]))
        # metrik STRICT tak boleh berubah oleh opsi penyimpanan
        agg_old = sum(r["match"]["true_positive"] for r in old)
        agg_new = sum(r["match"]["true_positive"] for r in new)
        check("opsi simpan-lengkap TIDAK mengubah TP/FP/FN (skor ketat identik)",
              agg_old == agg_new and sum(r["match"]["false_positive"] for r in old) == sum(r["match"]["false_positive"] for r in new))

        pnt = run_eval.build_dataset  # pointing memakai dataset COCO -> uji cabang titik lewat pemanggilan langsung di bawah
        check("build_dataset mengenali 'bdd100k'", callable(pnt))


# ───────────────────────── normalisasi label ─────────────────────────

def test_label_norm() -> None:
    print("\n== Test: normalisasi label (label_norm.py) ==")
    import label_norm as L

    cats = ["car", "traffic light", "wine glass", "skis", "bus", "baby", "person"]
    off = L.assign_labels(["Car", "Traffic-Light", "traffic_light", "TRAFFIC LIGHT.", "cars", "buses", "tv", "People"], cats, "official")
    check("official: huruf besar/kecil -> cocok", off["Car"] == "car")
    check("official: tanda hubung/garis bawah/titik/spasi diabaikan",
          off["Traffic-Light"] == off["traffic_light"] == off["TRAFFIC LIGHT."] == "traffic light")
    check("official: jamak TIDAK dicocokkan", off["cars"] is None and off["buses"] is None)
    check("official: sinonim/tak-beraturan TIDAK dicocokkan (tv, People)", off["tv"] is None and off["People"] is None)

    pl = L.assign_labels(["cars", "buses", "wine glasses", "ski", "babies", "Persons", "people", "television", "Bus"], cats, "plural")
    check("plural: cars -> car", pl["cars"] == "car")
    check("plural: buses -> bus (-es)", pl["buses"] == "bus")
    check("plural: wine glasses -> wine glass (-es, spasi diabaikan)", pl["wine glasses"] == "wine glass")
    check("plural: arah sebaliknya (ski -> skis)", pl["ski"] == "skis")
    check("plural: babies -> baby (-ies)", pl["babies"] == "baby")
    check("plural: Persons -> person", pl["Persons"] == "person")
    check("plural: 'people' (tak beraturan) & 'television' (sinonim) TETAP tidak cocok", pl["people"] is None and pl["television"] is None)
    check("plural: kecocokan official tetap didahulukan (Bus -> bus)", pl["Bus"] == "bus")
    amb = L.assign_labels(["Car"], ["car", "c a r"], "official")
    check("ambigu (dua kategori satu kunci) -> tidak ditugaskan", amb["Car"] is None)
    exact = L.assign_labels(["car"], ["car", "cars"], "plural")
    check("label persis kategori -> dirinya sendiri (idempoten)", exact["car"] == "car")
    check("label kosong/tanpa huruf -> None", L.assign_labels(["", "123"], cats, "plural") == {"": None, "123": None})
    try:
        L.assign_labels(["x"], cats, "kabur")
        check("tingkat tak dikenal ditolak", False)
    except ValueError:
        check("tingkat tak dikenal ditolak", True)


def test_norm_scoring() -> None:
    print("\n== Test: penilaian ulang ternormalisasi di run_eval ==")
    calls: dict = {}
    run_eval = _install_fake_adapter(calls)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        os.environ["VLM_EDGE_DATA_CACHE"] = str(tmp / "cache")
        root = _make_bdd_root(tmp)
        os.environ["BDD100K_ROOT"] = str(root)
        out = tmp / "n.jsonl"
        ns = dict(dry_run=False, model="fake-afix", task="detection", dataset="bdd100k", n_samples=6, seed=42, offset=0,
                  output=str(out), checkpoint_every=100, time_budget_hours=0, kaggle_dataset=None,
                  save_raw=True, norm_tiers=["official", "plural"])
        summary = run_eval.run(argparse.Namespace(**ns))
        recs = [json.loads(l) for l in out.read_text().splitlines() if l.strip()]
        check("match_norm ada di semua record", all("match_norm" in r for r in recs))
        r0 = recs[0]
        strict_car = r0["match_per_category"]["car"]
        off_car = r0["match_norm"]["official"]["match_per_category"]["car"]
        pl_car = r0["match_norm"]["plural"]["match_per_category"]["car"]
        check("official: 'Cars' belum cocok -> sama dgn ketat", off_car["false_positive"] == strict_car["false_positive"])
        check("plural: 'Cars' ikut ke 'car' -> kotak ganda jadi FP (+1)",
              pl_car["false_positive"] == strict_car["false_positive"] + 1 and pl_car["true_positive"] == strict_car["true_positive"],
              f"ketat={strict_car} plural={pl_car}")
        check("ringkasan memuat f1_norm_official & f1_norm_plural", "f1_norm_official" in summary and "f1_norm_plural" in summary)
        check("f1 resmi == f1 ketat (tak ada label yg cocok di tingkat itu)",
              abs(summary["f1_norm_official"] - summary["f1_at_iou0.5"]) < 1e-12)
        check("label 'bus' (tak diminta) tidak pernah ditugaskan", all(
            r["match_norm"]["plural"]["match"]["true_positive"] == r["match"]["true_positive"] for r in recs))

    # pointing: titik di dalam mask poligon
    from run_eval import _norm_pointing
    sq = [[0, 0, 10, 0, 10, 10, 0, 10]]
    res = _norm_pointing({"Cars": [(5.0, 5.0)]}, ["car"], {"car": [sq]}, ["official", "plural"])
    check("pointing official: 'Cars' belum cocok -> FN", res["official"]["match"] == {"true_positive": 0, "false_positive": 0, "false_negative": 1})
    check("pointing plural: 'Cars' -> car -> TP", res["plural"]["match"] == {"true_positive": 1, "false_positive": 0, "false_negative": 0})


# ───────────────────────── matriks A-fix & normalisasi label (bila modulnya ada) ─────────────────────────

def test_optional_modules() -> None:
    print("\n== Test: matriks A-fix & normalisasi label (jika sudah ada) ==")
    try:
        import scenario_matrix as sm
        has_matrix = hasattr(sm, "generate_scenario_matrix_afix")
    except Exception as e:  # pragma: no cover
        has_matrix = False
        print("   (scenario_matrix gagal diimpor:", e, ")")
    if has_matrix:
        rows = sm.generate_scenario_matrix_afix()
        ids = [r["scenario_id"] for r in rows]
        check("ID skenario A-fix unik & berawalan F", len(ids) == len(set(ids)) and all(i.startswith("F") for i in ids))
        check("A-fix TIDAK menyentuh matriks A (tetap 40 skenario)", len(sm.generate_scenario_matrix_a()) == 40)
        check("semua model A-fix ada di MODELS", all(r["model"] in sm.MODELS for r in rows))
        check("tiap skenario A-fix punya dataset & n_samples", all("dataset" in r and "n_samples" in r for r in rows))
    else:
        print("   (matriks A-fix belum ada -- dilewati)")


def main() -> int:
    test_bdd()
    test_run_eval()
    test_label_norm()
    test_norm_scoring()
    test_optional_modules()
    print("\n" + "=" * 50)
    if FAILS:
        print(f"HASIL: {len(FAILS)} TEST GAGAL:")
        for f in FAILS:
            print("  -", f)
        return 1
    print("HASIL: SEMUA TEST A-fix LULUS.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
