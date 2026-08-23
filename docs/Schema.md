# Schema — Skema Data & Format

> Definisi skema untuk semua format data yang digunakan dalam proyek.
> Setiap field didokumentasikan tipe, deskripsi, dan contoh.

---

## 1. Eval Output (JSONL)

Satu baris per gambar. File extension: `.jsonl`.

```json
{
  "meta": {
    "project": "vlm-edge-pi",
    "version": "1.0.0",
    "phase": "A",
    "run_id": "run_20260820_143000",
    "kernel_id": "kaggle_kernel_abc123"
  },
  "model": {
    "name": "rex-omni-3b",
    "hf_id": "IDEA-Research/Rex-Omni-3B",
    "quantization": "fp16",
    "gguf_file": null,
    "size_bytes": 6000000000
  },
  "task": "detection",
  "dataset": {
    "name": "coco",
    "split": "val2017",
    "sample_id": "coco_val2017_000000000139"
  },
  "input": {
    "image_path": "coco/val2017/000000000139.jpg",
    "image_size": [480, 640],
    "prompt": "Detect person, frisbee in this image. Return the output in box format.",
    "visual_prompt": null
  },
  "output": {
    "raw_text": "<|object_ref_start|>person<|object_ref_end|><|box_start|><12><42><512><612><|box_end|><|object_ref_start|>frisbee<|object_ref_end|><|box_start|><200><300><350><420><|box_end|>",
    "parsed_objects": [
      {
        "phrase": "person",
        "coords_norm": [12, 42, 512, 612],
        "coords_pixel": [7.7, 26.9, 327.7, 391.7],
        "score": 1.0,
        "parse_success": true
      },
      {
        "phrase": "frisbee",
        "coords_norm": [200, 300, 350, 420],
        "coords_pixel": [128.0, 192.0, 224.0, 268.8],
        "score": 1.0,
        "parse_success": true
      }
    ],
    "parse_error": null
  },
  "ground_truth": {
    "objects": [
      {
        "phrase": "person",
        "bbox_norm": [15, 40, 510, 615],
        "bbox_pixel": [9.6, 25.6, 326.4, 393.6],
        "category_id": 1
      },
      {
        "phrase": "frisbee",
        "bbox_norm": [195, 295, 355, 425],
        "bbox_pixel": [124.8, 188.8, 227.2, 272.0],
        "category_id": 39
      }
    ],
    "num_objects": 2
  },
  "metrics": {
    "per_object": [
      {
        "phrase": "person",
        "iou": 0.9234,
        "precision_at_0.5": 1.0,
        "recall_at_0.5": 1.0,
        "precision_at_0.95": 1.0,
        "recall_at_0.95": 0.85
      },
      {
        "phrase": "frisbee",
        "iou": 0.8812,
        "precision_at_0.5": 1.0,
        "recall_at_0.5": 1.0,
        "precision_at_0.95": 0.92,
        "recall_at_0.95": 0.78
      }
    ],
    "image_level": {
      "mean_iou": 0.9023,
      "f1_at_0.5": 1.0,
      "f1_at_0.95": 0.815,
      "precision": 1.0,
      "recall": 1.0,
      "num_gt": 2,
      "num_pred": 2,
      "num_matched": 2,
      "num_false_positive": 0,
      "num_false_negative": 0
    }
  },
  "performance": {
    "latency_ms": 1250.3,
    "latency_warmup_ms": 2100.5,
    "ram_peak_mb": 2145.7,
    "ram_avg_mb": 1823.4,
    "tokens_per_second": 8.2,
    "num_tokens_output": 16,
    "gpu_memory_mb": null
  },
  "timestamp": "2026-08-20T14:30:15.123Z",
  "duration_ms": 1250.3,
  "status": "success",
  "error": null
}
```

### 1.1 Field Reference

