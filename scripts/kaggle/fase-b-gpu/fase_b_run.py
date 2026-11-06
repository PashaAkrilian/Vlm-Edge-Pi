#!/usr/bin/env python3
"""
Kaggle kernel: Fase B — Evaluasi kuantisasi GGUF Rex-Omni (jalur resmi).

[DITULIS ULANG 2026-10-16] Versi lama file ini memanggil `scripts/gguf/run_fase_b.py`
(llama-cpp-python, Detection-saja, prompt buatan sendiri, output gguf_*) -- jalur yang
sudah disingkirkan oleh audit Fase B; jalur resmi sekarang:

  1. fase-b-convert (kernel terpisah, CPU)  -> model-{level}.gguf + mmproj-{f16,q8_0}.gguf
     di Kaggle Dataset hasil konversi (GGUF_DATASET)
  2. run_fase_b_matrix.py (32 skenario B1-B32) -> run_eval.run() + models/rex_omni_gguf.py
     (llama-server; prompt parity HF; 4 tugas; resume per-sampel + registry)
  3. restore di awal + sync SELURUH dir tiap checkpoint & tiap skenario ke
     RESULT_DATASET (resume lintas restart kernel; JANGAN pakai KaggleCheckpoint
     per-file -- mengganti isi dataset dan menghapus hasil skenario lain)

[2026-10-17] Observabilitas & fail-fast (pelajaran run akun2 yang jalan 4 jam
tanpa log/hasil yang bisa dipantau):
  - Tiap tahap setup memanggil _hb() -> heartbeat.json di dataset HB_DATASET
    (terpisah dari hasil) -- DARI LUAR kelihatan tahap mana yang sedang/terakhir
    berjalan, plus pesan versi dataset bergaris-waktu.
  - Tiap langkah jaringan/build ber- TIMEOUT; lewat batas -> heartbeat
    "TIMEOUT:<tahap>" lalu kernel ERROR (log terbaca setelah run selesai).
  - Skenario evaluasi di-hb oleh run_fase_b_matrix.py (scenario:<id>).

Cara push (KODE DIVENDOR -- repo GitHub kini PRIVATE & kernel tak punya kredensial
GitHub; klon anonim gagal "could not read Username"). Pakai skrip staging ini:
  KAGGLE_CONFIG_DIR=~/.kaggle-<akun> ./scripts/kaggle/fase-b-gpu/push-vendored.sh
(Versi lama: KAGGLE_USERNAME=.. KAGGLE_TOKEN=.. ./scripts/kaggle/push.sh gpu
 scripts/kaggle/fase-b-gpu -- masih jalan bila repo publik.)

Env kernel (opsional):
  GGUF_DATASET       dataset hasil konversi (default dimaspashaakrilian/vlm-edge-gguf-rex;
                     kalau dijalankan dari akun lain, dataset ini HARUS sudah di-share/dibuat ulang)
  RESULT_DATASET     dataset hasil evaluasi utk restore/sync (default dimaspashaakrilian/vlm-eval-results;
                     akun lain: buat slug sendiri + isi env ini)
  HB_DATASET         dataset heartbeat tahap (default {owner RESULT_DATASET}/fase-b-hb-heartbeat)
  TIME_BUDGET_HOURS  total jam run (default 7.0; setup clone/build dipotong dari jatah ini)
  CHOSEN_QUANT_LEVEL level utk B25-B32 (mis. q4_k_m) -- default: baris TBD dilewati
  ONLY_IDS           ID dipisah koma (mis. B1,B5) utk run penyelesaian
  N_SAMPLES / N_OCR  N per tugas (default 500 / 200, sesuai §7)
  LLAMA_SERVER_NGL   lapisan LLM ke GPU (default 99 utk T4; 0 = CPU penuh)
  DRY_RUN            "1" = verifikasi orkestrasi tanpa GGUF/download/build
"""

import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

T0 = time.time()

