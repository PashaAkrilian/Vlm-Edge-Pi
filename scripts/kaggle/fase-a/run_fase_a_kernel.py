#!/usr/bin/env python3
"""
Kaggle Kernel — Orchestrator Fase A (5 model × Detection, docs/riset/desain-penelitian.md §12.1)

Wrapper tipis di sekitar scripts/eval/run_fase_a.py::run_fase_a() -- setup (kredensial,
clone repo, install deps) di-ADAPTASI PERSIS dari
scripts/kaggle/eval-calibration/run_resume.py yang sudah 3x tervalidasi live (bukan
ditulis ulang dari nol, supaya semua pelajaran pahit sesi-sesi sebelumnya -- Secrets vs
CLI push, path mount dataset, git clone selalu `main`, Pillow/torch/torchvision
version-pairing -- otomatis ikut terbawa).

⚠️ BEDA PENTING dari run_resume.py: kernel ini menjalankan 5 MODEL BERBEDA dalam 1
kernel run (bukan 1 model/task tunggal) -- 4 dari 5 adapter (Qwen2.5-VL, YOLO-World,
LocateAnything, InternVL2) BELUM PERNAH divalidasi live sama sekali (beda dari
Rex-Omni). Kalau salah satu gagal, run_fase_a.py MENGISOLASI kegagalan per-skenario
(try/except di sekitar tiap scenario, TIDAK mempropagasi ke scenario lain) -- tapi
environment pip (torch/torchvision/dst) DIBAGI 1 kernel yang sama, jadi kalau instalasi
dependency 1 adapter mengacaukan versi shared (lihat catatan risiko di
scripts/eval/models/yolo_world.py), efeknya BISA menjalar ke adapter setelahnya dalam
urutan MODEL_REGISTRY (rex-omni, qwen2.5-vl, locateanything, internvl2, yolo-world).

Cara push:
    cd scripts/kaggle/fase-a && kaggle kernels push -p .
"""

import os
import subprocess
import sys
import time
from datetime import datetime, timezone

# ⚠️ [BARU 2026-09-13] Dicatat di level MODUL (saat script mulai dieksekusi),
# BUKAN di dalam main() setelah setup. Lihat perhitungan budget di main() --
# sebelumnya 11.5 jam dihitung SETELAH clone repo + pip install, jadi konsumsi
# wall-clock sesungguhnya = durasi setup + 11.5 jam. Batas KERAS Kaggle 12 jam,
# artinya setup >30 menit membuat kernel dibunuh paksa di tengah skenario --
# tepat skenario yang kita hindari dengan punya time budget.
KERNEL_T0 = time.time()