| Field Path | Tipe | Deskripsi |
|---|---|---|
| `meta.project` | `string` | Nama proyek, selalu `"vlm-edge-pi"` |
| `meta.version` | `string` | Versi schema (semver) |
| `meta.phase` | `string` | `"A"`, `"B"`, atau `"C"` |
| `meta.run_id` | `string` | ID unik run (timestamp-based) |
| `model.name` | `string` | Nama model pendek |
| `model.hf_id` | `string` | Hugging Face model ID |
| `model.quantization` | `string` | `"fp16"`, `"q8_0"`, `"q5_km"`, `"q4_km"`, `"q4_ks"`, `"q4_0"` |
| `model.gguf_file` | `string?` | Nama file GGUF (null untuk FP16) |
| `task` | `string` | `"detection"`, `"pointing"`, `"visual_prompting"`, `"ocr"` |
| `dataset.name` | `string` | `"coco"`, `"lvis"`, `"refcocog"`, `"visdrone"`, `"dense200"`, `"doclaynet"`, `"totaltext"`, `"m6doc"` |
| `output.parsed_objects` | `array` | Hasil parsing dari output model |
| `output.parsed_objects[].coords_norm` | `[int,int,int,int]` | Koordinat normalized [0, 1000] |
| `metrics.image_level.f1_at_0.5` | `float` | F1 score pada IoU threshold 0.5 |
| `performance.latency_ms` | `float` | Latensi inferensi dalam milidetik |
| `performance.ram_peak_mb` | `float` | RAM puncak dalam MB |
| `status` | `string` | `"success"`, `"parse_error"`, `"oom"`, `"timeout"`, `"skipped"` |

## 2. Manifest (Progress Tracker)

File: `manifest.json` (diupdate setiap batch).

```json
{
  "project": "vlm-edge-pi",
  "version": "1.0.0",
  "phase": "A",
  "run_id": "run_20260820_143000",
  "model": "rex-omni-3b",
  "quantization": "fp16",
  "task": "detection",
  "dataset": "coco",
  "subset_size": 300,
  "completed": 245,
  "failed": 3,
  "skipped": 2,
  "in_progress": 0,
  "last_sample_id": "coco_val2017_000000245",
  "last_updated": "2026-08-20T14:30:00Z",
  "runtime": {
    "type": "gpu",
    "name": "Tesla T4",
    "memory_gb": 15
  },
  "metrics_summary": {
    "mean_f1_at_0.5": 0.72,
    "mean_iou": 0.65,
    "mean_latency_ms": 1250,
    "mean_ram_mb": 2100,
    "std_f1_at_0.5": 0.12
  },
  "batches_uploaded": [
    {
      "batch_index": 9,
      "sample_range": [225, 247],
      "uploaded_at": "2026-08-20T14:25:00Z",
      "kaggle_dataset_version": "v10"
    }
  ],
  "completed_sample_ids": [
    "coco_val2017_000000000139",
    "coco_val2017_000000000285",
    "..."
  ]
}
```

### 2.1 Field Reference

| Field | Tipe | Deskripsi |
|---|---|---|
| `completed` | `int` | Jumlah sampel yang berhasil dievaluasi |
| `failed` | `int` | Jumlah sampel yang gagal (error) |
| `skipped` | `int` | Jumlah sampel yang dilewati (sudah ada di JSONL lama) |
| `last_sample_id` | `string` | ID sampel terakhir yang diproses |
| `completed_sample_ids` | `array[string]` | Semua ID yang sudah selesai (untuk skip saat resume) |
| `batches_uploaded` | `array` | Riwayat upload ke Kaggle Dataset |

## 3. Bundle Deploy

### 3.1 Struktur `bundle.tar.gz`

```
bundle/
├── model/
│   ├── model-q4_k_m.gguf       # Model utama
│   └── mmproj-f16.gguf          # Vision encoder projection
├── scripts/
│   ├── run_inference.sh          # Script jalankan llama-server
│   ├── run_pipeline.py           # Pipeline kamera + tracker
│   └── setup_pi.sh               # Install dependencies
├── config/
│   ├── model_config.json         # Konfigurasi model
│   └── pipeline_config.json      # Konfigurasi pipeline
└── README.md                     # Instruksi cepat
```

### 3.2 `model_config.json`

```json
{
  "model": {
    "gguf_file": "model-q4_k_m.gguf",
    "mmproj_file": "mmproj-f16.gguf",
    "context_length": 4096,
    "n_threads": 4,
    "cache_type_k": "q8_0",
    "cache_type_v": "q8_0"
  },
  "quantization": {
    "level": "Q4_K_M",
    "description": "4-bit quantization with K-quant method, medium quality",
    "size_bytes": 2200000000,
    "expected_ram_mb": 3500
  },
  "source_model": {
    "name": "rex-omni-3b",
    "hf_id": "IDEA-Research/Rex-Omni-3B",
    "base_architecture": "Qwen2.5-VL-3B",
    "total_params": 3000000000
  }
}
```

