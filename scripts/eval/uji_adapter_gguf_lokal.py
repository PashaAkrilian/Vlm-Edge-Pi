"""Uji lokal (CPU, TANPA GGUF/llama.cpp) adaptor Rex-Omni GGUF dengan server llama.cpp PALSU.  [2026-10-06]

Yang dibuktikan:
  1. pesan ke server: system prompt Rex-Omni, teks prompt == prompt latih scripts/tuning (Detection), gambar PNG ber-ukuran
     `smart_resize` (kelipatan 28) -- bukan ukuran asli
  2. keluaran mentah server (format token Rex-Omni) diurai oleh parser RESMI Rex-Omni menjadi kotak piksel absolut yang SAMA
     dgn yang dihitung langsung oleh parser
  3. tugas lain (pointing) ikut berfungsi lewat wrapper yang sama (prompt+parser diwarisi)
  4. server mengembalikan galat HTTP -> galat DITERUSKAN (bukan diam-diam kotak kosong)
  5. nama model & penurunan level dari nama berkas; berkas GGUF/mmproj hilang -> gagal keras
  6. run_eval.build_model("rex-omni-gguf", adapter=...) membuat adaptor yang benar
Jalankan: python scripts/eval/uji_adapter_gguf_lokal.py   (butuh torch, transformers, qwen_vl_utils, Pillow, repo Rex-Omni)
"""
import base64
import io
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/eval"))
sys.path.insert(0, str(REPO / "scripts/tuning"))
src = Path(os.environ.get("REX_OMNI_SRC", Path.home() / ".cache/vlm-edge/Rex-Omni-src"))
sys.path.insert(0, str(src))

from PIL import Image  # noqa: E402

fails: list[str] = []


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if not cond and detail else ""))
    if not cond:
        fails.append(name)


STATE = {"payloads": [], "reply": "", "status": 200}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"status":"ok"}')

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        STATE["payloads"].append(body)
        if STATE["status"] != 200:
            self.send_response(STATE["status"])
            self.end_headers()
            self.wfile.write(b'{"error":"gagal disimulasikan"}')
            return
        out = {"choices": [{"message": {"content": STATE["reply"]}, "finish_reason": "stop"}],
               "usage": {"completion_tokens": 20, "prompt_tokens": 300}}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(out).encode())


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["LLAMA_SERVER_URL"] = f"http://127.0.0.1:{srv.server_address[1]}"

from models.rex_omni_gguf import RexOmniGGUFAdapter  # noqa: E402
import qlora_finetune as q  # noqa: E402
from qwen_vl_utils import smart_resize  # noqa: E402
from rex_omni.parser import parse_prediction  # noqa: E402

print("== nama & penurunan level ==")
a = RexOmniGGUFAdapter(adapter_path="/x/y/model-q4_km.gguf")
check("nama model dari berkas", a.name == "rex-omni-3b-gguf-q4_km", a.name)
check("mmproj bawaan = mmproj-f16.gguf di folder yang sama", a.mmproj_path == "/x/y/mmproj-f16.gguf", a.mmproj_path)

print("\n== deteksi lewat server palsu ==")
W, Hh = 640, 480
img = Image.new("RGB", (W, Hh), (120, 130, 140))
STATE["reply"] = ("<|object_ref_start|>cat<|object_ref_end|><|box_start|><100><200><500><600>,<650><100><900><400><|box_end|>"
                  "<|im_end|>")
a.load()
out = a.predict_detection(img, ["cat"])
exp = parse_prediction(text=STATE["reply"], w=W, h=Hh, task_type="detection")
exp_boxes = [tuple(p["coords"]) for p in exp.get("cat", []) if p.get("type") == "box"]
got = out["boxes"].get("cat", [])
check("2 kotak terurai dari keluaran mentah", len(got) == 2 and len(exp_boxes) == 2, f"{got} vs {exp_boxes}")
check("kotak == hasil parser resmi Rex-Omni (piksel absolut)", [tuple(map(float, b)) for b in got] == [tuple(map(float, b)) for b in exp_boxes], f"{got} vs {exp_boxes}")
check("raw_output diteruskan apa adanya (token khusus utuh)", out["raw_output"] == STATE["reply"])

