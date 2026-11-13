"""GUI web sederhana untuk deteksi person di Jetson (tanpa dependensi tambahan).

Pengguna mengunggah gambar lewat halaman web, server menjalankan deteksi lewat
llama-server, lalu menampilkan gambar dengan kotak hasil deteksi.

Karena inferensi di CPU bisa memakan beberapa menit, pekerjaan berjalan di
background. Halaman akan memeriksa status secara berkala.

Prasyarat: llama-server berjalan di 127.0.0.1:8080 (scripts/jetson/serve_llama.sh).

Pakai:
  .venv/bin/python scripts/jetson/gui_detect.py --port 8000
Lalu buka http://127.0.0.1:8000 di Jetson, atau http://<IP-Jetson>:8000 dari perangkat
lain di jaringan yang sama.

Tidak ada autentikasi. Jalankan hanya di jaringan lokal yang tepercaya.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, unquote

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from vlm_client import VLMClient, smart_resize  # noqa: E402
from detect_person import PROMPT, load_parser, DEFAULT_REX  # noqa: E402

UPLOAD_DIR = Path.home() / "deploy" / "gui_uploads"
MAX_BYTES = 15 * 1024 * 1024
JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
PARSER = None
CLIENT = None

PAGE = """<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Deteksi Person - Jetson</title>
<style>
 body{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#111;color:#eee}
 h1{font-size:20px;margin:0 0 12px}
 .box{background:#1c1c1c;border-radius:8px;padding:12px;margin-bottom:12px}
 button{background:#2d7ff9;color:#fff;border:0;border-radius:6px;padding:10px 16px;font-size:15px}
 button:disabled{background:#555}
 #status{margin-top:10px;white-space:pre-wrap;font-size:14px}
 img{max-width:100%;border-radius:6px;margin-top:10px}
 .muted{color:#aaa;font-size:13px}
</style></head>
<body>
<h1>Deteksi person (model tuned, Jetson Nano)</h1>
<div class="box">
 <input type="file" id="file" accept="image/*">
 <button id="go" disabled>Deteksi</button>
 <div class="muted">Inferensi di CPU bisa memakan beberapa menit per gambar.</div>
 <div id="status"></div>
 <div id="out"></div>
</div>
<script>
const file = document.getElementById('file');
const go = document.getElementById('go');
const status = document.getElementById('status');
const out = document.getElementById('out');
file.onchange = () => { go.disabled = !file.files.length; out.innerHTML=''; status.textContent=''; };
go.onclick = async () => {
  const f = file.files[0];
  go.disabled = true; out.innerHTML = ''; status.textContent = 'Mengunggah...';
  const r = await fetch('/api/detect?name=' + encodeURIComponent(f.name), {
    method: 'POST', headers: {'Content-Type': f.type || 'application/octet-stream'}, body: f});
  const j = await r.json();
  if (!r.ok) { status.textContent = 'Gagal: ' + (j.error || r.status); go.disabled = false; return; }
  poll(j.job);
};
async function poll(id) {
  const t0 = Date.now();
  const timer = setInterval(async () => {
    const r = await fetch('/api/job/' + id); const j = await r.json();
    const secs = Math.round((Date.now() - t0) / 1000);
    if (j.state === 'running') { status.textContent = 'Sedang memproses... ' + secs + ' s'; return; }
    clearInterval(timer); go.disabled = false;
    if (j.state === 'error') { status.textContent = 'Gagal: ' + j.error; return; }
    status.textContent = 'Jumlah person terdeteksi: ' + j.count + '\\nLatensi: ' + j.latency_s + ' s';
    out.innerHTML = '<img src="/result/' + id + '.jpg?t=' + Date.now() + '">';
  }, 3000);
}
</script>
</body></html>
"""


def run_job(job_id: str, src: Path) -> None:
    t0 = time.time()
    try:
        img = Image.open(src).convert("RGB")
        rh, rw = smart_resize(img.size[1], img.size[0])
        text = CLIENT.ask(img, PROMPT)
        parsed = PARSER.parse_prediction(text, rw, rh, "detection") if text else {}
        sx, sy = img.size[0] / rw, img.size[1] / rh
        boxes = []
        for p in parsed.get("person", []):
            if p.get("type") == "box" and len(p.get("coords", [])) == 4:
                x0, y0, x1, y1 = p["coords"]
                boxes.append((x0 * sx, y0 * sy, x1 * sx, y1 * sy))
        draw = ImageDraw.Draw(img)
        for x0, y0, x1, y1 in boxes:
            draw.rectangle([x0, y0, x1, y1], outline=(0, 200, 0), width=3)
        out = UPLOAD_DIR / f"{job_id}.jpg"
        img.save(out, quality=90)
        update = {"state": "done", "count": len(boxes), "latency_s": round(time.time() - t0, 1)}
    except Exception as e:  # noqa: BLE001 -- galat ditampilkan ke pengguna, server tetap hidup
        update = {"state": "error", "error": f"{type(e).__name__}: {e}"}
    with JOBS_LOCK:
        JOBS[job_id].update(update)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json")

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        if path == "/":
            return self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        if path.startswith("/api/job/"):
            job_id = unquote(path.rsplit("/", 1)[-1])
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            if not job:
                return self._json(404, {"error": "job tidak ditemukan"})
            return self._json(200, job)
        if path.startswith("/result/") and path.endswith(".jpg"):
            job_id = path[len("/result/"):-len(".jpg")]
            f = UPLOAD_DIR / f"{job_id}.jpg"
            if not f.exists() or not f.name.replace("-", "").isalnum():
                return self._json(404, {"error": "hasil tidak ada"})
            return self._send(200, f.read_bytes(), "image/jpeg")
        return self._json(404, {"error": "tidak ditemukan"})

    def do_POST(self):  # noqa: N802
        if urlparse(self.path).path != "/api/detect":
            return self._json(404, {"error": "tidak ditemukan"})
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BYTES:
            return self._json(400, {"error": f"ukuran harus 1 byte sampai {MAX_BYTES // (1024 * 1024)} MB"})
        ctype = self.headers.get("Content-Type", "")
        if not ctype.startswith("image/"):
            return self._json(400, {"error": "berkas harus gambar"})
        body = self.rfile.read(length)
        job_id = uuid.uuid4().hex
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        src = UPLOAD_DIR / f"{job_id}_src"
        src.write_bytes(body)
        try:
            Image.open(src).verify()
        except Exception:  # noqa: BLE001
            src.unlink(missing_ok=True)
            return self._json(400, {"error": "gambar tidak bisa dibaca"})
        with JOBS_LOCK:
            JOBS[job_id] = {"state": "running"}
        threading.Thread(target=run_job, args=(job_id, src), daemon=True).start()
        return self._json(202, {"job": job_id})

    def log_message(self, fmt, *args):  # ringkas, tanpa log per request
        return


def main() -> int:
    global PARSER, CLIENT
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--server", default="http://127.0.0.1:8080")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--rex-dir", default=str(DEFAULT_REX))
    a = ap.parse_args()

    PARSER = load_parser(Path(a.rex_dir).expanduser())
    CLIENT = VLMClient(base_url=a.server, max_tokens=a.max_tokens, timeout_s=a.timeout)
    if not CLIENT.health():
        print("peringatan: llama-server belum siap. Jalankan scripts/jetson/serve_llama.sh.", file=sys.stderr)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    httpd = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"GUI berjalan di http://{a.host}:{a.port} (buka dari Jetson: http://127.0.0.1:{a.port})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
