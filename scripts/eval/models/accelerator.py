"""
Deteksi accelerator (GPU -> TPU -> CPU), dipakai oleh SEMUA adapter model
berbasis transformers (Rex-Omni, Qwen2.5-VL, LocateAnything, InternVL2-2B).
Dipisah ke modul sendiri supaya tidak duplikat logic yang sama di 4 file
berbeda -- kalau ada bugfix di sini (seperti 2 bugfix nyata yang sudah kejadian
di eksperimen TPU pertama, lihat .agent/HANDOFF.md 2026-08-20), otomatis kepakai
semua adapter tanpa perlu sinkronisasi manual.
"""

from __future__ import annotations

from typing import Any


def detect_accelerator() -> tuple[str, Any]:
    """Return (accel_type, xla_device_or_none). accel_type: 'cuda' | 'tpu' | 'cpu'."""
    import torch

    if torch.cuda.is_available():
        return "cuda", None
    try:
        import torch_xla.core.xla_model as xm

        return "tpu", xm.xla_device()
    except ImportError:
        return "cpu", None


def device_map_for(accel: str, xla_device: Any) -> str | dict:
    """device_map kwarg standar HuggingFace `from_pretrained()` untuk accelerator
    yang terdeteksi. Dipakai sama di semua adapter -- lihat catatan attn_implementation
    di rex_omni.py soal kenapa TPU perlu device_map eksplisit (bukan 'auto')."""
    if accel == "cuda":
        return "auto"
    if accel == "tpu":
        return {"": xla_device}
    return {"": "cpu"}
