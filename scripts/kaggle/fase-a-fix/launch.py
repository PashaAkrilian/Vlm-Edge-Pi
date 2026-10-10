#!/usr/bin/env python3
"""
Peluncur kernel A-fix untuk TIGA akun Kaggle (aturan user 2026-10-10: tiga akun -- Dimas/Irfan/Allvarel --
dipakai bergantian; `--akun auto` memilih akun dengan sisa GPU terbesar agar tugas bisa "dilempar" saat kuota habis).
Nama pengguna TIDAK ditanam di kode: dibaca dari kaggle.json masing-masing akun
(akun 1 Dimas: ~/.kaggle/kaggle.json; akun 2 Irfan: ~/.kaggle-akun2/kaggle.json; akun 3 Allvarel: ~/.kaggle-akun3/kaggle.json).
Hanya stdlib; memanggil CLI `kaggle` yang terpasang (pipx).

Pakai (dari akar repo):
  python3 scripts/kaggle/fase-a-fix/launch.py quota                      # kuota SEMUA akun (jangan menebak)
  python3 scripts/kaggle/fase-a-fix/launch.py probe  --akun auto         # <1 mnt: apakah akun mendapat GPU & internet?
  python3 scripts/kaggle/fase-a-fix/launch.py diag   --akun auto [--ref R]  # kernel diagnostik InternVL3/Qwen/YOLO (±1 j)
  python3 scripts/kaggle/fase-a-fix/launch.py main   --akun auto [--ref R] [--ids F13,F14] [--groups Y,Q,I,B] [--costly]
  python3 scripts/kaggle/fase-a-fix/launch.py status|logs|output --akun 2 --kind main
  (tambahkan --dry-run untuk hanya menyiapkan folder & menampilkan perintah, tanpa push)

Keamanan: semua keluaran log DISARING (token GitHub, kunci Kaggle) sebelum ditampilkan; kredensial tiap akun dibaca dari
folder masing-masing (KAGGLE_CONFIG_DIR) -- TIDAK pernah lewat baris perintah.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PIPX_PY = "/home/pasha/.local/share/pipx/venvs/kaggle/bin/python"
ACCOUNTS = {1: {"config_dir": None},                                # Dimas (cadangan; dipakai juga proyek lain)
            2: {"config_dir": str(Path.home() / ".kaggle-akun2")},  # Irfan (prioritas utama -- aturan 2026-10-08)
            3: {"config_dir": str(Path.home() / ".kaggle-akun3")}}  # Allvarel (lempar-lemparan, 2026-10-10)
COMMON_DATASETS = ["awsaf49/coco-2017-dataset", "ultralytics/brain-tumor",
                   "kmader/skin-cancer-mnist-ham10000", "tschandl/ham10000-lesion-segmentations"]
BDD_DATASET = "awsaf49/bdd100k-dataset"   # gambar train+val lengkap (cermin solesensei: train tidak lengkap)
KINDS = {"probe": ("probe", "probe_kernel.py", "vlm-edge-pi-afix-probe", False),
         "diag": ("diag", "run_diag_kernel.py", "vlm-edge-pi-afix-diag", True),
         "main": ("main", "run_afix_kernel.py", "vlm-edge-pi-afix-gpu", True)}


def creds_path(akun: int) -> Path:
    return Path(ACCOUNTS[akun]["config_dir"] or (Path.home() / ".kaggle")) / "kaggle.json"


def configured(akun: int) -> bool:
    return creds_path(akun).exists()


def account_name(akun: int) -> str:
    """Nama pengguna dibaca dari kaggle.json akun itu (hanya `username`; kunci tidak disentuh)."""
    p = creds_path(akun)
    if not p.exists():
        raise SystemExit(f"Akun {akun} BELUM dikonfigurasi: {p} tidak ada. Buat folder (chmod 700) berisi kaggle.json (chmod 600) "
                         f"dari Kaggle > Settings > API, lalu jalankan `launch.py quota` dan `launch.py probe --akun {akun}`.")
    return json.loads(p.read_text())["username"]


def env_for(akun: int) -> dict:
    env = dict(os.environ)
    cd = ACCOUNTS[akun]["config_dir"]
    if cd:
        env["KAGGLE_CONFIG_DIR"] = cd
    else:
        env.pop("KAGGLE_CONFIG_DIR", None)
    return env


def known_secrets() -> list[str]:
    out = []
    for akun in ACCOUNTS.values():
        p = Path(akun["config_dir"] or (Path.home() / ".kaggle")) / "kaggle.json"
        try:
            k = json.loads(p.read_text()).get("key", "")
            if k:
                out.append(k)
        except Exception:
            pass
    return out


def scrub(text: str) -> str:
    text = re.sub(r"(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}", "<token-github>", text)
    text = re.sub(r"github_pat_[A-Za-z0-9_]{20,}", "<token-github>", text)
    for k in known_secrets():
        text = text.replace(k, "<kunci-kaggle>")
    return text


def kaggle(akun: int, *args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(["kaggle", *args], env=env_for(akun), capture_output=True, text=True, timeout=timeout)


def say(msg: str) -> None:
    print(scrub(msg), flush=True)


def quota(akun: int) -> dict | None:
    r = subprocess.run([PIPX_PY, str(REPO / "scripts/kaggle/kuota.py")], env=env_for(akun), capture_output=True, text=True)
    if r.returncode != 0:
        say(f"  akun {akun}: gagal membaca kuota: {r.stderr.strip()[-200:]}")
        return None
    say(f"  akun {akun} ({account_name(akun)}):\n" + "\n".join("    " + ln for ln in r.stdout.strip().splitlines()))
    m = re.search(r"GPU:.*SISA ([0-9.]+) j", r.stdout)
    return {"gpu_left": float(m.group(1)) if m else None}


def pick_best_akun(min_gpu_hours: float = 1.0) -> int:
    """Pilih akun terkonfigurasi dgn sisa GPU terbesar (lempar-lempar antar akun saat kuota habis).
    Bila semua di bawah ambang, tetap pilih yang terbesar agar pesan galat kuota dari Kaggle yang menjelaskan."""
    best, best_left = None, -1.0
    for k in sorted(ACCOUNTS):
        if not configured(k):
            continue
        q = quota(k)
        left = q["gpu_left"] if q else None
        if left is not None and left > best_left:
            best, best_left = k, left
    if best is None:
        raise SystemExit("Tidak ada akun yang terkonfigurasi -- lihat scripts/kaggle/README.md.")
    if best_left < min_gpu_hours:
        say(f"PERINGATAN: sisa GPU terbesar ({best_left} j) < ambang {min_gpu_hours} j -- tetap dipakai; mungkin ditolak Kaggle.")
    return best


def dataset_exists(akun: int, slug: str) -> bool:
    r = kaggle(akun, "datasets", "status", slug)
    return r.returncode == 0 and "ready" in (r.stdout + r.stderr).lower()


def ensure_dataset(akun: int, slug: str, dry: bool) -> None:
    if dataset_exists(akun, slug):
        say(f"  dataset {slug}: sudah ada")
        return
    say(f"  dataset {slug}: belum ada -> dibuat (privat, placeholder)")
    if dry:
        return
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "README.txt").write_text("Hasil A-fix (JSONL per skenario) disinkronkan di sini oleh kernel. Privat.\n")
        (Path(t) / "dataset-metadata.json").write_text(json.dumps(
            {"title": slug.split("/")[1], "id": slug, "licenses": [{"name": "CC0-1.0"}]}))
        r = kaggle(akun, "datasets", "create", "-p", t)
        say("    " + (r.stdout.strip() or r.stderr.strip())[-200:])
        for _ in range(12):
            if dataset_exists(akun, slug):
                return
            time.sleep(5)
        raise SystemExit(f"dataset {slug} tidak kunjung siap")


def build_folder(kind: str, akun: int, overrides: dict, dest: Path) -> list[str]:
    sub, code_file, slug, needs_creds = KINDS[kind]
    user = account_name(akun)
    src = (HERE / sub / code_file).read_text()
    if "@@LAUNCH_OVERRIDES@@" in src:
        src = re.sub(r"_OVERRIDES: dict = \{\}  # @@LAUNCH_OVERRIDES@@",
                     lambda m: "_OVERRIDES: dict = " + json.dumps(overrides) + "  # @@LAUNCH_OVERRIDES@@", src)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / code_file).write_text(src)
    sources: list[str] = []
    if needs_creds:
        sources = list(COMMON_DATASETS) + [f"{user}/vlm-edge-pi-credentials"]
        if kind == "main":
            sources.append(BDD_DATASET)
    meta = {"id": f"{user}/{slug}", "title": slug, "code_file": code_file, "language": "python", "kernel_type": "script",
            "is_private": "true", "enable_gpu": "true", "enable_tpu": "false", "enable_internet": "true",
            "machine_shape": "", "dataset_sources": sources, "competition_sources": [], "kernel_sources": [], "model_sources": []}
    (dest / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
    return sources


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["quota", "probe", "diag", "main", "status", "logs", "output"])
    ap.add_argument("--akun", choices=["1", "2", "3", "auto"], default="auto",
                    help="bawaan auto = akun terkonfigurasi dgn sisa GPU terbesar (lempar-lempar antar akun)")
    ap.add_argument("--kind", choices=list(KINDS), default="main", help="untuk status/logs/output")
    ap.add_argument("--ref", default=None, help="cabang repo yang di-clone kernel (bawaan: main)")
    ap.add_argument("--ids", default="", help="main: hanya ID ini (mis. F13,F14)")
    ap.add_argument("--groups", default="", help="main: grup skenario (Y,Q,I,B)")
    ap.add_argument("--costly", action="store_true", help="main: ikutkan skenario ber-tanda costly (Qwen x VisDrone)")
    ap.add_argument("--budget-hours", type=float, default=None, help="anggaran dinding kernel (bawaan 11 utk main)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force-quota", action="store_true", help="push walau sisa kuota GPU < perkiraan")
    ap.add_argument("--out", default=None, help="output: folder tujuan")
    a = ap.parse_args()

    if a.action == "quota":
        say("Kuota Kaggle (API resmi):")
        for k in (1, 2, 3):
            if configured(k):
                quota(k)
            else:
                say(f"  akun {k}: belum dikonfigurasi ({creds_path(k)} tidak ada) -- dilewati")
        return 0

    if a.akun == "auto":
        a.akun = pick_best_akun(min_gpu_hours={"probe": 0.0, "diag": 1.0, "main": 2.0}.get(a.action, 1.0))
        say(f"akun terpilih otomatis: {a.akun} ({account_name(a.akun)})")
    a.akun = int(a.akun)
    if not configured(a.akun):
        account_name(a.akun)       # berhenti dgn pesan petunjuk konfigurasi
    if a.action in ("status", "logs", "output"):
        slug = f"{account_name(a.akun)}/{KINDS[a.kind][2]}"
        if a.action == "status":
            r = kaggle(a.akun, "kernels", "status", slug)
            say((r.stdout + r.stderr).strip())
        elif a.action == "logs":
            r = subprocess.run(["timeout", "25", "kaggle", "kernels", "logs", slug, "-f"], env=env_for(a.akun),
                               capture_output=True, text=True)
            say(r.stdout[-6000:] or r.stderr[-600:])
        else:
            out = a.out or tempfile.mkdtemp(prefix="afix_out_")
            r = kaggle(a.akun, "kernels", "output", slug, "-p", out)
            say((r.stdout + r.stderr).strip()[-400:])
            say(f"keluaran di: {out}")
        return 0

    kind = a.action
    overrides: dict = {}
    if a.ref:
        overrides["repo_ref"] = a.ref
    if kind == "main":
        if a.ids:
            overrides["select_ids"] = [x.strip() for x in a.ids.split(",") if x.strip()]
        if a.groups:
            overrides["select_groups"] = [x.strip() for x in a.groups.split(",") if x.strip()]
        if a.costly:
            overrides["include_costly"] = True
        if a.budget_hours:
            overrides["time_budget_hours"] = a.budget_hours
    budget = a.budget_hours or {"probe": 0.1, "diag": 1.9, "main": 11.0}[kind]
    timeout_s = int(budget * 3600 + (300 if kind == "probe" else 900))

    say(f"Kuota sebelum push:")
    q = quota(a.akun)
    if kind != "probe" and q and q["gpu_left"] is not None and q["gpu_left"] < 1.0 and not a.force_quota:
        say(f"BERHENTI: sisa kuota GPU akun {a.akun} = {q['gpu_left']} j (<1 j). Pakai --akun lain atau tunggu reset.")
        return 2

    user = account_name(a.akun)
    if kind == "main":
        for i in (0, 1):
            ensure_dataset(a.akun, f"{user}/vlm-edge-pi-afix-g{i}", a.dry_run)
    work = Path(tempfile.mkdtemp(prefix=f"afix_{kind}_"))
    sources = build_folder(kind, a.akun, overrides, work)
    say(f"Folder kernel: {work}\n  id: {user}/{KINDS[kind][2]} | sumber data: {sources}\n  override: {overrides}\n  batas waktu push: {timeout_s} detik")
    if a.dry_run:
        say("(dry-run: tidak ada push)")
        return 0
    r = kaggle(a.akun, "kernels", "push", "-p", str(work), "--accelerator", "NvidiaTeslaT4", "-t", str(timeout_s))
    say((r.stdout + r.stderr).strip()[-500:])
    shutil.rmtree(work, ignore_errors=True)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
