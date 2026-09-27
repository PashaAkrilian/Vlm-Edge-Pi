#!/usr/bin/env python3
"""
Ukur UKURAN MODEL & RAM PUNCAK — dua kolom Tabel A2a yang selama ini `?`.

KENAPA SCRIPT INI ADA (celah yang ditemukan 2026-09-27):
Fase A sudah selesai 20+/24 skenario, tapi **Tabel A2b tidak bisa diisi sama sekali**
karena formula $U(x) = w_1\\bar{A} - w_2\\bar{L} - w_3\\bar{S}$ butuh kolom **Ukuran (S)**,
sementara JSONL hasil Fase A hanya menyimpan latensi & hasil pencocokan per sampel
(lihat docstring `fase_a_tables.py`). Akibat berantai: pemenang Fase A tidak bisa
ditetapkan secara formal → Fase B tidak bisa dimulai. Jadi ini bukan pelengkap
kosmetik, ini prasyarat yang menghalangi seluruh sisa penelitian.

APA YANG DIUKUR
1. `size_gb`      — ukuran bobot di disk (jumlah seluruh berkas snapshot model).
                    Ini nilai S untuk U(x), diukur pada presisi native/FP16.
2. `ram_peak_gb`  — puncak memori selama inferensi nyata (bukan saat idle):
                    - GPU: `torch.cuda.max_memory_allocated()`
                    - proses: puncak RSS di-sample thread terpisah tiap 50 ms
                      (sesuai definisi operasional di desain-penelitian.md §6)

⚠️ BATAS TAFSIR — WAJIB dibaca sebelum angkanya dipakai:
Angka RAM di sini diukur di mesin Kaggle/Colab (GPU, RAM lega), **BUKAN** di Jetson
Nano B01. Ia dipakai sebagai (a) nilai pembanding antar-model di Fase A, dan (b)
perkiraan kasar. Angka penentu kelayakan deploy tetap `ram_peak_mb` dari **Fase B**
per level kuantisasi GGUF (desain-penelitian.md §9 poin 5) — jangan tukar keduanya.

CARA PAKAI (di kernel Kaggle/Colab ber-GPU, bukan lokal):
    python scripts/analysis/measure_model_footprint.py \\
        --models rex-omni,qwen2.5-vl,internvl2,internvl3,yolo-world,locateanything \\
        --n-samples 3 --output /kaggle/working/model_footprint.json
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))


def _dir_size_bytes(p: Path) -> int:
    """Total byte UNIK di bawah p — tiap berkas fisik dihitung SEKALI.

    ⚠️ [BUG NYATA 2026-09-27] Versi pertama menjumlahkan semua `f.is_file()` sambil
    mengikuti symlink. Cache HuggingFace menyimpan bobot di `blobs/` lalu membuat
    symlink ke sana dari `snapshots/<rev>/`, jadi tiap bobot TERHITUNG DUA KALI —
    seluruh ukuran yang dilaporkan persis 2× terlalu besar (InternVL2-2B terbaca
    8,8 GB padahal FP16 model 2B ~4,4 GB). Angka itu masuk ke U(x), jadi salahnya
    merembet ke keputusan pemenang Fase A.

    Perbaikan: deduplikasi lewat (st_dev, st_ino) — bukan dgn 'bagi 2', karena itu
    mengasumsikan persis satu symlink per blob (kebetulan benar utk cache HF saat
    ini, tapi bukan jaminan)."""
    total = 0
    seen: set[tuple[int, int]] = set()
    for f in p.rglob("*"):
        try:
            if not f.is_file():
                continue
            st = f.stat()                     # stat() mengikuti symlink -> inode blob asli
            key = (st.st_dev, st.st_ino)
            if key in seen:                   # blob yang sama via symlink: lewati
                continue
            seen.add(key)
            total += st.st_size
        except OSError:
            continue
    return total


class _PeakRSS(threading.Thread):
    """Sampling RSS proses tiap interval — definisi operasional RAM puncak
    (desain-penelitian.md §6: 'Memori maksimum selama inferensi, sampling per 50ms').

    ⚠️ [BUG NYATA 2026-09-27] Atribut penanda berhenti WAJIB bernama `_stop_event`,
    JANGAN `_stop`. Di Python 3.12 (versi Kaggle) `threading.Thread` punya metode
    internal `_stop()`; menamai atribut `self._stop` akan MENIMPA metode itu, lalu
    `join()` memanggilnya sebagai fungsi -> `TypeError: 'Event' object is not
    callable`. Seluruh 6 model gagal diukur karena ini.

    Yang membuatnya berbahaya: **uji lokal LOLOS** — Python 3.14 di mesin dev sudah
    tidak punya `Thread._stop`, jadi tabrakannya tidak ada di sini. Beda versi
    Python lokal vs Kaggle bisa menyembunyikan bug sampai kernel benar-benar jalan."""

    def __init__(self, interval: float = 0.05):
        super().__init__(daemon=True)
        self.interval = interval
        self.peak = 0
        self._stop_event = threading.Event()

    def run(self) -> None:
        try:
            import psutil
            proc = psutil.Process()
        except ImportError:
            return
        while not self._stop_event.is_set():
            try:
                self.peak = max(self.peak, proc.memory_info().rss)
            except Exception:
                pass
            time.sleep(self.interval)

    def stop(self) -> int:
        self._stop_event.set()
        self.join(timeout=2)
        return self.peak


def measure_one(model_name: str, n_samples: int) -> dict:
    from run_eval import build_model
    from datasets.coco_detection import load_samples

    out: dict = {"model": model_name}
    try:
        import torch
    except ImportError:
        torch = None  # type: ignore

    n_gpu = torch.cuda.device_count() if (torch is not None and torch.cuda.is_available()) else 0
    if n_gpu:
        # ⚠️ [BUG NYATA 2026-09-27, v5] `reset_peak_memory_stats(i)` melempar
        # "Invalid device argument" kalau CUDA belum diinisialisasi -- allocator per
        # device baru dibuat saat lazy-init. YOLO-World (model pertama) memuat bobot
        # di CPU dulu, jadi tidak ada yang memicu init -> YOLO-World gagal diukur.
        torch.cuda.init()
        # Bukti isolasi: di proses anak yang segar angka ini HARUS ~0. Kalau tidak,
        # ada sisa alokasi yang akan mencemari puncak model ini.
        out["gpu_alloc_before_load_gb"] = [round(torch.cuda.memory_allocated(i) / 1e9, 3)
                                          for i in range(n_gpu)]

    adapter = build_model(model_name, dry_run=False)

    t0 = time.time()
    adapter.load()
    out["load_seconds"] = round(time.time() - t0, 1)

    # --- ukuran bobot di disk ---
    size = 0
    for attr in ("model_path", "local_model_dir", "_local_dir"):
        v = getattr(adapter, attr, None)
        if v and Path(str(v)).exists():
            size = _dir_size_bytes(Path(str(v)))
            out["size_source"] = str(v)
            break
    if not size:
        # fallback: telusuri cache HF berdasarkan nama repo
        repo = str(getattr(adapter, "model_path", "")).replace("/", "--")
        for base in (Path.home() / ".cache/huggingface/hub", Path("/root/.cache/huggingface/hub")):
            cand = base / f"models--{repo}"
            if cand.exists():
                size = _dir_size_bytes(cand)
                out["size_source"] = str(cand)
                break
    out["size_gb"] = round(size / 1e9, 3) if size else None
    if not size:
        # YOLO-World bukan snapshot HF melainkan satu berkas .pt ultralytics --
        # ditemukan v3: size_source kosong sehingga ukurannya tidak terukur sama sekali.
        for pat in ("*.pt", "*.engine"):
            for base in (Path.cwd(), Path("/root"), Path("/kaggle/working"),
                         Path.home() / ".cache" / "ultralytics"):
                if not base.exists():
                    continue
                for f in base.rglob(pat):
                    try:
                        if f.is_file() and f.stat().st_size > 1_000_000:
                            size = f.stat().st_size
                            out["size_source"] = str(f)
                            break
                    except OSError:
                        continue
                if size:
                    break
            if size:
                break
        out["size_gb"] = round(size / 1e9, 3) if size else None
    if not size:
        out["size_note"] = "TIDAK TERUKUR — path bobot tidak ditemukan; JANGAN isi tabel dgn tebakan"

    # --- RAM puncak selama inferensi nyata ---
    out["gpu_count"] = n_gpu
    if n_gpu:
        # Memori yang sudah terpakai SEBELUM inferensi = bobot residen. Dipisah dari
        # puncak supaya tabel bisa membedakan "bobot" vs "bobot + aktivasi".
        out["gpu_alloc_after_load_gb"] = [round(torch.cuda.memory_allocated(i) / 1e9, 3)
                                         for i in range(n_gpu)]
    for i in range(n_gpu):          # SEMUA device -- lihat catatan di bawah
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats(i)

    sampler = _PeakRSS()
    sampler.start()
    lat = []
    errors = 0
    try:
        samples = load_samples(n_samples=n_samples, seed=42)
        for s in samples:
            try:
                # SampleRef menyimpan `load_image` sbg CALLABLE (bukan atribut
                # `.image`) -- pola sama dgn run_eval.py:230. Salah di sini
                # langsung AttributeError.
                img = s.load_image()
                t1 = time.time()
                adapter.predict_detection(img, s.categories)
                lat.append(time.time() - t1)
            except Exception as e:  # satu sampel gagal tidak membatalkan pengukuran
                errors += 1
                out.setdefault("errors_sample", []).append(str(e)[:160])
    finally:
        rss_peak = sampler.stop()

    out["n_inferensi"] = len(lat)
    out["n_error"] = errors
    out["latency_median_s"] = round(sorted(lat)[len(lat) // 2], 3) if lat else None
    out["rss_peak_gb"] = round(rss_peak / 1e9, 3) if rss_peak else None
    if n_gpu:
        # ⚠️ [2026-09-27] WAJIB dijumlah dari SEMUA device. Versi awal memanggil
        # max_memory_allocated() TANPA argumen = hanya GPU default. Model yang dimuat
        # dgn device_map="auto" (Rex-Omni, Qwen2.5-VL) bisa terbelah ke >1 GPU di
        # kernel Kaggle "T4 x2", sehingga sebagian bobotnya tak terhitung. Gejala nyata
        # di v4: Rex-Omni bobot 8,14 GB tapi 'RAM puncak' 4,12 GB -- mustahil secara fisik.
        per_dev = [torch.cuda.max_memory_allocated(i) / 1e9 for i in range(n_gpu)]
        out["gpu_peak_per_device_gb"] = [round(x, 3) for x in per_dev]
        out["gpu_peak_gb"] = round(sum(per_dev), 3)
        out["ram_peak_gb"] = max(out["gpu_peak_gb"], out["rss_peak_gb"] or 0)
    else:
        out["ram_peak_gb"] = out["rss_peak_gb"]

    # Cek kewajaran fisik: bobot HARUS ada di suatu memori saat inferensi. Kalau
    # (GPU total + RSS) < ~90% ukuran bobot, pengukuran melewatkan sesuatu (offload,
    # proses worker terpisah, device lain) -- tandai, JANGAN diam-diam dipakai.
    if out.get("size_gb") and out.get("ram_peak_gb") is not None:
        seen_mem = (out.get("gpu_peak_gb") or 0) + (out.get("rss_peak_gb") or 0)
        if seen_mem < 0.9 * out["size_gb"]:
            out["plausibility"] = (f"MENCURIGAKAN: memori terlihat {seen_mem:.2f} GB < 90% "
                                   f"bobot {out['size_gb']:.2f} GB -- ada memori yang tidak terukur")
        elif out.get("gpu_peak_gb") and out["gpu_peak_gb"] > 1.6 * out["size_gb"]:
            # [2026-09-27] Batas atas juga dicek. Di v5 Qwen2.5-VL & LocateAnything
            # terbaca ~2x bobotnya karena sisa model SEBELUMNYA ikut terhitung
            # (model ber-device_map tidak terbebas oleh `del` tanpa gc). Dengan isolasi
            # proses hal itu tak mungkin lagi, jadi kalau masih > 1,6x, penyebabnya
            # ada di model itu sendiri (mis. dtype FP32) -- periksa, jangan dipakai buta.
            out["plausibility"] = (f"PERIKSA: puncak GPU {out['gpu_peak_gb']:.2f} GB > 1,6x "
                                   f"bobot {out['size_gb']:.2f} GB")
        else:
            out["plausibility"] = "OK"

    del adapter
    gc.collect()
    if torch is not None and torch.cuda.is_available():
        torch.cuda.empty_cache()
    return out


def _run_isolated(name: str, n_samples: int, timeout_s: int) -> dict:
    """Ukur SATU model di proses anak yang segar.

    ⚠️ [BUG NYATA 2026-09-27, v5] Keenam model dulu diukur berurutan dalam SATU
    proses. Model yang dimuat dgn `device_map` memasang hook accelerate yang
    membentuk *reference cycle*, sehingga `del adapter` saja TIDAK membebaskan
    VRAM-nya. Akibatnya puncak model berikutnya ikut menghitung sisa model
    sebelumnya: Qwen2.5-VL (diukur tepat setelah Rex-Omni) terbaca 15,09 GB =
    ±2x bobotnya. Proses terpisah menjamin tiap model mulai dari VRAM nol."""
    import subprocess
    import tempfile

    fd, tmp = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    cmd = [sys.executable, str(Path(__file__).resolve()), "--child", name,
           "--n-samples", str(n_samples), "--output", tmp]
    try:
        proc = subprocess.run(cmd, timeout=timeout_s)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
    try:
        return json.loads(Path(tmp).read_text())
    except (OSError, json.JSONDecodeError):
        return {"model": name, "status": "GAGAL",
                "error": f"proses anak berakhir (rc={rc}) tanpa menulis hasil"}
    finally:
        Path(tmp).unlink(missing_ok=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="rex-omni,qwen2.5-vl,internvl2,internvl3,yolo-world,locateanything")
    ap.add_argument("--n-samples", type=int, default=3,
                    help="jumlah inferensi per model; 3 cukup utk memicu puncak alokasi")
    ap.add_argument("--output", default="model_footprint.json")
    ap.add_argument("--child", metavar="MODEL",
                    help="(internal) ukur satu model di proses ini lalu keluar")
    ap.add_argument("--timeout-per-model", type=int, default=1800)
    args = ap.parse_args()

    if args.child:
        try:
            r = measure_one(args.child, args.n_samples)
        except Exception as e:
            # Satu model gagal (mis. LocateAnything yg memang bermasalah) TIDAK boleh
            # menggugurkan pengukuran model lain -- dicatat apa adanya.
            r = {"model": args.child, "status": "GAGAL", "error": str(e)[:400]}
            print(f"[footprint] GAGAL: {e}", flush=True)
        Path(args.output).write_text(json.dumps(r, indent=2))
        return

    results = []
    for name in [m.strip() for m in args.models.split(",") if m.strip()]:
        print(f"\n{'='*60}\n[footprint] {name}\n{'='*60}", flush=True)
        r = _run_isolated(name, args.n_samples, args.timeout_per_model)
        results.append(r)
        print(json.dumps(r, indent=2), flush=True)
        Path(args.output).write_text(json.dumps(results, indent=2))  # tulis inkremental

    print(f"\n[footprint] Selesai -> {args.output}")
    print(f"{'MODEL':26s} {'UKURAN(GB)':>11s} {'RAM PUNCAK(GB)':>15s} {'LATENSI(s)':>11s}")
    for r in results:
        print(f"{r.get('model',''):26s} {str(r.get('size_gb','-')):>11s} "
              f"{str(r.get('ram_peak_gb','-')):>15s} {str(r.get('latency_median_s','-')):>11s}")


if __name__ == "__main__":
    main()
