#!/usr/bin/env python3
"""
Self-test harness -- jalan 100% lokal, TANPA GPU, TANPA Kaggle, TANPA download
apapun. Tujuannya membuktikan logika checkpoint/resume & metrics BENAR sebelum
harness ini dipakai untuk membakar kuota GPU/TPU Kaggle sungguhan (prinsip yang
sama dengan "wajib simulasi lokal sebelum beli Pi fisik" di .agent/MEMORY.md, diterapkan
ke kode).

Jalankan: python3 scripts/eval/test_harness_local.py
Keluar exit code 0 kalau semua PASS, exit code 1 kalau ada yang FAIL.
"""

from __future__ import annotations

import json
import shutil
import time
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checkpoint import ResumableCheckpoint  # noqa: E402
from metrics import (  # noqa: E402
    ParseFailure,
    box_iou,
    match_points,
    match_predictions,
    normalize_box,
    point_in_mask,
    point_in_polygon,
)
from models.kaggle_cache import cache_handle  # noqa: E402
from models.internvl2 import _parse_internvl_boxes, _parse_internvl_points  # noqa: E402
from models.locate_anything import _parse_boxes as _parse_locateanything_boxes  # noqa: E402
from models.locate_anything import _parse_points as _parse_locateanything_points  # noqa: E402
import scenario_matrix  # noqa: E402
from scenario_matrix import (  # noqa: E402
    generate_scenario_matrix_a,
    generate_scenario_matrix_b,
    generate_scenario_matrix_c,
    generate_scenario_matrix_d,
)
from degradation import apply_degradation  # noqa: E402
import run_eval  # noqa: E402

_failures: list[str] = []
tmpdir_ocr: Path  # di-set di main() -- dipakai test_ocr_infrastructure()


def check(label: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"  [{status}] {label}" + (f" -- {detail}" if detail and not condition else ""))
    if not condition:
        _failures.append(label)


def test_kaggle_cache_handle() -> None:
    print("\n== Test: kaggle_cache.cache_handle (logika, TANPA network) ==")
    handle = cache_handle("rex-omni-3b")
    check(
        "format handle == <username>/rex-omni-3b/transformers/default",
        handle.endswith("/rex-omni-3b/transformers/default") and "/" in handle,
        handle,
    )
    print(f"  (handle yang dihasilkan: {handle})")


def test_normalize_box() -> None:
    print("\n== Test: normalize_box ==")
    # Box penuh 1 gambar -> harus jadi (0,0,1000,1000)
    box = normalize_box((0, 0, 100, 100), image_width=100, image_height=100, src_format="xyxy_abs")
    check("full-image box -> (0,0,1000,1000)", box == (0.0, 0.0, 1000.0, 1000.0), str(box))

    # Box di luar batas (model kadang keluar sedikit negatif/lebih dari ukuran) -> clamp
    box2 = normalize_box((-5, -5, 105, 105), image_width=100, image_height=100, src_format="xyxy_abs")
    check("box di luar batas ter-clamp ke [0,1000]", box2 == (0.0, 0.0, 1000.0, 1000.0), str(box2))

    # Box degenerate (x1<=x0) harus raise ParseFailure, bukan silently salah
    raised = False
    try:
        normalize_box((50, 50, 40, 40), image_width=100, image_height=100, src_format="xyxy_abs")
    except ParseFailure:
        raised = True
    check("box degenerate -> ParseFailure", raised)


def test_box_iou() -> None:
    print("\n== Test: box_iou ==")
    identical = box_iou((0, 0, 100, 100), (0, 0, 100, 100))
    check("IoU box identik == 1.0", abs(identical - 1.0) < 1e-9, str(identical))

    no_overlap = box_iou((0, 0, 10, 10), (50, 50, 60, 60))
    check("IoU tanpa overlap == 0.0", no_overlap == 0.0, str(no_overlap))

    # Overlap separuh: box A (0,0,10,10), box B (0,0,10,5) -> intersection 10x5=50,
    # union = 100 + 50 - 50 = 100 -> IoU = 0.5
    half = box_iou((0, 0, 10, 10), (0, 0, 5, 10))
    check("IoU overlap separuh == 0.5", abs(half - 0.5) < 1e-9, str(half))


def test_match_predictions() -> None:
    print("\n== Test: match_predictions ==")
    gt = [(0, 0, 10, 10), (20, 20, 30, 30)]

    # Prediksi sempurna -> TP=2, FP=0, FN=0
    perfect = match_predictions(list(gt), gt, iou_threshold=0.5)
    check(
        "prediksi sempurna -> TP=2,FP=0,FN=0",
        (perfect.true_positive, perfect.false_positive, perfect.false_negative) == (2, 0, 0),
        f"got {perfect.true_positive},{perfect.false_positive},{perfect.false_negative}",
    )
    check("F1 prediksi sempurna == 1.0", abs(perfect.f1 - 1.0) < 1e-9)

    # Tidak ada prediksi sama sekali -> semua GT jadi FN
    empty = match_predictions([], gt, iou_threshold=0.5)
    check(
        "tanpa prediksi -> FN=len(gt)",
        empty.false_negative == len(gt) and empty.true_positive == 0,
    )

    # Prediksi meleset total -> FP untuk tiap prediksi, FN untuk tiap GT (tidak ada match)
    wrong = match_predictions([(500, 500, 510, 510)], gt, iou_threshold=0.5)
    check(
        "prediksi meleset -> FP=1,FN=2,TP=0",
        (wrong.true_positive, wrong.false_positive, wrong.false_negative) == (0, 1, 2),
    )

    # Parse failure harus dihitung sebagai FP tambahan
    with_pf = match_predictions(list(gt), gt, iou_threshold=0.5, n_parse_failures=3)
    check("parse_failures masuk sebagai FP tambahan", with_pf.false_positive == 3)


def test_checkpoint_basic(tmpdir: Path) -> None:
    print("\n== Test: ResumableCheckpoint dasar ==")
    path = tmpdir / "basic.jsonl"
    ckpt = ResumableCheckpoint(path)
    check("checkpoint baru -> 0 done_ids", len(ckpt.done_ids) == 0)

    ckpt.append({"sample_id": "a", "value": 1})
    ckpt.append({"sample_id": "b", "value": 2})
    check("2x append -> 2 done_ids", len(ckpt.done_ids) == 2)
    check("is_done('a') == True", ckpt.is_done("a"))
    check("is_done('c') == False", not ckpt.is_done("c"))

    # Append duplikat sample_id yang sama HARUS tidak menambah baris (no-op)
    ckpt.append({"sample_id": "a", "value": 999})
    records = ckpt.read_all()
    check("append duplikat tidak nambah baris", len(records) == 2, f"got {len(records)} baris")
    check(
        "append duplikat tidak menimpa nilai lama",
        [r for r in records if r["sample_id"] == "a"][0]["value"] == 1,
    )