### 3.3 `pipeline_config.json`

```json
{
  "camera": {
    "device": 0,
    "width": 1280,
    "height": 720,
    "fps": 30,
    "format": "RGB"
  },
  "keyframe": {
    "interval_seconds": 30,
    "trigger_on_lost": true,
    "trigger_on_new_instruction": true
  },
  "tracker": {
    "type": "CSRT",
    "max_frames_lost": 30,
    "reinitialize_on_keyframe": true
  },
  "servo": {
    "pan_pin": 18,
    "tilt_pin": 19,
    "pid": {
      "kp": 1.0,
      "ki": 0.1,
      "kd": 0.05
    },
    "min_angle": -90,
    "max_angle": 90
  },
  "inference": {
    "server_host": "127.0.0.1",
    "server_port": 8080,
    "max_retries": 3,
    "timeout_seconds": 120
  }
}
```

## 4. Query Templates (Input)

### 4.1 Detection

```
Detect {PHRASES} in this image. Return the output in box format.
```

**Contoh:**
```
Detect person, car, dog in this image. Return the output in box format.
```

### 4.2 Pointing

```
Point to {PHRASE} in this image.
```

**Contoh:**
```
Point to the traffic light in this image.
```

### 4.3 Visual Prompting

```
Here are some example boxes specifying the location of several objects in the image:
"object1": ["{BOX1}", "{BOX2}"].
Please detect all objects with the same category and return their bounding boxes in [x0, y0, x1, y1] format.
```

**Contoh:**
```
Here are some example boxes specifying the location of several objects in the image:
"person": ["<12><42><512><612>", "<24><66><172><623>"].
Please detect all objects with the same category and return their bounding boxes in [x0, y0, x1, y1] format.
```

### 4.4 OCR

```
Detect all the text in this image and return their bounding boxes in polygon format.
```

## 5. Output Parsing Rules

### 5.1 Format Keluaran Rex-Omni

```
<|object_ref_start|>PHRASE<|object_ref_end|><|box_start|><x0><y0><x1><y1><|box_end|>
```

Untuk multiple objects:
```
<|object_ref_start|>phrase1<|object_ref_end|><|box_start|><x0><y0><x1><y1><|box_end|><|object_ref_start|>phrase2<|object_ref_end|><|box_start|><x0><y0><x1><y1><|box_end|>
```

### 5.2 Normalisasi

Semua koordinat dinormalisasi ke rentang **[0, 1000]**:

```python
def normalize_coords(x: int, y: int, img_w: int, img_h: int) -> tuple[int, int]:
    """Normalisasi koordinat pixel ke [0, 1000]."""
    x_norm = int(round(x / img_w * 999))
    y_norm = int(round(y / img_h * 999))
    return max(0, min(999, x_norm)), max(0, min(999, y_norm))
```

### 5.3 Parse Failure

Jika output tidak bisa di-parse:
- `status` = `"parse_error"`
- `output.parsed_objects` = `[]`
- Semua metric = `0` (IoU = 0, precision = 0, recall = 0)
- Error dicatat di `output.parse_error`

## 6. Metric Definitions

| Metrik | Formula | Threshold |
|---|---|---|
| **IoU** | `area intersection / area union` | — |
| **Precision@T** | `matched predictions / total predictions` | T ∈ {0.5, 0.95} |
| **Recall@T** | `matched ground truths / total ground truths` | T ∈ {0.5, 0.95} |
| **F1@T** | `2 × precision × recall / (precision + recall)` | T ∈ {0.5, 0.95} |
| **mAP@T** | Mean Average Precision pada threshold T | T ∈ {0.5, 0.95} |
| **Latency** | Waktu dari input image sampai output tokens (ms) | — |
| **RAM peak** | Puncak penggunaan RAM selama inferensi (MB) | — |
| **Tokens/s** | Jumlah token output / latency (tok/s) | — |

### 6.1 Matching Rules

Untuk COCO-style matching:
1. Untuk setiap ground truth box, cari prediction box dengan IoU maksimum
2. Jika IoU ≥ threshold DAN kategori cocok → **matched**
3. Jika tidak ada match → **false negative**
4. Prediction yang tidak match → **false positive**
5. Satu GT hanya bisa match dengan 1 prediction (greedy matching)
