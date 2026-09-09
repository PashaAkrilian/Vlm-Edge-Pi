#!/usr/bin/env python3
"""
Self-test harness -- jalan 100% lokal, TANPA GPU, TANPA Kaggle, TANPA download
apapun. Tujuannya membuktikan logika checkpoint/resume & metrics BENAR sebelum
harness ini dipakai untuk membakar kuota GPU/TPU Kaggle sungguhan (prinsip yang
sama dengan "wajib simulasi lokal sebelum beli Pi fisik" di MEMORY.md, diterapkan
ke kode).

Jalankan: python3 scripts/eval/test_harness_local.py
Keluar exit code 0 kalau semua PASS, exit code 1 kalau ada yang FAIL.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checkpoint import ResumableCheckpoint  # noqa: E402
from metrics import ParseFailure, box_iou, match_predictions, normalize_box  # noqa: E402
from models.kaggle_cache import cache_handle  # noqa: E402

_failures: list[str] = []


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


def main() -> None:
    tmpdir = Path(tempfile.mkdtemp(prefix="vlm_edge_pi_harness_test_"))
    print(f"(direktori sementara: {tmpdir})")
    try:
        test_kaggle_cache_handle()
        test_normalize_box()
        test_box_iou()
        test_match_predictions()
        test_checkpoint_basic(tmpdir)
        test_checkpoint_resume_matches_fresh_run(tmpdir)
        test_checkpoint_corrupted_line(tmpdir)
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


if __name__ == "__main__":
    main()