CONFIG = {
    # Budget TOTAL kernel dari detik pertama script jalan (bukan dari mulai
    # orkestrasi). Sisa 0.5 jam dari batas keras Kaggle 12 jam dipakai sebagai
    # margin untuk sync final + shutdown.
    # [v12, 2026-09-26] 1.0 jam (normal: 11.5) -- ini SMOKE TEST. Kalau TPU
    # bermasalah, yang terbuang menit, bukan setengah hari.
    "time_budget_hours": 11.5,
    "output_dir": "/kaggle/working/fase_a",
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    "fase_a_dataset": os.environ.get(
        "FASE_A_DATASET", "dimaspashaakrilian/vlm-edge-pi-fase-a"
    ),
    # ID skenario dipisah koma yang dipaksa diulang walau sudah "done" (mis.
    # "A13" setelah fix bug prompt InternVL2 -- lihat .agent/HANDOFF.md 2026-09-10
    # update #6). Kosong = perilaku normal (skip yang sudah done).
    #
    # ⚠️ Default HARDCODE (bukan cuma os.environ.get) -- env var TERBUKTI tidak
    # reliably terbawa CLI push (pola sama dgn bug Kaggle Secrets, lihat
    # .agent/HANDOFF.md 2026-09-07).
    #
    # [v7, 2026-09-13] "A9" -- user minta LocateAnything dicoba lagi (setelah
    # sempat dilepas sbg limitasi). A9 (locateanything/detection) statusnya
    # "done" TAPI dgn hasil dari SEBELUM fix max_new_tokens 2048->512
    # (over-generation runaway, F1=0.0087 tidak valid, lihat commit 93dd218) --
    # fix itu BELUM PERNAH diuji live utk Detection, jadi force-retry supaya
    # ketahuan apakah cap token benar2 membatasi kerusakan. A10 (locateanything/
    # pointing) TIDAK perlu di sini -- belum pernah dicoba sama sekali (status
    # None, bukan "done"), otomatis jalan tanpa perlu force-retry. Skenario
    # Pointing lain (A2/A6/A14/A18) & Detection yg sudah valid (A1/A5/A13/A17)
    # otomatis tetap ter-skip/jalan sesuai status masing2 -- TIDAK perlu
    # disebut eksplisit di force_retry. Bug budget-waktu-bersama SUDAH diperbaiki
    # (fair-share+cap 2.5h/skenario, commit 8c48864) -- kalau A9 rusak lagi,
    # skenario lain TIDAK akan starve spt kernel v5. RESET ke "" setelah
    # dikonfirmasi hasilnya (baik/tidaknya) -- jangan biarkan force-retry A9
    # terus menerus kalau hasilnya sudah final (limitasi atau berhasil).
    # [v8, 2026-09-13] A9 sudah dicoba ulang di v7 (F1=0.0334, masih rusak walau
    # token dicap -- konfirmasi limitasi genuine). Sekarang giliran A14
    # (InternVL2 pointing, F1=0.0000 krn model selalu jawab box -- fix titik
    # tengah box baru diterapkan, HARUS mulai dari nol krn hasil lama invalid).
    # [v9, 2026-09-13] Kosong -- A14 sudah beres di v8 (F1 0.0000 -> 0.3926 setelah
    # fix titik-tengah-box). Tidak ada lagi hasil yang perlu dibuang & diulang
    # dari nol. Yang jalan di v9: 5 skenario Visual Prompting BARU (A3/A7/A11/
    # A15/A19) + A9 dilanjutkan ke 300 lewat resume_incomplete (274/300 di v8).
    # [v10, 2026-09-13] "A19" -- yolo-world/visual_prompting WAJIB diulang dari nol.
    # Hasil v9-nya INVALID secara ilmiah: run_eval.py menangkap semua Exception
    # per-sampel, jadi TaskUnsupportedByModelError ikut tertelan dan tercatat
    # sebagai 300 record `load_error` + skenario "done" dgn F1=0.0000 -- Task
    # Coverage YOLO-World jadi terbaca 3/4, padahal temuan yang BENAR adalah
    # "— model tidak mampu" (2/4). Bedanya bukan kosmetik: "mencoba lalu gagal"
    # dan "tidak punya jalurnya sama sekali" adalah dua klaim berbeda. Exception
    # itu sekarang diteruskan ke atas (fix + test di run_eval.py), jadi retry ini
    # cuma makan hitungan detik dan hasilnya skenario ditandai
    # task_unsupported_by_model. RESET ke "" setelah v10 dikonfirmasi.
    # [v11, 2026-09-13] A19 sudah beres di v10 (task_unsupported_by_model=True,
    # terkonfirmasi). Sekarang "A4,A8,A12" -- KETIGANYA terkontaminasi bug yang
    # baru ditemukan dari hasil v10:
    #   - A4 (rex-omni/ocr): 49/300 CUDA OutOfMemoryError di vision encoder --
    #     gambar TotalText jauh lebih besar dari COCO (terbesar ~18 MP vs 640px).
    #     Fix: datasets/ocr_totaltext.py sekarang meng-cap resolusi ke 1 MP
    #     (commit 3f36f1f) -- GT ikut diskalakan, IoU invarian jadi metrik valid.
    #   - A8 (qwen2.5-vl/ocr): F1=0.0247 dgn cuma 1 sample error -- 262/299 sample
    #     DIAM-DIAM 0 prediksi krn parser JSON gagal total pada trailing comma
    #     (`[...},\n]`, valid JS bukan JSON standar) & JSON terpotong (gambar
    #     padat teks, mentok max_new_tokens). Fix: parser buang trailing comma +
    #     selamatkan objek lengkap dari array terpotong (commit 03cbe8f).
    #   - A12 (locateanything/ocr): 67/300 OOM, sama spt A4 (parser teksnya
    #     SUDAH benar -- 0/233 sample sukses berupa 0-prediksi, cuma butuh fix
    #     resolusi yang sama dgn A4).
    # A16 (internvl2/ocr) & A20 (yolo-world/ocr) TIDAK dimasukkan -- keduanya
    # belum pernah selesai di v10 (jalan fresh dgn kode sudah-diperbaiki secara
    # alami, tidak perlu force-retry). RESET ke "" setelah v11 dikonfirmasi.
    # [v12, 2026-09-26] RESET ke "" -- A4/A8/A12 sudah tuntas & terkonfirmasi di v11
    # (keempat skenario OCR N=300, lihat desain-penelitian.md §12.1 Tabel A1).
    "force_retry": os.environ.get("FASE_A_FORCE_RETRY", ""),
    # [BARU v8] Lanjutkan skenario "done" tapi belum penuh 300 sampel. File lama
    # DIPERTAHANKAN, cuma sisa sampel yang diproses (beda dari force_retry).
    #
    # ⚠️ [v10] SENGAJA DIMATIKAN untuk run ini. Kalau dibiarkan "1", v10 akan
    # menjalankan 7 skenario sekaligus (5 OCR baru + A11=236/300 & A15=150/300
    # yang belum penuh), sehingga fair-share cuma ~1.64 jam/skenario dari budget
    # 11.5 jam -- besar kemungkinan TIDAK ADA yang selesai 300 dan kita cuma dapat
    # 7 skenario setengah jadi. Dengan dimatikan: 5 skenario OCR saja (4 nyata +
    # A20 yolo-world yang instan karena model-nya tidak bisa OCR), jatah ~2.3 jam
    # masing-masing -- task BARU dijamin tuntas lebih dulu. A11 & A15 dilengkapi
    # di run berikutnya dengan nilai ini dikembalikan ke "1".
    "resume_incomplete": os.environ.get("FASE_A_RESUME_INCOMPLETE", "1") == "1",
    # [BARU 2026-09-13] Batasi run ke scenario_id tertentu (dipisah koma). Kosong =
    # semua. Dipakai untuk run "penyelesaian": kalau budget dibagi fair-share ke
    # SEMUA skenario pending, skenario lambat yang tinggal sedikit lagi tetap cuma
    # kebagian 1/n dan berhenti lagi di tengah -- berulang tanpa pernah tuntas.
    # [v12, 2026-09-26] "A21" -- SMOKE TEST TPU. Tujuannya BUKAN menyelesaikan
    # skenario, tapi menjawab 2 pertanyaan secepat mungkin: (a) apakah torch_xla
    # benar2 aktif (guard di bawah), (b) apakah InternVL3 menghasilkan pred_boxes
    # di XLA. Kalau lolos, baru A21-A24 penuh dijalankan dgn budget normal.
    # [v13, 2026-09-27] A25-A40 -- domain lintas (Tabel A3, metode Abdelkader 2026):
    # Brain Tumor, HAM10000, Carparts, VisDrone x {YOLO-World, InternVL3, Rex-Omni,
    # Qwen2.5-VL}. Urutan ID = domain cepat dulu, VisDrone terakhir (lihat
    # scenario_matrix.DOMAINS). A1-A24 sudah tuntas, tidak disentuh.
    # [v15, 2026-09-30] Penyelesaian: A36 (Qwen Carparts 112/300) & A39 (Rex-Omni VisDrone
    # 129/300) tercatat done tapi belum genap -- dilanjutkan lewat resume_incomplete.
    # A40 (Qwen VisDrone 19/300, ~179 s/gambar -> ~14 jam) SENGAJA ditahan menunggu
    # keputusan user (biaya kuota tidak sebanding; lihat laporan 2026-09-30).
    # [v16, 2026-10-05] "A40" -- kuota GPU sudah di-reset & user memutuskan lanjut.
    # Satu2nya celah Fase A: 19/300 (dataset Kaggle berisi 19 baris; A20 sah-sah
    # saja tidak ada filenya, registry done dgn task_unsupported_by_model).
    # resume_incomplete=1 (default) → file 19 baris DIPERTAHANKAN, tinggal 281
    # sampel x ~179 s ≈ 14 jam -> TIDAK MUAT 1 run (limit keras 12 jam) → butuh
    # ~2x push. Eksekusi: run1 ≈ 11 jam (→ ±240/300), run2 ≈ 2-3 jam (tuntas).
    "only": os.environ.get("FASE_A_ONLY", "A40"),
    # Batas keras per skenario. 2.5 jam benar untuk run normal (20 skenario berebut
    # 1 budget); untuk run --only yang cuma 1-2 skenario, tidak ada yang bisa
    # kelaparan jadi cap-nya boleh jauh lebih longgar.
    # [v13] 4.0: satu skenario VisDrone (median 65 objek/gambar) bisa ±7 jam utk
    # Qwen2.5-VL (sering mentok max_new_tokens 2048). Cap 2.5 memaksa lebih banyak
    # sesi resume tanpa manfaat; fair-share tetap mencegah kelaparan skenario lain.
    # [v16, 2026-10-05] 11.5: run --only A40 (1 skenario) -- cap cuma mencegah
    # starvation antar-skenario, dan dengan n_pending=1 fair-share ≈ budget penuh
    # (11.5 - setup) yg MENGIKAT lebih dulu. Cap 4.0 lama akan memotong di ±220/300
    # lalu stop -- padahal sisa 60 sampel cuma ~3 jam, sayang 1 extra run + quota.
    "max_scenario_hours": float(os.environ.get("FASE_A_MAX_SCENARIO_HOURS", "11.5")),
    "credentials_path_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
    ],
}


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def run(cmd: str, **kwargs) -> subprocess.CompletedProcess:
    log(f"$ {cmd}")
    return subprocess.run(cmd, shell=True, check=True, **kwargs)