def test_checkpoint_resume_matches_fresh_run(tmpdir: Path) -> None:
    """Test paling penting: hasil akhir resume (dijalankan 2x, terputus di tengah)
    HARUS identik dengan hasil kalau dijalankan sekaligus tanpa gangguan."""
    print("\n== Test: resume menghasilkan angka akhir identik dengan run utuh ==")

    from datasets.synthetic import load_samples
    from models.mock import MockModelAdapter
    from metrics import aggregate_f1

    def run_full(output_path: Path, interrupt_after: int | None) -> None:
        model = MockModelAdapter()
        model.load()
        ckpt = ResumableCheckpoint(output_path, batch_size=10**9)  # nonaktifkan hook di test ini
        n = 0
        for sample in load_samples(n_samples=20):
            if ckpt.is_done(sample.sample_id):
                continue
            image = sample.load_image()
            w, h = image.size
            raw = model.predict_detection(image, sample.categories)
            totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
            # [BARU 2026-09-10] per_category wajib diisi -- aggregate_f1() sekarang
            # macro-average per kategori (lihat metrics.py), bukan lagi micro dari
            # 'match' totals ini. 'match' totals tetap ditulis (dipakai check lain).
            per_category = {}
            for cat in sample.categories:
                gt = [normalize_box(b, w, h, "xyxy_abs") for b in sample.ground_truth.get(cat, [])]
                pred = [normalize_box(b, w, h, "xyxy_abs") for b in raw["boxes"].get(cat, [])]
                m = match_predictions(pred, gt)
                per_category[cat] = {
                    "true_positive": m.true_positive,
                    "false_positive": m.false_positive,
                    "false_negative": m.false_negative,
                }
                for k in totals:
                    totals[k] += getattr(m, k)
            ckpt.append({"sample_id": sample.sample_id, "match": totals, "match_per_category": per_category})
            n += 1
            if interrupt_after is not None and n >= interrupt_after:
                break  # simulasi crash / kernel Kaggle mati di tengah jalan

    # Skenario A: run utuh tanpa gangguan
    path_a = tmpdir / "full_run.jsonl"
    run_full(path_a, interrupt_after=None)

    # Skenario B: run pertama terhenti di sample ke-7 (simulasi crash), lalu di-resume
    path_b = tmpdir / "interrupted_run.jsonl"
    run_full(path_b, interrupt_after=7)
    n_after_interrupt = len(ResumableCheckpoint(path_b).done_ids)
    check("run pertama berhenti tepat di 7 sample", n_after_interrupt == 7, str(n_after_interrupt))

    run_full(path_b, interrupt_after=None)  # resume, lanjutkan sampai selesai

    records_a = ResumableCheckpoint(path_a).read_all()
    records_b = ResumableCheckpoint(path_b).read_all()
    check("jumlah sample sama (20 vs 20)", len(records_a) == len(records_b) == 20)

    summary_a = aggregate_f1(records_a)
    summary_b = aggregate_f1(records_b)
    check(
        "F1 run utuh == F1 run yang di-resume",
        summary_a["f1_at_iou0.5"] == summary_b["f1_at_iou0.5"],
        f"{summary_a['f1_at_iou0.5']} vs {summary_b['f1_at_iou0.5']}",
    )
    check(
        "F1 == 1.0 (GT sintetis didesain identik dgn prediksi mock)",
        abs(summary_a["f1_at_iou0.5"] - 1.0) < 1e-9,
        str(summary_a["f1_at_iou0.5"]),
    )

    ids_a = {r["sample_id"] for r in records_a}
    ids_b = {r["sample_id"] for r in records_b}
    check("sample_id yang diproses identik di kedua skenario", ids_a == ids_b)


def test_checkpoint_corrupted_line(tmpdir: Path) -> None:
    print("\n== Test: baris JSONL rusak (simulasi crash mid-write) tidak menggagalkan resume ==")
    path = tmpdir / "corrupted.jsonl"
    ckpt = ResumableCheckpoint(path)
    ckpt.append({"sample_id": "x", "value": 1})
    ckpt.append({"sample_id": "y", "value": 2})

    # Simulasi proses mati tepat di tengah penulisan baris ke-3 -> baris terpotong.
    with open(path, "a", encoding="utf-8") as f:
        f.write('{"sample_id": "z", "value": ')  # sengaja tidak ditutup

    ckpt2 = ResumableCheckpoint(path)  # simulasi restart kernel -> baca ulang
    check("baris rusak diabaikan, bukan bikin crash", True)  # kalau sampai sini, tidak exception
    check("sample_id 'z' TIDAK dianggap selesai (baris rusak)", not ckpt2.is_done("z"))
    check("sample_id 'x','y' tetap dianggap selesai", ckpt2.is_done("x") and ckpt2.is_done("y"))


def test_scenario_matrix() -> None:
    print("\n== Test: scenario_matrix.py (jumlah & ID skenario, desain-penelitian.md §12) ==")

    check("scenario_matrix.MODELS == run_eval.MODEL_REGISTRY keys (WAJIB sinkron, "
          "lihat komentar di scenario_matrix.py -- 3 skema nama pernah drift)",
          set(scenario_matrix.MODELS) == set(run_eval.MODEL_REGISTRY.keys()),
          f"{sorted(scenario_matrix.MODELS)} vs {sorted(run_eval.MODEL_REGISTRY.keys())}")

    a = generate_scenario_matrix_a()
    check("Fase A = 40 skenario (6 model x 4 task + 4 domain x 4 model)", len(a) == 40, str(len(a)))
    check("A25-A40 = domain Tabel A3, task detection, A1-A24 tanpa kunci dataset",
          all(r.get("dataset") and r["task"] == "detection" for r in a[24:])
          and not any("dataset" in r for r in a[:24]), str(a[24:26]))
    check("ID Fase A unik & berurutan A1..A40",
          [r["scenario_id"] for r in a] == [f"A{i}" for i in range(1, 41)])

    b = generate_scenario_matrix_b(chosen_quant_level="q4_k_m")
    check("Fase B = 32 skenario (24 inti + 4 kontrol resolusi + 4 mmproj Q8_0)", len(b) == 32, str(len(b)))
    check("ID Fase B unik & berurutan B1..B32",
          [r["scenario_id"] for r in b] == [f"B{i}" for i in range(1, 33)])
    resolution_control = [r for r in b if r["resolution"] == "640x640"]
    check("Fase B25-B28 (kontrol resolusi) pakai quant_level yang di-inject",
          all(r["quant_level"] == "q4_k_m" for r in resolution_control)
          and len(resolution_control) == 4,
          str(resolution_control))

    b_no_choice = generate_scenario_matrix_b()
    check("Fase B tanpa chosen_quant_level -> placeholder 'TBD' (bukan crash)",
          all(r["quant_level"] == "TBD" for r in b_no_choice if r["resolution"] == "640x640"))

    c = generate_scenario_matrix_c()
    check("Fase C = 4 skenario (Q4_K_M tuned x 4 tugas)", len(c) == 4, str(len(c)))

    d = generate_scenario_matrix_d()
    check("Fase D = 9 skenario", len(d) == 9, str(len(d)))
    check("Fase D1 = clean baseline (degradation_type None)", d[0]["degradation_type"] is None)
    check("Fase D2-D9 = 4 jenis x 2 level, semua degradation_type terisi",
          all(r["degradation_type"] is not None for r in d[1:]))

    total = len(a) + len(b) + len(c) + len(d)
    check("Total Fase A+B+C+D = 85 (+1 Fase 0 = 86 sesuai naskah)",
          total == 85, str(total))


