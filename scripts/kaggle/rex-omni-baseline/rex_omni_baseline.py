"""
Kaggle kernel — Rex-Omni-3B: Baseline Setup & Inference Test
==============================================================
Fase 2 (lihat .agent/PROGRESS.md), langkah PERTAMA sebelum eksperimen kompresi:
pastikan Rex-Omni-3B bisa di-load & jalan inferensi di Kaggle, lalu catat
baseline (waktu load, memori, latensi inferensi) sebagai pembanding
"sebelum dikompresi".

Auto-detect accelerator: GPU (CUDA) -> TPU (torch_xla) -> CPU (fallback).
Tujuannya fleksibel: kuota GPU & TPU Kaggle terpisah, jadi kalau kuota GPU
mingguan habis, kernel yang sama bisa dipush ulang dengan accelerator TPU
tanpa ubah kode (lihat kernel-metadata.gpu.json vs kernel-metadata.tpu.json,
dan scripts/kaggle/README.md untuk cara switch).

PENTING — status dukungan TPU: Rex-Omni TIDAK resmi didukung untuk TPU/XLA
oleh repo aslinya (hanya sebut CUDA/CPU). Wrapper-nya pakai `device_map`
standar HuggingFace yang secara teknis bisa dipaksa ke device XLA, tapi
`.generate()` di TPU rawan lambat/gagal di percobaan pertama karena
graph-recompilation. Jalur TPU di sini bersifat EKSPERIMENTAL — kalau error,
itu temuan yang valid untuk dicatat, bukan berarti script-nya salah.

Cara pakai (dari lokal, lihat scripts/kaggle/README.md untuk detail):
    kaggle kernels push -p scripts/kaggle/rex-omni-baseline
    kaggle kernels status <id>
    kaggle kernels output <id> -p ./hasil/
"""

import os
import subprocess
import sys
import time


def run(cmd: str):
    print(f"$ {cmd}", flush=True)
    subprocess.run(cmd, shell=True, check=True)


def section(title: str):
    print(f"\n{'=' * 60}\n{title}\n{'=' * 60}", flush=True)


# ---------------------------------------------------------------------------
section("1. Clone repo Rex-Omni")
# ---------------------------------------------------------------------------
# Clone di LUAR /kaggle/working (default cwd Kaggle) dengan sengaja. Semua
# yang ada di /kaggle/working ikut ter-download tiap kali `kaggle kernels
# output` dipanggil -- kalau repo di-clone di situ, tiap ambil log jadi ikut
# narik ratusan file repo tanpa perlu. /tmp aman & pasti writable, dan tidak
# dianggap "output" oleh Kaggle.
REPO_DIR = "/tmp/Rex-Omni"
if not os.path.exists(REPO_DIR):
    run(f"git clone --depth 1 https://github.com/IDEA-Research/Rex-Omni.git {REPO_DIR}")
os.chdir(REPO_DIR)

# ---------------------------------------------------------------------------
section("2. Install dependency minimal (tanpa timpa torch/vllm/torch_xla bawaan Kaggle)")
# ---------------------------------------------------------------------------
# PENTING: pakai "{sys.executable} -m pip", BUKAN "pip" polos. Di environment
# Kaggle (khususnya image TPU) bisa ada lebih dari satu Python di PATH, dan
# `pip` polos pernah kejadian install ke interpreter yang BEDA dari yang
# menjalankan script ini -> paket ke-install "sukses" tapi tetap
# ModuleNotFoundError saat di-import. Sudah kejadian sekali di percobaan TPU
# pertama (2026-08-20), lihat .agent/HANDOFF.md.
PIP = f"{sys.executable} -m pip"
run(
    f"{PIP} install -q "
    "matplotlib==3.10.6 Pillow==10.4.0 qwen_vl_utils==0.0.14 "
    "transformers==4.51.3 accelerate==1.10.1 pydantic==2.10.6"
)
# Install package rex_omni itu sendiri tanpa menyeret ulang dependency-nya
run(f"{PIP} install -q -e . --no-deps")

# Fallback defensif: kalau karena alasan lain editable-install tetap tidak
# ke-register (mis. setup.py develop yang deprecated di Python 3.12+),
# tambahkan folder repo ke sys.path langsung. Aman untuk paket pure-Python
# seperti rex_omni.
if os.getcwd() not in sys.path:
    sys.path.insert(0, os.getcwd())

# ---------------------------------------------------------------------------
section("3. Deteksi accelerator: GPU -> TPU -> CPU")
# ---------------------------------------------------------------------------
import torch  # noqa: E402

print("Torch version:", torch.__version__)

accel = "cpu"
xla_device = None

if torch.cuda.is_available():
    accel = "cuda"
    print("Accelerator terdeteksi: GPU (CUDA)")
    print("GPU:", torch.cuda.get_device_name(0))
    print(
        "VRAM total (GB):",
        round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2),
    )
