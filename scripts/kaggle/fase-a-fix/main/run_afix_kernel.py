#!/usr/bin/env python3
"""
Kernel UTAMA perbaikan validitas Fase A ("A-fix") + domain BDD100K -- AGNOSTIK AKUN (akun 1 atau akun 2).
Dibuat 2026-10-08. Matriks: scripts/eval/scenario_matrix.py::generate_scenario_matrix_afix (ID F1..F27).
Protokol (usulan, menunggu persetujuan user): docs/riset/desain-penelitian.md §14.

CARA KERJA
  1. PREFLIGHT CEPAT-GAGAL: wajib ada GPU dan internet. (Pelajaran 2026-10-08: akun Kaggle yang belum verifikasi telepon
     diam-diam tidak mendapat GPU & internet; kernel pertama baru ketahuan gagal setelah 5 menit.)
  2. Kredensial dari dataset privat `<akun>/vlm-edge-pi-credentials` (token TIDAK pernah dicetak, termasuk di pesan galat).
  3. Clone repo (cabang `repo_ref`), pasang dependensi (pin sama dgn kernel Fase A yang terbukti).
  4. Bagi skenario ke 1 atau 2 PEKERJA (1 per GPU; sesi T4 punya 2 GPU, kuota dihitung per jam sesi -> 2 proses paralel = 2x
     lebih hemat kuota). Pembagian per MODEL (bukan per skenario) agar tiap pekerja memuat sedikit model berbeda.
  5. Tiap pekerja = run_fase_a.py --matrix afix (resume otomatis, anggaran waktu, sinkron ke dataset `<akun>/vlm-edge-pi-afix-gN`).

BIAYA: dibatasi oleh `time_budget_hours` (anggaran orkestrator) + `kaggle kernels push -t <detik>` (dari launch.py).
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

KERNEL_T0 = time.time()

CONFIG = {
    "repo_url": "github.com/PashaAkrilian/Vlm-Edge-Pi.git",
    "repo_ref": "main",                    # launch.py dapat menimpa baris ini (cabang A-fix)
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    "time_budget_hours": 11.0,             # total dinding kernel (batas keras Kaggle 12 j)
    "select_groups": ["Y", "Q", "I", "B"], # grup skenario yang dijalankan (lihat scenario_matrix)
    "select_ids": [],                      # bila tidak kosong: HANYA ID ini (mis. ["F13","F14"])
    "include_costly": False,
    "results_prefix": "vlm-edge-pi-afix",  # dataset hasil: <akun>/<prefix>-g0, -g1
    "max_scenario_hours": 11.0,
    "credentials_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
    ],
}

# Diisi oleh launch.py (cabang repo, pilihan skenario, anggaran) -- JANGAN diubah manual; kosong = bawaan di atas.
_OVERRIDES: dict = {}  # @@LAUNCH_OVERRIDES@@
CONFIG.update(_OVERRIDES)

_SECRETS: list[str] = []


def scrub(text: str) -> str:
    for sec in _SECRETS:
        if sec:
            text = text.replace(sec, "<rahasia>")
    return text


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(scrub(f"[{ts}] {msg}"), flush=True)


def run(cmd: str, check: bool = True, **kw) -> subprocess.CompletedProcess:
    """Jalankan perintah; perintah & galat DISARING dari rahasia (CalledProcessError membawa string perintah penuh)."""
    log(f"$ {cmd}")
    r = subprocess.run(cmd, shell=True, **kw)
    if check and r.returncode != 0:
        raise RuntimeError(scrub(f"perintah gagal (rc={r.returncode}): {cmd}"))
    return r


def preflight() -> int:
    """Wajib GPU + internet. Mengembalikan jumlah GPU; melempar RuntimeError jelas bila syarat tak terpenuhi."""
    smi = subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout.strip()
    n_gpu = len([ln for ln in smi.splitlines() if ln.startswith("GPU ")])
    log(f"nvidia-smi -L ({n_gpu} GPU):\n{smi or '(kosong)'}")
    import socket
    dead = []
    for host in ("github.com", "pypi.org", "huggingface.co"):
        try:
            socket.gethostbyname(host)
        except Exception:
            dead.append(host)
    problems = []
    if n_gpu < 1:
        problems.append("TIDAK ADA GPU")
    if dead:
        problems.append(f"TIDAK ADA INTERNET (DNS gagal: {dead})")
    if problems:
        raise RuntimeError(
            "PREFLIGHT GAGAL: " + "; ".join(problems) + ". Penyebab umum: akun Kaggle belum verifikasi nomor telepon "
            "(syarat Kaggle untuk GPU & internet di notebook) atau pengaturan sesi. Hentikan -- jangan menghabiskan kuota.")
    return n_gpu


def read_credentials() -> dict:
    # JANGAN glob rekursif di /kaggle/input (dataset COCO ±165 ribu berkas -> berpuluh menit).
    cands = list(CONFIG["credentials_candidates"]) + sorted(glob.glob("/kaggle/input/*/credentials.json")) \
        + sorted(glob.glob("/kaggle/input/datasets/*/*/credentials.json"))
    for p in cands:
        try:
            with open(p) as f:
                data = json.load(f)
            log(f"kredensial dibaca dari {p} (kunci: {sorted(data)})")
            return data
        except Exception:
            continue
    raise RuntimeError("dataset kredensial tidak ditemukan -- lampirkan <akun>/vlm-edge-pi-credentials ke kernel")


def clone_repo(token: str) -> str:
    d = CONFIG["repo_dir"]
    if os.path.exists(d):
        return d
    url = f"https://{token}@{CONFIG['repo_url']}" if token else f"https://{CONFIG['repo_url']}"
    run(f"git clone --depth 1 --branch {CONFIG['repo_ref']} {url} {d}")
    subprocess.run(f"git -C {d} remote set-url origin https://{CONFIG['repo_url']}", shell=True)   # buang token dari disk
    return d


def install_deps() -> None:
    """Pin SAMA dgn kernel Fase A yang terbukti (torch 2.7.1 + transformers 4.51.3, determinisme A21 30/30 teruji) + ultralytics."""
    pip = f"{sys.executable} -m pip"
    run(f"{pip} install -q torch==2.7.1 torchvision==0.22.1 transformers==4.51.3 accelerate==1.10.1 huggingface_hub "
        "peft datasets kagglehub qwen_vl_utils==0.0.14 Pillow==10.4.0 einops timm")
    run(f"{pip} install -q ultralytics")


def plan_shards(rows: list[dict], n_workers: int) -> list[list[dict]]:
    """Bagi baris skenario ke pekerja PER MODEL (LPT menurut total est_hours); urutan dalam pekerja = urutan matriks."""
    by_model: dict[str, list[dict]] = {}
    for r in rows:
        by_model.setdefault(r["model"], []).append(r)
    totals = sorted(((sum(x.get("est_hours", 1.0) for x in v), m) for m, v in by_model.items()), reverse=True)
    loads = [0.0] * n_workers
    assign: dict[str, int] = {}
    for tot, m in totals:
        i = loads.index(min(loads))
        assign[m] = i
        loads[i] += tot
    shards: list[list[dict]] = [[] for _ in range(n_workers)]
    for r in rows:
        shards[assign[r["model"]]].append(r)
    return shards


def main() -> None:
    log("=" * 60)
    log("KERNEL UTAMA A-fix (agnostik akun)")
    n_gpu = preflight()
    creds = read_credentials()
    _SECRETS.extend([creds.get("GITHUB_TOKEN", ""), creds.get("KAGGLE_KEY", "")])
    user = creds.get("KAGGLE_USERNAME", "")
    if not (user and creds.get("KAGGLE_KEY")):
        raise RuntimeError("KAGGLE_USERNAME/KAGGLE_KEY tidak ada di dataset kredensial -- hasil tak bisa disinkronkan")
    os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_KEY"] = user, creds["KAGGLE_KEY"]
    log(f"akun kernel: {user} | GPU: {n_gpu}")
    repo = clone_repo(creds.get("GITHUB_TOKEN", ""))
    head = subprocess.run(f"git -C {repo} rev-parse HEAD", shell=True, capture_output=True, text=True).stdout.strip()
    log(f"commit repo: {head} (ref {CONFIG['repo_ref']})")
    install_deps()
    os.environ["VLM_EDGE_DISABLE_MODEL_CACHE"] = "1"   # cache Kaggle Model milik akun lain/tak ada; jangan unggah ±7 GB

    sys.path.insert(0, f"{repo}/scripts/eval")
    import scenario_matrix as sm
    rows = sm.generate_scenario_matrix_afix()
    if CONFIG["select_ids"]:
        rows = [r for r in rows if r["scenario_id"] in set(CONFIG["select_ids"])]
    else:
        rows = [r for r in rows if r["group"] in CONFIG["select_groups"]
                and (CONFIG["include_costly"] or not r.get("costly"))]
    if not rows:
        raise RuntimeError("tidak ada skenario terpilih -- periksa select_groups/select_ids")
    n_workers = 2 if n_gpu >= 2 else 1
    shards = plan_shards(rows, n_workers)
    # [2026-10-11] 1 skenario tersisa (mis. F26 Qwen x BDD ~500 dtk/sampel) + 2 GPU -> jangan buang GPU ke-2:
    # pecah dataset per-sampel (run_eval --shard i/n). Deterministik & resume aman (file per pekerja/outdir).
    sample_shard = ""
    if n_workers == 2 and len(rows) == 1:
        shards = [[rows[0]], [rows[0]]]
        sample_shard = "PECAH-SAMPEL"
    for i, sh in enumerate(shards):
        log(f"pekerja {i}: {len(sh)} skenario, ±{sum(x.get('est_hours', 1.0) for x in sh):.1f} j (perkiraan) -> "
            f"{[x['scenario_id'] for x in sh]}")

    setup_h = (time.time() - KERNEL_T0) / 3600
    budget = max(0.5, CONFIG["time_budget_hours"] - setup_h)
    log(f"setup {setup_h * 60:.1f} menit -> anggaran pekerja {budget:.2f} j")

    procs = []
    for i, sh in enumerate(shards):
        if not sh:
            # [2026-10-11] --ids tunggal (mis. F26 dijalankan terpisah di akun lain) membuat shard kosong;
            # --only "" akan DIANGGAP TIDAK ADA filter -> menjalankan SEMUA skenario dari nol. Lewati pekerja kosong.
            log(f"pekerja {i}: kosong (tidak ada skenario model ini) -- dilewati")
            continue
        outdir = f"/kaggle/working/afix_g{i}"
        os.makedirs(outdir, exist_ok=True)
        with open(f"{outdir}/meta_g{i}.json", "w") as f:
            json.dump({"commit": head, "ref": CONFIG["repo_ref"], "worker": i, "n_workers": n_workers, "account": user,
                       "scenario_ids": [x["scenario_id"] for x in sh], "t_setup_h": round(setup_h, 3),
                       "nvidia_smi": subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout.strip()}, f, indent=1)
        env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(i) if n_workers == 2 else "0", PYTHONUNBUFFERED="1")
        cmd = [sys.executable, f"{repo}/scripts/eval/run_fase_a.py", "--matrix", "afix", "--output-dir", outdir,
               "--kaggle-dataset", f"{user}/{CONFIG['results_prefix']}-g{i}", "--time-budget-hours", f"{budget:.3f}",
               "--only", ",".join(x["scenario_id"] for x in sh), "--max-scenario-hours", str(CONFIG["max_scenario_hours"]),
               "--resume-incomplete"]
        if sample_shard:
            cmd += ["--shard", f"{i}/{n_workers}"]
        log(f"pekerja {i} dimulai (GPU {env['CUDA_VISIBLE_DEVICES']}): {' '.join(cmd[1:])}")
        procs.append(subprocess.Popen(cmd, env=env))

    deadline = KERNEL_T0 + CONFIG["time_budget_hours"] * 3600 + 600
    while any(p.poll() is None for p in procs):
        if time.time() > deadline:
            log("ANGGARAN WAKTU HABIS -- menghentikan pekerja (hasil terakhir sudah tersinkron per skenario)")
            for p in procs:
                if p.poll() is None:
                    p.terminate()
            break
        time.sleep(30)
    log("pekerja selesai: " + json.dumps([p.poll() for p in procs]))
    log(f"total waktu kernel: {(time.time() - KERNEL_T0) / 3600:.2f} jam")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:     # galat disaring dari rahasia; tidak ada traceback dengan string perintah
        log(f"GAGAL: {type(e).__name__}: {scrub(str(e))}")
        raise SystemExit(1)