def test_degradation() -> None:
    print("\n== Test: degradation.py (Fase D, desain-penelitian.md §12.5) ==")
    from PIL import Image
    import numpy as np

    # Gambar sintetis dgn variasi cukup (bukan warna solid) supaya efek blur/noise
    # terukur (warna solid -> blur tidak mengubah apa-apa, uji jadi tidak berarti).
    rng = np.random.default_rng(0)
    arr = rng.integers(0, 255, size=(100, 100, 3), dtype=np.uint8)
    img = Image.fromarray(arr, mode="RGB")

    clean = apply_degradation(img, None, None)
    check("D1 (clean) ukuran & mode tidak berubah",
          clean.size == img.size and clean.mode == "RGB")
    check("D1 (clean) piksel identik dgn input (tidak diproses ulang)",
          np.array_equal(np.array(clean), np.array(img)))

    def diff(a: Image.Image, b: Image.Image) -> float:
        return float(np.abs(np.array(a, dtype=np.int32) - np.array(b, dtype=np.int32)).mean())

    for dtype in ["motion_blur", "gaussian_noise", "low_light", "jpeg_compression"]:
        mild = apply_degradation(img, dtype, "mild", seed=42)
        severe = apply_degradation(img, dtype, "severe", seed=42)
        check(f"{dtype}: ukuran/mode terjaga (mild & severe)",
              mild.size == img.size and severe.size == img.size
              and mild.mode == "RGB" and severe.mode == "RGB")
        d_mild = diff(img, mild)
        d_severe = diff(img, severe)
        check(f"{dtype}: severe beda lebih jauh dari clean dibanding mild "
              f"({d_severe:.2f} > {d_mild:.2f})",
              d_severe > d_mild, f"mild={d_mild:.2f} severe={d_severe:.2f}")

    # Determinisme: seed sama -> hasil identik (penting utk reproduksibilitas §6).
    r1 = apply_degradation(img, "motion_blur", "severe", seed=7)
    r2 = apply_degradation(img, "motion_blur", "severe", seed=7)
    check("motion_blur deterministik utk seed sama", np.array_equal(np.array(r1), np.array(r2)))

    check("Jenis degradasi tidak dikenal -> ValueError (bukan silent-fail)",
          _raises(ValueError, apply_degradation, img, "unknown_type", "mild"))


def _raises(exc_type, fn, *args, **kwargs) -> bool:
    try:
        fn(*args, **kwargs)
        return False
    except exc_type:
        return True


def test_run_fase_a_orchestration(tmpdir: Path) -> None:
    """Black-box (subprocess) -- run_fase_a.py adalah CLI orchestrator, cara paling
    representatif mengujinya adalah menjalankannya persis seperti dipakai sungguhan.
    Cek 2 hal paling krusial: (1) SELURUH 24 skenario (6 model x 4 task) benar2
    dijalankan -- 0 yang ditandai not_implemented, (2) run ke-2 di direktori sama ->
    0 re-run (checkpoint level-skenario §12.4 benar2 skip).
    [UPDATE 2026-09-13] Angka ekspektasi bergerak seiring SUPPORTED_TASKS bertambah:
    5 jalan/15 not_impl (Detection) -> 10/10 (+Pointing) -> 15/5 (+VisualPrompting)
    -> **20/0** (+OCR, task terakhir). Kalau test ini gagal dgn angka < 20, artinya
    ada task yang DIAM-DIAM keluar dari SUPPORTED_TASKS -- itu regresi cakupan
    ilmiah (sel Tabel A1 jadi kosong), bukan sekadar angka test basi."""
    print("\n== Test: run_fase_a.py orkestrasi (dry-run, subprocess) ==")
    import subprocess

    out_dir = tmpdir / "fase_a"
    script = Path(__file__).resolve().parent / "run_fase_a.py"

    r1 = subprocess.run(
        [sys.executable, str(script), "--dry-run", "--output-dir", str(out_dir)],
        capture_output=True, text=True, timeout=120,
    )
    check("run pertama exit code 0", r1.returncode == 0, r1.stderr[-500:] if r1.returncode else "")
    check("run pertama: SEMUA 40 skenario dijalankan (24 + 16 domain)",
          "Ringkasan: 40 dijalankan" in r1.stdout, r1.stdout[-300:])
    check("run pertama: 0 skenario not_implemented (keempat task sudah ada)",
          "0 belum diimplementasikan" in r1.stdout, r1.stdout[-300:])

    r2 = subprocess.run(
        [sys.executable, str(script), "--dry-run", "--output-dir", str(out_dir)],
        capture_output=True, text=True, timeout=120,
    )
    check("run ke-2 (resume) exit code 0", r2.returncode == 0)
    check("run ke-2 (resume): 0 skenario dijalankan ulang (skip-jika-selesai bekerja)",
          "Ringkasan: 0 dijalankan" in r2.stdout, r2.stdout[-300:])
    check("run ke-2 (resume): 40 skenario tetap tercatat 'sudah selesai'",
          "40 sudah selesai" in r2.stdout, r2.stdout[-300:])

    registry_path = out_dir / "scenario_registry.jsonl"
    check("scenario_registry.jsonl dibuat", registry_path.exists())
    records = [json.loads(line) for line in registry_path.read_text().splitlines() if line.strip()]
    latest = {}
    for r in records:
        latest[r["scenario_id"]] = r["status"]
    check("40 scenario_id unik tercatat", len(latest) == 40, str(len(latest)))
    check("persis 40 'done' & 0 'not_implemented' di status TERBARU",
          list(latest.values()).count("done") == 40
          and list(latest.values()).count("not_implemented") == 0,
          str(latest))

    # [BARU 2026-09-10] --force-retry -- ditemukan perlu setelah kernel v2 Fase A
    # asli: skenario "done" dgn hasil diketahui bug (InternVL2 F1=0.0000) TIDAK
    # bisa diulang tanpa mekanisme ini (registry.is_done() selalu skip).
    out_file_a1 = out_dir / "A1_rex-omni_detection.jsonl"
    mtime_before = out_file_a1.stat().st_mtime
    r3 = subprocess.run(
        [sys.executable, str(script), "--dry-run", "--output-dir", str(out_dir),
         "--force-retry", "A1"],
        capture_output=True, text=True, timeout=120,
    )
    check("force-retry exit code 0", r3.returncode == 0, r3.stderr[-500:] if r3.returncode else "")
    check("force-retry: A1 dijalankan ulang (1 dijalankan, bukan 0)",
          "Ringkasan: 1 dijalankan" in r3.stdout, r3.stdout[-300:])
    check("force-retry: 39 skenario lain TETAP di-skip (bukan ikut diulang)",
          "39 sudah selesai" in r3.stdout, r3.stdout[-300:])
    check("force-retry: file hasil A1 benar2 ditulis ulang (mtime berubah)",
          out_file_a1.stat().st_mtime > mtime_before)


