#!/usr/bin/env python3
"""
Kernel Kaggle -- Fase C: gabung adapter LoRA + konversi Rex-Omni TUNED ke GGUF Q4_K_M (CPU, tanpa kuota GPU).  Turunan kernel Fase B:
Fase B: konversi Rex-Omni ke GGUF (level penuh; GPU T4 agar build/upload stabil & tidak bergantung CPU quota).  [dibuat 2026-10-06; 2026-10-17: level penuh + upload_fp16 + tujuan dinamis per akun + fallback env kredensial)

Membuktikan alur konversi NYATA (scripts/gguf/convert.py setelah audit): unduh model, bangun llama-quantize, konversi FP16 lewat
peluncur tokenizer lambat + verifikasi vocab, kuantisasi, mmproj f16/q8_0. Keluaran besar diunggah ke Kaggle Dataset (diverifikasi
lewat ukuran berkas); laporan kecil `convert_report.json` ada di /kaggle/working.

CONFIG["levels"]: level kuantisasi yang dibuat (smoke: ["q4_km"]; penuh: semua). "upload": level (dan mmproj) yang diunggah.
Cara push:  cd scripts/kaggle/fase-b-convert && kaggle kernels push -p .
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

KERNEL_T0 = time.time()
CONFIG = {
    "model": "IDEA-Research/Rex-Omni",
    "levels": ["q4_km"],                    # Fase C hanya q4_k_m_tuned (keputusan user 2026-10-22)
    "mmproj_levels": ["q8_0"],              # bundel deploy = LLM Q4_K_M + mmproj Q8_0 (Tabel B1c)
    "upload_levels": ["q4_km"],
    "upload_fp16": False,                   # F16 baseline sudah ada dari Fase B
    # adapter LoRA: dataset yang di-MOUNT (dataset_sources) berisi qlora_state.pack. Gladi bersih = adapter K5 (nama dataset di bawah).
    "adapter_dataset_name": "vlm-edge-tune-ckpt-rex",
    "out_suffix": "-k5dry",                 # dataset keluaran {user}/vlm-edge-gguf-rex-tuned{suffix}; adapter FINAL Fase C: ganti suffix ""
    "out_dataset": None,                   # dinamis {KAGGLE_USERNAME}/vlm-edge-gguf-rex (lihat main); override dgn env GGUF_OUT_DATASET
    "repo_branch": "afix/validitas-fase-a",  # branch dgn kode Fase B + scripts/tuning/merge_adapter.py
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    "work": "/kaggle/tmp/gguf",
    "credentials_path_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/nxtirfan/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/alverlfarfaraway/vlm-edge-pi-credentials/credentials.json",
    ],
}
REPORT = Path("/kaggle/working/convert_report.json")


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd: str, **kw) -> subprocess.CompletedProcess:
    log(f"$ {cmd}")
    return subprocess.run(cmd, shell=True, check=True, **kw)


def credentials() -> dict:
    for p in CONFIG["credentials_path_candidates"]:
        try:
            return json.loads(Path(p).read_text())
        except Exception:
            continue
    # mount dataset credentials per-akun apa pun (glob; utk push lintas akun)
    for p in Path("/kaggle/input").glob("*/vlm-edge-pi-credentials/credentials.json"):
        try:
            return json.loads(p.read_text())
        except Exception:
            continue
    return {}


def upload_verified(slug: str, files: list[Path], msg: str) -> bool:
    """Unggah ke Kaggle Dataset privat; SAH hanya bila keluaran memuat 'being created' DAN ukuran tiap berkas terdaftar.
    (`kaggle datasets create` mengembalikan rc 0 walau gagal -- kegagalan senyap yang sudah pernah terjadi di proyek ini.)"""
    with tempfile.TemporaryDirectory(dir="/kaggle/tmp") as tmp:
        for f in files:
            os.link(f, Path(tmp) / f.name) if os.stat(f).st_dev == os.stat(tmp).st_dev else shutil.copy2(f, Path(tmp) / f.name)
        (Path(tmp) / "dataset-metadata.json").write_text(json.dumps(
            {"id": slug, "title": slug.split("/")[-1], "licenses": [{"name": "other"}]}))
        exists = subprocess.run(f"kaggle datasets status {slug}", shell=True, capture_output=True, text=True).returncode == 0
        cmd = (f"kaggle datasets version -p {tmp} -m '{msg}' --quiet" if exists else f"kaggle datasets create -p {tmp} --quiet")
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=14400)
        out = (r.stdout + r.stderr).lower()
        ok = r.returncode == 0 and "being created" in out and "error" not in out
        log(f"   {'versi baru' if exists else 'buat'} dataset {slug}: {'OK' if ok else 'GAGAL'} {(r.stdout + r.stderr).strip()[:160]}")
        if not ok:
            return False
    want = {f.name: f.stat().st_size for f in files}
    for _ in range(120):
        listing = subprocess.run(f"kaggle datasets files {slug}", shell=True, capture_output=True, text=True).stdout
        have = {ln.split()[0]: ln.split()[1] for ln in listing.splitlines() if len(ln.split()) >= 2}
        if all(have.get(n) == str(s) for n, s in want.items()):
            log(f"   ✅ terverifikasi di Kaggle: {len(want)} berkas, ukuran cocok")
            return True
        time.sleep(30)
    log("   ❌ ukuran berkas TIDAK cocok di Kaggle setelah 30 menit")
    return False


def main() -> None:
    cred = credentials()
    # fallback ke env bawaan kernel Kaggle (KAGGLE_USERNAME/KAGGLE_KEY otomatis terisi di runtime)
    user = cred.get("KAGGLE_USERNAME") or os.environ.get("KAGGLE_USERNAME", "")
    key = cred.get("KAGGLE_KEY") or os.environ.get("KAGGLE_KEY", "")
    if not (user and key):
        sys.exit("❌ kredensial Kaggle tidak ada (credentials.json maupun env) -- hasil tak bisa diunggah, batal")
    os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_KEY"] = user, key
    if not CONFIG["out_dataset"]:
        CONFIG["out_dataset"] = os.environ.get("GGUF_OUT_DATASET") or f"{user}/vlm-edge-gguf-rex-tuned{CONFIG['out_suffix']}"
    log(f"Fase C konversi GGUF TUNED -- model {CONFIG['model']} level {CONFIG['levels']} mmproj {CONFIG['mmproj_levels']} -> {CONFIG['out_dataset']}")
    repo = CONFIG["repo_dir"]
    if not Path(repo).exists():
        tok = cred.get("GITHUB_TOKEN", "")
        url = (f"https://{tok}@github.com/PashaAkrilian/Vlm-Edge-Pi.git" if tok else "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git")
        run(f"git clone -q --depth 1 -b {CONFIG['repo_branch']} {url} {repo}")
    run(f"git -C {repo} log --oneline -1")
    os.environ["HF_HOME"] = "/kaggle/tmp/hf"
    os.environ["LLAMA_CPP_DIR"] = "/kaggle/tmp/llama.cpp"
    # transformers dipin = versi yang diuji utk peluncur tokenizer lambat (shim .vocab); torch bawaan image cukup (CPU)
    run(f"{sys.executable} -m pip install -q transformers==4.51.3 sentencepiece protobuf safetensors huggingface_hub numpy peft==0.15.2 accelerate==1.10.1")
    sys.path.insert(0, f"{repo}/scripts/gguf")
    import convert as c

    work = Path(CONFIG["work"])
    work.mkdir(parents=True, exist_ok=True)
    rep: dict = {"started": datetime.now(timezone.utc).isoformat(), "llama_cpp_ref": c.LLAMA_CPP_REF, "steps": {}}

    def step(name, fn):
        t0 = time.time()
        r = fn()
        rep["steps"][name] = {"seconds": round(time.time() - t0, 1)}
        REPORT.write_text(json.dumps(rep, indent=1))
        log(f"   ⏱ {name}: {rep['steps'][name]['seconds']} s")
        return r

    step("build_llama_quantize", lambda: c.ensure_llama_cpp())
    base_dir = step("download_model", lambda: c.download_model(CONFIG["model"]))

    def do_merge() -> str:
        import tarfile
        sys.path.insert(0, f"{repo}/scripts/tuning")
        import merge_adapter as m
        name = CONFIG["adapter_dataset_name"]
        # JANGAN glob rekursif di /kaggle/input (COCO dll. ±165 ribu berkas) -- jalur mount dicoba eksplisit
        cands = [Path(f"/kaggle/input/{name}/qlora_state.pack")] + [
            Path(f"/kaggle/input/datasets/{o}/{name}/qlora_state.pack") for o in (user, "dimaspashaakrilian", "nxtirfan", "alverlfarfaraway")]
        pack = next((p for p in cands if p.exists()), None)
        if pack is None:
            sys.exit(f"❌ qlora_state.pack tidak ditemukan; lampirkan dataset '{name}' sebagai dataset_sources ({[str(c) for c in cands]})")
        ad = work / "adapter"
        ad.mkdir(parents=True, exist_ok=True)
        with tarfile.open(pack) as tf:
            tf.extractall(ad, filter="data")
        merged = work / "merged_hf"
        rep["merge"] = m.merge(base_dir, str(ad), str(merged), "float16")
        return str(merged)

    model_dir = step("merge_adapter", do_merge)
    fp16 = step("convert_fp16+verify_vocab", lambda: c.convert_to_gguf_fp16(model_dir, str(work)))
    outs: dict[str, str] = {}
    for lv in CONFIG["levels"]:
        outs[lv] = step(f"quantize_{lv}", lambda lv=lv: c.quantize_gguf(fp16, str(work), lv))
    mm = {lv: step(f"mmproj_{lv}", lambda lv=lv: c.convert_mmproj(model_dir, str(work), lv)) for lv in CONFIG["mmproj_levels"]}
    rep["sizes_mb"] = {Path(p).name: round(os.path.getsize(p) / 1e6, 1) for p in [fp16, *outs.values(), *mm.values()]}
    REPORT.write_text(json.dumps(rep, indent=1))
    log("ukuran: " + json.dumps(rep["sizes_mb"]))

    files = [Path(outs[lv]) for lv in CONFIG["upload_levels"]] + [Path(p) for p in mm.values()]
    if CONFIG["upload_fp16"]:
        files.append(Path(fp16))
    rep["uploaded"] = {"slug": CONFIG["out_dataset"], "files": [f.name for f in files],
                       "ok": step("upload", lambda: upload_verified(CONFIG["out_dataset"], files, "konversi Rex-Omni TUNED (Fase C) GGUF"))}
    rep["total_seconds"] = round(time.time() - KERNEL_T0, 1)
    REPORT.write_text(json.dumps(rep, indent=1))
    log("LAPORAN: " + json.dumps({k: rep[k] for k in ("sizes_mb", "uploaded", "total_seconds")}))
    if not rep["uploaded"]["ok"]:
        sys.exit("❌ unggahan tidak terverifikasi")


if __name__ == "__main__":
    main()
