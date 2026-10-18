"""
Adapter Rex-Omni-3B dalam format GGUF (Fase B) lewat `llama-server` (llama.cpp).  [dibuat 2026-10-06]

KENAPA adapter, bukan `scripts/gguf/eval_quantized.py`: alur lama itu (a) memakai prompt buatan sendiri, bukan prompt Rex-Omni,
(b) meneruskan `clip_model_path` langsung ke `Llama(...)` (llama-cpp-python butuh chat handler multimodal -> gambar bisa diabaikan
TANPA galat), (c) hanya Detection, (d) tanpa batas 1 MP, (e) tidak merender token koordinat (bertipe CONTROL di GGUF).
Adapter ini membuat Fase B memakai harness Fase A yang sama (run_eval.run: sampel, pencocokan, metrik, checkpoint) dan hanya
mengganti MESIN generasi: HF Transformers -> llama-server. Prompt, system prompt, penguraian keluaran, dan keempat tugas
(detection/pointing/visual_prompting/ocr) dipakai ulang dari `RexOmniWrapper` (tidak ditulis ulang -> tidak bisa menyimpang).

Kesetaraan yang dijaga:
  - ukuran gambar: `smart_resize(h, w, 28, min/max_pixels)` sama dgn wrapper; gambar di-resize di sini (BICUBIC, PNG lossless)
    sehingga resize internal llama.cpp menjadi identitas (dimensi kelipatan 28)
  - system prompt "You are a helpful assistant" dikirim eksplisit; template chat dari metadata GGUF (asal tokenizer_config HF)
  - dekode greedy: temperature 0, top_k 1, repeat_penalty 1,05 atas seluruh konteks (HF: atas seluruh input_ids), max_tokens 4096
  - token khusus DIRENDER (`--special`) -- parser Rex-Omni bergantung pada <|object_ref_start|>/<|box_start|>/<k>
Perbedaan yang TIDAK bisa dihapus (dilaporkan sbg keterbatasan): aritmetika llama.cpp (GGML) vs PyTorch, dan encoder visual
dijalankan oleh mtmd. Kesetaraannya diukur (uji paritas thd keluaran HF Fase A), bukan diasumsikan.

Pakai lewat run_eval:  python scripts/eval/run_eval.py --model rex-omni-gguf --adapter /path/model-q4_km.gguf ...
  env: REX_GGUF_MMPROJ (default <folder gguf>/mmproj-f16.gguf), LLAMA_SERVER_BIN, LLAMA_SERVER_URL (pakai server yang sudah jalan),
       LLAMA_SERVER_THREADS, LLAMA_SERVER_NGL (lapisan di GPU), LLAMA_SERVER_CTX
"""

from __future__ import annotations

import base64
import io
import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

from .rex_omni import RexOmniAdapter, _ensure_installed

