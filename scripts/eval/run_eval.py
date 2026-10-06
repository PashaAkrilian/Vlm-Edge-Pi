#!/usr/bin/env python3
"""
Entry point harness evaluasi. Jalan di 2 mode:

  --dry-run   : model = MockModelAdapter, dataset = synthetic. TIDAK butuh GPU,
                TIDAK download apapun, TIDAK butuh Kaggle. Untuk menguji harness
                (checkpoint/resume, metrics) di laptop lokal SEBELUM kirim ke
                Kaggle -- lihat .agent/MEMORY.md: "wajib diuji dulu secara lokal/simulasi
                sebelum pakai resource asli", prinsip yang sama dipakai di sini
                untuk kode, bukan cuma untuk keputusan beli hardware.

  (default)   : model & dataset asli (Rex-Omni + COCO). HANYA jalan di kernel
                Kaggle (butuh GPU/TPU/CPU kuat + dataset ter-attach). BELUM
                dipush ke Kaggle -- lihat scripts/kaggle/eval-calibration/README.md.

Fitur anti-Kaggle-timeout (12 jam limit):
  --time-budget-hours : batas waktu kernel dalam jam (default: 11.5 = 12 jam - 30 menit margin)
  --kaggle-dataset    : upload checkpoint ke Kaggle Dataset privat per batch
  --flush-before-kill : auto-flush ke Kaggle sebelum waktu habis

Contoh pakai (lokal, sekarang):
    python scripts/eval/run_eval.py --dry-run --n-samples 20

Contoh pakai (Kaggle, anti-timeout):
    python scripts/eval/run_eval.py --model rex-omni --task detection \\
        --dataset coco --n-samples 500 \\
        --output /kaggle/working/results.jsonl \\
        --kaggle-dataset username/my-checkpoints \\
        --time-budget-hours 11.5 \\
        --checkpoint-every 10
"""

from __future__ import annotations

import argparse
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checkpoint import ResumableCheckpoint  # noqa: E402
from models.base import (  # noqa: E402
    TaskNotImplementedError,
    TaskUnsupportedByModelError,
)
from metrics import (  # noqa: E402
    ParseFailure,
    aggregate_f1,
    match_points,
    match_predictions,
    merge_boxes_by_normalized_text,
    normalize_box,
)


MODEL_REGISTRY = {
    "rex-omni": ("models.rex_omni", "RexOmniAdapter"),
    "qwen2.5-vl": ("models.qwen25vl", "Qwen25VLAdapter"),
    "locateanything": ("models.locate_anything", "LocateAnythingAdapter"),
    "internvl2": ("models.internvl2", "InternVL2Adapter"),
    "internvl3": ("models.internvl3", "InternVL3Adapter"),
    "yolo-world": ("models.yolo_world", "YOLOWorldAdapter"),
}
# Model Fase B (di LUAR MODEL_REGISTRY: scenario_matrix.MODELS == MODEL_REGISTRY dijaga uji sinkron utk matriks Fase A).
# --adapter = path berkas model-<level>.gguf (mmproj default mmproj-f16.gguf di folder yang sama; lihat models/rex_omni_gguf.py)
PHASE_B_MODELS = {
    "rex-omni-gguf": ("models.rex_omni_gguf", "RexOmniGGUFAdapter"),
}

"""5 model final (desain-penelitian.md §2.1). Rex-Omni sudah divalidasi live 3x di
Kaggle (lihat .agent/HANDOFF.md); 4 lainnya BELUM PERNAH DITES LIVE -- ditulis dari
riset dokumentasi resmi, lihat docstring masing-masing file untuk detail &
keterbatasan yang diketahui."""


def build_model(name: str, dry_run: bool, adapter: str | None = None):
    """`adapter` [BARU 2026-10-01, tuning seimbang K5]: jalur adapter LoRA / bobot hasil tuning; hanya adaptor
    Rex-Omni, Qwen2.5-VL dan YOLO-World yang menerimanya (lainnya -> TypeError, memang tidak didukung)."""
    if dry_run:
        from models.mock import MockModelAdapter

        return MockModelAdapter()
    registry = {**MODEL_REGISTRY, **PHASE_B_MODELS}
    if name not in registry:
        raise ValueError(
            f"Model '{name}' tidak dikenal. Pilihan: {list(registry)} "
            f"(lihat desain-penelitian.md §2.1)."
        )
    module_name, class_name = registry[name]
    import importlib

    module = importlib.import_module(module_name)
    cls = getattr(module, class_name)
    return cls(adapter_path=adapter) if adapter else cls()


