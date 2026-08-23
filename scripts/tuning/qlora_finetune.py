#!/usr/bin/env python3
"""
Fine-tuning model VLM menggunakan QLoRA (Quantized Low-Rank Adaptation).

Fase C (metopen-design.md §4, RQ5):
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


def load_dataset_coco(n_samples: int, seed: int = 42) -> list[dict]:
    """Load COCO dataset untuk fine-tuning.

    Format: [{"image": PIL.Image, "conversations": [...]}]
    """
    from datasets.coco_detection import load_samples

    samples = load_samples(n_samples=n_samples, seed=seed)

    dataset = []
    for sample in samples:
        image = sample.load_image()
        categories = sample.categories
        gt_boxes = sample.ground_truth

        # Build conversation format
        prompt = f"Detect {', '.join(categories)} in this image."
        response_parts = []
        for cat in categories:
            boxes = gt_boxes.get(cat, [])
            for box in boxes:
                x0, y0, x1, y1 = box
                response_parts.append(
                    f" безопасн{cat}<|box_start|><int(x0)><int(y0)><int(x1)><int(y1)}<|box_end|>"
                )

        dataset.append({
            "image": image,
            "conversations": [
                {"role": "user", "content": [
                    {"type": "image"},
                    {"type": "text", "text": prompt},
                ]},
                {"role": "assistant", "content": "".join(response_parts)},
            ],
        })

    return dataset


def train(model, tokenizer, dataset: list[dict], output_dir: str,
          n_epochs: int = 1, batch_size: int = 2, learning_rate: float = 2e-4):
    """Fine-tuning dengan SFT (Supervised Fine-Tuning)."""
    from trl import SFTTrainer
    from transformers import TrainingArguments

    print(f"[qlora] Training: {n_epochs} epochs, lr={learning_rate}, batch={batch_size}")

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
        save_strategy="epoch",
        fp16=False,
        bf16=True,
        optim="paged_adamw_8bit",
        gradient_checkpointing=True,
        max_grad_norm=0.3,
        report_to="none",
    )

    trainer = SFTTrainer(
        model=model,
        train_dataset=dataset,
        tokenizer=tokenizer,
        args=training_args,
        max_seq_length=2048,
    )

    t0 = time.time()
    trainer.train()
    elapsed = time.time() - t0

    # Save
    trainer.save_model(output_dir)
    tokenizer.save_pretrained(output_dir)

    print(f"[qlora] Training selesai dalam {elapsed:.1f}s")
    print(f"[qlora] Model tersimpan di: {output_dir}")

    return {
        "output_dir": output_dir,
        "training_time_s": round(elapsed, 1),
        "n_epochs": n_epochs,
        "n_samples": len(dataset),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model-path", default="IDEA-Research/Rex-Omni",
                        help="HuggingFace model ID")
    parser.add_argument("--dataset", default="coco")
    parser.add_argument("--n-samples", type=int, default=300,
                        help="Jumlah sampel fine-tuning (Fase C: 300)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default="/tmp/qlora_output")
    parser.add_argument("--n-epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--lr", type=float, default=2e-4)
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

    # Load dataset
    print(f"[qlora] Load dataset: {args.dataset}, {args.n_samples} sampel")
    dataset = load_dataset_coco(args.n_samples, args.seed)

    # Train
    result = train(
        model, tokenizer, dataset, args.output_dir,
        n_epochs=args.n_epochs, batch_size=args.batch_size,
        learning_rate=args.lr,
    )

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