SYSTEM_PROMPT = "You are a helpful assistant"                      # RexOmniWrapper default
MIN_PIXELS, MAX_PIXELS = 16 * 28 * 28, 2560 * 28 * 28              # RexOmniWrapper default
MAX_TOKENS = 4096


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def hw_diag() -> str:
    """[2026-10-18] Cuplikan VRAM/RAM/disk utk DITEMPEL di pesan crash server.
    Run #2: 12 skenario crash SIGABRT (clip_init/pre_decode) tanpa satu pun jejak
    memori di log -- post-mortem mustahil, jadi konteks dibawa saat error terjadi."""
    import shutil
    out = []
    for cmd in (["nvidia-smi", "--query-gpu=memory.used,memory.free,utilization.gpu",
                 "--format=csv,noheader"],
                ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader"]):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
            out.append((r.stdout.strip() or "-").replace("\n", ";"))
        except Exception as ex:
            out.append(f"n/a({type(ex).__name__})")
    try:
        for line in open("/proc/meminfo"):
            if line.startswith(("MemAvailable", "MemFree")):
                out.append(line.strip())
    except OSError:
        pass
    try:
        out.append(f"tmp_free={shutil.disk_usage('/tmp').free / 1e9:.1f}GB")
    except Exception:
        pass
    return " | ".join(out)


class LlamaServer:
    """Proses `llama-server` + klien HTTP minimal (tanpa dependensi tambahan)."""

    def __init__(self, bin_path: str, gguf: str, mmproj: str, ctx: int = 8192, threads: int = 4, ngl: int = 0,
                 log_path: str = "/tmp/llama_server.log"):
        self.bin_path, self.gguf, self.mmproj = bin_path, gguf, mmproj
        self.ctx, self.threads, self.ngl, self.log_path = ctx, threads, ngl, log_path
        self.port = _free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._proc: subprocess.Popen | None = None

    def start(self, timeout_s: float = 900.0) -> None:
        cmd = [self.bin_path, "-m", self.gguf, "--mmproj", self.mmproj, "-c", str(self.ctx), "-t", str(self.threads),
               "-ngl", str(self.ngl), "--host", "127.0.0.1", "--port", str(self.port), "--special", "-np", "1"]
        print(f"[rex-omni-gguf] $ {' '.join(cmd)}", flush=True)
        # [2026-10-18] start pertama per objek truncate log; start ulang (restart di
        # tengah skenario) APPEND supaya crash sebelumnya tak hilang. Tail 80 baris /
        # 8000 char (dulu 12/900: pesan error SEBELUM backtrace -- 'terminate...',
        # 'out of memory' -- terpotong, sisa backtrace saja).
        mode = "a" if getattr(self, "_started_once", False) else "w"
        self._started_once = True
        self._log = open(self.log_path, mode)
        if mode == "a":
            self._log.write(f"\n===== restart {time.strftime('%H:%M:%S')} =====\n")
            self._log.flush()
        self._proc = subprocess.Popen(cmd, stdout=self._log, stderr=subprocess.STDOUT)
        t0 = time.time()
        while time.time() - t0 < timeout_s:
            if self._proc.poll() is not None:
                raise RuntimeError(f"llama-server berhenti (kode {self._proc.returncode}); "
                                   f"log: {self.tail_log()} || hw: {hw_diag()}")
            try:
                with urllib.request.urlopen(f"{self.base_url}/health", timeout=5) as r:
                    if r.status == 200:
                        print(f"[rex-omni-gguf] llama-server siap ({time.time() - t0:.0f} s)", flush=True)
                        return
            except (urllib.error.URLError, ConnectionError, OSError):
                pass
            time.sleep(2)
        self.stop()
        raise TimeoutError(f"llama-server tidak siap dalam {timeout_s:.0f} s; "
                           f"log: {self.tail_log()} || hw: {hw_diag()}")

    def tail_log(self, n: int = 80) -> str:
        try:
            return " | ".join(Path(self.log_path).read_text(errors="replace").splitlines()[-n:])[-8000:]
        except OSError:
            return "(log tak terbaca)"

    def alive(self) -> bool:
        return self._proc is None or self._proc.poll() is None

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None


def post_json(url: str, payload: dict, timeout_s: float = 3600.0) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        # [2026-10-18] Insiden run B1-B24: SEMUA request 400 tapi body server
        # hilang (urllib tak menyertakannya) -> susah diagnosis. Baca body utk
        # pesan galat (llama-server mengirim {"error": {"message": ...}}).
        body = e.read().decode("utf-8", "replace")[:600]
        raise RuntimeError(f"HTTP {e.code} dari llama-server: {body}") from None


class RexOmniGGUFAdapter(RexOmniAdapter):
    """RexOmniAdapter yang mesin generasinya llama-server. Semua predict_* diwarisi (prompt+parser Rex-Omni resmi)."""

    def __init__(self, adapter_path: str | None = None, mmproj_path: str | None = None):
        super().__init__()
        self.gguf_path = adapter_path or os.environ.get("REX_GGUF_PATH", "")
        stem = Path(self.gguf_path).stem                                   # model-q4_km -> q4_km
        self.level = stem.split("model-", 1)[-1] if stem.startswith("model-") else (stem or "gguf")
        self.name = f"rex-omni-3b-gguf-{self.level}"
        self.mmproj_path = mmproj_path or os.environ.get("REX_GGUF_MMPROJ") or str(Path(self.gguf_path).parent / "mmproj-f16.gguf")
        self._server: LlamaServer | None = None
        self._restarts = 0
        self.base_url = os.environ.get("LLAMA_SERVER_URL", "")
        self.accelerator = "llama.cpp"

    # ── siklus hidup ──
    def load(self) -> None:
        if not self.base_url:
            for p, what in ((self.gguf_path, "GGUF"), (self.mmproj_path, "mmproj")):
                if not p or not os.path.exists(p):
                    raise FileNotFoundError(f"{what} tidak ditemukan: {p!r} (model tanpa mmproj tak bisa membaca gambar)")
            bin_path = os.environ.get("LLAMA_SERVER_BIN", "/tmp/llama.cpp/build/bin/llama-server")
            self._server = LlamaServer(bin_path, self.gguf_path, self.mmproj_path,
                                       ctx=int(os.environ.get("LLAMA_SERVER_CTX", "8192")),
                                       threads=int(os.environ.get("LLAMA_SERVER_THREADS", "4")),
                                       ngl=int(os.environ.get("LLAMA_SERVER_NGL", "0")))
            try:
                self._server.start()
            except RuntimeError:
                # [2026-10-18] Coba sekali lagi setelah jeda -- crash saat load bisa
                # bersifat transien (proses lama belum melepas VRAM). Bila persisten,
                # raise ke-2 membawa log panjang + hw_diag (krn log APPEND).
                print("[rex-omni-gguf] start gagal -- tunggu 15 dtk lalu coba sekali lagi", flush=True)
                time.sleep(15)
                self._server.stop()
                self._server.start()
            self.base_url = self._server.base_url
        self._wrapper = self._make_wrapper()

    def unload(self) -> None:
        if self._server:
            self._server.stop()
        self._server = None
        self._wrapper = None

    def _make_wrapper(self):
        """RexOmniWrapper TANPA memuat bobot HF: hanya atribut + metode prompt/parser; generasi diganti ke llama-server."""
        try:
            from rex_omni import RexOmniWrapper
        except ImportError:                                           # kernel baru: clone + pip install repo Rex-Omni (parser/tasks)
            _ensure_installed()
            from rex_omni import RexOmniWrapper

        w = RexOmniWrapper.__new__(RexOmniWrapper)
        w.model_path, w.backend, w.model_type = self.gguf_path or self.base_url, "transformers", "transformers"
        w.system_prompt, w.min_pixels, w.max_pixels = SYSTEM_PROMPT, MIN_PIXELS, MAX_PIXELS
        w.max_tokens, w.temperature, w.top_p, w.top_k, w.repetition_penalty = MAX_TOKENS, 0.0, 0.8, 1, 1.05
        w.skip_special_tokens, w.stop, w.quantization = False, ["<|im_end|>"], None
        w._generate_transformers_batch = self._generate_batch            # menimpa metode kelas pada instans ini
        w._generate_transformers = lambda messages: (lambda o, i: (o[0], i[0]))(
            *self._generate_batch([messages], [messages[1]["content"][0]["image"]]))
        return w

    # ── generasi ──
    def request_payload(self, messages: list[dict], image: Image.Image) -> tuple[dict, tuple[int, int]]:
        """Pesan wrapper (system + user[image,text]) -> payload OpenAI chat utk llama-server. Mengembalikan (payload, (rw, rh))."""
        from qwen_vl_utils import smart_resize

        w, h = image.size
        rh, rw = smart_resize(h, w, 28, min_pixels=MIN_PIXELS, max_pixels=MAX_PIXELS)
        buf = io.BytesIO()
        image.convert("RGB").resize((rw, rh), Image.BICUBIC).save(buf, format="PNG")
        uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        text = next(c["text"] for c in messages[1]["content"] if c.get("type") == "text")
        # [2026-10-18] repeat_last_n: -1 (seluruh konteks, gaya lama llama.cpp)
        # DITOLAK server sejak skema strict: hard limit 0..INT32_MAX (server-schema.cpp)
        # -> SEMUA request kena HTTP 400 pada run B1-B24. Ganti dgn ukuran konteks
        # (8192 = cakup penuh prompt+generasi = kesetaraan HF repetition_penalty).
        repeat_last_n = int(os.environ.get("LLAMA_SERVER_CTX", "8192"))
        payload = {
            "messages": [{"role": "system", "content": messages[0]["content"]},
                         {"role": "user", "content": [{"type": "image_url", "image_url": {"url": uri}},
                                                      {"type": "text", "text": text}]}],
            "max_tokens": MAX_TOKENS, "temperature": 0.0, "top_k": 1, "top_p": 1.0,
            "repeat_penalty": 1.05, "repeat_last_n": repeat_last_n, "seed": 42, "stream": False,
        }
        return payload, (rw, rh)

    def _generate_batch(self, batch_messages: list[list[dict]], batch_images: list[Image.Image]) -> tuple[list[str], list[dict]]:
        if self._server is not None and not self._server.alive():
            # [2026-10-18] Run #2: server crash di tengah skenario -> SEMUA sisa sampel
            # load_error (B13-B15: 197/200). Restart dulu (maks LLAMA_SERVER_MAX_RESTART);
            # bila mati lagi -> angkat dgn log+hw utk diagnosis.
            max_restart = int(os.environ.get("LLAMA_SERVER_MAX_RESTART", "2"))
            if self._restarts >= max_restart:
                raise RuntimeError(f"llama-server mati (habis {max_restart} restart); "
                                   f"log: {self._server.tail_log()} || hw: {hw_diag()}")
            self._restarts += 1
            print(f"[rex-omni-gguf] ⚠️ llama-server mati -- restart #{self._restarts}: "
                  f"{self._server.tail_log()[-500:]}", flush=True)
            self._server.stop()
            self._server.start()
        outs, infos = [], []
        for messages, image in zip(batch_messages, batch_images):
            payload, _ = self.request_payload(messages, image)
            t0 = time.time()
            try:
                res = post_json(f"{self.base_url}/v1/chat/completions", payload)
            except Exception as e:
                if self._server is not None and not self._server.alive():
                    # Server mati tepat saat request -> pesan error asli ada di LOG
                    # server (urllib hanya dpt RemoteDisconnected polos).
                    raise RuntimeError(f"llama-server mati saat request ({type(e).__name__}: {e}); "
                                       f"log: {self._server.tail_log()} || hw: {hw_diag()}") from None
                raise
            dt = time.time() - t0
            choice = res["choices"][0]
            if choice.get("finish_reason") == "length":
                print("[rex-omni-gguf] ⚠️  keluaran terpotong max_tokens", flush=True)
            usage = res.get("usage", {})
            outs.append(choice["message"]["content"] or "")
            infos.append({"num_output_tokens": usage.get("completion_tokens"), "num_prompt_tokens": usage.get("prompt_tokens"),
                          "generation_time": dt,
                          "tokens_per_second": (usage.get("completion_tokens") or 0) / dt if dt > 0 else 0})
        return outs, infos