# ── Auth ──
# [2026-10-17] CLI Kaggle di image kernel TIDAK punya kredensial sendiri (env
# KAGGLE_USERNAME/KEY kosong; jangan andalkan). Urutan: (1) KAGGLE_TOKEN env,
# (2) salinan dataset credentials per-akun yg di-MOUNT (dataset_sources metadata;
# pola sama spt fase-b-convert), (3) biarkan -- mungkin sudah ada kaggle.json.
_kcfg = Path.home() / ".kaggle" / "kaggle.json"
if os.environ.get("KAGGLE_TOKEN"):
    _kcfg.parent.mkdir(parents=True, exist_ok=True)
    _kcfg.write_text(f'{{"username":"{os.environ.get("KAGGLE_USERNAME","")}",'
                     f'"key":"{os.environ.get("KAGGLE_TOKEN","")}"}}')
elif not _kcfg.exists():
    for _p in [Path("/kaggle/input/vlm-edge-pi-credentials/credentials.json"),
               *Path("/kaggle/input").glob("*/vlm-edge-pi-credentials/credentials.json")]:
        if _p.is_file():
            _kcfg.parent.mkdir(parents=True, exist_ok=True)
            _kcfg.write_text(_p.read_text())
            print(f"[fase-b-gpu] kredensial dari mount {_p}", flush=True)
            break
# (4) GITHUB_TOKEN dari kredensial yg sama -> GIT_ASKPASS utk klone repo PRIVATE.
# Token TIDAK disematkan di URL/kalimat error git (bocor ke log) -- dijawab lewat
# skrip askpass saat git bertanya. GIT_TERMINAL_PROMPT=0 supaya gagal cepat
# (bukan nunggu 600s timeout) kalau askpass tak terpakai.
if not os.environ.get("GITHUB_TOKEN"):
    for _cp in [Path("/kaggle/input/vlm-edge-pi-credentials/credentials.json"),
                *Path("/kaggle/input").glob("*/vlm-edge-pi-credentials/credentials.json"),
                _kcfg]:
        if not _cp.is_file():
            continue
        try:
            _tok = json.loads(_cp.read_text()).get("GITHUB_TOKEN") or ""
        except Exception:  # noqa: BLE001
            _tok = ""
        if _tok:
            _ap = Path("/tmp/gh-askpass.sh")
            _ap.write_text('#!/bin/sh\n'
                           'case "$1" in *sername*) echo x-access-token;; '
                           '*) echo "$GH_TOK";; esac\n')
            _ap.chmod(0o700)
            os.environ["GITHUB_TOKEN"] = _tok
            os.environ["GH_TOK"] = _tok
            os.environ["GIT_ASKPASS"] = str(_ap)
            os.environ["GIT_TERMINAL_PROMPT"] = "0"
            print(f"[fase-b-gpu] GITHUB_TOKEN aktif (askpass) dari {_cp.name}", flush=True)
            break

RESULT_DATASET = os.environ.get("RESULT_DATASET", "alverlfarfaraway/vlm-eval-results-faseb")
# [LOKAL 2026-10-19, JANGAN di-commit] run #6 (akun3): buka B25-B32 dgn chosen
# quant q4_k_m (kontrol resolusi 640 + mmproj Q8_0); ONLY_IDS dibatasi 8 skenario,
# FORCE_RETRY kosong (registry akun3 mulai dari nol -- tidak ada hasil lama).
os.environ.setdefault("FORCE_RETRY_IDS", "")
os.environ.setdefault("ONLY_IDS", "B25,B26,B27,B28,B29,B30,B31,B32")
os.environ.setdefault("CHOSEN_QUANT_LEVEL", "q4_k_m")
# GGUF per-file (whole-archive dataset akun3 404; lihat blok gguf-download).
os.environ.setdefault("GGUF_FILES", "model-q4_km.gguf mmproj-f16.gguf mmproj-q8_0.gguf")
HB_DATASET = os.environ.get("HB_DATASET") or RESULT_DATASET.split("/")[0] + "/fase-b-hb-heartbeat"
os.environ.setdefault("HB_DATASET", HB_DATASET)   # warisan ke subproses runner


