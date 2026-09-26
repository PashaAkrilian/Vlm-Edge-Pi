#!/usr/bin/env python3
"""
Evaluasi model GGUF terkuantisasi via llama.cpp server/CLI.

Berbeda dengan run_eval.py yang pakai HuggingFace Transformers, script ini
mengevaluasi model yang SUDAH dalam format GGUF (output dari convert.py).

Cara kerja:
1. Load GGUF model via llama.cpp Python bindings (llama-cpp-python) atau
   via llama-server HTTP API.
2. Jalankan inferensi pada dataset yang sama dengan Fase A.
3. Output JSONL dengan format sama (bisa di-resume).

Cara pakai (lokal, dry-run):
    python scripts/gguf/eval_quantized.py --dry-run --n-samples 20

Cara pakai (Kaggle, real):
    python scripts/gguf/eval_quantized.py \\
        --gguf-path /tmp/gguf_output/model-q4_km.gguf \\
        --mmproj-path /tmp/gguf_output/mmproj-f16.gguf \\
        --task detection --dataset coco --n-samples 500 \\
        --output results/q4_km_coco_detection.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

from checkpoint import ResumableCheckpoint  # noqa: E402
from metrics import ParseFailure, aggregate_f1, match_predictions, normalize_box  # noqa: E402

# Quantization level dari filename
QUANT_LEVELS = ["fp16", "q8_0", "q5_km", "q4_km", "q4_ks", "q4_0"]


def detect_quantization_level(gguf_path: str) -> str:
    """Deteksi level kuantisasi dari nama file GGUF."""
    filename = os.path.basename(gguf_path).lower()
    for level in QUANT_LEVELS:
        if level in filename:
            return level
    return "unknown"


class LlamaCppModel:
    """Wrapper untuk model GGUF via llama-cpp-python."""

    def __init__(self, gguf_path: str, mmproj_path: str | None = None,
                 n_ctx: int = 4096, n_threads: int = 4):
        self.gguf_path = gguf_path
        self.mmproj_path = mmproj_path
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        self._llm = None

    def load(self) -> None:
        try:
            from llama_cpp import Llama
        except ImportError:
            print("[llama-cpp] Package tidak ditemukan, install...")
            import subprocess
            subprocess.run(f"{sys.executable} -m pip install llama-cpp-python", shell=True, check=True)
            from llama_cpp import Llama

        print(f"[llama-cpp] Load model: {self.gguf_path}")
        kwargs = {
            "model_path": self.gguf_path,
            "n_ctx": self.n_ctx,
            "n_threads": self.n_threads,
            "verbose": False,
        }
        if self.mmproj_path and os.path.exists(self.mmproj_path):
            kwargs["clip_model_path"] = self.mmproj_path

        self._llm = Llama(**kwargs)
        print("[llama-cpp] Model loaded")

    def predict(self, image_path: str, prompt: str) -> str:
        """Inferensi dengan image + text prompt.

        Note: llama-cpp-python's multimodal support depends on the model.
        For VLM models, we use the chat completion API.
        """
        if self._llm is None:
            raise RuntimeError("Panggil .load() dulu")

        # Format chat message dengan image
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"file://{image_path}"}},
                    {"type": "text", "text": prompt},
                ],
            }
        ]

        output = self._llm.create_chat_completion(
            messages=messages,
            # [FIX 2026-09-10] max_tokens disamakan ke default resmi RexOmniWrapper
            # (4096, bukan 2048) -- lihat scripts/eval/models/rex_omni.py & .agent/HANDOFF.md
            # utk investigasi lengkap. top_p/repetition_penalty TIDAK disamakan di
            # sini (beda backend -- llama.cpp, bukan HF Transformers -- belum
            # diverifikasi apakah do_sample/top_p ditangani sama; jangan asumsikan
            # tanpa cek langsung saat Fase B benar-benar dijalankan).
            max_tokens=4096,
            temperature=0.0,
            top_p=0.05,
        )

        return output["choices"][0]["message"]["content"]

    def unload(self) -> None:
        self._llm = None
        import gc
        gc.collect()


class LlamaCppServer:
    """Wrapper untuk model GGUF via llama-server HTTP API."""

    def __init__(self, gguf_path: str, mmproj_path: str | None = None,
                 host: str = "127.0.0.1", port: int = 8080,
                 n_ctx: int = 4096, n_threads: int = 4):
        self.gguf_path = gguf_path
        self.mmproj_path = mmproj_path
        self.host = host
        self.port = port
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        self._process = None

    def load(self) -> None:
        """Start llama-server as subprocess."""
        import subprocess

        cmd = [
            f"{sys.executable}",
            "-m", "llama_cpp.server",
            "--model", self.gguf_path,
            "--host", self.host,
            "--port", str(self.port),
            "--n_ctx", str(self.n_ctx),
            "--n_threads", str(self.n_threads),
        ]
        if self.mmproj_path and os.path.exists(self.mmproj_path):
            cmd.extend(["--mmproj", self.mmproj_path])

        print(f"[llama-server] Starting: {' '.join(cmd)}")
        self._process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(5)  # Wait for server to start
        print(f"[llama-server] Running on {self.host}:{self.port}")

    def predict(self, image_path: str, prompt: str) -> str:
        """HTTP request ke llama-server."""
        import urllib.request

        # Read image as base64
        import base64
        with open(image_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode()

        payload = json.dumps({
            "model": "gguf-model",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "max_tokens": 2048,
            "temperature": 0.0,
        }).encode()

        req = urllib.request.Request(
            f"http://{self.host}:{self.port}/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
        )

        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read())
            return result["choices"][0]["message"]["content"]

    def unload(self) -> None:
        if self._process:
            self._process.terminate()
            self._process.wait()
        self._process = None
        import gc
        gc.collect()


def parse_output_boxes(raw_text: str, categories: list[str]) -> dict[str, list]:
    """Parse output model VLM menjadi boxes per kategori.

    Mendukung format Rex-Omni (<|object_ref_start|>...<|object_ref_end|>...).
    Extend untuk format lain (Qwen, InternVL) jika diperlukan.
    """
    import re

    boxes: dict[str, list] = {}

    # Rex-Omni format: <|object_ref_start|>cat<|object_ref_end|><|box_start|><x0><y0><x1><y1><|box_end|>
    pattern = r'<|object_ref_end|>(.*?)<|object_ref_end|><|box_start|>(\d+)<(\d+)<(\d+)<(\d+)<|box_end|>'
    matches = re.findall(pattern, raw_text)

    for cat, x0, y0, x1, y1 in matches:
        cat = cat.strip()
        if cat not in boxes:
            boxes[cat] = []
        boxes[cat].append((float(x0), float(y0), float(x1), float(y1)))

    return boxes


def build_dataset(name: str, dry_run: bool, n_samples: int, seed: int):
    """Load dataset (reuses eval harness loaders)."""
    if dry_run:
        from datasets.synthetic import load_samples
        return load_samples(n_samples=n_samples)
    if name == "coco":
        from datasets.coco_detection import load_samples
        return load_samples(n_samples=n_samples, seed=seed)
    raise ValueError(f"Dataset '{name}' belum diimplementasikan")


def run(args: argparse.Namespace) -> dict:
    checkpoint = ResumableCheckpoint(args.output)
    n_skipped = 0
    n_processed = 0

    quant_level = detect_quantization_level(args.gguf_path) if not args.dry_run else "fp16"

    print(f"[eval_gguf] GGUF: {args.gguf_path}")
    print(f"[eval_gguf] Quantization level: {quant_level}")
    print(f"[eval_gguf] {len(checkpoint.done_ids)} sample sudah selesai (resume)")

    # Load model
    if args.dry_run:
        from models.mock import MockModelAdapter
        model = MockModelAdapter()
        model.load()
    else:
        model = LlamaCppModel(
            gguf_path=args.gguf_path,
            mmproj_path=args.mmproj,
            n_ctx=args.n_ctx,
            n_threads=args.n_threads,
        )
        model.load()

    # Load dataset
    dataset = build_dataset(args.dataset, args.dry_run, args.n_samples, args.seed)

    # Load image
    from PIL import Image

    for sample in dataset:
        if checkpoint.is_done(sample.sample_id):
            n_skipped += 1
            continue

        image = sample.load_image()
        w, h = image.size

        # Build prompt
        prompt = f"Detect {', '.join(sample.categories)} in this image. Return the output in box format."

        # Inference
        t0 = time.time()
        if args.dry_run:
            raw = model.predict_detection(image, sample.categories)
            raw_text = raw.get("raw_output", "")
            pred_boxes_all = raw.get("boxes", {})
        else:
            # Save image temporarily for llama-cpp
            tmp_img = f"/tmp/eval_{sample.sample_id}.jpg"
            image.save(tmp_img)
            raw_text = model.predict(tmp_img, prompt)
            pred_boxes_all = parse_output_boxes(raw_text, sample.categories)
            os.remove(tmp_img)
        latency_s = time.time() - t0

        # Match predictions
        match_totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
        per_category = {}
        for cat in sample.categories:
            gt_boxes_raw = sample.ground_truth.get(cat, [])
            pred_boxes_raw = pred_boxes_all.get(cat, [])

            gt_boxes = [normalize_box(b, w, h, "xyxy_abs") for b in gt_boxes_raw]

            pred_boxes = []
            n_parse_failures = 0
            for b in pred_boxes_raw:
                try:
                    pred_boxes.append(normalize_box(b, w, h, "xyxy_abs"))
                except ParseFailure:
                    n_parse_failures += 1

            m = match_predictions(pred_boxes, gt_boxes, n_parse_failures=n_parse_failures)
            per_category[cat] = {
                "true_positive": m.true_positive,
                "false_positive": m.false_positive,
                "false_negative": m.false_negative,
                "parse_failures": m.parse_failures,
            }
            for k in match_totals:
                match_totals[k] += per_category[cat][k]

        checkpoint.append({
            "sample_id": sample.sample_id,
            "model": f"gguf-{quant_level}",
            "quantization": quant_level,
            "gguf_file": os.path.basename(args.gguf_path),
            "latency_s": round(latency_s, 4),
            "image_size": [w, h],
            "match": match_totals,
            "match_per_category": per_category,
        })
        n_processed += 1

    model.unload()

    # Summary
    all_records = checkpoint.read_all()
    summary = aggregate_f1(all_records)
    summary["quantization"] = quant_level
    summary["gguf_file"] = os.path.basename(args.gguf_path)
    summary["n_processed_this_run"] = n_processed
    summary["n_skipped_resume"] = n_skipped

    print("\n=== RINGKASAN ===")
    for k, v in summary.items():
        print(f"  {k} = {v}")

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="Pakai mock model (tes lokal)")
    parser.add_argument("--gguf-path", required=True, help="Path ke file GGUF")
    parser.add_argument("--mmproj", default=None, help="Path ke mmproj GGUF (vision encoder)")
    parser.add_argument("--task", default="detection", choices=["detection"])
    parser.add_argument("--dataset", default="coco")
    parser.add_argument("--n-samples", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default=None, help="Path output JSONL")
    parser.add_argument("--n-ctx", type=int, default=4096, help="Context length")
    parser.add_argument("--n-threads", type=int, default=4, help="CPU threads")
    args = parser.parse_args()

    if args.output is None:
        level = detect_quantization_level(args.gguf_path) if not args.dry_run else "fp16"
        args.output = f"scripts/eval/results/gguf_{level}_{args.dataset}_{args.task}.jsonl"

    run(args)


if __name__ == "__main__":
    main()