def test_pointing_infrastructure() -> None:
    """[BARU 2026-09-12] Task Pointing (Schema.md §6.1/§6.2) -- point-in-mask,
    BUKAN IoU. Cek: (1) ray-casting poligon dasar, (2) RLE/dict fail-soft (bukan
    dependency pycocotools), (3) match_points greedy TP/FP/FN, (4) parser
    per-model (InternVL2 tag+fallback, LocateAnything verbatim README resmi)."""
    print("\n== Test: infrastruktur Pointing (metrics + parser per-model) ==")

    square = [0, 0, 10, 0, 10, 10, 0, 10]
    check("point_in_polygon: titik di dalam", point_in_polygon(5, 5, square))
    check("point_in_polygon: titik di luar", not point_in_polygon(15, 15, square))
    check("point_in_polygon: titik di tepi/luar sedikit", not point_in_polygon(10.001, 5, square))

    check("point_in_mask: format poligon COCO ([[poly]])", point_in_mask(5, 5, [square]))
    check("point_in_mask: RLE dict -> False fail-soft (bukan crash, no pycocotools)",
          point_in_mask(5, 5, {"size": [100, 100], "counts": "abc"}) is False)

    gt_masks = [[square], [[20, 20, 30, 20, 30, 30, 20, 30]]]  # 2 GT instance
    preds = [(5, 5), (25, 25), (100, 100)]  # 2 benar (1 per GT), 1 salah
    m = match_points(preds, gt_masks)
    check("match_points: TP=2 FP=1 FN=0 (2 GT ketemu, 1 pred nyasar)",
          m.true_positive == 2 and m.false_positive == 1 and m.false_negative == 0,
          f"TP={m.true_positive} FP={m.false_positive} FN={m.false_negative}")
    check("match_points: 1 GT tanpa pred yg cocok -> FN bertambah",
          match_points([(100, 100)], gt_masks).false_negative == 2)

    # Parser InternVL2 pointing -- BELUM diverifikasi live, tapi konsistensi
    # internal (tag resmi + fallback + tidak salah-tangkap box 4-angka) wajib benar.
    check("InternVL2 pointing: tag resmi <ref>/<point>",
          _parse_internvl_points("<ref>cat</ref><point>[500,300]</point>", 640, 480) == [(320.0, 144.0)])
    check("InternVL2 pointing: fallback tanpa-tag [x,y]",
          _parse_internvl_points("cat[500,300]", 640, 480) == [(320.0, 144.0)])
    # [UPDATE 2026-09-13, terverifikasi live kernel v7] Model TERBUKTI selalu
    # jawab format BOX walau diminta point -- box 4-angka sekarang dikonversi ke
    # TITIK TENGAH (fallback #2), BUKAN ditolak. Yang penting: TIDAK dipecah jadi
    # 2 titik palsu (x1,y1) & (x2,y2).
    box_pts = _parse_internvl_points("cat[[100, 200, 300, 400]]", 1000, 1000)
    check("InternVL2 pointing: box 4-angka -> 1 titik TENGAH (bukan 2 titik palsu)",
          box_pts == [(200.0, 300.0)], str(box_pts))

    # Parser LocateAnything pointing -- VERBATIM README resmi (WebFetch 2026-09-12):
    # reuse tag <box> yg SAMA dgn Detection, cuma 2 angka bukan 4.
    check("LocateAnything pointing: <box><x><y></box> (2 angka, tag sama dgn Detection)",
          _parse_locateanything_points("<box><500><300></box>", 640, 480) == [(320.0, 144.0)])
    check("LocateAnything pointing: TIDAK salah-tangkap box 4-angka",
          _parse_locateanything_points("<box><185><0><916><600></box>", 640, 480) == [])


def test_qlora_training_format() -> None:
    """Regresi utk `scripts/tuning/qlora_finetune.py` -- format data latih WAJIB sama
    dgn resep RESMI Rex-Omni (repo IDEA-Research/Rex-Omni, finetuning/dataset/
    task_fns/grounding_task.py, dibaca 2026-09-28): satu blok per KATEGORI, kotak
    diurutkan x0 & digabung ",", blok digabung ", ", koordinat int(clip*999), prompt =
    prompt inferensi rex_omni/tasks.py. [2026-09-28] Versi test sebelumnya justru
    MENGUNCI format yang keliru (satu blok per kotak, pembulatan round)."""
    print("\n== Test: format data training QLoRA (Fase C) ==")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tuning"))
    from qlora_finetune import build_conversation, category_name, norm_coord

    check("norm_coord: 0 -> 0", norm_coord(0, 100) == 0)
    check("norm_coord: ukuran penuh -> 999", norm_coord(100, 100) == 999)
    check("norm_coord: tengah -> 499 (int, bukan round)", norm_coord(50, 100) == 499, str(norm_coord(50, 100)))
    check("norm_coord: di luar batas ter-clamp", norm_coord(200, 100) == 999 and norm_coord(-5, 100) == 0)
    check("nama kategori resmi: '_' -> spasi, '/' dipotong", category_name("hair_drier/x") == "hair drier")

    prompt, response = build_conversation(["cat"], {"cat": [(0.0, 0.0, 100.0, 50.0)]}, img_w=100, img_h=100)
    check("prompt = prompt inferensi rex_omni/tasks.py",
          prompt == "Detect cat. Output the bounding box coordinates in [x0, y0, x1, y1] format.", prompt)
    check("jawaban satu kotak", response ==
          "<|object_ref_start|>cat<|object_ref_end|><|box_start|><0><0><999><499><|box_end|>", response)

    _, multi = build_conversation(
        ["cat", "dog"],
        {"cat": [(20, 20, 30, 30), (0, 0, 10, 10)], "dog": [(40, 40, 50, 50)]},
        img_w=100, img_h=100,
    )
    check("satu blok per kategori (2 blok, bukan 3)", multi.count("<|box_start|>") == 2, multi)
    check("kotak diurutkan x0 & digabung koma, blok digabung ', '", multi ==
          "<|object_ref_start|>cat<|object_ref_end|><|box_start|><0><0><99><99>,<199><199><299><299><|box_end|>, "
          "<|object_ref_start|>dog<|object_ref_end|><|box_start|><399><399><499><499><|box_end|>", multi)
    _, neg = build_conversation(["car"], {}, img_w=100, img_h=100)
    check("kategori tanpa kotak -> None (sampel negatif resmi)", "<|box_start|>None<|box_end|>" in neg, neg)


def test_internvl2_box_parser() -> None:
    """[BARU 2026-09-10] Regresi berbasis raw_output ASLI yang tertangkap dari Fase A
    kernel v4 (coco_val2017_504711) -- InternVL2-2B checkpoint ini TIDAK memakai
    format `<ref>/<box>` yang didokumentasikan umum, cuma `label[[x,y,x,y]]` polos.
    Parser harus tangani KEDUA format (fallback + tag asli, siapa tahu checkpoint
    lain pakai tag resmi)."""
    print("\n== Test: InternVL2 box parser (fallback format tanpa-tag) ==")

    # Raw output ASLI (bukan direkayasa) -- lihat .agent/HANDOFF.md 2026-09-10 update #6.
    boxes = _parse_internvl_boxes("cake[[185, 0, 916, 600]]", orig_w=640, orig_h=483)
    check("format tanpa-tag ('label[[...]]') -> 1 box di key '_query'",
          "_query" in boxes and len(boxes["_query"]) == 1, str(boxes))
    x1, y1, x2, y2 = boxes["_query"][0]
    check("koordinat ter-skala benar (1000-scale -> piksel asli)",
          abs(x1 - 118.4) < 0.01 and abs(y2 - 289.8) < 0.01, str((x1, y1, x2, y2)))

    multi = _parse_internvl_boxes("cake[[100,100,200,200],[300,300,400,400]]", orig_w=1000, orig_h=1000)
    check("multi-instance dalam 1 blok [[...]] -> 2 box",
          len(multi.get("_query", [])) == 2, str(multi))

    tagged = _parse_internvl_boxes(
        "<ref>person</ref><box>[[100,200,300,400]]</box>", orig_w=640, orig_h=483
    )
    check("format tag resmi (<ref>/<box>) TETAP jalan (bukan cuma fallback)",
          "person" in tagged and len(tagged["person"]) == 1, str(tagged))

    empty = _parse_internvl_boxes("I cannot find a cake in this image.", orig_w=640, orig_h=483)
    check("teks tanpa koordinat sama sekali -> dict kosong (bukan crash/box palsu)",
          empty == {}, str(empty))


