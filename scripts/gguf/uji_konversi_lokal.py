"""Uji lokal (CPU, tanpa build/konversi bobot) utk scripts/gguf/convert.py -- regresi 3 cacat Fase B (audit 2026-10-06).

Yang dibuktikan:
  1. perintah konversi FP16 memakai PELUNCUR tokenizer lambat + konverter llama.cpp (bukan konverter polos)
  2. kuantisasi memakai biner `llama-quantize` dgn nama tipe yang benar
  3. mmproj SELALU dikonversi (`--mmproj`), level f16/q8_0 -> nama berkas & --outtype benar, dan GAGAL KERAS bila _run gagal
  4. verify_gguf_vocab: lolos utk vocab benar; GAGAL utk koordinat bergeser, token khusus salah, dan ukuran vocab salah
  5. (bila llama.cpp + berkas tokenizer Rex-Omni ada) konverter NYATA lewat peluncur menghasilkan vocab yang lolos verifikasi
Jalankan: python scripts/gguf/uji_konversi_lokal.py   (butuh numpy + paket `gguf`; LLAMA_CPP_DIR=<clone llama.cpp> utk uji 4-5)
"""
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/gguf"))

CLONE = Path(os.environ.get("LLAMA_CPP_DIR", Path.home() / ".cache/vlm-edge/llama.cpp-src"))
os.environ["LLAMA_CPP_DIR"] = str(CLONE)
sys.path.insert(0, str(CLONE / "gguf-py"))

import convert as c  # noqa: E402

fails: list[str] = []


def check(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" -- {detail}" if not cond and detail else ""))
    if not cond:
        fails.append(name)


# ── 1-3: perintah yang dibangun ──────────────────────────────────────────────────
print("== perintah konversi (mock _run) ==")
cmds: list[str] = []
tmp = Path(tempfile.mkdtemp(prefix="uji_konversi_"))


def fake_run(cmd, cwd=None):
    cmds.append(cmd)
    for tok in cmd.split():                       # tiru keluaran: buat berkas pada --outfile / argumen terakhir kuantisasi
        pass
    out = None
    parts = shlex.split(cmd)
    if "--outfile" in parts:
        out = parts[parts.index("--outfile") + 1]
    elif "llama-quantize" in cmd:
        out = parts[2]
    if out:
        Path(out).write_bytes(b"x")
    return subprocess.CompletedProcess(cmd, 0)


c._run = fake_run
c.verify_gguf_vocab = lambda p: None              # vocab diuji terpisah di bawah

fp16 = c.convert_to_gguf_fp16("/model", str(tmp))
check("FP16: memakai peluncur tokenizer lambat", "convert_slow_tokenizer.py" in cmds[0], cmds[0])
check("FP16: memanggil convert_hf_to_gguf.py llama.cpp", "convert_hf_to_gguf.py" in cmds[0] and "--outtype f16" in cmds[0])
check("FP16: argumen pertama setelah python = peluncur (bukan konverter polos)",
      shlex.split(cmds[0])[1].endswith("convert_slow_tokenizer.py") and shlex.split(cmds[0])[2].endswith("convert_hf_to_gguf.py"), cmds[0])

q = c.quantize_gguf(fp16, str(tmp), "q4_km")
check("kuantisasi: biner llama-quantize (bukan 'quantize')", shlex.split(cmds[-1])[0].endswith("/build/bin/llama-quantize"), cmds[-1])
check("kuantisasi: tipe Q4_K_M & berkas model-q4_km.gguf", cmds[-1].endswith("Q4_K_M") and q.endswith("model-q4_km.gguf"), cmds[-1])
check("kuantisasi fp16 = tanpa perintah baru", c.quantize_gguf(fp16, str(tmp), "fp16") == fp16 and len(cmds) == 2)

m16 = c.convert_mmproj("/model", str(tmp))
check("mmproj f16: --mmproj + --outtype f16 + mmproj-f16.gguf", "--mmproj" in cmds[-1] and "--outtype f16" in cmds[-1]
      and m16.endswith("mmproj-f16.gguf"), cmds[-1])
m8 = c.convert_mmproj("/model", str(tmp), "q8_0")
check("mmproj q8_0 (B29-B32): --outtype q8_0 + mmproj-q8_0.gguf", "--outtype q8_0" in cmds[-1] and m8.endswith("mmproj-q8_0.gguf"))
check("mmproj tidak lagi bergantung pada berkas '*mmproj*' di folder HF (selalu dikonversi)",
      sum("--mmproj" in x for x in cmds) == 2)


