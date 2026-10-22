#!/usr/bin/env python3
"""
Orchestrator Fase A — Seleksi Model (docs/riset/desain-penelitian.md §12.1, 20 skenario A1–A20:
5 model × 4 task). Sebelumnya HANYA didesain, belum ada kode sampai file ini ditulis
(2026-09-10) — lihat .agent/HANDOFF.md TODO lama "`run_fase_a.py` belum ada".

Cakupan versi ini (JUJUR, bukan diam-diam dikecilkan) -- lihat `SUPPORTED_TASKS`:
KEEMPAT task Fase A sekarang benar2 dieksekusi -- Detection (2026-09-10),
Pointing (2026-09-12), Visual Prompting (2026-09-13), OCR (2026-09-13) -- jadi
20 skenario (5 model x 4 task) semuanya dijalankan, TIDAK ada lagi yang dicatat
`status="not_implemented"`. Riwayat: versi sebelumnya cuma 2 task (10 skenario
jalan, 10 dicatat not_implemented) -- pembedaan `not_implemented` (kode KITA belum
ditulis) vs `task_unsupported_by_model` (klaim ilmiah Task Coverage: MODEL-nya yang
tidak mampu) tetap dipertahankan di registry, karena sekarang cuma alasan kedua yang
boleh muncul.

⚠️ [2026-09-12] Budget waktu SEKARANG fair-share per skenario tersisa + hard cap
2.5 jam/skenario (`MAX_PER_SCENARIO_HOURS`) -- BUKAN lagi "semua sisa waktu ke
skenario yang lagi jalan". Fix bug nyata: Fase A kernel v5 (LocateAnything
over-generation >9 jam) menghabiskan hampir seluruh budget bersama, skenario
berikutnya (InternVL2) cuma kebagian ~11 menit (0 sampel diproses) -- lihat
.agent/HANDOFF.md 2026-09-11/12.

Sampling: N=300 per §7, offset=0 (lihat datasets/coco_detection.py utk skema disjoint
lengkap: A=0, B=300, C=800, D=1100 — dicadangkan dari sekarang biar Fase B/C/D nanti
otomatis tidak beririsan tanpa perlu diingat manual).

Cara pakai (lokal, dry-run — TANPA GPU, TANPA Kaggle, verifikasi orkestrasi/skip-logic):
    python scripts/eval/run_fase_a.py --dry-run

Cara pakai (Kaggle, real):
    python scripts/eval/run_fase_a.py \\
        --output-dir /kaggle/working/fase_a \\
        --kaggle-dataset username/vlm-edge-pi-fase-a \\
        --time-budget-hours 11.5
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from models.base import TaskUnsupportedByModelError  # noqa: E402
from scenario_matrix import generate_scenario_matrix_a, generate_scenario_matrix_afix  # noqa: E402
from scenario_registry import ScenarioRegistry  # noqa: E402

N_SAMPLES = 300  # Fase A, §7
SEED = 42
OFFSET = 0  # Fase A dapat blok pertama -- lihat docstring coco_detection.py::load_samples


def sync_dir_to_kaggle(output_dir: Path, dataset_slug: str) -> bool:
    """Upload SELURUH isi output_dir (semua JSONL skenario + scenario_registry.jsonl)
    sbg 1 versi dataset -- BUKAN reuse KaggleCheckpoint (itu didesain utk 1 file
    per-sample, kalau dipakai bergantian utk 20 skenario file berbeda saling menimpa
    di versi 'latest' -- lihat komentar desain lengkap saat file ini ditulis, dicatat
    di .agent/HANDOFF.md 2026-09-10). Fail-soft: True/False, TIDAK raise."""
    if not output_dir.exists() or not any(output_dir.iterdir()):
        return False
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            for item in output_dir.iterdir():
                if item.is_file():
                    shutil.copy2(item, Path(tmpdir) / item.name)
            metadata = Path(tmpdir) / "dataset-metadata.json"
            metadata.write_text(json.dumps({
                "id": dataset_slug, "title": dataset_slug.split("/")[-1],
            }))
            result = subprocess.run(
                f"kaggle datasets version -p {tmpdir} -m 'fase_a sync' -r zip --quiet",
                shell=True, capture_output=True, text=True, timeout=600,
            )
            if result.returncode != 0:
                print(f"[run_fase_a] ⚠️  Sync ke Kaggle gagal: {result.stderr.strip()[:200]}")
                return False
            n_files = len(list(output_dir.iterdir()))
            print(f"[run_fase_a] ✅ Sync: {n_files} file → {dataset_slug}")
            return True
    except Exception as e:
        print(f"[run_fase_a] ⚠️  Sync ke Kaggle gagal ({type(e).__name__}: {e})")
        return False


def restore_dir_from_kaggle(output_dir: Path, dataset_slug: str) -> bool:
    """Kebalikan sync_dir_to_kaggle -- dipanggil SEKALI di awal run utk pulihkan
    progres dari kernel run sebelumnya (resume lintas restart kernel Kaggle).
    Fail-soft: dataset belum ada di run PERTAMA itu WAJAR, bukan error."""
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        # [2026-10-08, A-fix] folder unduhan UNIK per pemanggilan: dua pekerja paralel (1 per GPU) sebelumnya akan berbagi
        # /tmp/fase_a_dl dan bisa saling menyalin berkas hasil satu sama lain saat resume.
        dl_dir = Path(tempfile.mkdtemp(prefix="fase_a_dl_"))
        result = subprocess.run(
            f"kaggle datasets download -d {dataset_slug} --path {dl_dir} "
            f"--force --quiet",
            shell=True, capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            print(f"[run_fase_a] Belum ada progres tersimpan di Kaggle (run pertama?): "
                  f"{result.stderr.strip()[:150]}")
            return False
        for zf in dl_dir.glob("*.zip"):
            subprocess.run(f"unzip -o {zf} -d {dl_dir}", shell=True, check=True)
        n_restored = 0
        for jf in dl_dir.rglob("*.jsonl"):
            shutil.copy2(jf, output_dir / jf.name)
            n_restored += 1
        print(f"[run_fase_a] 📥 Restored {n_restored} file dari {dataset_slug}")
        return n_restored > 0
    except Exception as e:
        print(f"[run_fase_a] Restore gagal ({type(e).__name__}: {e}) -- mulai dari kosong")
        return False


SUPPORTED_TASKS = {"detection", "pointing", "visual_prompting", "ocr"}
"""Task yang punya adapter+dataset loader lengkap. Diperluas bertahap:
{"detection"} (2026-09-10) -> +pointing (2026-09-12) -> +visual_prompting
(2026-09-13) -> +ocr (2026-09-13). SEKARANG LENGKAP: keempat task Fase A
(desain-penelitian.md §12.1 Tabel A1) sudah punya implementasi nyata, jadi TIDAK
ADA lagi skenario berstatus `not_implemented` -- semua 20 skenario (5 model x 4
task) benar2 dieksekusi, dan satu2nya alasan sah sebuah sel tabel kosong adalah
`task_unsupported_by_model` (klaim ilmiah Task Coverage), bukan kode kita yang
belum ditulis.