def main() -> None:
    tmpdir = Path(tempfile.mkdtemp(prefix="vlm_edge_pi_harness_test_"))
    print(f"(direktori sementara: {tmpdir})")
    global tmpdir_ocr
    tmpdir_ocr = tmpdir
    try:
        test_kaggle_cache_handle()
        test_normalize_box()
        test_box_iou()
        test_match_predictions()
        test_checkpoint_basic(tmpdir)
        test_checkpoint_resume_matches_fresh_run(tmpdir)
        test_checkpoint_corrupted_line(tmpdir)
        test_scenario_matrix()
        test_degradation()
        test_run_fase_a_orchestration(tmpdir)
        test_pointing_infrastructure()
        test_qlora_training_format()
        test_internvl2_box_parser()
        test_ocr_infrastructure()
        test_qwen_json_parser_robustness()
        test_checkpoint_time_trigger(tmpdir)
        test_only_and_scenario_cap()
        test_kaggle_download_matches_filename(tmpdir)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    print("\n" + "=" * 50)
    if _failures:
        print(f"HASIL: {len(_failures)} test GAGAL:")
        for f in _failures:
            print(f"  - {f}")
        sys.exit(1)
    else:
        print("HASIL: SEMUA TEST PASS. Harness aman dipakai (secara logika) sebelum ke Kaggle.")
        sys.exit(0)