def build_dataset(name: str, dry_run: bool, n_samples: int, seed: int, offset: int = 0, task: str = "detection"):
    """[BARU 2026-09-12] Parameter `task` menentukan LOADER mana yang dipakai
    saat `name == "coco"` -- Detection pakai box (`coco_detection.py`), Pointing
    pakai mask segmentasi (`coco_pointing.py`, dataclass beda: `PointingSampleRef`).
    Gambar & anotasi SUMBER-nya sama persis (file COCO yg sama), cuma field yang
    diekstrak beda (`bbox` vs `segmentation`) -- lihat docstring coco_pointing.py."""
    if dry_run:
        if task == "pointing":
            from datasets.synthetic import load_samples_pointing

            return load_samples_pointing(n_samples=n_samples)
        if task == "visual_prompting":
            from datasets.synthetic import load_samples_visual_prompting

            return load_samples_visual_prompting(n_samples=n_samples)
        if task == "ocr":
            from datasets.synthetic import load_samples_ocr

            return load_samples_ocr(n_samples=n_samples)
        from datasets.synthetic import load_samples

        return load_samples(n_samples=n_samples)
    if task == "ocr":
        # OCR pakai dataset SENDIRI (TotalText, anotasi eval resmi Rex-Omni) --
        # bukan COCO. Nama dataset di CLI diabaikan di sini secara sadar: tidak ada
        # varian OCR lain yg didukung saat ini, dan run_fase_a.py tetap mengirim
        # `--dataset coco` seragam utk semua skenario.
        from datasets.ocr_totaltext import load_samples

        return load_samples(n_samples=n_samples, seed=seed, offset=offset)
    if name == "coco" and task == "visual_prompting":
        from datasets.coco_visual_prompting import load_samples

        return load_samples(n_samples=n_samples, seed=seed, offset=offset)
    if name == "coco" and task == "pointing":
        from datasets.coco_pointing import load_samples

        return load_samples(n_samples=n_samples, seed=seed, offset=offset)
    if name == "coco":
        from datasets.coco_detection import load_samples

        return load_samples(n_samples=n_samples, seed=seed, offset=offset)
    # [BARU 2026-09-27] Domain tambahan Fase A (A25-A40, Tabel A3 keandalan lintas
    # domain, ala Abdelkader 2026) -- HANYA task Detection. Pola sampling identik
    # dgn COCO (lihat datasets/_domain.py).
    domain_loaders = {
        "visdrone": "datasets.visdrone_detection",
        "brain_tumor": "datasets.brain_tumor_detection",
        "carparts": "datasets.carparts_detection",
        "ham10000": "datasets.ham10000_detection",
    }
    if name in domain_loaders:
        if task != "detection":
            raise ValueError(f"Dataset '{name}' hanya disiapkan utk task detection, bukan '{task}'")
        import importlib

        return importlib.import_module(domain_loaders[name]).load_samples(
            n_samples=n_samples, seed=seed, offset=offset)
    raise ValueError(
        f"Dataset '{name}' belum diimplementasikan. Dataset lain (LVIS, RefCOCOg, "
        f"VisDrone, Dense200, dst) menyusul bertahap -- lihat desain-penelitian.md §2.2."
    )


