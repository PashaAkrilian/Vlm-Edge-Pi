#!/usr/bin/env python3
"""
Kernel Kaggle -- Fase C: pelatihan QLoRA Rex-Omni (scripts/tuning/qlora_finetune.py).

MODE (CONFIG["mode"]):
  "smoke" -- UJI ASAP sebelum pelatihan penuh diizinkan user. Membuktikan, bukan
             mengasumsikan:
               1. model termuat 4-bit di GPU ini & loss berhingga (tidak NaN)
               2. checkpoint tersimpan DAN terunggah ke Kaggle Dataset
               3. LANJUT-LATIH: sesi 1 dihentikan BATAS WAKTU di tengah jalan, folder
                  lokal DIHAPUS, sesi 2 harus memulihkan checkpoint dari Kaggle dan
                  meneruskan dari langkah yang sama sampai selesai
               4. adapter hasil latih masih menghasilkan FORMAT KELUARAN Rex-Omni
                  yang benar pada gambar val (model tidak rusak)
               5. kecepatan (detik/langkah) -> proyeksi biaya pelatihan penuh
             Laporan: /kaggle/working/smoke_report.json
  "full"  -- pelatihan penuh COCO train2017, lanjut otomatis dari checkpoint terakhir.
             Jalankan ulang kernel ini tiap sesi sampai training_metadata.complete=true.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

CONFIG = {
    "mode": os.environ.get("FASE_C_MODE", "smoke"),
    "repo_dir": "/kaggle/tmp/Vlm-Edge-Pi",
    "full_dataset": "dimaspashaakrilian/vlm-edge-qlora-ckpt",
    "smoke_dataset": "dimaspashaakrilian/vlm-edge-qlora-smoke",
    "coco_candidates": ["/kaggle/input/coco-2017-dataset/coco2017",
                        "/kaggle/input/datasets/awsaf49/coco-2017-dataset/coco2017"],
    "credentials_path_candidates": [
        "/kaggle/input/vlm-edge-pi-credentials/credentials.json",
        "/kaggle/input/datasets/dimaspashaakrilian/vlm-edge-pi-credentials/credentials.json",
    ],
    # versi DIPIN: torch/transformers/accelerate = lingkungan Fase A yang terbukti
    # deterministik; peft/bitsandbytes = rilis seumur transformers 4.51.3.
    "pip": ("torch==2.7.1 torchvision==0.22.1 transformers==4.51.3 accelerate==1.10.1 "
            "peft==0.15.2 bitsandbytes==0.46.1 Pillow==10.4.0 huggingface_hub"),
    "full_time_budget_hours": 11.0,
}
WORK = Path("/kaggle/working")


def log(msg: str) -> None:
    print(f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd: str, check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess:
    log(f"$ {cmd}")
    return subprocess.run(cmd, shell=True, check=check, env=env)


def credentials() -> dict:
    for p in CONFIG["credentials_path_candidates"]:
        if Path(p).exists():
            return json.loads(Path(p).read_text())
    return {}


def setup() -> tuple[str, str]:
    cred = credentials()
    if cred.get("KAGGLE_USERNAME") and cred.get("KAGGLE_KEY"):
        os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_KEY"] = cred["KAGGLE_USERNAME"], cred["KAGGLE_KEY"]
        log("✅ Kaggle API auth OK")
    else:
        sys.exit("❌ kredensial Kaggle tidak ada -- checkpoint tidak bisa diunggah, batal")
    repo = CONFIG["repo_dir"]
    if not Path(repo).exists():
        tok = cred.get("GITHUB_TOKEN", "")
        url = (f"https://{tok}@github.com/PashaAkrilian/Vlm-Edge-Pi.git" if tok
               else "https://github.com/PashaAkrilian/Vlm-Edge-Pi.git")
        run(f"git clone -q --depth 1 {url} {repo}")
    run(f"git -C {repo} log --oneline -1")
    run(f"{sys.executable} -m pip install -q {CONFIG['pip']}")
    run(f"{sys.executable} -c \"import torch,transformers,peft,bitsandbytes as b;"
        f"print('VERSI', torch.__version__, transformers.__version__, peft.__version__, b.__version__,"
        f" torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0))\"")
    coco = next((c for c in CONFIG["coco_candidates"]
                 if Path(c, "annotations", "instances_train2017.json").exists()), None)
    if coco is None or not Path(coco, "train2017").exists():
        sys.exit(f"❌ COCO train2017 tidak ditemukan di {CONFIG['coco_candidates']}")
    log(f"✅ COCO: {coco} ({sum(1 for _ in Path(coco, 'train2017').iterdir())} gambar train2017)")
    return repo, coco


def train_cmd(repo: str, coco: str, out: str, slug: str, extra: str) -> str:
    return (f"{sys.executable} {repo}/scripts/tuning/qlora_finetune.py --coco-root {coco} "
            f"--output-dir {out} --kaggle-dataset {slug} {extra}")


def meta(out: str) -> dict:
    p = Path(out, "training_metadata.json")
    return json.loads(p.read_text()) if p.exists() else {}


def finite_losses(m: dict) -> tuple[bool, list]:
    # "train_loss" ikut dihitung: sesi yang berhenti sebelum logging_steps (10) tidak punya
    # entri "loss" per langkah (uji asap v3: sesi 1 berhenti di langkah 8 -> alarm palsu).
    losses = [x.get("loss", x.get("train_loss")) for x in m.get("log_tail", [])
              if "loss" in x or "train_loss" in x]
    ok = bool(losses) and all(v == v and abs(v) != float("inf") for v in losses)
    return ok, losses


def wait_dataset_ready(slug: str, max_s: int = 900) -> int:
    """Kaggle memproses versi dataset baru beberapa saat; unduh sebelum siap bisa
    memberi versi LAMA -> uji lanjut-latih gagal palsu."""
    t0 = time.time()
    while time.time() - t0 < max_s:
        r = subprocess.run(f"kaggle datasets status {slug}", shell=True, capture_output=True, text=True)
        st = (r.stdout + r.stderr).strip().lower()
        if r.returncode != 0:                       # dataset tidak ada = sesi 1 gagal unggah
            log(f"   dataset {slug} tidak ada ({st[:60]}) -- sesi 1 tidak mengunggah apa pun")
            return -1
        log(f"   status dataset {slug}: {st[:60]}")
        if "ready" in st:
            return round(time.time() - t0)
        time.sleep(20)
    return -1


INFER = r'''
import json, re, sys, torch
from PIL import Image
from peft import PeftModel
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
sys.path.insert(0, "{repo}/scripts/tuning")
from qlora_finetune import PROMPT_DETECTION, SYSTEM_PROMPT, load_processor
# bf16 PENUH tanpa kuantisasi = konfigurasi evaluasi Fase A (terbukti jalan di T4) = kondisi
# "FP16-Tuned" desain 2x2 (adapter QLoRA dipasang ke model presisi penuh).
base = Qwen2_5_VLForConditionalGeneration.from_pretrained("IDEA-Research/Rex-Omni",
        torch_dtype=torch.bfloat16, device_map={{"": 0}}, attn_implementation="sdpa")
proc = load_processor("IDEA-Research/Rex-Omni")   # use_fast=False, spt pembungkus resmi
ann = json.load(open("{coco}/annotations/instances_val2017.json"))
cats = {{c["id"]: c["name"] for c in ann["categories"]}}
imgs = {{i["id"]: i for i in ann["images"]}}
per = {{}}
for a in ann["annotations"]:
    per.setdefault(a["image_id"], set()).add(cats[a["category_id"]])
ids = [i for i in sorted(per) if 1 <= len(per[i]) <= 3][:3]
def gen(model):
    out = []
    for i in ids:
        img = Image.open("{coco}/val2017/" + imgs[i]["file_name"]).convert("RGB")
        q = PROMPT_DETECTION.format(categories=", ".join(sorted(per[i])))
        msgs = [{{"role": "system", "content": SYSTEM_PROMPT}},
                {{"role": "user", "content": [{{"type": "image"}}, {{"type": "text", "text": q}}]}}]
        text = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        enc = proc(text=[text], images=[img], return_tensors="pt").to(0)
        with torch.no_grad():
            o = model.generate(**enc, max_new_tokens=512, do_sample=False)
        s = proc.batch_decode(o[:, enc["input_ids"].shape[1]:], skip_special_tokens=False)[0]
        s = s.replace("<|im_end|>", "").replace("<|endoftext|>", "").strip()
        ok = bool(re.search(r"<\|box_start\|>(<\d+>){{4}}", s))
        out.append({{"image_id": i, "prompt": q, "output": s[:400], "format_ok": ok}})
    return out
res = {{"base": gen(base)}}
model = PeftModel.from_pretrained(base, "{adapter}")
res["tuned"] = gen(model)
json.dump(res, open("{out}", "w"), indent=1)
print(json.dumps(res, indent=1)[:3000])
'''


def smoke(repo: str, coco: str) -> None:
    slug, out = CONFIG["smoke_dataset"], str(WORK / "qlora_smoke")
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="0", PYTHONUNBUFFERED="1")
    rep: dict = {"started": datetime.now(timezone.utc).isoformat(), "checks": {}}
    base_args = "--n-samples 400 --max-steps 30 --save-steps 5"
    # Sesi 1: unggah TIAP simpan (menguji callback unggah) & dihentikan batas waktu
    # (0,04 jam ~ 2,4 menit setelah Trainer dibuat) di tengah jalan.
    t0 = time.time()
    r1 = run(train_cmd(repo, coco, out, slug, base_args + " --sync-every-min 0 --time-budget-hours 0.04"),
             check=False, env=env)
    m1 = meta(out)
    rep["session1"] = {"rc": r1.returncode, "wall_s": round(time.time() - t0), **{k: m1.get(k) for k in (
        "global_step", "max_steps", "complete", "precision", "seconds_per_step", "log_tail")}}
    ok1, l1 = finite_losses(m1)
    rep["checks"]["1_loss_finite"] = ok1
    rep["checks"]["2_stopped_midway_by_budget"] = bool(m1) and 0 < m1.get("global_step", 0) < 30 and not m1.get("complete")
    # Buang SEMUA jejak lokal -> sesi 2 hanya bisa lanjut kalau unggahan Kaggle benar
    shutil.rmtree(out, ignore_errors=True)
    rep["dataset_ready_wait_s"] = wait_dataset_ready(slug)
    # Sesi 2: unggahan di tengah dimatikan (999 menit) supaya detik/langkah bersih dari
    # waktu unggah -- di pelatihan penuh unggahan hanya tiap 30 menit.
    t0 = time.time()
    r2 = run(train_cmd(repo, coco, out, slug, base_args + " --sync-every-min 999 --time-budget-hours 3"),
             check=False, env=env)
    m2 = meta(out)
    rep["session2"] = {"rc": r2.returncode, "wall_s": round(time.time() - t0), **{k: m2.get(k) for k in (
        "global_step", "max_steps", "complete", "resumed_from", "seconds_per_step", "log_tail")}}
    s1 = m1.get("global_step", -1)
    resumed = m2.get("resumed_from") or ""
    # berhenti karena batas waktu -> checkpoint disimpan TEPAT di langkah berhenti (s1)
    rep["checks"]["3_resumed_from_kaggle"] = bool(resumed) and resumed.endswith(f"checkpoint-{s1}")
    rep["checks"]["4_completed_after_resume"] = m2.get("global_step") == 30 and bool(m2.get("complete"))
    ok2, l2 = finite_losses(m2)
    rep["checks"]["1_loss_finite"] = ok1 and ok2
    # Format keluaran sebelum/sesudah
    if m2.get("complete"):
        ipath = WORK / "infer_check.json"
        script = INFER.format(repo=repo, coco=coco, adapter=out, out=ipath)
        Path("/kaggle/tmp/infer_check.py").write_text(script)
        r3 = run(f"{sys.executable} /kaggle/tmp/infer_check.py", check=False, env=env)
        if ipath.exists():
            ic = json.loads(ipath.read_text())
            rep["inference"] = ic
            rep["checks"]["5_output_format_ok_after_tuning"] = all(x["format_ok"] for x in ic["tuned"])
        else:
            rep["checks"]["5_output_format_ok_after_tuning"] = False
            rep["inference_rc"] = r3.returncode
    sps = m2.get("seconds_per_step")
    if sps:
        # 1 langkah optimasi = batch 1 x grad_accum 8 = 8 gambar
        n_img = 117_266
        steps = n_img // 8
        rep["projection_full_epoch"] = {"images": n_img, "optimizer_steps": steps,
                                        "seconds_per_step": sps, "hours": round(steps * sps / 3600, 1),
                                        "kaggle_sessions_11h": round(steps * sps / 3600 / 11, 1)}
    rep["all_pass"] = all(rep["checks"].values()) and len(rep["checks"]) == 5
    (WORK / "smoke_report.json").write_text(json.dumps(rep, indent=1))
    log("=" * 60)
    for k, v in sorted(rep["checks"].items()):
        log(f"  {'✅' if v else '❌'} {k}")
    log(f"  proyeksi: {rep.get('projection_full_epoch')}")
    log(f"  SEMUA LULUS: {rep['all_pass']}")


def full(repo: str, coco: str) -> None:
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="0", PYTHONUNBUFFERED="1")
    out = str(WORK / "qlora")
    run(train_cmd(repo, coco, out, CONFIG["full_dataset"],
                  f"--time-budget-hours {CONFIG['full_time_budget_hours']}"), check=False, env=env)
    log(json.dumps(meta(out), indent=1)[:2000])


def main() -> None:
    log(f"Fase C QLoRA -- mode {CONFIG['mode']}")
    repo, coco = setup()
    smoke(repo, coco) if CONFIG["mode"] == "smoke" else full(repo, coco)


if __name__ == "__main__":
    main()