def test_ocr_infrastructure() -> None:
    """[BARU 2026-09-13] Task OCR (task ke-4 & terakhir Fase A). Yang dijaga:

    (1) `normalize_ocr_text` PERSIS protokol resmi Rex-Omni
        (`evaluation/metrics/other_metric.py` branch task_name=
        "common_object_detection"): lowercase + buang non-huruf. Ini BUKAN
        kosmetik -- tanpa normalisasi, "STOP" vs "stop" dihitung salah-baca dan
        F1 kelima model anjlok palsu.
    (2) `merge_boxes_by_normalized_text` MENGGABUNG (bukan menimpa) saat 2 teks
        bertabrakan setelah normalisasi -- resmi pakai assign yg menghilangkan
        box GT, kita sengaja beda (lihat docstringnya).
    (3) Prediksi yang teksnya TIDAK ADA di GT tetap dihitung FALSE POSITIVE.
        Ini jebakan paling mahal di task ini: kalau run_eval.py meng-iterasi
        `sample.categories` saja (pola cabang Detection), kata halusinasi tidak
        pernah masuk penyebut presisi -> presisi terlihat sempurna padahal
        modelnya mengarang. Dites lewat run_eval sungguhan (end-to-end), bukan
        cuma unit metrik, karena bugnya ada di sisi loop run_eval.
    (4) Adapter YOLO-World menolak OCR dgn `TaskUnsupportedByModelError`
        (temuan Task Coverage yang SAH), BUKAN `TaskNotImplementedError`.
    """
    print("\n== Test: infrastruktur OCR (normalisasi teks + FP di luar GT) ==")

    from metrics import merge_boxes_by_normalized_text, normalize_ocr_text

    check("normalize_ocr_text: kapitalisasi diabaikan", normalize_ocr_text("STOP") == "stop")
    check("normalize_ocr_text: tanda baca dibuang", normalize_ocr_text("Cafe!") == "cafe")
    check("normalize_ocr_text: spasi dibuang", normalize_ocr_text("Thank You") == "thankyou")
    check("normalize_ocr_text: angka dibuang (ikut resmi, 'Open 24'->'open')",
          normalize_ocr_text("Open 24") == "open")
    check("normalize_ocr_text: angka murni -> string kosong (ikut resmi)",
          normalize_ocr_text("2024") == "")
    # CJK LOLOS filter isalpha() di Python -- teks non-Latin tetap dinilai, jangan
    # sampai 'optimasi' regex [a-z] menghapusnya diam-diam.
    check("normalize_ocr_text: CJK tidak ikut terbuang", normalize_ocr_text("多喜万") == "多喜万")

    merged = merge_boxes_by_normalized_text({"Stop": [(1, 2, 3, 4)], "STOP.": [(5, 6, 7, 8)]})
    check("merge_boxes_by_normalized_text: tabrakan kunci DIGABUNG, bukan ditimpa",
          merged == {"stop": [(1, 2, 3, 4), (5, 6, 7, 8)]}, str(merged))

    # ── (3) end-to-end: prediksi di luar GT HARUS jadi FP ──
    import argparse

    import run_eval
    from PIL import Image

    from datasets.base import SampleRef

    img = Image.new("RGB", (100, 100), "white")
    gt_box = (10.0, 10.0, 50.0, 50.0)

    class _HallucinatingModel:
        name = "fake-ocr"
        accelerator = "n/a"

        def load(self):
            pass

        def unload(self):
            pass

        def predict_ocr(self, image):
            # 1 kata BENAR (teks & box cocok GT) + 1 kata KARANGAN yang sama
            # sekali tidak ada di GT. Harapan: TP=1, FP=1.
            return {"raw_output": "", "boxes": {"stop": [gt_box], "banana": [(60.0, 60.0, 90.0, 90.0)]}}

    def _one_sample(*args, **kwargs):
        yield SampleRef(
            sample_id="ocr_fp_test",
            categories=["STOP"],
            ground_truth={"STOP": [gt_box]},
            load_image=lambda: img,
        )

    orig_model, orig_dataset = run_eval.build_model, run_eval.build_dataset
    out = tmpdir_ocr / "ocr_fp.jsonl"
    try:
        run_eval.build_model = lambda *a, **k: _HallucinatingModel()
        run_eval.build_dataset = _one_sample
        summary = run_eval.run(argparse.Namespace(
            model="rex-omni", task="ocr", dataset="coco", dry_run=False,
            n_samples=1, seed=42, offset=0, output=str(out),
            checkpoint_every=1, time_budget_hours=1.0, kaggle_dataset=None,
        ))
    finally:
        run_eval.build_model, run_eval.build_dataset = orig_model, orig_dataset

    check("OCR end-to-end: kata benar dihitung TP",
          summary["true_positive"] == 1, f"TP={summary['true_positive']}")
    check("OCR end-to-end: kata KARANGAN (di luar GT) dihitung FP -- bukan diabaikan",
          summary["false_positive"] == 1, f"FP={summary['false_positive']}")
    check("OCR end-to-end: presisi TIDAK 1.0 (kalau 1.0 berarti FP hilang)",
          summary["precision"] < 1.0, f"precision={summary['precision']}")

    # ── parser OCR per-model (BELUM bisa dites live -- konsistensi internal wajib) ──
    from models.locate_anything import _parse_boxes_with_text
    from models.qwen25vl import _parse_qwen_json_boxes

    # Qwen: nama field teks bisa bervariasi. Default "label" (Detection) TIDAK
    # boleh berubah perilakunya.
    ocr_keys = ("text", "text_content", "content", "label")
    for field in ocr_keys:
        parsed = _parse_qwen_json_boxes(
            '[{"bbox_2d": [1,2,3,4], "%s": "STOP"}]' % field, label_key=ocr_keys)
        check(f"Qwen OCR: field '{field}' terbaca", parsed == [(1.0, 2.0, 3.0, 4.0, "STOP")], str(parsed))
    check("Qwen Detection: default label_key tetap 'label' (perilaku lama utuh)",
          _parse_qwen_json_boxes('[{"bbox_2d": [1,2,3,4], "label": "cat"}]')
          == [(1.0, 2.0, 3.0, 4.0, "cat")])

    # LocateAnything: teks diambil dari potongan SEBELUM <box>. Harus tahan pola
    # bertag & scaffelding percakapan, TAPI tidak boleh memotong frasa asli.
    def _la_texts(ans):
        return [t for t, _ in _parse_boxes_with_text(ans, 1000, 1000)]

    check("LocateAnything OCR: pola polos TEKS<box>",
          _la_texts("STOP<box><1><2><3><4></box>") == ["STOP"])
    check("LocateAnything OCR: pola bertag <ref>TEKS</ref><box>",
          _la_texts("<ref>STOP</ref><box><1><2><3><4></box>") == ["STOP"])
    check("LocateAnything OCR: kalimat pembuka dibuang",
          _la_texts("Here are the texts: HELLO<box><1><2><3><4></box>") == ["HELLO"])
    check("LocateAnything OCR: daftar bernomor multi-baris",
          _la_texts("The texts are:\n1. CAFE<box><1><2><3><4></box>\n2. OPEN<box><5><6><7><8></box>")
          == ["CAFE", "OPEN"])
    # Anti-gaming: memotong frasa jadi kata terakhir akan MENAIKKAN F1 (GT
    # TotalText semuanya 1 kata), justru karena itu dilarang -- lihat docstring
    # _parse_boxes_with_text.
    check("LocateAnything OCR: frasa multi-kata TIDAK dipotong (anti-gaming metrik)",
          _la_texts("Thank You For Visiting<box><1><2><3><4></box>") == ["Thank You For Visiting"])
    check("LocateAnything OCR: box tanpa teks dibuang (tak bisa dinilai)",
          _la_texts("<box><1><2><3><4></box>") == [])
    check("LocateAnything Detection: _parse_boxes resmi TIDAK ikut berubah",
          _parse_locateanything_boxes("<box><100><200><300><400></box>", 1000, 1000)
          == [(100.0, 200.0, 300.0, 400.0)])

    # ── (4) Task Coverage: YOLO-World memang tidak bisa OCR ──
    from models.base import TaskNotImplementedError, TaskUnsupportedByModelError
    from models.yolo_world import YOLOWorldAdapter

    try:
        YOLOWorldAdapter().predict_ocr(img)
        check("YOLO-World OCR: harus raise", False)
    except TaskUnsupportedByModelError:
        check("YOLO-World OCR: TaskUnsupportedByModelError (temuan Task Coverage sah)", True)
    except TaskNotImplementedError:
        check("YOLO-World OCR: TaskUnsupportedByModelError (temuan Task Coverage sah)", False,
              "dapat TaskNotImplementedError -- itu klaim 'kode kita belum ditulis', beda arti")

    # ── TaskUnsupportedByModelError HARUS naik ke atas, bukan ditelan ──
    # Regresi untuk bug NYATA Fase A kernel v9: handler per-sampel di run_eval.py
    # menangkap SEMUA Exception, jadi A19 (yolo-world/visual_prompting) menghasilkan
    # 300 record `load_error` lalu ditandai "done" dgn F1=0.0000 -- Task Coverage
    # YOLO-World terbaca 3/4, padahal yang benar "— model tidak mampu", 2/4.
    # Bedanya bukan kosmetik: "mencoba lalu gagal" vs "tidak punya jalurnya sama
    # sekali" adalah dua klaim ilmiah yang berbeda.
    class _UnsupportedModel:
        name = "fake-unsupported"
        accelerator = "n/a"

        def load(self):
            pass

        def unload(self):
            pass

        def predict_ocr(self, image):
            raise TaskUnsupportedByModelError("model ini memang tidak bisa OCR")

    out2 = tmpdir_ocr / "ocr_unsupported.jsonl"
    orig_model, orig_dataset = run_eval.build_model, run_eval.build_dataset
    raised = None
    try:
        run_eval.build_model = lambda *a, **k: _UnsupportedModel()
        run_eval.build_dataset = _one_sample
        run_eval.run(argparse.Namespace(
            model="rex-omni", task="ocr", dataset="coco", dry_run=False,
            n_samples=1, seed=42, offset=0, output=str(out2),
            checkpoint_every=1, time_budget_hours=1.0, kaggle_dataset=None,
        ))
    except TaskUnsupportedByModelError as e:
        raised = e
    except Exception as e:  # noqa: BLE001
        raised = e
    finally:
        run_eval.build_model, run_eval.build_dataset = orig_model, orig_dataset

    check("run_eval: TaskUnsupportedByModelError DITERUSKAN ke pemanggil (bukan jadi load_error)",
          isinstance(raised, TaskUnsupportedByModelError), f"dapat: {raised!r}")
    n_written = len([l for l in out2.read_text().splitlines() if l.strip()]) if out2.exists() else 0
    check("run_eval: tidak menulis record load_error massal utk task yg model-nya tak mampu",
          n_written == 0, f"{n_written} record tertulis")

    # ── batas resolusi OCR (anti-OOM) + invariansi metrik ──
    # Regresi untuk kegagalan NYATA Fase A kernel v10: 49 dari 300 sampel A4
    # (rex-omni/ocr) mati torch.OutOfMemoryError di vision encoder. Pemisahannya
    # bersih total menurut ukuran gambar: semua yang berhasil <=1.328.640 piksel,
    # semua yang OOM >=1.425.000 piksel (terbesar ~18 MP).
    from datasets.ocr_totaltext import MAX_PIXELS, _fit_to_budget

    small = Image.new("RGB", (640, 480))
    kept, sc_small = _fit_to_budget(small, MAX_PIXELS)
    check("resolusi di bawah cap TIDAK disentuh (skala 1.0, objek sama)",
          sc_small == 1.0 and kept.size == (640, 480))

    huge = Image.new("RGB", (4000, 3000))  # 12 MP, sekelas yang bikin OOM
    fitted, sc_huge = _fit_to_budget(huge, MAX_PIXELS)
    check("resolusi di atas cap di-resize sampai muat",
          fitted.size[0] * fitted.size[1] <= MAX_PIXELS,
          f"{fitted.size} = {fitted.size[0] * fitted.size[1]} px")
    check("resize menjaga rasio aspek (4:3 tetap 4:3)",
          abs((fitted.size[0] / fitted.size[1]) - (4000 / 3000)) < 0.01,
          str(fitted.size))

    # Inti kenapa cap ini aman dipakai: IoU invarian terhadap penskalaan seragam,
    # jadi TP/FP/FN -- dan karenanya F1 -- tidak berubah. Kalau properti ini rusak,
    # seluruh angka OCR jadi tidak sebanding dgn task lain.
    a, b = (10, 10, 110, 110), (60, 60, 160, 160)
    iou_asli = box_iou(normalize_box(a, 1000, 1000, "xyxy_abs"),
                       normalize_box(b, 1000, 1000, "xyxy_abs"))
    iou_skala = box_iou(normalize_box(tuple(v * sc_huge for v in a), *fitted.size, "xyxy_abs"),
                        normalize_box(tuple(v * sc_huge for v in b), *fitted.size, "xyxy_abs"))
    check("IoU INVARIAN terhadap penskalaan seragam (metrik tidak berubah)",
          abs(iou_asli - iou_skala) < 1e-9, f"{iou_asli} vs {iou_skala}")

    # ── keempat task Fase A kini benar2 dieksekusi ──
    from run_fase_a import SUPPORTED_TASKS
    from scenario_matrix import generate_scenario_matrix_a

    scenarios = generate_scenario_matrix_a()
    not_impl = [s["scenario_id"] for s in scenarios if s["task"] not in SUPPORTED_TASKS]
    check("Fase A: 0 skenario berstatus not_implemented (20/20 dieksekusi)",
          not_impl == [], f"masih not_implemented: {not_impl}")