def run(args: argparse.Namespace, on_batch=None) -> dict:
    """`on_batch`: dipanggil tiap `args.checkpoint_every` sample selesai. Default-nya
    cuma log ke stdout (cukup untuk lokal/dry-run). Kernel Kaggle
    (scripts/kaggle/eval-calibration/run_calibration.py) mengoper callback lain di
    sini yang beneran upload ke Kaggle Dataset privat (desain-penelitian.md §8.2) --
    lewat parameter, BUKAN edit file ini, supaya satu run_eval.py yang sama dipakai
    baik lokal maupun di Kaggle (tidak ada duplikasi/fork logic)."""
    model = build_model(args.model, args.dry_run, getattr(args, "adapter", None))
    # getattr dgn default 0 -- `offset` BARU 2026-09-10 (sampling disjoint antar fase,
    # §7), argparse.Namespace dari CLI lama/run_fase_a.py yang belum diupdate tetap
    # jalan (offset=0 -- perilaku identik dgn sebelum field ini ada).
    dataset = build_dataset(
        args.dataset, args.dry_run, args.n_samples, args.seed, getattr(args, "offset", 0),
        task=args.task,
    )

    # ── Time Budget (anti Kaggle timeout) ──
    time_budget = None
    if args.time_budget_hours and args.time_budget_hours > 0:
        from time_budget import TimeBudget, AdaptiveBatchSizer
        time_budget = TimeBudget(total_hours=args.time_budget_hours)
        batch_sizer = AdaptiveBatchSizer(time_budget)
        print(f"[run_eval] ⏱  Time budget: {args.time_budget_hours} jam "
              f"(margin {args.time_budget_hours * 60 - 720:.0f} menit sebelum kill)")
    else:
        print("[run_eval] ⚠️  Tidak ada time budget — berjalan tanpa batas waktu "
              "(aman untuk dry-run/lokal, BERISIKO untuk Kaggle)")

    # ── Kaggle Checkpoint (upload/download) ──
    checkpoint = None
    if args.kaggle_dataset:
        from kaggle_checkpoint import KaggleCheckpoint
        checkpoint = KaggleCheckpoint(
            output_path=args.output,
            dataset_slug=args.kaggle_dataset,
            on_batch=on_batch,
            batch_size=args.checkpoint_every,
            auto_sync=True,
        )
        print(f"[run_eval] 🔗 Kaggle Dataset: {args.kaggle_dataset}")
        print(f"[run_eval] 📥 Checkpoint synced: {len(checkpoint.done_ids)} records")
    else:
        checkpoint = ResumableCheckpoint(args.output, on_batch=on_batch,
                                         batch_size=args.checkpoint_every)

    # ── Graceful shutdown handler ──
    _shutdown_requested = False

    def _signal_handler(signum, frame):
        nonlocal _shutdown_requested
        _shutdown_requested = True
        print(f"\n[run_eval] ⚠️  Signal {signum} diterima — flush checkpoint sebelum stop...")

    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)

    # ── Main eval loop ──
    n_skipped_resume = 0
    n_processed = 0

    print(f"[run_eval] model={model.name} dry_run={args.dry_run} output={args.output}")
    print(f"[run_eval] {len(checkpoint.done_ids)} sample sudah selesai sebelumnya (resume)")

    t_load0 = time.time()
    model.load()
    print(f"[run_eval] Model dimuat dalam {time.time() - t_load0:.1f}s")

    for sample in dataset:
        # ── Time budget check ──
        if time_budget and not time_budget.has_time():
            print(f"\n[run_eval] 🛑  Time budget habis — stop setelah {n_processed} sample "
                  f"(sisa: {time_budget.remaining():.0f}s)")
            break

        # ── Graceful shutdown check ──
        if _shutdown_requested:
            print(f"\n[run_eval] ⚠️  Shutdown requested — stop setelah {n_processed} sample")
            break

        if checkpoint.is_done(sample.sample_id):
            n_skipped_resume += 1
            continue

        # ── Isolasi kegagalan per-sampel (BARU 2026-09-08) ──
        # 1 gambar rusak/aneh (mis. CMYK/corrupt -- terbukti terjadi di subset
        # acak COCO val2017 saat run sungguhan pertama) TIDAK BOLEH menggagalkan
        # seluruh run 500 sampel yang sudah berjalan berjam-jam. Ditangkap di
        # sini (bukan cuma di load_image) supaya predict_detection() yang gagal
        # (mis. OOM sesaat, error decode model) juga tidak fatal. Skema
        # "status": "load_error" konsisten dengan pola parse_error di
        # Schema.md §5.3 (metrik dinolkan, TAPI sample_id tetap ditandai
        # selesai/`checkpoint.append` supaya tidak retry tanpa henti tiap resume).
        try:
            image = sample.load_image()
            w, h = image.size
            match_totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
            per_category = {}

            if args.task == "pointing":
                # [BARU 2026-09-12] Pointing: match point-in-mask (Schema.md §6.1),
                # BUKAN IoU box -- tidak ada normalize_box/ParseFailure (titik tunggal
                # tidak punya konsep "degenerate" spt box x1>=x2). `raw["points"]`
                # (BUKAN "boxes") dari predict_pointing() -- lihat base.py.
                t0 = time.time()
                raw = model.predict_pointing(image, sample.categories)
                latency_s = time.time() - t0

                for cat in sample.categories:
                    gt_masks = sample.ground_truth_masks.get(cat, [])
                    pred_points = raw["points"].get(cat, [])
                    m = match_points(pred_points, gt_masks)
                    per_category[cat] = {
                        "true_positive": m.true_positive,
                        "false_positive": m.false_positive,
                        "false_negative": m.false_negative,
                        "parse_failures": 0,
                        # gt_masks SENGAJA TIDAK disimpan di sini (bisa besar --
                        # poligon kompleks puluhan-ratusan titik per instance,
                        # lihat pelajaran file 5.2MB LocateAnything .agent/HANDOFF.md
                        # 2026-09-12) -- rekonstruksi dari file anotasi COCO asli
                        # via sample_id kalau perlu debug spesifik.
                        "pred_points": [[round(v, 1) for v in p] for p in pred_points],
                    }
                    for k in match_totals:
                        match_totals[k] += per_category[cat][k]
            elif args.task == "ocr":
                # [BARU 2026-09-13] OCR: matching IoU box ≥0.5 SAMA spt Detection
                # (anotasi resmi TotalText berbasis BOX, bukan poligon -- lihat
                # datasets/ocr_totaltext.py), TAPI dgn 2 perbedaan wajib:
                #
                #  (a) Kunci pencocokan = STRING TEKS yg DINORMALISASI protokol
                #      resmi (metrics.normalize_ocr_text: lowercase + buang
                #      non-huruf). Tanpa ini "STOP" vs "stop" dihitung salah baca,
                #      padahal eval resmi menganggapnya sama.
                #
                #  (b) Iterasi atas GABUNGAN kunci GT **dan** prediksi -- BUKAN
                #      `sample.categories` spt cabang lain. Kritikal: model TIDAK
                #      diberi tahu daftar teks (justru itu yg harus dibaca), jadi
                #      kata hasil salah-baca/halusinasi punya kunci di luar GT.
                #      Kalau hanya kunci GT yg diiterasi (pola cabang Detection),
                #      box2 itu TIDAK PERNAH terhitung FP -> presisi jadi terlalu
                #      bagus secara artifisial. Eval resmi pun memasukkannya ke
                #      penyebut presisi (total_pred_count di other_metric.py).
                t0 = time.time()
                raw = model.predict_ocr(image)
                latency_s = time.time() - t0

                gt_by_text = merge_boxes_by_normalized_text(sample.ground_truth)
                pred_by_text = merge_boxes_by_normalized_text(raw.get("boxes") or {})

                for key in sorted(set(gt_by_text) | set(pred_by_text)):
                    gt_boxes = [normalize_box(b, w, h, "xyxy_abs") for b in gt_by_text.get(key, [])]

                    pred_boxes = []
                    n_parse_failures = 0
                    for b in pred_by_text.get(key, []):
                        try:
                            pred_boxes.append(normalize_box(b, w, h, "xyxy_abs"))
                        except ParseFailure:
                            n_parse_failures += 1

                    m = match_predictions(pred_boxes, gt_boxes, n_parse_failures=n_parse_failures)
                    per_category[key] = {
                        "true_positive": m.true_positive,
                        "false_positive": m.false_positive,
                        "false_negative": m.false_negative,
                        "parse_failures": m.parse_failures,
                        "pred_boxes": [[round(v, 1) for v in b] for b in pred_boxes],
                        "gt_boxes": [[round(v, 1) for v in b] for b in gt_boxes],
                    }
                    for k in match_totals:
                        match_totals[k] += per_category[key][k]
            else:
                # Detection & Visual Prompting: matching IDENTIK (IoU box ≥0.5,
                # Schema.md §6.1) -- cuma cara memanggil model yang beda (VP
                # mengirim box contoh, bukan nama kategori).
                t0 = time.time()
                if args.task == "visual_prompting":
                    raw = model.predict_visual_prompting(image, sample.example_boxes)
                else:
                    raw = model.predict_detection(image, sample.categories)
                latency_s = time.time() - t0

                for cat in sample.categories:
                    gt_boxes_raw = sample.ground_truth.get(cat, [])
                    pred_boxes_raw = raw["boxes"].get(cat, [])

                    gt_boxes = [normalize_box(b, w, h, "xyxy_abs") for b in gt_boxes_raw]

                    pred_boxes = []
                    n_parse_failures = 0
                    for b in pred_boxes_raw:
                        try:
                            pred_boxes.append(normalize_box(b, w, h, "xyxy_abs"))
                        except ParseFailure:
                            n_parse_failures += 1

                    m = match_predictions(pred_boxes, gt_boxes, n_parse_failures=n_parse_failures)
                    per_category[cat] = {
                        "true_positive": m.true_positive,
                        "false_positive": m.false_positive,
                        "false_negative": m.false_negative,
                        "parse_failures": m.parse_failures,
                        # [BARU 2026-09-10] Box mentah (skala [0,1000], format yxyx) --
                        # supaya sisa gap presisi vs paper (desain-penelitian.md §8.1) bisa
                        # dibedah offline: duplikat prediksi vs halusinasi vs near-miss
                        # IoU, tanpa perlu re-run GPU lagi tiap kali analisis berubah.
                        # Dibulatkan 1 desimal supaya ukuran JSONL tidak membengkak.
                        "pred_boxes": [[round(v, 1) for v in b] for b in pred_boxes],
                        "gt_boxes": [[round(v, 1) for v in b] for b in gt_boxes],
                    }
                    for k in match_totals:
                        match_totals[k] += per_category[cat][k]

            record = {
                "sample_id": sample.sample_id,
                "model": model.name,
                "accelerator": getattr(model, "accelerator", "n/a"),
                "latency_s": round(latency_s, 4),
                "image_size": [w, h],
                "match": match_totals,
                "match_per_category": per_category,
            }
            # [BARU 2026-09-10] raw_output disimpan HANYA kalau model tidak
            # menghasilkan box SAMA SEKALI (semua kategori kosong) -- ditemukan
            # perlu setelah 2 kali gagal diagnosis InternVL2 Fase A (F1=0.0000
            # tanpa exception, tanpa parse_failures -- tidak ada cara tahu APA yang
            # sebenarnya dihasilkan model tanpa ini). TIDAK disimpan untuk semua
            # sample (model yang jalan normal, mis. Rex-Omni, tidak perlu -- bikin
            # JSONL bengkak tanpa manfaat diagnostik krn boxnya sudah lengkap di
            # pred_boxes).
            # [BARU 2026-09-12] key hasil beda per task ("boxes" vs "points") --
            # getattr-style .get() ganda supaya generik tanpa if/else task lagi.
            raw_results = raw.get("boxes") if args.task != "pointing" else raw.get("points")
            if not any((raw_results or {}).values()):
                record["raw_output"] = raw.get("raw_output", "")
            checkpoint.append(record)
        except (TaskUnsupportedByModelError, TaskNotImplementedError):
            # ⚠️ [FIX 2026-09-13, bug TERBUKTI dari hasil Fase A kernel v9] Dua
            # exception ini adalah properti MODEL/KODE, bukan kegagalan satu sampel
            # -- kalau sampel pertama melemparnya, 300 sampel berikutnya PASTI sama.
            # Sebelum fix ini keduanya ikut tertangkap `except Exception` di bawah,
            # sehingga skenario A19 (yolo-world/visual_prompting) menghasilkan 300
            # record `load_error` lalu ditandai "done" dengan F1=0.0000 -- dan Task
            # Coverage YOLO-World terhitung 3/4, padahal temuan yang BENAR adalah
            # "— model tidak mampu" dengan coverage 2/4. Itu bukan cuma boros waktu,
            # itu KESIMPULAN ILMIAH YANG SALAH: "model mencoba lalu gagal" vs "model
            # memang tidak punya jalur untuk task ini" adalah klaim yang berbeda.
            # Diteruskan ke atas supaya run_fase_a.py bisa menandai skenario dgn
            # `task_unsupported_by_model=True` (lihat handler di sana).
            raise
        except Exception as e:
            # [FIX 2026-09-10] traceback LENGKAP disimpan (bukan cuma str(e)) --
            # ditemukan penting saat debug LocateAnything Fase A kernel v2:
            # "NotImplementedError: self._attn_implementation='eager'" saja TIDAK
            # cukup utk tahu baris/fungsi mana yang raise, terpaksa nebak. traceback
            # module dipakai (bukan e.__traceback__ langsung) supaya hasilnya string
            # yg aman ditulis JSONL (JSON tidak bisa serialize objek traceback).
            import traceback
            tb_str = traceback.format_exc()
            print(f"[run_eval] ⚠️  Sample {sample.sample_id} GAGAL ({type(e).__name__}: {e}) -- dilewati, dicatat sebagai load_error")
            checkpoint.append(
                {
                    "sample_id": sample.sample_id,
                    "model": model.name,
                    "accelerator": getattr(model, "accelerator", "n/a"),
                    "status": "load_error",
                    "error": f"{type(e).__name__}: {e}",
                    "traceback": tb_str,
                    "match": {"true_positive": 0, "false_positive": 0, "false_negative": 0},
                    "match_per_category": {},
                }
            )
        n_processed += 1

        # ── Time budget: adaptif batch size + status log ──
        if time_budget:
            time_budget.tick()
            if n_processed % 10 == 0:
                print(f"   {time_budget.format_status()}")

            # Adaptif batch size: upload lebih sering saat waktu mepet
            if time_budget.should_flush() and hasattr(checkpoint, 'force_upload'):
                print("[run_eval] ⚠️  Flush paksa ke Kaggle (waktu mepet)...")
                checkpoint.force_upload()

    # ── Cleanup: unload model + final flush ──
    model.unload()

    # Final flush ke Kaggle Dataset
    if hasattr(checkpoint, 'force_upload'):
        print("[run_eval] 📤 Final upload ke Kaggle Dataset...")
        checkpoint.force_upload()

    # ── Summary ──
    all_records = checkpoint.read_all()
    summary = aggregate_f1(all_records)
    summary["n_processed_this_run"] = n_processed
    summary["n_skipped_resume"] = n_skipped_resume
    summary["n_total_in_checkpoint"] = len(all_records)

    if time_budget:
        summary["time_budget"] = time_budget.status().__dict__
        summary["time_budget"]["formatted"] = time_budget.format_status()

    print("\n=== RINGKASAN ===")
    for k, v in summary.items():
        print(f"  {k} = {v}")

    if time_budget:
        print(f"\n{time_budget.format_status()}")

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Pakai mock model + data sintetis (tes lokal, tanpa GPU)")
    parser.add_argument(
        "--model", default="rex-omni", choices=[*MODEL_REGISTRY, *PHASE_B_MODELS],
        help="Nama model (diabaikan kalau --dry-run). rex-omni sudah divalidasi "
             "live di Kaggle; 4 lainnya belum pernah dites live -- lihat "
             "docstring models/<nama>.py masing-masing.",
    )
    parser.add_argument("--task", default="detection", choices=["detection", "pointing", "visual_prompting", "ocr"], help="Task evaluasi. Keempatnya (detection/pointing/visual_prompting/ocr) = 4 task Fase A, desain-penelitian.md §12.1 Tabel A1")
    parser.add_argument("--adapter", default=None,
                        help="[BARU 2026-10-01] adapter LoRA / bobot hasil tuning (hanya rex-omni, qwen2.5-vl, yolo-world)")
    parser.add_argument("--dataset", default="coco", help="Nama dataset (diabaikan kalau --dry-run)")
    parser.add_argument("--n-samples", type=int, default=20, help="Jumlah sampel")
    parser.add_argument("--seed", type=int, default=42, help="Seed sampling (harus tetap sama lintas run, lihat desain-penelitian.md §6)")
    parser.add_argument("--offset", type=int, default=0, help="Indeks awal setelah shuffle -- sampling disjoint antar fase (desain-penelitian.md §7), lihat datasets/coco_detection.py")
    parser.add_argument("--output", default="scripts/eval/results/run.jsonl", help="Path output JSONL (resumable)")
    parser.add_argument("--checkpoint-every", type=int, default=25, help="Trigger hook checkpoint tiap N sample (desain-penelitian.md §8.2)")
    # ── Anti-timeout flags ──
    parser.add_argument("--time-budget-hours", type=float, default=0,
                        help="Batas waktu kernel dalam jam (0 = tanpa batas). "
                             "Rekomendasi Kaggle: 11.5 (12 jam - 30 menit margin)")
    parser.add_argument("--kaggle-dataset", default=None,
                        help="Kaggle Dataset slug (e.g., 'user/my-checkpoints') "
                             "untuk upload checkpoint per batch. Tanpa ini, "
                             "checkpoint hanya tersimpan lokal (hilang saat kernel selesai).")
    args = parser.parse_args()

    if args.dry_run and args.output == parser.get_default("output"):
        args.output = "scripts/eval/results/dry_run.jsonl"

    run(args)


if __name__ == "__main__":
    main()