def boom(cmd, cwd=None):
    raise subprocess.CalledProcessError(1, cmd)


c._run = boom
try:
    c.convert_mmproj("/model", str(tmp / "baru"), "f16")
    check("mmproj gagal -> GAGAL KERAS (bukan return None diam-diam)", False, "tidak melempar")
except (subprocess.CalledProcessError, FileNotFoundError, OSError):
    check("mmproj gagal -> GAGAL KERAS (bukan return None diam-diam)", True)
try:
    c.convert_mmproj("/model", str(tmp), "q4_0")
    check("level mmproj tak dikenal ditolak", False)
except ValueError:
    check("level mmproj tak dikenal ditolak", True)

# ── 4: verify_gguf_vocab ─────────────────────────────────────────────────────────
print("\n== verify_gguf_vocab ==")
import importlib  # noqa: E402

importlib.reload(c)                                # kembalikan verify_gguf_vocab asli
from gguf import GGUFWriter  # noqa: E402


def make_gguf(path: Path, shift: int = 0, size: int = c.EXPECTED_VOCAB_SIZE, wrong_special: bool = False) -> str:
    toks = [f"tok{i}" for i in range(size)]
    for k in range(c.N_COORD):
        if c.COORD_BASE + k + shift < size:
            toks[c.COORD_BASE + k + shift] = f"<{k}>"
    for i, e in c.EXPECTED_TOKENS.items():
        if i < size:
            toks[i] = e
    if wrong_special:
        toks[151644] = "<|salah|>"
    w = GGUFWriter(str(path), "qwen2vl")
    w.add_token_list(toks)
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()
    return str(path)


def passes(p: str) -> tuple[bool, str]:
    try:
        c.verify_gguf_vocab(p)
        return True, ""
    except RuntimeError as e:
        return False, str(e)


ok, _ = passes(make_gguf(tmp / "benar.gguf"))
check("vocab benar -> lolos", ok)
ok, msg = passes(make_gguf(tmp / "geser.gguf", shift=1000))
check("koordinat bergeser 1000 (bug tokenizer cepat) -> GAGAL", not ok and "salah ID" in msg, msg[:120])
ok, msg = passes(make_gguf(tmp / "khusus.gguf", wrong_special=True))
check("token khusus salah -> GAGAL", not ok and "salah ID" in msg, msg[:120])
ok, msg = passes(make_gguf(tmp / "ukuran.gguf", size=152000))
check("ukuran vocab != 151936 -> GAGAL", not ok and "151936" in msg, msg[:120])

# ── 5: konverter NYATA (opsional) ────────────────────────────────────────────────
print("\n== konverter nyata via peluncur (opsional) ==")
vocab_dir = Path.home() / ".cache/vlm-edge/rex-vocab-only"
if (CLONE / "convert_hf_to_gguf.py").exists() and (vocab_dir / "config.json").exists():
    out = tmp / "nyata.gguf"
    r = subprocess.run([sys.executable, str(c.LAUNCHER), str(CLONE / "convert_hf_to_gguf.py"), str(vocab_dir),
                        "--vocab-only", "--outfile", str(out)], capture_output=True, text=True)
    check("peluncur + konverter llama.cpp menghasilkan GGUF vocab-only", r.returncode == 0 and out.exists(), r.stderr[-200:])
    if out.exists():
        ok, msg = passes(str(out))
        check("vocab hasil konverter NYATA lolos verifikasi (ID koordinat benar)", ok, msg[:150])
    r2 = subprocess.run([sys.executable, str(CLONE / "convert_hf_to_gguf.py"), str(vocab_dir), "--vocab-only",
                         "--outfile", str(tmp / "polos.gguf")], capture_output=True, text=True)
    check("KONTROL: konverter polos (tanpa peluncur) memang GAGAL (AssertionError)",
          r2.returncode != 0 and "AssertionError" in r2.stderr, r2.stderr[-150:])
else:
    print("  (dilewati: butuh clone llama.cpp di", CLONE, "dan folder", vocab_dir, ")")

shutil.rmtree(tmp, ignore_errors=True)
print("\nHASIL:", "SEMUA LULUS" if not fails else f"{len(fails)} GAGAL: {fails}")
sys.exit(1 if fails else 0)