def test_checkpoint_time_trigger(tmpdir: Path) -> None:
    """[BARU 2026-09-13] Upload checkpoint harus dipicu WAKTU, bukan cuma jumlah.

    Tiap record memang sudah di-`fsync` ke disk lokal, TAPI /kaggle/working DIHAPUS
    antar-run kernel -- yang benar2 aman cuma yang sudah ter-upload. Dengan batas
    jumlah saja, jendela kehilangan = batch_size x detik-per-sampel, dan itu tidak
    terbatas: diukur nyata di Fase A, InternVL2 36 dtk/sampel & LocateAnything 24
    dtk/sampel (10 sampel = 4-6 menit), dan skenario yang lebih lambat bisa berjam2
    tanpa satu pun upload. Kalau kernel dibunuh PAKSA (SIGKILL -- force_upload tidak
    sempat jalan), semua itu hilang.

    Yang dijaga: (1) pemicu waktu benar2 aktif sebelum batch penuh, DAN (2) timernya
    ter-reset setelah upload. Poin (2) bukan detail sepele -- tanpa reset, sekali
    pemicu waktu aktif maka SETIAP append berikutnya ikut memicu upload (timer tidak
    pernah maju), membanjiri API Kaggle tiap sample."""
    print("\n== Test: pemicu upload checkpoint berbasis waktu (anti-timeout) ==")
    from kaggle_checkpoint import KaggleCheckpoint

    # dataset_slug kosong -> upload jadi no-op (fail-soft), jalur pemicunya tetap teruji
    ck = KaggleCheckpoint(tmpdir / "time_trigger.jsonl", dataset_slug="",
                          auto_sync=False, batch_size=10, max_seconds_between_uploads=0.4)
    for i in range(3):
        ck.append({"sample_id": f"s{i}"})
    check("belum genap batch & belum lewat waktu -> belum upload",
          ck._since_last_batch == 3, str(ck._since_last_batch))

    time.sleep(0.5)
    ck.append({"sample_id": "s3"})
    check("lewat batas waktu -> upload terpicu walau baru 4 dari 10 sample",
          ck._since_last_batch == 0, str(ck._since_last_batch))

    ck.append({"sample_id": "s4"})
    check("timer ter-reset setelah upload (append berikutnya TIDAK ikut memicu)",
          ck._since_last_batch == 1,
          f"_since_last_batch={ck._since_last_batch} -- timer tidak maju = banjir upload")

    # Batas jumlah harus tetap bekerja seperti semula.
    ck2 = KaggleCheckpoint(tmpdir / "count_trigger.jsonl", dataset_slug="",
                           auto_sync=False, batch_size=3, max_seconds_between_uploads=9999)
    for i in range(3):
        ck2.append({"sample_id": f"c{i}"})
    check("batas JUMLAH tetap memicu upload spt sebelumnya (perilaku lama utuh)",
          ck2._since_last_batch == 0, str(ck2._since_last_batch))


def test_only_and_scenario_cap() -> None:
    """[BARU 2026-09-13] `--only` + `--max-scenario-hours`.

    Masalah nyata yang diselesaikan: budget dibagi fair-share ke SEMUA skenario
    pending, jadi skenario lambat yang tinggal sedikit lagi (A15 n=150, butuh ~1.5
    jam) tetap cuma kebagian 1/n budget dan berhenti lagi di tengah -- berulang
    tanpa pernah mencapai N=300. `--only` memberi seluruh budget ke skenario yang
    memang mau dituntaskan.

    ⚠️ Ini memilih skenario MANA yang dijalankan, BUKAN sampel/angka mana yang
    dipakai -- tidak ada cherry-picking hasil."""
    print("\n== Test: --only & --max-scenario-hours (run penyelesaian) ==")
    import subprocess

    script = Path(__file__).resolve().parent / "run_fase_a.py"
    out_dir = tmpdir_ocr / "only_run"
    r = subprocess.run(
        [sys.executable, str(script), "--dry-run", "--output-dir", str(out_dir),
         "--only", "A11,A15", "--max-scenario-hours", "5"],
        capture_output=True, text=True, timeout=120,
    )
    check("--only exit code 0", r.returncode == 0, r.stderr[-400:] if r.returncode else "")
    check("--only: hanya 2 skenario dijalankan (bukan 20)",
          "Ringkasan: 2 dijalankan" in r.stdout, r.stdout[-300:])
    check("--only: skenario lain TIDAK ikut tercatat di registry",
          not (out_dir / "A1_rex-omni_detection.jsonl").exists())

    r2 = subprocess.run(
        [sys.executable, str(script), "--dry-run", "--output-dir",
         str(tmpdir_ocr / "only_bad"), "--only", "A99"],
        capture_output=True, text=True, timeout=120,
    )
    check("--only: ID tak dikenal ditolak (bukan diam2 jalan 0 skenario)",
          r2.returncode != 0 and "tak dikenal" in (r2.stdout + r2.stderr), r2.stdout[-200:])