# ── Kredensial & clone repo -- SAMA PERSIS dgn run_resume.py (proven, jangan diubah
# tanpa alasan kuat -- lihat komentar lengkap di file itu) ──

_DATASET_CREDENTIALS_CACHE: dict | None = None


def _dataset_credentials() -> dict:
    global _DATASET_CREDENTIALS_CACHE
    if _DATASET_CREDENTIALS_CACHE is not None:
        return _DATASET_CREDENTIALS_CACHE
    import json
    for path in CONFIG["credentials_path_candidates"]:
        try:
            with open(path) as f:
                _DATASET_CREDENTIALS_CACHE = json.load(f)
                log(f"✅ Kredensial dibaca dari Dataset: {path}")
                return _DATASET_CREDENTIALS_CACHE
        except Exception:
            continue
    log(f"⚠️  Kredensial Dataset tidak ditemukan: {CONFIG['credentials_path_candidates']}")
    _DATASET_CREDENTIALS_CACHE = {}
    return _DATASET_CREDENTIALS_CACHE


def get_credential(name: str) -> str:
    val = _dataset_credentials().get(name)
    if val:
        return val
    try:
        from kaggle_secrets import UserSecretsClient
        return UserSecretsClient().get_secret(name) or ""
    except Exception:
        return ""