else:
    print("CUDA tidak tersedia, coba deteksi TPU (torch_xla)...")
    try:
        import torch_xla.core.xla_model as xm  # noqa: E402

        xla_device = xm.xla_device()
        accel = "tpu"
        print(f"Accelerator terdeteksi: TPU ({xla_device})")
    except ImportError:
        print("torch_xla tidak tersedia. Fallback ke CPU (akan LAMBAT untuk model 3B).")
        accel = "cpu"

print(f"\n>>> Accelerator dipakai sesi ini: {accel.upper()} <<<")

# device_map yang dioper ke RexOmniWrapper -> diteruskan ke from_pretrained()
if accel == "cuda":
    device_map_kwarg = "auto"
elif accel == "tpu":
    device_map_kwarg = {"": xla_device}
else:
    device_map_kwarg = {"": "cpu"}

# attn_implementation: wrapper default-nya "flash_attention_2", tapi paket
# flash-attn sengaja tidak diinstall (CUDA-only, build lama, tidak jalan di
# TPU/CPU sama sekali). "sdpa" = scaled-dot-product-attention bawaan PyTorch,
# jalan di CUDA/TPU/CPU tanpa dependency tambahan. (Percobaan run pertama
# gagal persis di titik ini, lihat .agent/HANDOFF.md.)
attn_impl_kwarg = "sdpa"

# ---------------------------------------------------------------------------
section("4. Load model Rex-Omni-3B")
# ---------------------------------------------------------------------------
from rex_omni import RexOmniWrapper  # noqa: E402

t0 = time.time()
try:
    rex = RexOmniWrapper(
        model_path="IDEA-Research/Rex-Omni",
        backend="transformers",
        max_tokens=2048,
        temperature=0.0,
        top_p=0.05,
        device_map=device_map_kwarg,
        attn_implementation=attn_impl_kwarg,
    )
except Exception as e:
    print(f"\n!!! GAGAL load model dengan accelerator={accel}: {e}")
    print(
        "Jangan langsung simpulkan ini gara-gara TPU -- 2 kegagalan pertama di "
        "kernel ini ternyata bug packaging biasa (pip salah interpreter, lalu "
        "attn_implementation butuh flash-attn), BUKAN masalah TPU/XLA. Cek dulu "
        "traceback-nya baik-baik sebelum menandai ini sebagai 'TPU tidak "
        "kompatibel' di .agent/HANDOFF.md & .agent/MEMORY.md."
    )
    raise

load_time_s = time.time() - t0
print(f"Model load time: {load_time_s:.1f}s")

mem_after_load_gb = None
if accel == "cuda":
    mem_after_load_gb = torch.cuda.memory_allocated() / 1e9
    print(f"VRAM terpakai setelah load: {mem_after_load_gb:.2f} GB")

# ---------------------------------------------------------------------------
section("5. Uji inferensi pada 1 gambar contoh (COCO sample, stabil & publik)")
# ---------------------------------------------------------------------------
from PIL import Image  # noqa: E402

sample_path = "sample.jpg"
if not os.path.exists(sample_path):
    run(
        f"wget -q -O {sample_path} "
        "http://images.cocodataset.org/val2017/000000039769.jpg"
    )

image = Image.open(sample_path).convert("RGB")
categories = ["cat", "remote control", "couch"]  # sesuai isi gambar COCO ini

t0 = time.time()
try:
    results = rex.inference(images=image, task="detection", categories=categories)
    if accel == "tpu":
        # Paksa eksekusi graph XLA yang lazy, biar timing-nya akurat
        xm.mark_step()
except Exception as e:
    print(f"\n!!! GAGAL inferensi dengan accelerator={accel}: {e}")
    if accel == "tpu":
        print(
            "Kemungkinan besar ini titik gagal TPU yang diperingatkan di atas "
            "(generate() + graph recompilation di XLA). Temuan ini VALID untuk "
            "dicatat sebagai 'TPU belum bisa dipakai untuk Rex-Omni tanpa "
            "modifikasi lebih lanjut' di .agent/MEMORY.md / .agent/HANDOFF.md."
        )
    raise

infer_time_ms = (time.time() - t0) * 1000
predictions = results[0]["extracted_predictions"]

print(f"Inference time: {infer_time_ms:.1f} ms")
print("Hasil deteksi:", predictions)

# ---------------------------------------------------------------------------
section("RINGKASAN BASELINE (catat angka ini di .agent/PROGRESS.md / .agent/HANDOFF.md)")
# ---------------------------------------------------------------------------
print(f"accelerator       = {accel}")
print(f"load_time_s       = {load_time_s:.2f}")
print(f"mem_after_load_gb = {mem_after_load_gb}")
print(f"infer_time_ms     = {infer_time_ms:.2f}")
print(f"num_detections    = {sum(len(v) for v in predictions.values())}")
print("\nBASELINE SELESAI.")
