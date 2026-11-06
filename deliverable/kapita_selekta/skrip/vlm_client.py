"""Klien HTTP untuk llama-server (llama.cpp) di Jetson Nano.

Hanya memakai stdlib dan Pillow, tanpa torch/transformers, supaya bisa
berjalan di Python 3.8 (JetPack R32). Dipakai oleh node ROS 2
(`ros2_vlm_node.py`) dan bisa dipakai langsung untuk uji asap.

Catatan: prompt sistem dan parser keluaran Rex-Omni TIDAK disalin di sini.
Keluaran berupa teks mentah. Paritas dengan jalur evaluasi
(`scripts/eval/models/rex_omni_gguf.py`) belum diverifikasi.
"""
from __future__ import annotations

import base64
import io
import json
import urllib.request
from typing import Optional, Tuple

from PIL import Image

# Sama dengan batas di rex_omni_gguf.py (RexOmniWrapper default).
MIN_PIXELS = 16 * 28 * 28
MAX_PIXELS = 2560 * 28 * 28
FACTOR = 28


def smart_resize(height: int, width: int) -> Tuple[int, int]:
    """Bulatkan ke kelipatan 28 dan jaga jumlah piksel di dalam [MIN, MAX].

    Aritmetika yang sama dengan qwen_vl_utils.smart_resize, tanpa dependensinya.
    """
    h = max(FACTOR, round(height / FACTOR) * FACTOR)
    w = max(FACTOR, round(width / FACTOR) * FACTOR)
    if h * w > MAX_PIXELS:
        scale = (height * width / MAX_PIXELS) ** 0.5
        h = max(FACTOR, int(height / scale // FACTOR) * FACTOR)
        w = max(FACTOR, int(width / scale // FACTOR) * FACTOR)
    elif h * w < MIN_PIXELS:
        scale = (MIN_PIXELS / (height * width)) ** 0.5
        h = int(round(height * scale / FACTOR) * FACTOR)
        w = int(round(width * scale / FACTOR) * FACTOR)
    return h, w


class VLMClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8080", timeout_s: float = 600.0,
                 max_tokens: int = 512, extra: Optional[dict] = None):
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.max_tokens = max_tokens
        self.extra = extra or {}      # bidang tambahan payload, mis. {"repeat_penalty": 1.1}
        self.last_meta = None         # {"prompt_tokens", "completion_tokens", "finish_reason"} dari jawaban terakhir

    def health(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.base_url}/health", timeout=5) as r:
                return r.status == 200
        except Exception:
            return False

    def ask(self, image: Image.Image, prompt: str, system: str = "You are a helpful assistant.") -> str:
        """Kirim satu gambar + teks, kembalikan teks jawaban model."""
        rh, rw = smart_resize(image.size[1], image.size[0])
        buf = io.BytesIO()
        image.convert("RGB").resize((rw, rh), Image.BICUBIC).save(buf, format="PNG")
        uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        payload = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": uri}},
                    {"type": "text", "text": prompt},
                ]},
            ],
            "max_tokens": self.max_tokens,
            "temperature": 0.0,
            "top_k": 1,
            "top_p": 1.0,
            "seed": 42,
            "stream": False,
        }
        payload.update(self.extra)
        req = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
            body = json.loads(r.read().decode())
        u = body.get("usage") or {}
        self.last_meta = {"prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
                          "finish_reason": body["choices"][0].get("finish_reason")}
        return body["choices"][0]["message"]["content"]
