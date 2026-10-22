#!/usr/bin/env bash
# Push kernel fase-b-gpu dgn KODE scripts/ DIVENDOR inline (base64) ke code_file.
#
# [2026-10-17] Fakta lapangan (run v3-v5 hari ini):
#   * repo GitHub PashaAkrilian/Vlm-Edge-Pi -> PRIVATE; klone anonim di kernel
#     mati: "could not read Username for 'https://github.com'".
#   * `kaggle kernels push` TIDAK mengirim file selain code_file: staging
#     scripts/ subdirektori MAUPUN scripts.zip top-level SAMA-SAMA tak sampai
#     (terbukti dari log ERROR kernel).
#   * -> Satu-satunya file pasti terkirim = code_file. Karena itu zip semua
#     scripts/ (dari `git archive HEAD scripts`, kode ter-commit, reproduktif)
#     di-BASE64 ke variabel VEND_B64 di dalam fase_b_run.py. Wrapper mengekstrak
#     sendiri di runtime (jalur b) lalu lanjut. Jalur cadangan bila ada: klone
#     repo dgn GITHUB_TOKEN via GIT_ASKPASS (wrapper bagian Auth).
# Staging:
#   1. fase_b_run.py        <- WORKING TREE + VEND_B64 disuntik (membawa default
#                              akun, mis. nxtirfan)  + py_compile check
#   2. kernel-metadata.json <- salinan kernel-metadata.gpu.json (id/title akun target)
# lalu `kaggle kernels push -p $DIR`.
#
# Pemakaian (dari root repo):
#   KAGGLE_CONFIG_DIR=~/.kaggle-akun2 ./scripts/kaggle/fase-b-gpu/push-vendored.sh
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
D=$(mktemp -d)
T=$(mktemp -d)
trap 'rm -rf "$D" "$T"' EXIT
cp scripts/kaggle/fase-b-gpu/kernel-metadata.gpu.json "$D"/kernel-metadata.json
git archive HEAD scripts | tar -x -C "$T"
python3 - "$T" scripts/kaggle/fase-b-gpu/fase_b_run.py "$D/fase_b_run.py" <<'EOF'
import base64, io, sys, zipfile
from pathlib import Path
root, src_path, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
    n = 0
    for p in sorted((root / "scripts").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            zf.write(p, p.relative_to(root))
            n += 1
b64 = base64.b64encode(buf.getvalue()).decode()
src = src_path.read_text()
MARK = 'VEND_B64: str = ""'
assert src.count(MARK) == 1, f"marker vendor tak ketemu/kembar: {src.count(MARK)}"
src = src.replace(MARK, f'VEND_B64: str = "{b64}"')
out.write_text(src)
print(f"vendor inline: {n} file -> zip {len(buf.getvalue())//1024}K -> b64 {len(b64)//1024}K "
      f"-> fase_b_run.py {out.stat().st_size//1024}K")
EOF
PYTHONPYCACHEPREFIX="$T/pyc" python3 -m py_compile "$D/fase_b_run.py"
echo "Staged di $D: $(ls "$D" | tr '\n' ' ') ($(du -sh "$D" | cut -f1))"
kaggle kernels push -p "$D"
