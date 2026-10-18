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
import label_norm  # noqa: E402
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


def _norm_detection(raw_boxes: dict, categories: list, gt_by_cat: dict, w: int, h: int, tiers: list) -> dict:
    """[BARU 2026-10-08, A-fix] Penilaian ulang dengan NORMALISASI LABEL (label_norm.py): kotak berlabel di luar kategori yang
    diminta ditugaskan ke kategori yang cocok lalu dicocokkan SAMA seperti jalur ketat. Jalur ketat TIDAK diubah.
    -> {tingkat: {"match": {tp,fp,fn}, "match_per_category": {kategori: {tp,fp,fn,parse_failures}}}}"""
    known = set(categories)
    result: dict = {}
    for tier in tiers:
        mapping = label_norm.assign_labels([lab for lab in raw_boxes if lab not in known], categories, tier)
        extra: dict = {}
        for lab, cat in mapping.items():
            if cat is not None:
                extra.setdefault(cat, []).extend(raw_boxes[lab])
        totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
        per: dict = {}
        for cat in categories:
            gts = [normalize_box(b, w, h, "xyxy_abs") for b in gt_by_cat.get(cat, [])]
            preds, n_pf = [], 0
            for b in list(raw_boxes.get(cat, [])) + extra.get(cat, []):
                try:
                    preds.append(normalize_box(b, w, h, "xyxy_abs"))
                except ParseFailure:
                    n_pf += 1
            m = match_predictions(preds, gts, n_parse_failures=n_pf)
            per[cat] = {"true_positive": m.true_positive, "false_positive": m.false_positive,
                        "false_negative": m.false_negative, "parse_failures": m.parse_failures}
            for k in totals:
                totals[k] += per[cat][k]
        result[tier] = {"match": totals, "match_per_category": per}
    return result


def _norm_pointing(raw_points: dict, categories: list, gt_masks_by_cat: dict, tiers: list) -> dict:
    """Analog `_norm_detection` untuk Pointing (titik di dalam mask GT)."""
    known = set(categories)
    result: dict = {}
    for tier in tiers:
        mapping = label_norm.assign_labels([lab for lab in raw_points if lab not in known], categories, tier)
        extra: dict = {}
        for lab, cat in mapping.items():
            if cat is not None:
                extra.setdefault(cat, []).extend(raw_points[lab])
        totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
        per: dict = {}
        for cat in categories:
            m = match_points(list(raw_points.get(cat, [])) + extra.get(cat, []), gt_masks_by_cat.get(cat, []))
            per[cat] = {"true_positive": m.true_positive, "false_positive": m.false_positive,
                        "false_negative": m.false_negative, "parse_failures": 0}
            for k in totals:
                totals[k] += per[cat][k]
        result[tier] = {"match": totals, "match_per_category": per}
    return result


def _norm_summary(records: list, tiers: list) -> dict:
    """F1 agregat per tingkat normalisasi; record tanpa `match_norm` (mis. galat muat) memakai angka ketatnya, sama seperti
    jalur ketat menghitungnya -- jumlah sampel kedua jalur identik."""
    out = {}
    for tier in tiers:
        pseudo = []
        for r in records:
            mn = (r.get("match_norm") or {}).get(tier)
            pseudo.append(mn if mn else {"match": r["match"], "match_per_category": r.get("match_per_category") or {}})
        out[f"f1_norm_{tier}"] = aggregate_f1(pseudo)["f1_at_iou0.5"]
    return out