def setup_kaggle_auth() -> bool:
    username = get_credential("KAGGLE_USERNAME")
    key = get_credential("KAGGLE_KEY")
    if username and key:
        os.environ["KAGGLE_USERNAME"] = username
        os.environ["KAGGLE_KEY"] = key
        log("✅ Kaggle API auth: OK")
        return True
    log("⚠️  KAGGLE_USERNAME/KAGGLE_KEY tidak ditemukan — sync progres DINONAKTIFKAN")
    return False


def clone_repo() -> str:
    """⚠️ PENTING: clone TIDAK menentukan branch -> selalu ambil `main`. SELALU
    `git push origin HEAD:main` sebelum push kernel kalau baru commit fix -- lihat
    catatan lengkap di run_resume.py::clone_repo()."""
    repo_dir = CONFIG["repo_dir"]
    if os.path.exists(repo_dir):
        log(f"📦 Repo sudah ada: {repo_dir}")
        return repo_dir
    token = get_credential("GITHUB_TOKEN")
    url = (f"https://{token}@github.com/PashaAkrilian/Vlm-Edge-Pi.git" if token
           else "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git")
    run(f"git clone --depth 1 {url} {repo_dir}")
    return repo_dir


def _is_tpu_machine() -> bool:
    """Deteksi mesin TPU SEBELUM pip install apa pun.

    Sengaja TIDAK memakai detect_accelerator() (yang meng-import torch) karena
    fungsi ini harus jalan duluan untuk MEMUTUSKAN apa yang di-install. Indikator
    yang dipakai: torch_xla sudah terpasang bawaan image (ciri khas VM TPU Kaggle),
    atau env var TPU standar."""
    import importlib.util
    if importlib.util.find_spec("torch_xla") is not None:
        return True
    return any(os.environ.get(v) for v in ("TPU_NAME", "COLAB_TPU_ADDR", "XRT_TPU_CONFIG"))