pl = STATE["payloads"][-1]
check("system prompt = 'You are a helpful assistant'", pl["messages"][0] == {"role": "system", "content": "You are a helpful assistant"})
user = pl["messages"][1]["content"]
txt = next(c["text"] for c in user if c["type"] == "text")
check("teks prompt == prompt latih scripts/tuning (Detection)", txt == q.PROMPT_DETECTION.format(categories="cat"), txt)
uri = next(c["image_url"]["url"] for c in user if c["type"] == "image_url")
png = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
rh, rw = smart_resize(Hh, W, 28, min_pixels=16 * 28 * 28, max_pixels=2560 * 28 * 28)
check(f"gambar dikirim berukuran smart_resize {rw}x{rh} (kelipatan 28), bukan {W}x{Hh}", png.size == (rw, rh) and rw % 28 == 0 and rh % 28 == 0, str(png.size))
check("PNG lossless (bukan JPEG)", uri.startswith("data:image/png;base64,"))
check("dekode greedy: temperature 0, top_k 1, repeat_penalty 1,05 atas seluruh konteks, max_tokens 4096",
      pl["temperature"] == 0.0 and pl["top_k"] == 1 and pl["repeat_penalty"] == 1.05 and pl["repeat_last_n"] == -1 and pl["max_tokens"] == 4096)

print("\n== pointing lewat wrapper yang sama ==")
STATE["reply"] = "<|object_ref_start|>cat<|object_ref_end|><|box_start|><500><500><|box_end|><|im_end|>"   # titik = 2 koordinat dlm pembungkus box (parser resmi)
pt = a.predict_pointing(img, ["cat"])
pts = pt.get("points", {}).get("cat", [])
check("titik terurai (1 titik di tengah)", len(pts) == 1 and abs(pts[0][0] - W * 500 / 999) < 2 and abs(pts[0][1] - Hh * 500 / 999) < 2, str(pt)[:200])
check("prompt pointing berbeda dari deteksi (diwarisi dari wrapper)", "Point to" in STATE["payloads"][-1]["messages"][1]["content"][1]["text"])

print("\n== galat server diteruskan ==")
STATE["status"] = 500
try:
    a.predict_detection(img, ["cat"])
    check("HTTP 500 -> galat dilempar (bukan kotak kosong diam-diam)", False, "tidak melempar")
except Exception as e:
    check("HTTP 500 -> galat dilempar (bukan kotak kosong diam-diam)", "500" in str(e) or "HTTP" in type(e).__name__ or "URL" in type(e).__name__, f"{type(e).__name__}: {e}")
STATE["status"] = 200

print("\n== berkas hilang & registri ==")
del os.environ["LLAMA_SERVER_URL"]
try:
    RexOmniGGUFAdapter(adapter_path="/tidak/ada/model-q4_km.gguf").load()
    check("GGUF/mmproj hilang -> gagal keras", False)
except FileNotFoundError as e:
    check("GGUF/mmproj hilang -> gagal keras", "tidak ditemukan" in str(e))
import run_eval  # noqa: E402

m = run_eval.build_model("rex-omni-gguf", False, "/x/model-q8_0.gguf")
check("run_eval.build_model('rex-omni-gguf', adapter=...) -> adaptor GGUF dgn level q8_0",
      isinstance(m, RexOmniGGUFAdapter) and m.level == "q8_0", getattr(m, "name", "?"))

srv.shutdown()
print("\nHASIL:", "SEMUA LULUS" if not fails else f"{len(fails)} GAGAL: {fails}")
sys.exit(1 if fails else 0)
