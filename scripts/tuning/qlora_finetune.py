#!/usr/bin/env python3
"""
Fine-tuning model VLM menggunakan QLoRA (Quantized Low-Rank Adaptation).

Fase C (desain-penelitian.md §4, RQ5):
  - Model pemenang dari Fase A
  - Fine-tune dengan QLoRA (4-bit)
  - Bandingkan sebelum vs sesudah tuning
  - Interaksi 2×2: {Untuned, Tuned} × {FP16, GGUF Q4_K_M}

Cara pakai (Kaggle GPU):
    python scripts/tuning/qlora_finetune.py \\
        --model-path IDEA-Research/Rex-Omni \\
        --dataset coco \\
        --n-samples 300 \\
        --output-dir /tmp/qlora_output

Catatan:
  - BUTUH GPU dengan minimal 16GB VRAM (Kaggle T4/P100)
  - Menggunakan bitsandbytes untuk kuantisasi 4-bit
  - LoRA rank=16, alpha=32 (standar untuk VLM)
  - Training 1 epoch (karena ini fine-tuning, bukan training dari awal)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Lazy imports (torch/transformers hanya di import saat dibutuhkan)


def check_gpu():
    """Cek apakah GPU tersedia."""
    try:
        import torch
        if not torch.cuda.is_available():
            print("[qlora] WARNING: GPU tidak terdeteksi. QLoRA membutuhkan GPU.")
            return False
        print(f"[qlora] GPU: {torch.cuda.get_device_name(0)}")
        print(f"[qlora] VRAM: {torch.cuda.get_device_properties(0).total_mem / 1024**3:.1f} GB")
        return True
    except ImportError:
        print("[qlora] WARNING: torch tidak terinstall")
        return False


def install_deps():
    """Install dependencies yang dibutuhkan."""
    import subprocess

    deps = [
        "torch",
        "transformers>=4.40.0",
        "peft>=0.10.0",
        "bitsandbytes>=0.43.0",
        "accelerate>=0.28.0",
        "datasets",
        "trl",
        "qwen_vl_utils",
    ]
    print("[qlora] Installing dependencies...")
    subprocess.run(
        f"{sys.executable} -m pip install -q {' '.join(deps)}",
        shell=True, check=True,
    )


def load_model_qlora(model_path: str, use_4bit: bool = True):
    """Load model dengan QLoRA (4-bit kuantisasi + LoRA adapters).

    Returns: (model, tokenizer, peft_config)
    """
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

    print(f"[qlora] Load model: {model_path} (4-bit: {use_4bit})")

    # BitsAndBytes config untuk 4-bit
    bnb_config = None
    if use_4bit:
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )

    # Load model
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
        torch_dtype=torch.bfloat16 if not use_4bit else None,
    )

    # Load tokenizer
    tokenizer = AutoTokenizer.from_pretrained(
        model_path,
        trust_remote_code=True,
    )
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # Prepare untuk kuantisasi
    if use_4bit:
        model = prepare_model_for_kbit_training(model)

    # LoRA config
    peft_config = LoraConfig(
        r=16,
        lora_alpha=32,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"],
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
    )

    model = get_peft_model(model, peft_config)
    model.print_trainable_parameters()

    return model, tokenizer, peft_config


def load_dataset_coco(
    n_samples: int, seed: int = 42, split: str = "train2017", offset: int = 0
) -> list[dict]:
    """Load COCO untuk fine-tuning. Format: [{"image": PIL.Image, "conversations": [...]}]

    ⚠️ [FIX 2026-09-13] Fungsi ini SEBELUMNYA RUSAK TOTAL dan tidak pernah bisa
    dijalankan sama sekali (file-nya `SyntaxError` saat di-compile). 4 bug sekaligus:
      1. `SyntaxError`: f-string dgn `}` tak berpasangan -> file TIDAK BISA di-import.
      2. Teks Rusia nyasar "безопасн" di tengah string format output.
      3. `<int(x0)>` di dalam f-string TIDAK dievaluasi (itu teks literal, bukan
         `{...}`) -- walau syntax-nya diperbaiki, outputnya akan berisi tulisan
         "int(x0)" bukan angka.
      4. Koordinat dipakai MENTAH (piksel absolut), padahal format Rex-Omni
         mensyaratkan normalisasi ke [0,1000] (Schema.md §5.2).
    Format response sekarang mengikuti Schema.md §5.1 PERSIS:
      <|object_ref_start|>PHRASE<|object_ref_end|><|box_start|><x0><y0><x1><y1><|box_end|>

    ⚠️ [FIX 2026-09-13 #2 -- KEBOCORAN DATA] `split` default sekarang **train2017**,
    BUKAN val2017. Sebelumnya fungsi ini memanggil `load_samples()` tanpa `offset`
    pada val2017 -> mengambil `shuffled[0:n]` = **subset yang SAMA PERSIS dgn
    evaluasi Fase A** (offset=0). Model akan dilatih pada gambar yang dipakai
    menilainya -- melanggar sampling disjoint §7 ("menghindari double-dipping").
    train2017 (118rb gambar) TERPISAH TOTAL dari val2017 yang dipakai SEMUA
    evaluasi (Fase 0/A/B/C/D), jadi kebocoran mustahil terjadi by construction."""
    from datasets.coco_detection import load_samples

    samples = load_samples(n_samples=n_samples, seed=seed, split=split, offset=offset)

    dataset = []
    for sample in samples:
        image = sample.load_image()
        w, h = image.size
        prompt, response = build_conversation(sample.categories, sample.ground_truth, w, h)
        dataset.append({
            "image": image,
            "conversations": [
                {"role": "user", "content": [
                    {"type": "image"},
                    {"type": "text", "text": prompt},
                ]},
                {"role": "assistant", "content": response},
            ],
        })

    return dataset


def norm_coord(v: float, size: int) -> int:
    """Normalisasi piksel -> [0,999] (Schema.md §5.2, rumusnya PERSIS sama)."""
    return max(0, min(999, int(round(v / size * 999))))


def build_conversation(
    categories: list[str],
    ground_truth: dict[str, list[tuple[float, float, float, float]]],
    img_w: int,
    img_h: int,
) -> tuple[str, str]:
    """Bangun pasangan (prompt, response) untuk 1 sampel training.

    DIPISAH dari `load_dataset_coco()` supaya bisa diuji unit TANPA butuh file
    COCO (bagian inilah yang dulu rusak total & tidak pernah ketahuan karena
    tidak ada test -- lihat catatan bug di docstring load_dataset_coco).

    Format response WAJIB sama persis dgn yang di-parse saat evaluasi
    (Schema.md §5.1) -- kalau beda, model di-tune ke format yang nanti tidak
    dikenali parser evaluasi, dan hasil Fase C akan tampak "buruk" padahal
    penyebabnya mismatch format, bukan kualitas tuning."""
    prompt = f"Detect {', '.join(categories)} in this image."
    parts = []
    for cat in categories:
        for x0, y0, x1, y1 in ground_truth.get(cat, []):
            parts.append(
                f"<|object_ref_start|>{cat}<|object_ref_end|>"
                f"<|box_start|><{norm_coord(x0, img_w)}><{norm_coord(y0, img_h)}>"
                f"<{norm_coord(x1, img_w)}><{norm_coord(y1, img_h)}><|box_end|>"
            )
    return prompt, "".join(parts)


def restore_checkpoint_from_kaggle(output_dir: str, dataset_slug: str) -> bool:
    """[BARU 2026-09-13] Pulihkan checkpoint training dari Kaggle Dataset privat.
    /kaggle/working HILANG tiap kernel selesai -- tanpa ini, resume lintas run
    (yang jadi inti mekanisme anti-timeout) mustahil. Pola SAMA dgn
    scripts/eval/kaggle_checkpoint.py yang sudah terbukti jalan utk evaluasi.
    Fail-soft: run pertama (dataset belum ada/kosong) BUKAN error."""
    import shutil
    import subprocess

    os.makedirs(output_dir, exist_ok=True)
    try:
        dl = "/tmp/qlora_ckpt_dl"
        os.makedirs(dl, exist_ok=True)
        r = subprocess.run(
            f"kaggle datasets download -d {dataset_slug} --path {dl} --force --quiet",
            shell=True, capture_output=True, text=True, timeout=600,
        )
        if r.returncode != 0:
            print(f"[qlora] Belum ada checkpoint tersimpan (run pertama?): "
                  f"{r.stderr.strip()[:150]}")
            return False
        import glob
        for zf in glob.glob(f"{dl}/*.zip"):
            subprocess.run(f"unzip -oq {zf} -d {dl}", shell=True, check=True)
        n = 0
        for item in Path(dl).iterdir():
            if item.name.endswith(".zip"):
                continue
            dst = Path(output_dir) / item.name
            if item.is_dir():
                shutil.copytree(item, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dst)
            n += 1
        print(f"[qlora] 📥 Checkpoint dipulihkan: {n} item dari {dataset_slug}")
        return n > 0
    except Exception as e:
        print(f"[qlora] Restore checkpoint gagal ({type(e).__name__}: {e}) -- mulai dari nol")
        return False


def sync_checkpoint_to_kaggle(output_dir: str, dataset_slug: str) -> bool:
    """[BARU 2026-09-13] Upload checkpoint training ke Kaggle Dataset privat supaya
    run berikutnya bisa resume. HANYA checkpoint TERAKHIR + adapter final yang
    diupload (checkpoint QLoRA bisa ratusan MB; `save_total_limit=2` sudah
    membatasi di disk, di sini dibatasi lagi supaya upload tidak kelamaan).
    dataset-metadata.json WAJIB ditulis -- lihat fix 2026-09-08 di
    scripts/eval/kaggle_checkpoint.py (tanpa itu, `kaggle datasets version`
    gagal diam-diam)."""
    import json as _json
    import shutil
    import subprocess
    import tempfile

    last = find_last_checkpoint(output_dir)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            n = 0
            if last:
                shutil.copytree(last, Path(tmp) / Path(last).name)
                n += 1
            # Adapter final + metadata (file kecil di root output_dir)
            for item in Path(output_dir).iterdir():
                if item.is_file():
                    shutil.copy2(item, Path(tmp) / item.name)
                    n += 1
            if n == 0:
                print("[qlora] Tidak ada checkpoint utk diupload")
                return False
            (Path(tmp) / "dataset-metadata.json").write_text(_json.dumps({
                "id": dataset_slug, "title": dataset_slug.split("/")[-1],
            }))
            r = subprocess.run(
                f"kaggle datasets version -p {tmp} -m 'qlora checkpoint' -r zip --quiet",
                shell=True, capture_output=True, text=True, timeout=1800,
            )
            if r.returncode != 0:
                print(f"[qlora] ⚠️  Upload checkpoint gagal: {r.stderr.strip()[:200]}")
                return False
            print(f"[qlora] 📤 Checkpoint diupload ({n} item) → {dataset_slug}")
            return True
    except Exception as e:
        print(f"[qlora] ⚠️  Upload checkpoint gagal ({type(e).__name__}: {e})")
        return False


def find_last_checkpoint(output_dir: str) -> str | None:
    """[BARU 2026-09-13] Cari checkpoint terakhir (`checkpoint-<step>/`) di
    output_dir. Return None kalau belum ada (run pertama)."""
    p = Path(output_dir)
    if not p.exists():
        return None
    ckpts = [d for d in p.iterdir() if d.is_dir() and d.name.startswith("checkpoint-")]
    if not ckpts:
        return None
    latest = max(ckpts, key=lambda d: int(d.name.split("-")[-1]))
    return str(latest)


class TimeBudgetCallback:
    """[BARU 2026-09-13] Hentikan training dgn RAPI sebelum Kaggle mem-kill kernel
    (batas 12 jam). Berhenti di batas waktu = checkpoint terakhir tetap utuh &
    bisa di-resume; ke-kill paksa = risiko checkpoint setengah tertulis.

    Diimplementasi sbg TrainerCallback (dibuat di dalam fungsi krn `transformers`
    di-import lazy -- lihat catatan di kepala modul)."""

    def __new__(cls, budget_hours: float):
        from transformers import TrainerCallback

        class _Impl(TrainerCallback):
            def __init__(self, budget_s: float):
                self.deadline = time.time() + budget_s
                self.stopped = False

            def on_step_end(self, args, state, control, **kwargs):
                if time.time() >= self.deadline and not self.stopped:
                    self.stopped = True
                    print(f"\n[qlora] ⏱  Batas waktu tercapai di step {state.global_step} "
                          f"-- simpan checkpoint & stop dgn rapi (resume di run berikutnya)")
                    control.should_save = True
                    control.should_training_stop = True
                return control

        return _Impl(budget_hours * 3600)


def train(model, tokenizer, dataset: list[dict], output_dir: str,
          n_epochs: int = 1, batch_size: int = 2, learning_rate: float = 2e-4,
          save_steps: int = 50, time_budget_hours: float = 0.0):
    """Fine-tuning dengan SFT (Supervised Fine-Tuning).

    ⚠️ [BARU 2026-09-13] Checkpoint/resume anti-timeout Kaggle:
      - `save_strategy="steps"` + `save_steps` (default 50) -- BUKAN lagi
        `save_strategy="epoch"` yang cuma menyimpan di AKHIR epoch (kalau kernel
        ke-kill di tengah epoch pertama, SELURUH progres training hilang).
      - Auto-resume dari `checkpoint-<step>/` terakhir kalau ada.
      - `TimeBudgetCallback` menghentikan training dgn rapi sebelum batas waktu,
        supaya checkpoint terakhir utuh (bukan ke-kill paksa di tengah tulis)."""
    from trl import SFTTrainer
    from transformers import TrainingArguments

    resume_from = find_last_checkpoint(output_dir)
    if resume_from:
        print(f"[qlora] 🔄 RESUME dari checkpoint: {resume_from}")
    else:
        print(f"[qlora] Training BARU (tidak ada checkpoint sebelumnya)")
    print(f"[qlora] Training: {n_epochs} epochs, lr={learning_rate}, batch={batch_size}, "
          f"save tiap {save_steps} step")

    training_args = TrainingArguments(
        output_dir=output_dir,
        num_train_epochs=n_epochs,
        per_device_train_batch_size=batch_size,
        gradient_accumulation_steps=4,
        learning_rate=learning_rate,
        weight_decay=0.01,
        warmup_ratio=0.03,
        lr_scheduler_type="cosine",
        logging_steps=10,
        save_strategy="steps",
        save_steps=save_steps,
        save_total_limit=2,  # hemat disk /kaggle/working (batas ~20GB)
        fp16=False,
        bf16=True,
        optim="paged_adamw_8bit",
        gradient_checkpointing=True,
        max_grad_norm=0.3,
        report_to="none",
    )

    callbacks = []
    if time_budget_hours and time_budget_hours > 0:
        callbacks.append(TimeBudgetCallback(time_budget_hours))
        print(f"[qlora] ⏱  Time budget: {time_budget_hours} jam")

    trainer = SFTTrainer(
        model=model,
        train_dataset=dataset,
        tokenizer=tokenizer,
        args=training_args,
        max_seq_length=2048,
        callbacks=callbacks or None,
    )

    t0 = time.time()
    trainer.train(resume_from_checkpoint=resume_from)
    elapsed = time.time() - t0

    trainer.save_model(output_dir)
    tokenizer.save_pretrained(output_dir)

    state = trainer.state
    done = state.global_step >= state.max_steps if state.max_steps else False
    print(f"[qlora] Training berhenti dalam {elapsed:.1f}s "
          f"(step {state.global_step}/{state.max_steps})")
    if not done:
        print(f"[qlora] ⚠️  BELUM SELESAI -- jalankan ulang kernel ini untuk resume "
              f"dari checkpoint terakhir")
    print(f"[qlora] Model/adapter tersimpan di: {output_dir}")

    return {
        "output_dir": output_dir,
        "training_time_s": round(elapsed, 1),
        "n_epochs": n_epochs,
        "n_samples": len(dataset),
        "global_step": state.global_step,
        "max_steps": state.max_steps,
        "training_complete": done,
        "resumed_from": resume_from,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model-path", default="IDEA-Research/Rex-Omni",
                        help="HuggingFace model ID")
    parser.add_argument("--dataset", default="coco")
    parser.add_argument("--split", default="train2017",
                        help="Split COCO utk TRAINING. WAJIB train2017 (bukan val2017) "
                             "-- val2017 dipakai SEMUA evaluasi (Fase 0/A/B/C/D), "
                             "memakainya di sini = kebocoran data (§7 sampling disjoint)")
    parser.add_argument("--n-samples", type=int, default=5000,
                        help="Jumlah sampel TRAINING (default 5000). CATATAN: angka 300 "
                             "di §7 itu ukuran sampel EVALUASI Fase C, BUKAN data training "
                             "-- sempat salah dipakai di sini sebelum 2026-09-13")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default="/tmp/qlora_output")
    parser.add_argument("--n-epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--save-steps", type=int, default=50,
                        help="Simpan checkpoint tiap N step (anti-timeout Kaggle)")
    parser.add_argument("--time-budget-hours", type=float, default=11.0,
                        help="Stop dgn rapi sebelum batas ini (0 = tanpa batas). "
                             "Kaggle kill di 12 jam -- 11.0 memberi margin 1 jam "
                             "utk simpan checkpoint + upload")
    parser.add_argument("--kaggle-dataset", default=None,
                        help="Kaggle Dataset slug utk sync checkpoint lintas kernel run "
                             "(tanpa ini, checkpoint HILANG saat kernel selesai)")
    parser.add_argument("--skip-deps", action="store_true",
                        help="Skip dependency installation")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Check GPU
    if not check_gpu():
        print("[qlora] GPU tidak tersedia, abort")
        sys.exit(1)

    # Install deps
    if not args.skip_deps:
        install_deps()

    # Load model
    model, tokenizer, peft_config = load_model_qlora(args.model_path, use_4bit=True)

    # Pulihkan checkpoint dari run kernel SEBELUMNYA (kalau ada) -- WAJIB sebelum
    # train() supaya find_last_checkpoint() menemukannya.
    if args.kaggle_dataset:
        restore_checkpoint_from_kaggle(args.output_dir, args.kaggle_dataset)

    # Load dataset
    print(f"[qlora] Load dataset: {args.dataset}/{args.split}, {args.n_samples} sampel")
    dataset = load_dataset_coco(args.n_samples, args.seed, split=args.split)

    # Train
    result = train(
        model, tokenizer, dataset, args.output_dir,
        n_epochs=args.n_epochs, batch_size=args.batch_size,
        learning_rate=args.lr, save_steps=args.save_steps,
        time_budget_hours=args.time_budget_hours,
    )

    # Upload checkpoint supaya run berikutnya bisa resume (checkpoint di
    # /kaggle/working HILANG saat kernel selesai -- lihat kaggle_checkpoint.py)
    if args.kaggle_dataset:
        sync_checkpoint_to_kaggle(args.output_dir, args.kaggle_dataset)

    # Save metadata
    metadata = {
        "model_path": args.model_path,
        "dataset": args.dataset,
        "n_samples": args.n_samples,
        "seed": args.seed,
        "peft_config": {
            "r": peft_config.r,
            "lora_alpha": peft_config.lora_alpha,
            "lora_dropout": peft_config.lora_dropout,
        },
        **result,
    }

    metadata_path = os.path.join(args.output_dir, "training_metadata.json")
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)
    print(f"[qlora] Metadata: {metadata_path}")


if __name__ == "__main__":
    main()