def install_deps() -> None:
    """Baseline shared. Pin torch/torchvision/Pillow: lihat run_resume.py utk alasan
    tiap pin. Tiap adapter menambah dependency SENDIRI lewat _ensure_installed()
    masing2 saat .load() dipanggil.

    ⚠️ [FIX 2026-09-26 — JALUR TPU] Pin `torch==2.7.1` itu obat untuk bug GPU
    (P100/sm_60 + pasangan torchvision), TAPI RACUN di mesin TPU: image TPU Kaggle
    sudah membawa build torch yang DIPASANGKAN dengan torch_xla. Menimpanya dengan
    wheel torch dari PyPI memutus pasangan ABI itu -> `import torch_xla` gagal ->
    detect_accelerator() DIAM-DIAM jatuh ke CPU. Kernel tetap "jalan" tanpa error,
    cuma ratusan kali lebih lambat -- kegagalan senyap yang paling mahal.
    Karena itu di TPU: torch & torchvision TIDAK disentuh."""
    pip = f"{sys.executable} -m pip"
    if _is_tpu_machine():
        log("🔌 Mesin TPU terdeteksi -- torch/torchvision BAWAAN dipertahankan "
            "(TIDAK di-pin ke 2.7.1, lihat docstring)")
        run(f"{pip} install -q "
            "transformers accelerate huggingface_hub "
            "peft datasets kagglehub qwen_vl_utils Pillow==10.4.0")
        # bitsandbytes & llama-cpp-python sengaja dilewati: keduanya CUDA-only,
        # instalasinya di TPU cuma buang waktu (dan bisa gagal build).
    else:
        run(f"{pip} install -q "
            "torch==2.7.1 torchvision==0.22.1 transformers accelerate huggingface_hub "
            "peft bitsandbytes datasets "
            "kagglehub qwen_vl_utils Pillow==10.4.0 "
            "llama-cpp-python")


def assert_accelerator_as_requested() -> None:
    """Gagal KERAS kalau TPU diminta tapi yang terdeteksi malah CPU.

    Tanpa ini, kegagalan pasangan torch/torch_xla berakhir sebagai run CPU senyap
    yang menghabiskan seluruh time budget tanpa hasil berarti. Lebih baik kernel
    mati dalam 1 menit dengan pesan jelas daripada 'sukses' setelah 11 jam sia-sia."""
    from pathlib import Path

    expected = os.environ.get("FASE_A_EXPECT_ACCEL", "cuda").strip().lower()
    if not expected:
        return
    sys.path.insert(0, str(Path(CONFIG["repo_dir"]) / "scripts" / "eval"))
    from models.accelerator import detect_accelerator
    actual, _ = detect_accelerator()
    log(f"🔎 Accelerator diminta='{expected}', terdeteksi='{actual}'")
    if actual != expected:
        raise RuntimeError(
            f"Accelerator TIDAK sesuai: diminta '{expected}', terdeteksi '{actual}'. "
            f"Kalau ini TPU: kemungkinan besar torch_xla rusak karena torch ditimpa "
            f"(lihat install_deps()). Kernel dihentikan supaya tidak jalan berjam-jam "
            f"di accelerator yang salah.")


def sync_registry_and_results_to_kaggle() -> None:
    """Upload scenario_registry.jsonl + semua hasil JSONL Fase A ke Kaggle Dataset --
    dipanggil sekali di akhir run (run_fase_a.py sendiri SUDAH sync per-skenario via
    sync_dir_to_kaggle(), ini cuma jaring pengaman final kalau ada yg terlewat)."""
    from run_fase_a import sync_dir_to_kaggle
    from pathlib import Path
    sync_dir_to_kaggle(Path(CONFIG["output_dir"]), CONFIG["fase_a_dataset"])