def _hb(stage: str, detail: str = "") -> None:
    """Heartbeat tahap ke HB_DATASET (fail-soft; inline -- bisa dipakai sebelum clone)."""
    payload = {"stage": stage, "detail": detail,
               "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "elapsed_s": round(time.time() - T0, 1)}
    print(f"[fase-b-gpu] {stage}" + (f" | {detail}" if detail else ""), flush=True)
    if os.environ.get("FASE_B_HB_DISABLED") == "1":
        return
    try:
        with tempfile.TemporaryDirectory() as td:
            Path(td, "heartbeat.json").write_text(json.dumps(payload, indent=2))
            # `licenses` WAJIB utk `datasets create` (tanpa: "Key licenses not found").
            Path(td, "dataset-metadata.json").write_text(
                json.dumps({"id": HB_DATASET, "title": HB_DATASET.split("/")[-1],
                            "licenses": [{"name": "Other"}]}))
            msg = f"hb {stage}"[:95].replace("'", "")
            # [2026-10-17] `datasets create` utk dataset yg SUDAH ADA = exit 0
            # ("title already in use" dicetak TAPI rc=0!) -> `|| version` tak
            # pernah jalan & hb senyap tak pernah menulis. Kebalikan: version dulu
            # (dataset selalu dibuat sekali via push/prep), create sbg cadangan
            # bila dataset benar-benar belum ada (version gagal rc!=0).
            r = subprocess.run(
                f"kaggle datasets version -p {td} -m '{msg}' -r zip -q || "
                f"kaggle datasets create -p {td} -r zip -q",
                shell=True, capture_output=True, text=True, timeout=180)
            if r.returncode != 0:
                print(f"[fase-b-gpu] hb version gagal rc={r.returncode}: "
                      f"{(r.stderr or r.stdout).strip()[:200]}", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[fase-b-gpu] hb gagal: {type(e).__name__}: {e}", flush=True)


def _run(cmd: str, stage: str, timeout: int) -> None:
    """Jalankan langkah setup dgn timeout; lewat batas -> heartbeat TIMEOUT lalu raise."""
    _hb(f"setup:{stage}")
    try:
        subprocess.run(cmd, shell=True, check=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        _hb(f"TIMEOUT:{stage}", f"limit {timeout}s")
        raise


# ── Sumber kode ──
# [2026-10-17] Urutan: (a) struktur scripts/ sudah ada (lokal), (b) vendor INLINE
# base64 -- disuntik push-vendored.sh ke sini; satu-satunya file yang pasti
# terkirim `kaggle kernels push` = code_file (terbukti 17 Okt: staging scripts/
# MAUPUN scripts.zip terpisah TAK sampai ke kernel), (c) scripts.zip fisik bila
# suatu saat ikut, (d) klone repo GitHub -- repo kini PRIVATE, klone anonim mati
# ("could not read Username"); dgn token di atas jalan via askpass. Default branch
# afix/validitas-fase-a (bukan main) biar tak ketinggalan kode Fase B.
REPO_URL = "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git"
REPO_BRANCH = os.environ.get("REPO_BRANCH", "afix/validitas-fase-a")
VEND_B64: str = ""  # vendor:push-vendored.sh

SRC_DIR = Path(__file__).resolve().parent      # /kaggle/src saat kernel; dir wrapper lokal
_candidates = []
if os.environ.get("KAGGLE_SRC"):
    _candidates.append(Path(os.environ["KAGGLE_SRC"]))
_candidates += [SRC_DIR, Path.cwd()]


def _extract_vend(_z) -> bool:
    """Ekstrak zip vendor ke /tmp/vend; True bila runner Fase B terbentuk."""
    _tgt = Path("/tmp/vend")
    _tgt.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(_z) as _zf:
        _zf.extractall(_tgt)
    return (_tgt / "scripts" / "eval" / "run_fase_b_matrix.py").exists()


REPO_ROOT = None
for _c in _candidates:                          # (a) struktur scripts/ sudah ada (lokal/staging)
    if (_c / "scripts" / "eval" / "run_fase_b_matrix.py").exists():
        REPO_ROOT = _c
        _hb("setup:vendored", f"struktur penuh di {_c}")
        break
if REPO_ROOT is None and VEND_B64:              # (b) vendor inline di code_file (selalu ikut)
    if _extract_vend(io.BytesIO(base64.b64decode(VEND_B64))):
        REPO_ROOT = Path("/tmp/vend")
        _hb("setup:vendored", f"ekstrak vendor inline ({len(VEND_B64) // 1024}K b64)")
if REPO_ROOT is None:                           # (c) scripts.zip fisik (bila ikut ter-upload)
    for _c in _candidates:
        _z = _c / "scripts.zip"
        if _z.is_file() and _extract_vend(_z):
            REPO_ROOT = Path("/tmp/vend")
            _hb("setup:vendored", f"ekstrak {_z}")
            break
if REPO_ROOT is None:                           # (d) fallback: klone repo private via askpass
    # Diagnostik utk log pasca-run: apa yg benar-benar terbanting di /kaggle/src.
    _diag = (f"b64={bool(VEND_B64)} "
             f"zip={any((_c / 'scripts.zip').is_file() for _c in _candidates)} "
             f"tok={bool(os.environ.get('GITHUB_TOKEN'))} "
             f"src={[p.name for p in sorted(SRC_DIR.iterdir())][:6]}")
    _hb("setup:clone-src", _diag)
    _run(f"git clone --depth 1 -b {REPO_BRANCH} {REPO_URL} /tmp/repo", "clone", 600)
    REPO_ROOT = Path("/tmp/repo")
sys.path.insert(0, str(REPO_ROOT))

# ── Deps ──
# Pillow DI-PIN 10.4.0 (pelajaran fase A: ganti Pillow bikin Image.open().convert()
# AssertionError serentak); psutil utk kolom RAM Puncak (RamPeak di run_fase_b_matrix).
# transformers/qwen_vl_utils/dsbnya dipasang terpin oleh _ensure_installed() adapter
# Rex-Omni saat .load() pertama -- jangan diduplikasi di sini (lihat HANDOFF fase A).
_run(f"{sys.executable} -m pip install -q Pillow==10.4.0 psutil", "deps-pip", 900)

DRY = os.environ.get("DRY_RUN", "") == "1"
GGUF_DIR = Path("/tmp/gguf_output")
OUT_DIR = REPO_ROOT / "scripts/eval/results/fase_b"

if not DRY:
    # ── llama-server (biner yang DIPAKAI adapter; llama-cpp-python TIDAK dipakai) ──
    _run(f"{sys.executable} -m pip install -q cmake", "pip-cmake", 600)
    sys.path.insert(0, str(REPO_ROOT / "scripts/gguf"))
    import convert as gguf_convert  # noqa: E402

    # Build bisa nge-hang (clone/build llama.cpp); thread daemon + join bertimeout
    # supaya TIMEOUT ke-deteksi dan proses tetap bisa mati (daemon mati saat exit).
    _hb("setup:llama-build")
    _build_err: list = []

    def _build() -> None:
        try:
            # cuda=True: llama-server wajib backend GPU (GGML_CUDA); tanpa itu
            # build CPU-only -> generasi ~1 tok/s (insiden run B1-B24). Opt-out
            # env LLAMA_CUDA=0 utk darurat/lokal.
            gguf_convert.ensure_llama_cpp(
                targets=("llama-server",),
                cuda=os.environ.get("LLAMA_CUDA", "1") == "1")
        except Exception as e:  # noqa: BLE001
            _build_err.append(e)

    _th = threading.Thread(target=_build, daemon=True)
    _th.start()
    _th.join(3600)
    if _th.is_alive():
        _hb("TIMEOUT:llama-build", "limit 3600s")
        raise SystemExit("[fase-b-gpu] build llama.cpp melebihi 3600s")
    if _build_err:
        raise SystemExit(f"[fase-b-gpu] ensure_llama_cpp gagal: {_build_err[0]!r}")

    # ── GGUF hasil konversi ──
    # [LOKAL 2026-10-19] Arsip zip WHOLE-dataset utk vlm-edge-gguf-rex (akun3) 404
    # ('DownloadDataset') dari kernel MAUPUN lokal; unduh per-file (-f) normal.
    # GGUF_FILES diisi -> unduh per file; kosong -> whole-archive + retry 3x.
    gguf_ds = os.environ.get("GGUF_DATASET", "alverlfarfaraway/vlm-edge-gguf-rex")
    GGUF_DIR.mkdir(parents=True, exist_ok=True)

    def _dl(args: str, tag: str) -> None:
        for _try in range(1, 4):
            try:
                _run(f"kaggle datasets download -d {gguf_ds} {args} -p {GGUF_DIR} --force -q",
                     f"{tag} try {_try}", 3600)
                return
            except subprocess.CalledProcessError:
                if _try == 3:
                    raise
                _hb("setup:gguf-download-retry", f"{tag} gagal, ulang 60s")
                time.sleep(60)

    _gguf_files = (os.environ.get("GGUF_FILES") or "").split()
    if _gguf_files:
        for _f in _gguf_files:
            _dl(f"-f {_f}", f"gguf-download({_f})")
    else:
        _dl("", "gguf-download")
    _hb("setup:gguf-extract", gguf_ds)
    for z in GGUF_DIR.glob("*.zip"):
        with zipfile.ZipFile(z) as zf:
            zf.extractall(GGUF_DIR)
        z.unlink()
    levels = sorted(p.name for p in GGUF_DIR.glob("model-*.gguf"))
    mms = sorted(p.name for p in GGUF_DIR.glob("mmproj-*.gguf"))
    if not levels:
        raise SystemExit(f"[fase-b-gpu] TIDAK ADA model-*.gguf di {GGUF_DIR} -- "
                         f"jalankan fase-b-convert dulu / cek GGUF_DATASET={gguf_ds}")
    _hb("setup:gguf-ready", f"{levels} | {mms}")

# ── Env adapter ──
os.environ.setdefault("LLAMA_SERVER_NGL", "99")     # T4 muat 3B penuh; 0 = CPU/RSS penuh
os.environ.setdefault("LLAMA_SERVER_THREADS", "4")   # vCPU Kaggle
os.environ.setdefault("LLAMA_SERVER_BIN", "/tmp/llama.cpp/build/bin/llama-server")

# ── Jalankan orkestrator ──
TIME_H = float(os.environ.get("TIME_BUDGET_HOURS", "7.0"))
SETUP_H = (time.time() - T0) / 3600
BUDGET = max(0.5, TIME_H - SETUP_H - 0.25)          # sisa setelah clone+build+download
print(f"[fase-b-gpu] setup {SETUP_H:.2f} h, budget evaluasi {BUDGET:.2f} h", flush=True)

cmd = [sys.executable, str(REPO_ROOT / "scripts/eval/run_fase_b_matrix.py"),
       "--output-dir", str(OUT_DIR),
       "--gguf-dir", str(GGUF_DIR),
       "--time-budget-hours", f"{BUDGET}",
       "--n-samples", os.environ.get("N_SAMPLES", "500"),
       "--n-ocr", os.environ.get("N_OCR", "200")]
if RESULT_DATASET and not DRY:
    cmd += ["--kaggle-dataset", RESULT_DATASET]
if os.environ.get("CHOSEN_QUANT_LEVEL"):
    cmd += ["--chosen-quant-level", os.environ["CHOSEN_QUANT_LEVEL"]]
if os.environ.get("ONLY_IDS"):
    cmd += ["--only", os.environ["ONLY_IDS"]]
if os.environ.get("FORCE_RETRY_IDS"):
    # [2026-10-18] ID dipisah koma utk --force-retry (hapus hasil lama + paksa
    # ulang skenario 'done'; dipakai saat hasil run sebelumnya rusak global).
    cmd += ["--force-retry", os.environ["FORCE_RETRY_IDS"]]
# [2026-10-18] Default NYALA: skenario 'done' dgn n<N (kena time-budget, mis. B1
# berhenti 138/500) DILANJUTKAN utk capai N penuh; matikan dgn RESUME_INCOMPLETE=0.
if os.environ.get("RESUME_INCOMPLETE", "1") not in ("0", "", "false", "False"):
    cmd += ["--resume-incomplete"]
if DRY:
    cmd += ["--dry-run"]
print(f"[fase-b-gpu] $ {' '.join(cmd)}", flush=True)
_hb("runner-launch", f"budget={BUDGET:.2f}h hb={HB_DATASET}")
subprocess.run(cmd, check=True)