def test_qwen_json_parser_robustness() -> None:
    """[BARU 2026-09-13] Regresi untuk bug NYATA Fase A kernel v10: A8
    (qwen2.5-vl/ocr) F1=0.0247 dengan cuma 1 sample error -- 262 dari 299 sample
    diam-diam menghasilkan 0 prediksi (BUKAN error, jadi tidak kelihatan di log
    kegagalan). Dibedah dari raw_output live, 2 pola:

    1. TRAILING COMMA (250/262): model konsisten mengeluarkan
       `[..., {...},\n]` -- valid JavaScript, BUKAN JSON standar. `json.loads()`
       gagal TOTAL karenanya walau isinya benar & lengkap.
    2. JSON TERPOTONG (12/262): gambar padat teks -> mentok max_new_tokens=2048,
       array tidak pernah ditutup `]`. Objek SEBELUM titik potong sudah lengkap
       dan harus diselamatkan; objek yang genuinely terpotong di tengah harus
       tetap dilewati (bukan ditebak isinya)."""
    print("\n== Test: parser JSON Qwen tahan trailing-comma & JSON terpotong ==")
    from models.qwen25vl import _parse_qwen_json_boxes as P

    # Pola 1: trailing comma persis seperti raw_output live (multi-baris, tab, fence)
    trailing = (
        '```json\n[\n\t{"bbox_2d": [56, 14, 98, 47], "text": "BEST"},\n'
        '\t{"bbox_2d": [113, 10, 223, 56], "text": "SELECTION"},\n]\n```'
    )
    check("trailing comma: kedua objek terselamatkan (bukan 0 gara2 json.loads gagal)",
          P(trailing, label_key=("text",)) ==
          [(56.0, 14.0, 98.0, 47.0, "BEST"), (113.0, 10.0, 223.0, 56.0, "SELECTION")])

    # Pola 2: JSON terpotong di tengah objek ke-3 (persis pola live: koma lalu putus)
    truncated = (
        '```json\n[\n\t{"bbox_2d": [1, 2, 3, 4], "text": "A"},\n'
        '\t{"bbox_2d": [5, 6, 7, 8], "text": "B"},\n'
        '\t{"bbox_2d": [9, 10, 11'  # terpotong di tengah angka, tanpa penutup
    )
    result = P(truncated, label_key=("text",))
    check("JSON terpotong: 2 objek LENGKAP sebelum titik potong terselamatkan",
          result == [(1.0, 2.0, 3.0, 4.0, "A"), (5.0, 6.0, 7.0, 8.0, "B")], str(result))
    check("JSON terpotong: objek ke-3 yg genuinely putus TIDAK ditebak/dihalusinasi",
          len(result) == 2, str(result))

    # Format lama (JSON valid, tanpa trailing comma) harus TETAP jalan -- no regresi.
    valid = '[{"bbox_2d": [1,2,3,4], "label": "cat"}]'
    check("JSON valid biasa (tanpa trailing comma) tidak terpengaruh fix ini",
          P(valid) == [(1.0, 2.0, 3.0, 4.0, "cat")])

    # Rusak total (bukan trailing-comma, bukan truncation valid) -> tetap list kosong,
    # BUKAN exception, BUKAN mengarang hasil.
    garbage = "aku tidak tahu formatnya seperti apa"
    check("teks tanpa struktur JSON sama sekali -> list kosong (bukan crash)",
          P(garbage) == [])

    # [2026-10-02] Regresi: parser TITIK Qwen (Pointing) sempat memakai nama `label_key` yang tak ada -> NameError
    from models.qwen25vl import _parse_qwen_json_points as PP
    pts = '[{"point_2d": [10, 20], "label": "cat"}, {"point_2d": [30.5, 40], "label": "dog"}]'
    check("parser TITIK Qwen: respons valid terurai tanpa NameError",
          PP(pts) == [(10.0, 20.0, "cat"), (30.5, 40.0, "dog")], str(PP(pts)))
    check("parser TITIK Qwen: item tanpa point_2d dilewati, teks rusak -> list kosong",
          PP('[{"x": 1}]') == [] and PP("bukan json") == [])



def test_kaggle_download_matches_filename(tmpdir: Path) -> None:
    """[BARU 2026-09-14] `_download_from_kaggle()` dipakai BERSAMA oleh ~20
    skenario Fase A (satu dataset Kaggle slug utk semuanya, plus
    scenario_registry.jsonl) -- begitu dataset berisi >1 file, kode LAMA yang
    ambil ".jsonl PERTAMA yang ditemukan tanpa cek nama" beresiko menimpa file
    skenario dgn file skenario LAIN (atau registry) tergantung urutan filesystem
    yang TIDAK dijamin. Diverifikasi 2026-09-14: dicek 18 file skenario hasil
    live (kernel v1-v11), TIDAK ada bukti kontaminasi -- fix ini pengerasan
    struktural, BUKAN perbaikan atas kerusakan yang sudah terbukti terjadi.

    Simulasi isi `/tmp/kaggle_dl` (path yang di-hardcode method ini) dgn BANYAK
    file, termasuk decoy yang namanya sengaja beda dari target -- HARUS tetap
    mengambil yang cocok persis dgn `output_path.name`, bukan asal file pertama
    yang ditemukan `rglob`. subprocess.run di-patch supaya TIDAK benar2
    menjalankan `kaggle datasets download` (tidak butuh network/kredensial utk
    test lokal) -- method tetap memakai `/tmp/kaggle_dl` asli, dibersihkan di
    `finally` supaya tidak bocor ke test lain."""
    print("\n== Test: restore checkpoint mencocokkan NAMA file, bukan asal ambil ==")
    import shutil as shutil_module
    import subprocess

    import kaggle_checkpoint
    from kaggle_checkpoint import KaggleCheckpoint

    dl_dir = Path("/tmp/kaggle_dl")
    dl_dir.mkdir(parents=True, exist_ok=True)
    try:
        # Decoy yg akan ditemukan LEBIH DULU oleh glob tanpa-filter pada
        # BANYAK filesystem (nama lebih pendek/awal) -- isinya BEDA dari target.
        (dl_dir / "A1_rex-omni_detection.jsonl").write_text(
            '{"sample_id": "SALAH_should_not_appear", "match": {}}\n'
        )
        (dl_dir / "scenario_registry.jsonl").write_text(
            '{"scenario_id": "A1", "status": "done"}\n'  # TANPA "sample_id"
        )
        (dl_dir / "A5_qwen2.5-vl_detection.jsonl").write_text(
            '{"sample_id": "BENAR_target_sample", "match": {}}\n'
        )

        orig_run = subprocess.run

        def fake_run(cmd, **kwargs):
            if isinstance(cmd, str) and "datasets download" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            return orig_run(cmd, **kwargs)

        kaggle_checkpoint.subprocess.run = fake_run
        try:
            ck = KaggleCheckpoint(tmpdir / "A5_qwen2.5-vl_detection.jsonl",
                                  dataset_slug="fake/dataset", auto_sync=False, batch_size=25)
            ok = ck._download_from_kaggle()
        finally:
            kaggle_checkpoint.subprocess.run = orig_run

        check("download restore berhasil (fail-soft tidak triggered)", ok is True)
        restored = (tmpdir / "A5_qwen2.5-vl_detection.jsonl").read_text()
        check("file yang di-restore ISINYA file TARGET (bukan decoy/registry)",
              "BENAR_target_sample" in restored, restored)
        check("file decoy/registry TIDAK ikut tersalin",
              "SALAH_should_not_appear" not in restored and '"scenario_id"' not in restored,
              restored)
    finally:
        shutil_module.rmtree(dl_dir, ignore_errors=True)



if __name__ == "__main__":
    main()