def main() -> None:
    log("=" * 60)
    log("🚀 Kaggle Kernel — Orchestrator Fase A (5 model x Detection)")
    log(f"   Time budget: {CONFIG['time_budget_hours']} jam")
    log(f"   Fase A dataset: {CONFIG['fase_a_dataset']}")
    log(f"   Force-retry: {CONFIG['force_retry'] or '(tidak ada)'}")
    log(f"   Resume-incomplete: {CONFIG['resume_incomplete']}")
    log(f"   Only: {CONFIG['only'] or '(semua skenario)'}")
    log(f"   Max per skenario: {CONFIG['max_scenario_hours']} jam")
    log("=" * 60)

    auth_ok = setup_kaggle_auth()
    # ⚠️ [GUARD 2026-09-27] Tanpa auth Kaggle, kaggle_dataset=None di bawah ->
    # sync_dir_to_kaggle() TIDAK PERNAH dipanggil (run_fase_a.py:348 dijaga
    # `if args.kaggle_dataset`) -> SELURUH hasil run hilang saat kernel berakhir.
    # Ini BUKAN hipotetis: pola persis ini sudah memakan korban 2026-09-26 (A21
    # selesai 300/300 di Colab lalu lenyap karena argumen itu tidak diberikan).
    # Lebih baik mati di menit pertama daripada "sukses" setelah 11,5 jam tanpa
    # menyimpan apa pun. Set FASE_A_ALLOW_NO_SYNC=1 hanya untuk uji coba sadar.
    if not auth_ok and os.environ.get("FASE_A_ALLOW_NO_SYNC", "") != "1":
        raise RuntimeError(
            "Auth Kaggle GAGAL -> hasil run TIDAK akan tersinkronisasi dan akan "
            "HILANG saat kernel berakhir. Kernel dihentikan sekarang. Perbaiki "
            "dataset kredensial (vlm-edge-pi-credentials), atau set "
            "FASE_A_ALLOW_NO_SYNC=1 kalau memang sengaja menjalankan tanpa sync.")
    repo_dir = clone_repo()
    install_deps()
    assert_accelerator_as_requested()

    sys.path.insert(0, f"{repo_dir}/scripts/eval")

    import argparse
    from run_fase_a import run_fase_a

    # Budget yang dioper ke orkestrator = budget total DIKURANGI waktu yang sudah
    # habis untuk auth + clone + pip install. Tanpa ini, total pemakaian kernel =
    # setup + budget, yang bisa melewati batas keras 12 jam Kaggle dan membuat
    # proses dibunuh SIGKILL di tengah skenario (progres sejak upload terakhir
    # hilang, karena /kaggle/working dihapus antar-run).
    setup_hours = (time.time() - KERNEL_T0) / 3600
    remaining_budget = max(0.5, CONFIG["time_budget_hours"] - setup_hours)
    log(f"⏱  Setup (auth+clone+install) memakan {setup_hours * 60:.1f} menit -- "
        f"budget orkestrasi disesuaikan: {remaining_budget:.2f} jam "
        f"(dari total {CONFIG['time_budget_hours']} jam)")

    force_retry = [s.strip() for s in CONFIG["force_retry"].split(",") if s.strip()]
    only = [s.strip() for s in CONFIG["only"].split(",") if s.strip()]
    args = argparse.Namespace(
        dry_run=False,
        output_dir=CONFIG["output_dir"],
        kaggle_dataset=CONFIG["fase_a_dataset"] if auth_ok else None,
        time_budget_hours=remaining_budget,
        force_retry=force_retry,
        only=only,
        max_scenario_hours=CONFIG["max_scenario_hours"],
        resume_incomplete=CONFIG["resume_incomplete"],
    )

    log("▶️  Mulai orkestrasi Fase A...")
    t0 = time.time()
    result = run_fase_a(args)
    elapsed = time.time() - t0

    if auth_ok:
        log("📤 Sync final ke Kaggle Dataset...")
        sync_registry_and_results_to_kaggle()

    log("=" * 60)
    log("✅ SELESAI")
    log(f"   Waktu: {elapsed / 3600:.1f} jam")
    log(f"   Dijalankan: {result['n_run']}, Skip (sudah selesai): {result['n_skipped']}, "
        f"Belum diimplementasikan: {result['n_not_impl']} / {result['n_total']} total")
    log("=" * 60)

    if result["n_run"] + result["n_skipped"] < 5:
        log("\n💡 Belum semua 5 skenario Detection selesai — jalankan ulang kernel "
            "ini untuk resume (scenario_registry.jsonl otomatis skip yang sudah 'done')")


if __name__ == "__main__":
    main()