def build_model(name: str, dry_run: bool, adapter: str | None = None, model_kwargs: dict | None = None):
    """`adapter` [BARU 2026-10-01, tuning seimbang K5]: jalur adapter LoRA / bobot hasil tuning; hanya adaptor
    Rex-Omni, Qwen2.5-VL dan YOLO-World yang menerimanya (lainnya -> TypeError, memang tidak didukung).
    `model_kwargs` [BARU 2026-10-08, A-fix]: argumen konstruktor tambahan per skenario (mis. `confidence_threshold`
    YOLO-World, `max_tiles`/`num_beams` InternVL). None/{} = perilaku lama persis."""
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
    kwargs = dict(model_kwargs or {})
    if adapter:
        kwargs["adapter_path"] = adapter
    return cls(**kwargs)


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
        # [BARU 2026-10-08, A-fix] domain navigasi (jalan raya) bertingkat cuaca/waktu -- lihat datasets/bdd100k_detection.py
        "bdd100k": "datasets.bdd100k_detection",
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
    model = build_model(args.model, args.dry_run, getattr(args, "adapter", None), getattr(args, "model_kwargs", None))
    # [BARU 2026-10-08, A-fix] Opsi simpan-lengkap (default MATI -> perilaku & ukuran berkas lama tidak berubah):
    #   save_raw    : `raw_output` SEMUA sampel + kotak/titik berlabel di luar kategori diminta (`unmatched_*`) --
    #                 syarat menilai ulang dengan normalisasi label tanpa inferensi baru (cacat validitas Qwen).
    #   save_scores : skor keyakinan tiap kotak prediksi (YOLO-World) -- syarat pemilihan ambang τ lewat validasi.
    save_raw = bool(getattr(args, "save_raw", False))
    save_scores = bool(getattr(args, "save_scores", False))
    norm_tiers = list(getattr(args, "norm_tiers", None) or [])   # mis. ["official", "plural"] -> lihat label_norm.py
    # getattr dgn default 0 -- `offset` BARU 2026-09-10 (sampling disjoint antar fase,
    # §7), argparse.Namespace dari CLI lama/run_fase_a.py yang belum diupdate tetap
    # jalan (offset=0 -- perilaku identik dgn sebelum field ini ada).
    dataset = build_dataset(
        args.dataset, args.dry_run, args.n_samples, args.seed, getattr(args, "offset", 0),
        task=args.task,
    )
    # [2026-10-11, A-fix] --shard "i/n":pecah dataset per-sampel (posisi enumerate % n == i) agar 1 skenario
    # mahal (mis. F26 Qwen x BDD ~500 dtk/sampel) bisa diparalelkan ke 2 GPU. Deterministik: urutan dataset
    # sama (seed+offset tetap) -> shard stabil lintas sesi/resume; tiap shard menulis file output SENDIRI
    # (outdir per pekerja) sehingga checkpoint/resume tetap per-shard tanpa konflik.
    shard = str(getattr(args, "shard", "") or "")
    if shard:
        si, sn = (int(x) for x in shard.split("/"))
        dataset = [s for k, s in enumerate(dataset) if k % sn == si]
        print(f"[run_eval] 🔀 shard {si}/{sn}: {len(dataset)} sample")

    # ── Time Budget (anti Kaggle timeout) ──
    time_budget = None
    if args.time_budget_hours and args.time_budget_hours > 0:
        from time_budget import TimeBudget, AdaptiveBatchSizer
        # [2026-10-18] flush_margin default 15 mnt dirancang utk budget RUN UTUH
        # (11.5h). Diterapkan pada budget PER-SKENARIO (~0.4-0.5h, fair-share) efeknya
        # kebalik: tiap skenario berhenti pada sisa <15 mnt -> run #2 semua skenario
        # stop di ~0.2h (n=138-175/500) walau budget 0.45h. Margin kini proporsional:
        # 10% budget, min 2 mnt, cap 15 mnt (run utuh tetap dpt 15 mnt).
        _margin_min = min(15.0, max(2.0, float(args.time_budget_hours) * 6.0))
        time_budget = TimeBudget(total_hours=args.time_budget_hours,
                                 flush_margin_minutes=_margin_min)
        batch_sizer = AdaptiveBatchSizer(time_budget)
        print(f"[run_eval] ⏱  Time budget: {args.time_budget_hours} jam "
              f"(flush margin {_margin_min:.1f} menit)")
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
    # [2026-10-18] Gagal BERUNTUN = masalah sistemik (server mati massal dsb).
    # Run #2: B13-B15 menulis 200 load_error lalu tetap ditandai 'done' F1=0 --
    # status 'selesai' PALSU. Lewat ambang ini skenario dihentikan + error diangkat;
    # matrix TIDAK mark_done dan menghapus file hasil (retry bersih run berikutnya).
    consec_fail = 0
    fatal_error: Exception | None = None
    import os as _os
    MAX_CONSEC_FAIL = int(_os.environ.get("EVAL_MAX_CONSEC_FAIL", "30"))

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
            # [BARU 2026-10-16, Fase B B25-B28] --resize "WxH": kontrol resolusi input.
            # (w,h) = dimensi ASLI -> GT/mask/image_size TIDAK berubah; (pw,ph) = dimensi
            # input model (ruang koordinat prediksi). Pecahan [0,1000] keduanya setara utk
            # IoU 0,5. Via getattr(default="") supaya Namespace lama run_fase_a.py (tanpa
            # field `resize`) tetap jalan persis seperti sebelumnya. Parser Rex-Omni
            # mengembalikan koordinat dgn skala gambar PASSED (rex_omni/parser.py:
            # x = bin/999*w dgn w = image.size) -- dikonfirmasi ke source 2026-10-16.
            resize = str(getattr(args, "resize", "") or "")
            if resize:
                from PIL import Image as _PILImage
                rw_, rh_ = (int(v) for v in resize.lower().replace("×", "x").split("x"))
                image = image.resize((rw_, rh_), _PILImage.BICUBIC)
            pw, ph = image.size
            match_totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
            per_category = {}
            unmatched_payload = None   # kotak/titik berlabel di luar kategori diminta (hanya diisi bila save_raw)
            record_norm = None         # penilaian ulang dgn normalisasi label (hanya bila norm_tiers)

            if args.task == "pointing":
                # [BARU 2026-09-12] Pointing: match point-in-mask (Schema.md §6.1),
                # BUKAN IoU box -- tidak ada normalize_box/ParseFailure (titik tunggal
                # tidak punya konsep "degenerate" spt box x1>=x2). `raw["points"]`
                # (BUKAN "boxes") dari predict_pointing() -- lihat base.py.
                t0 = time.time()
                raw = model.predict_pointing(image, sample.categories)
                latency_s = time.time() - t0
                if (pw, ph) != (w, h):
                    # Titik dari parser = px gambar PASSED (input) -> balik ke ruang px
                    # ASLI sebelum match (gt_masks = poligon px asli COCO). Juga berlaku
                    # utk unmatched_points (save_raw) & _norm_pointing di bawah karena
                    # raw["points"] dimutasi in-place di sini.
                    sx_, sy_ = w / pw, h / ph
                    raw["points"] = {lab: [[p[0] * sx_, p[1] * sy_] + list(p[2:]) for p in pts]
                                     for lab, pts in (raw.get("points") or {}).items()}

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
                if save_raw:
                    known = set(sample.categories)
                    unmatched_payload = {"unmatched_points": {
                        lab: [[round(v, 1) for v in p] for p in pts]
                        for lab, pts in (raw.get("points") or {}).items() if lab not in known}}
                if norm_tiers:
                    record_norm = _norm_pointing(raw.get("points") or {}, list(sample.categories),
                                                 sample.ground_truth_masks, norm_tiers)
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
                            pred_boxes.append(normalize_box(b, pw, ph, "xyxy_abs"))   # ruang input (resize), GT tetap asli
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
                    ex_boxes = sample.example_boxes
                    if (pw, ph) != (w, h):
                        # Box contoh dikirim ke model dlm px gambar PASSED (wrapper
                        # memakai image_width/height = dimensi input utk menskalakan
                        # visual_prompt_boxes) -> diskalakan MAJU ke ruang resized.
                        fx_, fy_ = pw / w, ph / h
                        ex_boxes = {lab: [[b[0] * fx_, b[1] * fy_, b[2] * fx_, b[3] * fy_] for b in bxs]
                                    for lab, bxs in sample.example_boxes.items()}
                    raw = model.predict_visual_prompting(image, ex_boxes)
                else:
                    raw = model.predict_detection(image, sample.categories)
                latency_s = time.time() - t0

                for cat in sample.categories:
                    gt_boxes_raw = sample.ground_truth.get(cat, [])
                    pred_boxes_raw = raw["boxes"].get(cat, [])

                    gt_boxes = [normalize_box(b, w, h, "xyxy_abs") for b in gt_boxes_raw]

                    pred_boxes = []
                    pred_scores = []
                    scores_raw = (raw.get("scores") or {}).get(cat) if save_scores else None
                    n_parse_failures = 0
                    for bi, b in enumerate(pred_boxes_raw):
                        try:
                            pred_boxes.append(normalize_box(b, pw, ph, "xyxy_abs"))   # ruang input (resize), GT tetap asli
                            if scores_raw is not None and bi < len(scores_raw):
                                pred_scores.append(scores_raw[bi])   # selaras dengan pred_boxes (kotak degenerate ikut dibuang)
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
                    if scores_raw is not None:
                        per_category[cat]["pred_scores"] = [round(float(sc), 5) for sc in pred_scores]
                    for k in match_totals:
                        match_totals[k] += per_category[cat][k]
                if save_raw:
                    known = set(sample.categories)
                    un: dict = {}
                    for lab, bxs in (raw.get("boxes") or {}).items():
                        if lab in known:
                            continue
                        nb = []
                        for b in bxs:
                            try:
                                nb.append([round(v, 1) for v in normalize_box(b, pw, ph, "xyxy_abs")])
                            except ParseFailure:
                                pass
                        un[lab] = nb
                    if un:
                        unmatched_payload = {"unmatched_boxes": un}
                if norm_tiers and args.task == "detection":
                    # ⚠️ kombinasi --resize + norm_tiers TIDAK didukung (fungsi ini
                    # memakai 1 pasang dimensi utk GT & pred); Fase B tidak memakai
                    # norm_tiers, Fase A tidak memakai --resize.
                    record_norm = _norm_detection(raw.get("boxes") or {}, list(sample.categories),
                                                  sample.ground_truth, w, h, norm_tiers)

            record = {
                "sample_id": sample.sample_id,
                "model": model.name,
                "accelerator": getattr(model, "accelerator", "n/a"),
                "latency_s": round(latency_s, 4),
                "image_size": [w, h],
                "match": match_totals,
                "match_per_category": per_category,
            }
            if (pw, ph) != (w, h):
                # ruang koordinat PREDIKSI (hanya berbeda kalau --resize dipakai);
                # image_size tetap dimensi asli (GT) — lihat §12.2 desain-penelitian.md
                record["input_size"] = [pw, ph]
            if save_raw:
                record["raw_output"] = raw.get("raw_output", "")
                if unmatched_payload:
                    record.update(unmatched_payload)
            if record_norm:
                record["match_norm"] = record_norm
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
            consec_fail = 0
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
            consec_fail += 1
            if consec_fail >= MAX_CONSEC_FAIL:
                fatal_error = RuntimeError(
                    f"FATAL_SAMPLE_STREAK: {consec_fail} sampel beruntun gagal -- "
                    f"terakhir {type(e).__name__}: {e}"
                )
        n_processed += 1
        if fatal_error is not None:
            print(f"[run_eval] 🛑 {fatal_error} -- hentikan skenario ini", flush=True)
            break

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

    # [2026-10-18] Streak gagal -> naikkan error SETELAH unload+flush (resource
    # beres), sebelum summary: matrix memakai penanda FATAL_SAMPLE_STREAK utk tidak
    # mark_done + menghapus file agar run berikutnya mulai bersih.
    if fatal_error is not None:
        raise fatal_error

    # ── Summary ──
    all_records = checkpoint.read_all()
    summary = aggregate_f1(all_records)
    if norm_tiers:
        summary.update(_norm_summary(all_records, norm_tiers))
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
    parser.add_argument("--shard", default="",
                        help="[A-fix] Pecah dataset per-sampel 'i/n' (mis. '0/2' & '1/2') utk paralel 1 "
                             "skenario mahal ke n GPU -- urutan dataset deterministik, tiap shard tulis file sendiri")
    parser.add_argument("--resize", default="",
                        help="[2026-10-16, Fase B B25-B28] Resize input sebelum inferensi, format 'WxH' (mis. '640x640'). "
                             "Default '' = asli (perilaku lama identik). GT tetap pakai dimensi asli, prediksi otomatis "
                             "disamakan ruangnya (lihat cabang task di run())")
    args = parser.parse_args()

    if args.dry_run and args.output == parser.get_default("output"):
        args.output = "scripts/eval/results/dry_run.jsonl"

    run(args)


if __name__ == "__main__":
    main()