Catatan `ocr`: TIDAK jadi butuh `polygon_iou`/`shapely` spt dugaan Schema.md
§6.2 -- anotasi eval RESMI Rex-Omni utk TotalText ternyata berbasis BOX
(repo HF `Mountchicken/Rex-Omni-EvalData` cuma punya folder `_annotations/
box_eval/`, TIDAK ada `polygon_eval/` -- diverifikasi lewat listing API HF
2026-09-13). Lihat datasets/ocr_totaltext.py."""


def scenario_output_path(output_dir: Path, scenario: dict) -> Path:
    return output_dir / f"{scenario['scenario_id']}_{scenario['model']}_{scenario['task']}.jsonl"


def run_scenario(
    scenario: dict, output_dir: Path, dry_run: bool, remaining_budget_hours: float, shard: str = ""
) -> dict:
    """Jalankan 1 skenario (task apa saja di SUPPORTED_TASKS) lewat run_eval.run()
    -- reuse penuh checkpoint/resume/time-budget yang sudah teruji (bukan ditulis
    ulang di sini). [GENERALISASI 2026-09-12] sebelumnya hardcode task="detection"."""
    import run_eval

    model_key = scenario["model"]
    task = scenario["task"]
    output_path = scenario_output_path(output_dir, scenario)

    args = argparse.Namespace(
        dry_run=dry_run,
        model=model_key,
        task=task,
        # A1-A24 tidak punya kunci `dataset` (= COCO); A25-A40 = domain Tabel A3.
        dataset=scenario.get("dataset", "coco"),
        n_samples=scenario.get("n_samples", N_SAMPLES) if not dry_run else 10,  # dry-run: kecil, cuma tes alur
        seed=SEED,
        offset=scenario.get("offset", OFFSET),   # A-fix: blok validasi/BDD punya offset sendiri; matriks A tidak punya kunci ini
        output=str(output_path),
        checkpoint_every=10,
        time_budget_hours=max(0.1, remaining_budget_hours),
        kaggle_dataset=None,  # per-sample sync TIDAK dipakai di sini, lihat docstring modul
        # [BARU 2026-10-08, A-fix] opsi per skenario; matriks A tidak punya kunci-kunci ini -> perilaku lama persis
        model_kwargs=scenario.get("model_kwargs"),
        save_raw=bool(scenario.get("save_raw", False)),
        save_scores=bool(scenario.get("save_scores", False)),
        norm_tiers=scenario.get("norm_tiers"),
        shard=shard,   # [2026-10-11] "i/n" = pecah dataset per-sampel utk paralel 1 skenario ke n GPU (lihat run_eval)
    )
    summary = run_eval.run(args)
    return {"summary": summary, "output_path": str(output_path)}


def run_fase_a(args: argparse.Namespace) -> dict:
    """Inti orkestrasi, DIPISAH dari main() (2026-09-10) -- supaya bisa dipanggil
    langsung sbg fungsi dari kernel wrapper Kaggle (scripts/kaggle/fase-a/), konsisten
    dgn pola run_eval.py (run(args) vs main()). `args` butuh field: dry_run,
    output_dir, kaggle_dataset, time_budget_hours, force_retry (lihat main() di bawah
    utk default). Return dict ringkasan (n_run/n_skipped/n_not_impl) -- dipakai kernel
    wrapper utk log."""
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.kaggle_dataset and not args.dry_run:
        restore_dir_from_kaggle(output_dir, args.kaggle_dataset)

    registry = ScenarioRegistry(output_dir / "scenario_registry.jsonl")

    # ⚠️ [FIX 2026-09-10] `--force-retry` -- ditemukan PENTING setelah kernel v2
    # Fase A: A13 (InternVL2) statusnya SUDAH "done" (walau hasilnya F1=0.0000
    # karena bug prompt, bukan hasil valid) -- SEBELUM fix ini, tidak ada cara
    # memaksa re-run scenario yang technically "done" tapi diketahui perlu diulang
    # setelah kode-nya diperbaiki. `registry.is_done(sid)` sengaja DILEWATI kalau
    # sid ada di force_retry_ids -- treat seolah belum pernah dicatat.
    force_retry_ids = set(getattr(args, "force_retry", None) or [])
    if force_retry_ids:
        print(f"[run_fase_a] 🔁 Force-retry diminta utk: {sorted(force_retry_ids)}")

    # [BARU 2026-10-08] `--matrix afix` = perbaikan validitas + BDD100K (scenario_matrix.generate_scenario_matrix_afix); bawaan "a".
    matrix = getattr(args, "matrix", "a") or "a"
    phase = "F" if matrix == "afix" else "A"
    scenarios = generate_scenario_matrix_afix() if matrix == "afix" else generate_scenario_matrix_a()
    print(f"[run_fase_a] {len(scenarios)} skenario matriks '{matrix}' dimuat (scenario_matrix.py)")

    # ⚠️ [BARU 2026-09-13] `--only` -- batasi run ke daftar scenario_id tertentu.
    # Dibuat untuk masalah NYATA: budget dibagi fair-share ke SEMUA skenario yang
    # masih pending, jadi skenario lambat yang tinggal sedikit lagi (mis. A15 n=150
    # butuh ~1.5 jam lagi) tetap cuma kebagian 1/n budget dan berhenti lagi di
    # tengah -- berulang tanpa pernah tuntas. Dengan --only, run khusus
    # "penyelesaian" memberi seluruh budget ke skenario yang memang mau
    # dituntaskan. BUKAN cherry-picking hasil: yang dipilih adalah skenario MANA
    # yang dijalankan, bukan sampel/angka mana yang dipakai.
    only_ids = set(getattr(args, "only", None) or [])
    if matrix == "afix" and not getattr(args, "include_costly", False):
        costly = [sc["scenario_id"] for sc in scenarios if sc.get("costly") and sc["scenario_id"] not in only_ids]
        if costly:
            scenarios = [sc for sc in scenarios if sc["scenario_id"] not in costly]
            print(f"[run_fase_a] 💰 {costly} bertanda `costly` DILEWATI (jalankan lewat --only atau --include-costly)")
    if only_ids:
        unknown = only_ids - {sc["scenario_id"] for sc in scenarios}
        if unknown:
            raise SystemExit(f"[run_fase_a] --only berisi ID tak dikenal: {sorted(unknown)}")
        scenarios = [sc for sc in scenarios if sc["scenario_id"] in only_ids]
        print(f"[run_fase_a] 🎯 --only aktif: {len(scenarios)} skenario saja "
              f"({sorted(only_ids)}) -- sisanya TIDAK disentuh")

    t_start = time.time()
    budget_s = args.time_budget_hours * 3600
    n_run = n_skipped = n_not_impl = 0

    # ⚠️ [BARU 2026-09-13] `resume_incomplete` -- kernel v7 menghasilkan 3 skenario
    # ber-status "done" TAPI belum penuh N_SAMPLES (A6 n=227, A9 n=132, A10 n=182 --
    # kehabisan fair-share budget di tengah jalan). Utk validitas perbandingan,
    # semua model harus dievaluasi pada jumlah sampel yang SAMA (§7 N=300).
    # BEDA dari `force_retry`: force_retry MENGHAPUS file hasil lama (mulai dari
    # nol -- benar utk hasil yg diketahui SALAH/bug), sedangkan resume_incomplete
    # MEMPERTAHANKAN file (ResumableCheckpoint lanjut dari sample terakhir, cuma
    # proses sisanya -- benar utk hasil yg VALID tapi belum selesai).
    def _is_incomplete(s: dict) -> bool:
        # getattr default False -- kernel wrapper lama yg bikin Namespace manual
        # tanpa field ini tetap jalan (perilaku identik spt sebelum fitur ini ada).
        if not getattr(args, "resume_incomplete", False):
            return False
        row = registry.summary_table_by_id().get(s["scenario_id"])
        if not row or row.get("status") != "done":
            return False
        n_done = (row.get("summary") or {}).get("n_samples", 0)
        return n_done < s.get("n_samples", N_SAMPLES)

    def _will_attempt(s: dict) -> bool:
        return s["task"] in SUPPORTED_TASKS and (
            not registry.is_done(s["scenario_id"])
            or s["scenario_id"] in force_retry_ids
            or _is_incomplete(s)
        )

    # ⚠️ [FIX 2026-09-12, bug ditemukan Fase A kernel v5] Sebelumnya SEMUA sisa
    # waktu dioper ke skenario yang lagi jalan (`remaining_s / 3600`) -- kalau 1
    # skenario lambat/rusak (LocateAnything, over-generation runaway, >9 jam utk
    # 211/300 sampel), skenario BERIKUTNYA dlm run yang sama kebagian sisa <1 jam
    # bahkan cuma ~11 menit (InternVL2 di kernel v5 sampai 0 sampel diproses).
    # Fix: tiap skenario dapat FAIR-SHARE (sisa waktu dibagi rata dgn skenario yg
    # MASIH akan dicoba, dihitung ulang tiap iterasi) DAN dibatasi hard cap --
    # skenario lambat/rusak paling banter makan jatahnya sendiri, tidak melahap
    # skenario setelahnya.
    # [BARU 2026-09-13] Bisa dinaikkan lewat --max-scenario-hours. Default 2.5 jam
    # tetap benar untuk run normal (20 skenario berebut 1 budget). TAPI untuk run
    # "penyelesaian" yang cuma menjalankan 1-2 skenario lambat (lihat --only), cap
    # 2.5 jam justru jadi penghambat: A15 (InternVL2 VP, ~36 dtk/sampel) butuh
    # ~1.5 jam untuk 150 sampel sisa, masih muat -- tapi kalau ada skenario yang
    # butuh lebih dari 2.5 jam, ia akan berhenti lagi di tengah selamanya betapapun
    # besar budget totalnya. Cap-nya ada untuk mencegah starvation antar-skenario;
    # kalau cuma 1-2 skenario yang jalan, tidak ada yang bisa kelaparan.
    MAX_PER_SCENARIO_HOURS = float(getattr(args, "max_scenario_hours", None) or 2.5)

    for sc in scenarios:
        sid = sc["scenario_id"]

        incomplete = _is_incomplete(sc)
        if registry.is_done(sid) and sid not in force_retry_ids and not incomplete:
            n_skipped += 1
            print(f"[run_fase_a] ⏭️  {sid} ({sc['model']}/{sc['task']}) sudah 'done' -- skip")
            continue
        if incomplete:
            n_done_before = (registry.summary_table_by_id()[sid].get("summary") or {}).get("n_samples", 0)
            print(f"[run_fase_a] 🔄 {sid} ({sc['model']}/{sc['task']}) 'done' TAPI baru "
                  f"{n_done_before}/{sc.get('n_samples', N_SAMPLES)} sampel -- LANJUTKAN (file lama TIDAK dihapus)")

        # ⚠️ Cek dukungan task berdasar KODE SEKARANG, BUKAN cache status registry --
        # kalau cuma cek `registry.status(sid) == "not_implemented"` dari run
        # sebelumnya, skenario ini akan SELAMANYA di-skip walau task-nya sudah
        # diimplementasikan di sesi berikutnya (bug yang ketahuan & diperbaiki saat
        # nulis file ini, sebelum sempat jadi masalah nyata). `mark_not_implemented`
        # tetap aman dipanggil berkali-kali (append-only, idempotent secara efek).
        if sc["task"] not in SUPPORTED_TASKS:
            reason = (f"Task '{sc['task']}' belum ada adapter/dataset loader di harness "
                       f"(SUPPORTED_TASKS={sorted(SUPPORTED_TASKS)} per 2026-09-12) -- "
                       f"GAP ENGINEERING, bukan temuan task-coverage.")
            registry.mark_not_implemented(sid, phase, sc, reason)
            n_not_impl += 1
            print(f"[run_fase_a] ⚪ {sid} ({sc['model']}/{sc['task']}): not_implemented")
            continue

        elapsed = time.time() - t_start
        remaining_s = budget_s - elapsed
        if remaining_s < 300 and not args.dry_run:  # <5 menit sisa -- jangan mulai skenario baru
            print(f"[run_fase_a] 🛑 Budget waktu hampir habis ({remaining_s:.0f}s sisa) "
                  f"-- stop sebelum mulai {sid}, lanjutkan di run berikutnya")
            break

        n_pending = sum(1 for s in scenarios if _will_attempt(s))  # termasuk sc ini sendiri
        fair_share_hours = (remaining_s / 3600) / max(1, n_pending)
        scenario_budget_hours = min(fair_share_hours, MAX_PER_SCENARIO_HOURS)
        if n_pending > 1:
            print(f"[run_fase_a]    Budget skenario ini: {scenario_budget_hours:.2f} jam "
                  f"(fair-share dari {n_pending} skenario tersisa, cap {MAX_PER_SCENARIO_HOURS}h)")

        # Force-retry: hapus dulu file hasil LAMA (kalau ada) -- run_eval.py pakai
        # ResumableCheckpoint yang skip sample_id yang SUDAH ADA di file output,
        # jadi tanpa dihapus, 300 sample lama (walau isinya bug/tidak valid) akan
        # dianggap "sudah selesai" dan di-skip semua, bukan benar2 diulang.
        out_path = scenario_output_path(output_dir, sc)
        if sid in force_retry_ids and out_path.exists():
            print(f"[run_fase_a] 🗑️  Hapus hasil lama {out_path.name} (force-retry)")
            out_path.unlink()

        print(f"[run_fase_a] ▶️  {sid} ({sc['model']}/{sc['task']}) mulai...")
        registry.mark_in_progress(sid, phase, sc, str(out_path))
        try:
            result = run_scenario(sc, output_dir, args.dry_run, scenario_budget_hours,
                                  shard=getattr(args, "shard", ""))
            registry.mark_done(sid, phase, sc, result["output_path"], result["summary"])
            n_run += 1
            print(f"[run_fase_a] ✅ {sid} selesai: F1@IoU0.5="
                  f"{result['summary'].get('f1_at_iou0.5', float('nan')):.4f}")
        except TaskUnsupportedByModelError as e:
            # ⚠️ [BARU 2026-09-13] BEDA dari kegagalan biasa: MODEL-nya yang tidak
            # mampu (mis. YOLO-World tidak punya jalur input box-contoh utk visual
            # prompting) -- ini TEMUAN ILMIAH yang sah utk kolom Task Coverage
            # Tabel A1 (§12.1), BUKAN bug/gap engineering. Ditandai "done" dgn
            # summary F1=0 + flag eksplisit supaya TIDAK dicoba ulang tiap run
            # (percuma, model memang tidak bisa) TAPI juga tidak disalahartikan
            # sbg "belum dikerjakan".
            summary = {
                "f1_at_iou0.5": 0.0, "precision": 0.0, "recall": 0.0,
                "n_samples": 0, "task_unsupported_by_model": True,
                "reason": str(e),
            }
            registry.mark_done(sid, phase, sc, "", summary)
            n_run += 1
            print(f"[run_fase_a] 🚫 {sid} ({sc['model']}/{sc['task']}): MODEL TIDAK MAMPU "
                  f"task ini -- dicatat sbg Task Coverage (temuan ilmiah, bukan bug): {e}")
        except Exception as e:
            print(f"[run_fase_a] ❌ {sid} GAGAL ({type(e).__name__}: {e}) -- "
                  f"TIDAK ditandai done, akan dicoba ulang run berikutnya")
            # Sengaja TIDAK mark_done -- baris 'in_progress' di atas tetap jadi status
            # terakhir, resume berikutnya akan coba lagi (bukan skip permanen).

        if args.kaggle_dataset and not args.dry_run:
            sync_dir_to_kaggle(output_dir, args.kaggle_dataset)

    print(f"\n[run_fase_a] ============================================================")
    print(f"[run_fase_a] Ringkasan: {n_run} dijalankan, {n_skipped} sudah selesai "
          f"(skip), {n_not_impl} belum diimplementasikan, dari {len(scenarios)} total")
    for row in registry.summary_table():
        if row["status"] == "done":
            f1 = row["summary"].get("f1_at_iou0.5", float("nan"))
            print(f"  {row['scenario_id']:4s} {row['params']['model']:20s} "
                  f"{row['params']['task']:12s} F1={f1:.4f}")
    print(f"[run_fase_a] ============================================================")

    return {"n_run": n_run, "n_skipped": n_skipped, "n_not_impl": n_not_impl,
            "n_total": len(scenarios), "registry": registry.summary_table()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Mock model + 10 sampel/skenario -- verifikasi orkestrasi TANPA GPU/Kaggle")
    parser.add_argument("--output-dir", default="scripts/eval/results/fase_a", help="Direktori hasil per-skenario + scenario_registry.jsonl")
    parser.add_argument("--kaggle-dataset", default=None, help="Kaggle Dataset slug utk sync progres lintas kernel run (opsional)")
    parser.add_argument("--time-budget-hours", type=float, default=11.5, help="Total budget waktu SELURUH orchestrator (bukan per-skenario)")
    parser.add_argument("--force-retry", default="", help="ID skenario dipisah koma (mis. 'A9,A13') yang dipaksa diulang WALAU sudah 'done' -- HAPUS hasil lama, mulai dari nol (utk hasil yg diketahui invalid/bug)")
    parser.add_argument("--only", default=None, help="ID skenario dipisah koma (mis. 'A11,A15') -- HANYA ini yang dijalankan, sisanya tidak disentuh. Untuk run 'penyelesaian' supaya budget tidak terbagi ke skenario lain")
    parser.add_argument("--max-scenario-hours", type=float, default=2.5, help="Batas keras waktu per skenario (jam). Naikkan untuk run --only yang skenarionya lambat -- cap ini mencegah starvation antar-skenario, tidak relevan kalau cuma 1-2 skenario jalan")
    parser.add_argument("--matrix", default="a", choices=["a", "afix"], help="[BARU 2026-10-08] a = 40 skenario pra-registrasi (bawaan); afix = perbaikan validitas + BDD100K (F1..Fn)")
    parser.add_argument("--include-costly", action="store_true", help="[BARU 2026-10-08] ikut jalankan skenario A-fix ber-tanda costly (mis. Qwen x VisDrone ±10 j)")
    parser.add_argument("--resume-incomplete", action="store_true", help="Lanjutkan skenario ber-status 'done' TAPI belum penuh N_SAMPLES (file lama DIPERTAHANKAN, cuma sisa sampel yang diproses) -- beda dari --force-retry")
    parser.add_argument("--shard", default="", help="[A-fix] 'i/n' pecah dataset per-sampel utk 1 skenario mahal di n GPU (kernel mengisi otomatis; lihat run_eval --shard)")
    args = parser.parse_args()
    args.force_retry = [s.strip() for s in args.force_retry.split(",") if s.strip()]
    args.only = [s.strip() for s in (args.only or "").split(",") if s.strip()]
    run_fase_a(args)


if __name__ == "__main__":
    main()
