#!/usr/bin/env python3
"""[BARU 2026-10-16] Orkestrator Fase B -- 32 skenario kuantisasi GGUF Rex-Omni.

Jawaban atas celah hasil audit 2026-10-16: `scenario_matrix.generate_scenario_matrix_b()`
(B1-B32) sudah ada sejak 2026-09-26 tapi TIDAK PERNAH punya runner -- satu-satunya
jalur eksekusi saat itu `scripts/gguf/run_fase_b.py` (llama-cpp-python, Detection-saja,
prompt buatan sendiri, dataset hardcode COCO) sudah DISEBAHKAN oleh adapter
`models/rex_omni_gguf.py` (llama-server, prompt parity HF, 4 tugas). File ini
mengorkestrasi matriks B lewat `run_eval.run()` -- harness yang SAMA dengan Fase A
(dataset, pencocokan, metrik, resume per-sampel, time budget) -- sehingga angka Fase A
dan Fase B berasal dari kode evaluasi identik (hanya mesin generasi yang berbeda:
HF Transformers -> llama-server GGUF).

Peta 32 skenario (desain-penelitian.md §12.2):
  B1-B24  6 level (fp16,q8_0,q5_k_m,q4_k_m,q4_k_s,q4_0) x 4 task, resolusi native,
          mmproj f16   -> Tabel B1 (R/P/F1 absolut per tugas)
  B25-B28 level terpilih x 4 task @ 640x640                -> Tabel B1b (resolusi)
  B29-B32 level terpilih x 4 task dgn mmproj q8_0          -> Tabel B1c (mmproj)
  Baris B25-B32 ber-"TBD" sampai `--chosen-quant-level` diisi (isi SETELAH B1-B24
  selesai, lihat §12.4 poin 4) -- baris TBD dilewati dengan catatan, BUKAN error.

Desain checkpoint (sama dgn run_fase_a, KRU sengaja beda dari KaggleCheckpoint):
  - `kaggle_dataset` TIDAK diteruskan ke run_eval (KaggleCheckpoint mengunggah HANYA
    file-nya sendiri; `kaggle datasets version` MENGGANTI isi dataset -> file skenario
    lain TERHAPUS -- jebakan yang sudah terdokumentasi di run_fase_a).
  - Sebagai gantinya: (a) `restore_dir_from_kaggle` SEKALI di awal (resume lintas
    restart kernel), (b) `on_batch` -> `sync_dir_to_kaggle` (SELURUH dir) tiap
    `--checkpoint-every` sampel, (c) sync penuh setelah tiap skenario.
  - JSONL per record fsync (ResumableCheckpoint) -> kehilangan maksimal satu batch
    lokal kalau kernel mati mendadak; file lain di dataset utuh karena sync SELURUH dir.
  - Registry: in_progress -> done; skenario GAGAL tidak ditandai done (coba lagi run
    berikutnya); `--force-retry` menghapus file lama (mulai nol), `--resume-incomplete`
    melanjutkan file lama yang valid tapi belum penuh N (spt Fase A).

Koordinat resolusi (B25-B28): run_eval --resize 640x640 -- GT tetap dimensi asli,
prediksi otomatis dinormalisasi dgn dimensi input (parser Rex-Omni mengembalikan
koordinat ruang gambar PASSED; lihat cabang task di run_eval.run).

RAM Puncak (kolom B1/B1b/B1c): sampel RSS total proses + anak (llama-server adalah
anak proses runner) selama tiap skenario, ditulis ke fase_b_resource.jsonl
psutil tree-sum; fallback getrusage(approx) -- lihat RamPeak.

Nama file skenario: fase_b_{level}_{dataset}_{task}[_res640][_mmprojq8].jsonl
  level pakai EJAAN file GGUF (q4_km, bukan q4_k_m scenario_matrix) supaya cocok
  dgn model-{level}.gguf (convert.py) & nama adapter rex-omni-3b-gguf-{level}.

Contoh:
  python scripts/eval/run_fase_b_matrix.py --dry-run            # mock, verifikasi orkestrasi
  python scripts/eval/run_fase_b_matrix.py --gguf-dir /tmp/gguf_output \
      --kaggle-dataset slug/dataset-hasil --time-budget-hours 11.5
  python scripts/eval/run_fase_b_matrix.py --only B1,B2         # run penyelesaian
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from heartbeat import hb  # noqa: E402
from models.base import TaskUnsupportedByModelError  # noqa: E402
from run_fase_a import restore_dir_from_kaggle, sync_dir_to_kaggle  # noqa: E402
from scenario_matrix import QUANT_LEVELS, generate_scenario_matrix_b  # noqa: E402
from scenario_registry import ScenarioRegistry  # noqa: E402

SEED = 42          # seragam seluruh fase (desain-penelitian.md §6) -- tanpa flag CLI
OFFSET = 0         # sampling B = sampel ke-0..N dgn shuffle seed sama (§7)
SUPPORTED_TASKS = {"detection", "pointing", "visual_prompting", "ocr"}
# §7: det/ptr/vp N=500, ocr N=200. ⚠️ judul Tabel B1 di tex/md masih "N=500/300" --
# keputusan N FINAL ditanya ke user sebelum run sungguhan; ubah default di sini saja.
N_BY_TASK = {"detection": 500, "pointing": 500, "visual_prompting": 500, "ocr": 200}
# scenario_matrix memakai q5_k_m/q4_k_m/q4_k_s; convert.py & nama file GGUF memakai
# q5_km/q4_km/q4_ks. Peta ejaan -> nama file (level lain identik).
GGUF_LEVEL = {"q5_k_m": "q5_km", "q4_k_m": "q4_km", "q4_k_s": "q4_ks"}


def gguf_level(level: str) -> str:
    return GGUF_LEVEL.get(level, level)


def n_target(scenario: dict, args: argparse.Namespace) -> int:
    if args.dry_run:
        return 10
    task = scenario["task"]
    if task == "ocr":
        return int(getattr(args, "n_ocr", N_BY_TASK["ocr"]))
    return int(getattr(args, "n_samples", N_BY_TASK[task]))


def scenario_output_path(output_dir: Path, scenario: dict) -> Path:
    level = gguf_level(scenario["quant_level"])
    dataset = scenario.get("dataset", "coco")
    task = scenario["task"]
    tag = ""
    if scenario.get("resolution") == "640x640":
        tag += "_res640"
    if scenario.get("mmproj_quant", "f16") != "f16":
        tag += "_mmprojq8"
    return output_dir / f"fase_b_{level}_{dataset}_{task}{tag}.jsonl"


def scenario_params(scenario: dict, adapter: Path, mmproj: Path) -> dict:
    """Params utk registry -- lengkap enough utk debug + reproduksi dari registry saja."""
    p = dict(scenario)
    p["gguf_file"] = adapter.name
    p["mmproj_file"] = mmproj.name
    p["model"] = "rex-omni-gguf"
    p["dataset"] = scenario.get("dataset", "coco")
    return p


# ── RAM Puncak ──────────────────────────────────────────────────────────────────

def _ru_maxrss_bytes() -> int:
    """getrusage: ru_maxrss = KILOBYTA di Linux. Ambil max(SELF, CHILDREN) -- kasar
    tapi tanpa dependensi; CHILDREN hanya berisi anak yang SUDAH di-reap (llama-server
    di-terminate+wait oleh adapter -> reaped ✓)."""
    import resource
    self_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    child_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return max(self_kb, child_kb) * 1024


class RamPeak:
    """Puncak RSS total (runner + seluruh anak proses, termasuk llama-server) selama
    satu skenario. psutil tree-sum di thread 0,5 dtk; fallback getrusage kumulatif."""

    def __init__(self, interval_s: float = 0.5) -> None:
        self._interval = interval_s
        self._stop = threading.Event()
        self._thr: threading.Thread | None = None
        self._psutil = None
        self.peak_bytes = 0
        self.method = "none"

    def _loop(self) -> None:
        p = self._psutil.Process()
        while not self._stop.is_set():
            try:
                rss = p.memory_info().rss
                for ch in p.children(recursive=True):
                    try:
                        rss += ch.memory_info().rss
                    except (self._psutil.NoSuchProcess, self._psutil.AccessDenied):
                        pass
                if rss > self.peak_bytes:
                    self.peak_bytes = rss
            except Exception:
                pass
            self._stop.wait(self._interval)

    def start(self) -> None:
        try:
            import psutil
            self._psutil = psutil
            self.method = "psutil_tree"
            self._stop.clear()
            self._thr = threading.Thread(target=self._loop, daemon=True, name="ram-peak")
            self._thr.start()
        except ImportError:
            # getrusage = AKUMULASI sepanjang hidup proses, jadi puncak per-skenario
            # TIDAK benar-benar ter-reset -- tetap dicatat (dengan label approx) agar
            # kolom RAM terisi; jalur kaggle meng-install psutil utk angka bersih.
            self.method = "getrusage_cumulative(approx)"
            self.peak_bytes = _ru_maxrss_bytes()

    def stop(self) -> float:
        if self._psutil is None:
            self.peak_bytes = max(self.peak_bytes, _ru_maxrss_bytes())
            return self.peak_bytes / 1e9
        self._stop.set()
        if self._thr:
            self._thr.join(timeout=5)
        return self.peak_bytes / 1e9


def append_resource(output_dir: Path, row: dict) -> None:
    path = output_dir / "fase_b_resource.jsonl"
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


# ── Inti ────────────────────────────────────────────────────────────────────────

def _gpu_hygiene(tag: str) -> None:
    """[2026-10-18] (1) Bunuh llama-server sisa skenario sebelumnya -- jalur exception
    (dataset gagal saat iterasi, TaskUnsupported) MELEWATKAN model.unload() di
    run_eval (tanpa finally) -> server bocor memegang VRAM. (2) Cetak cuplikan
    VRAM/RAM/disk ke log kernel: run #2 memuncak dgn 12 skenario crash SIGABRT
    klaim 'resource habis' tapi TAK ADA satu pun angka memori di log -- tak bisa
    dibedakan VRAM bocor vs bug CUDA vs disk penuh. Panggil di awal & akhir skenario."""
    import subprocess
    try:
        subprocess.run(["pkill", "-9", "-f", "llama-server"], capture_output=True, timeout=10)
    except Exception:
        pass
    parts = []
    for cmd in (["nvidia-smi", "--query-gpu=memory.used,memory.free,utilization.gpu",
                 "--format=csv,noheader"],
                ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader"]):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
            parts.append((r.stdout.strip() or "-").replace("\n", ";"))
        except Exception as ex:
            parts.append(f"n/a({type(ex).__name__})")
    try:
        for line in open("/proc/meminfo"):
            if line.startswith(("MemAvailable", "MemFree")):
                parts.append(line.strip())
    except OSError:
        pass
    try:
        import shutil
        parts.append(f"tmp_free={shutil.disk_usage('/tmp').free / 1e9:.1f}GB")
    except Exception:
        pass
    print(f"[hw:{tag}] " + " | ".join(parts), flush=True)


def run_one_scenario(scenario: dict, out_path: Path, adapter: Path, mmproj: Path,
                     remaining_hours: float, args: argparse.Namespace, on_batch) -> dict:
    """Bangun Namespace utk run_eval.run() -- pola sama dgn run_fase_a.run_scenario.
    kaggle_dataset=None SENGAJA: sync per-batch diserahkan ke on_batch whole-dir
    (alasan lengkap di docstring modul)."""
    import run_eval

    ns = argparse.Namespace(
        dry_run=args.dry_run,
        model="rex-omni-gguf",
        task=scenario["task"],
        dataset=scenario.get("dataset", "coco"),
        n_samples=n_target(scenario, args),
        seed=SEED,
        offset=OFFSET,
        output=str(out_path),
        checkpoint_every=int(getattr(args, "checkpoint_every", 10) or 10),
        time_budget_hours=max(0.1, remaining_hours),
        kaggle_dataset=None,
        adapter=str(adapter),
        model_kwargs=None,
        save_raw=False,
        save_scores=False,
        norm_tiers=None,
        shard="",
        resize="640x640" if scenario.get("resolution") == "640x640" else "",
    )
    return run_eval.run(ns, on_batch=on_batch)


def run_fase_b(args: argparse.Namespace) -> dict:
    """Inti orkestrasi (dipisah dari main() spt run_fase_a -- bisa dipanggil dari
    kernel wrapper Kaggle). Field args: dry_run, output_dir, kaggle_dataset,
    time_budget_hours, force_retry, only, resume_incomplete, gguf_dir, n_samples,
    n_ocr, checkpoint_every, max_scenario_hours, chosen_quant_level."""
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.kaggle_dataset and not args.dry_run:
        restore_dir_from_kaggle(output_dir, args.kaggle_dataset)

    hb("runner-start", f"dataset={args.kaggle_dataset or '-'} "
                       f"budget={args.time_budget_hours}h n={args.n_samples}/{args.n_ocr}")

    registry = ScenarioRegistry(output_dir / "scenario_registry.jsonl")
    force_retry_ids = set(getattr(args, "force_retry", None) or [])
    only_ids = set(getattr(args, "only", None) or [])
    if force_retry_ids:
        print(f"[run_fase_b] 🔁 Force-retry: {sorted(force_retry_ids)}")

    chosen = getattr(args, "chosen_quant_level", None) or None
    scenarios = generate_scenario_matrix_b(chosen)
    print(f"[run_fase_b] {len(scenarios)} skenario Fase B dimuat "
          f"(chosen_quant_level={chosen or 'TBD -> B25-B32 dilewati'})")

    # Sync SELURUH dir tiap checkpoint -- JANGAN KaggleCheckpoint (mengganti isi
    # dataset, menghapus file skenario lain; lihat docstring modul & run_fase_a).
    on_batch = None
    if args.kaggle_dataset and not args.dry_run:
        def on_batch(n_done: int) -> None:
            print(f"[run_fase_b] 📤 sync seluruh dir ({n_done} sampel skenario aktif) "
                  f"-> {args.kaggle_dataset}")
            sync_dir_to_kaggle(output_dir, args.kaggle_dataset)

    def _is_incomplete(s: dict) -> bool:
        if not getattr(args, "resume_incomplete", False):
            return False
        row = registry.summary_table_by_id().get(s["scenario_id"])
        if not row or row.get("status") != "done":
            return False
        return (row.get("summary") or {}).get("n_samples", 0) < n_target(s, args)

    def _will_attempt(s: dict) -> bool:
        return s["quant_level"] != "TBD" and s["task"] in SUPPORTED_TASKS and (
            not registry.is_done(s["scenario_id"])
            or s["scenario_id"] in force_retry_ids
            or _is_incomplete(s)
        )

    MAX_PER_SCENARIO_HOURS = float(getattr(args, "max_scenario_hours", None) or 3.0)
    budget_s = args.time_budget_hours * 3600
    t_start = time.time()

    n_run = n_skipped = n_missing = n_tbd = n_failed = 0

    for sc in scenarios:
        sid = sc["scenario_id"]
        level, task = sc["quant_level"], sc["task"]

        if sc["quant_level"] == "TBD":
            n_tbd += 1
            print(f"[run_fase_b] ⏭️  {sid} ({sc['task']}, control {sc.get('resolution', sc.get('mmproj_quant'))}) "
                  f"quant_level=TBD -- jalankan ulang dgn --chosen-quant-level SETELAH B1-B24 selesai")
            continue
        if only_ids and sid not in only_ids:
            continue

        incomplete = _is_incomplete(sc)
        if registry.is_done(sid) and sid not in force_retry_ids and not incomplete:
            n_skipped += 1
            print(f"[run_fase_b] ⏭️  {sid} ({level}/{task}) sudah 'done' -- skip")
            continue

        level_file = gguf_level(level)
        adapter = Path(args.gguf_dir) / f"model-{level_file}.gguf"
        mmproj = Path(args.gguf_dir) / f"mmproj-{sc.get('mmproj_quant', 'f16')}.gguf"
        if not args.dry_run and (not adapter.exists() or not mmproj.exists()):
            # File belum dikonversi (fase-b-convert belum jalan / level belum dibuat):
            # dilewati tanpa menulis status apa pun supaya run berikutnya otomatis coba lagi.
            n_missing += 1
            print(f"[run_fase_b] ⚠️  {sid} ({level_file}/{task}) GGUF belum ada "
                  f"({adapter.name if not adapter.exists() else mmproj.name}) -- skip, belum 'done'")
            continue

        elapsed = time.time() - t_start
        remaining_s = budget_s - elapsed
        if remaining_s < 300 and not args.dry_run:
            print(f"[run_fase_b] 🛑 Budget hampir habis ({remaining_s:.0f}s sisa) "
                  f"-- stop sebelum {sid}, lanjut run berikutnya")
            break
        n_pending = sum(1 for s in scenarios if _will_attempt(s))
        fair_share_h = (remaining_s / 3600) / max(1, n_pending)
        scenario_budget_h = min(fair_share_h, MAX_PER_SCENARIO_HOURS)
        if n_pending > 1:
            print(f"[run_fase_b]    Budget {sid}: {scenario_budget_h:.2f} jam "
                  f"(fair-share {n_pending} skenario tersisa, cap {MAX_PER_SCENARIO_HOURS}h)")

        out_path = scenario_output_path(output_dir, sc)
        if sid in force_retry_ids and out_path.exists():
            print(f"[run_fase_b] 🗑️  Hapus hasil lama {out_path.name} (force-retry)")
            out_path.unlink()

        params = scenario_params(sc, adapter, mmproj)
        registry.mark_in_progress(sid, "B", params, str(out_path))
        print(f"[run_fase_b] ▶️  {sid} ({level_file}/{task}"
              f"{', res640' if sc.get('resolution') == '640x640' else ''}"
              f"{', mmproj ' + sc['mmproj_quant'] if sc.get('mmproj_quant', 'f16') != 'f16' else ''}) mulai...")
        # [2026-10-17] Heartbeat: skenario terakhir yang terekam di HB_DATASET =
        # indikator dari luar bila run berhenti maju (load adapter/llama-server
        # hang, dsb) -- log kernel baru terbaca SETELAH run selesai.
        hb(f"scenario:{sid}", f"{level_file}/{task} budget={scenario_budget_h:.2f}h")
        _gpu_hygiene(f"{sid} start")

        # mmproj per skenario (adapter membaca env ini saat .load()); simpan-nilai-lama
        # supaya baris berikutnya tidak mewarisi setting skenario sebelumnya.
        old_mmproj = os.environ.get("REX_GGUF_MMPROJ")
        os.environ["REX_GGUF_MMPROJ"] = str(mmproj)
        ram = RamPeak()
        ram.start()
        t0 = time.time()
        try:
            summary = run_one_scenario(sc, out_path, adapter, mmproj,
                                       scenario_budget_h, args, on_batch)
            wall = time.time() - t0
            peak = ram.stop()
            registry.mark_done(sid, "B", params, str(out_path), summary)
            n_run += 1
            print(f"[run_fase_b] ✅ {sid} selesai: F1={summary.get('f1_at_iou0.5', float('nan')):.4f} "
                  f"wall={wall / 60:.1f} mnt RAM_puncak={peak:.2f} GB")
        except TaskUnsupportedByModelError as e:
            wall = time.time() - t0
            peak = ram.stop()
            summary = {"f1_at_iou0.5": 0.0, "precision": 0.0, "recall": 0.0,
                       "n_samples": 0, "task_unsupported_by_model": True, "reason": str(e)}
            registry.mark_done(sid, "B", params, str(out_path), summary)
            n_run += 1
            print(f"[run_fase_b] 🚫 {sid}: MODEL TIDAK MAMPU task ini: {e}")
        except Exception as e:
            wall = time.time() - t0
            peak = ram.stop()
            n_failed += 1
            # Sengaja TIDAK mark_done -- baris in_progress tetap status terakhir,
            # run berikutnya mencoba lagi (JSONL resume per-sampel tetap dipakai).
            print(f"[run_fase_b] ❌ {sid} GAGAL ({type(e).__name__}: {e}) -- coba lagi run berikutnya")
            _gpu_hygiene(f"{sid} gagal")
            if "FATAL_SAMPLE_STREAK" in str(e) and out_path.exists():
                # Semua record = load_error (server mati massal); resume berikutnya
                # akan melewatkan SEMUA id (dianggap done) -> HAPUS supaya mulai bersih.
                print(f"[run_fase_b] 🗑️  Hapus {out_path.name} (streak gagal) -- run berikutnya mulai nol")
                out_path.unlink(missing_ok=True)
            summary = None
        finally:
            if old_mmproj is None:
                os.environ.pop("REX_GGUF_MMPROJ", None)
            else:
                os.environ["REX_GGUF_MMPROJ"] = old_mmproj
            append_resource(output_dir, {
                "scenario_id": sid,
                "level": level_file,
                "task": task,
                "control": ("res640" if sc.get("resolution") == "640x640"
                            else f"mmproj-{sc['mmproj_quant']}" if sc.get("mmproj_quant", "f16") != "f16"
                            else "native"),
                # [2026-10-17] ukuran file = sumber kolom "Ukuran (MB)" Tabel B1
                # (sebelumnya pareto.py hardcode 0); null saat dry-run/file hilang.
                "gguf_size_mb": (round(adapter.stat().st_size / 1e6, 1)
                                 if adapter.exists() else None),
                "mmproj_size_mb": (round(mmproj.stat().st_size / 1e6, 1)
                                   if mmproj.exists() else None),
                "ram_peak_gb": round(peak, 3),
                "ram_method": ram.method,
                "wall_s": round(wall, 1),
                "n_total_in_checkpoint": (summary or {}).get("n_total_in_checkpoint"),
                "n_processed_this_run": (summary or {}).get("n_processed_this_run"),
                "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            })

        if args.kaggle_dataset and not args.dry_run:
            sync_dir_to_kaggle(output_dir, args.kaggle_dataset)

    # ── Ringkasan ──
    peaks: dict[str, float] = {}
    res_path = output_dir / "fase_b_resource.jsonl"
    if res_path.exists():
        for line in res_path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                peaks[row["scenario_id"]] = row.get("ram_peak_gb") or peaks.get(row["scenario_id"], 0.0)
            except json.JSONDecodeError:
                pass

    print(f"\n[run_fase_b] ============================================================")
    print(f"[run_fase_b] Ringkasan: {n_run} dijalankan, {n_skipped} skip (done), "
          f"{n_missing} GGUF hilang, {n_tbd} TBD, {n_failed} gagal, dari {len(scenarios)} total")
    for row in registry.summary_table():
        if row["phase"] != "B" or row["status"] != "done":
            continue
        s = row["summary"] or {}
        if s.get("task_unsupported_by_model"):
            f1_txt = "MODEL-NYA"
        else:
            f1_txt = f"F1={s.get('f1_at_iou0.5', float('nan')):.4f}"
        peak = peaks.get(row["scenario_id"])
        print(f"  {row['scenario_id']:4s} {row['params'].get('quant_level', '?'):7s} "
              f"{row['params']['task']:17s} {f1_txt:12s} n={s.get('n_samples', 0):4d} "
              f"RAM={f'{peak:.2f} GB' if peak else '—'}")
    print(f"[run_fase_b] ============================================================")

    return {"n_run": n_run, "n_skipped": n_skipped, "n_missing": n_missing,
            "n_tbd": n_tbd, "n_failed": n_failed, "n_total": len(scenarios),
            "registry": registry.summary_table()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true",
                        help="Mock model + 10 sampel/skenario -- verifikasi orkestrasi TANPA GPU/Kaggle/GGUF")
    parser.add_argument("--output-dir", default="scripts/eval/results/fase_b",
                        help="Direktori hasil per-skenario + scenario_registry.jsonl + fase_b_resource.jsonl")
    parser.add_argument("--gguf-dir", default="/tmp/gguf_output",
                        help="Folder hasil fase-b-convert: model-{level}.gguf & mmproj-{f16,q8_0}.gguf")
    parser.add_argument("--kaggle-dataset", default=None,
                        help="Kaggle Dataset slug utk restore di awal + sync whole-dir (opsional; JANGAN pakai utk run awal)")
    parser.add_argument("--time-budget-hours", type=float, default=11.5,
                        help="Total budget SELURUH orchestrator (jam)")
    parser.add_argument("--max-scenario-hours", type=float, default=3.0,
                        help="Cap keras per skenario (fair-share dicek ulang tiap iterasi)")
    parser.add_argument("--checkpoint-every", type=int, default=10,
                        help="Sync whole-dir ke Kaggle tiap N sampel (kalau --kaggle-dataset diisi)")
    parser.add_argument("--n-samples", type=int, default=N_BY_TASK["detection"],
                        help="N utk det/ptr/vp (§7: 500; judul tex B1 masih '500/300' -> pastikan sebelum run)")
    parser.add_argument("--n-ocr", type=int, default=N_BY_TASK["ocr"],
                        help="N utk OCR (§7: 200)")
    parser.add_argument("--chosen-quant-level", default=None, choices=list(QUANT_LEVELS),
                        help="Level terpilih utk B25-B32 (isi SETELAH B1-B24 selesai); default: baris TBD dilewati")
    parser.add_argument("--force-retry", default="",
                        help="ID dipisah koma (mis. 'B1,B2') dipaksa ulang WALAU 'done' (HAPUS hasil lama)")
    parser.add_argument("--only", default="",
                        help="ID dipisah koma -- HANYA ini yang dijalankan (run penyelesaian)")
    parser.add_argument("--resume-incomplete", action="store_true",
                        help="Lanjutkan skenario 'done' tapi belum penuh N (file lama dipertahankan)")
    args = parser.parse_args()
    args.force_retry = [s.strip() for s in args.force_retry.split(",") if s.strip()]
    args.only = [s.strip() for s in args.only.split(",") if s.strip()]
    run_fase_b(args)


if __name__ == "__main__":
    main()
