#!/usr/bin/env bash
# Push kernel fase-c-eval dgn scripts/ working tree DIVENDOR inline.
# `git archive HEAD` TIDAK memuat file baru yang belum di-commit; karena itu
# arsip diambil dari working tree + file baru disalin eksplisit.
#
# Pemakaian (dari root repo):
#   KAGGLE_CONFIG_DIR=~/.kaggle-akun2 ./scripts/kaggle/fase-c-eval/push.sh
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
D=$(mktemp -d)
T=$(mktemp -d)
trap 'rm -rf "$D" "$T"' EXIT
cp scripts/kaggle/fase-c-eval/kernel-metadata.json "$D"/kernel-metadata.json
git archive HEAD scripts | tar -x -C "$T"
cp scripts/eval/run_fase_c_matrix.py "$T/scripts/eval/"
mkdir -p "$T/scripts/kaggle/fase-c-eval"
cp scripts/kaggle/fase-c-eval/fase_c_run.py "$T/scripts/kaggle/fase-c-eval/"
python3 - "$T" scripts/kaggle/fase-c-eval/fase_c_run.py "$D/fase_c_run.py" <<'EOF'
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
      f"-> fase_c_run.py {out.stat().st_size//1024}K")
EOF
PYTHONPYCACHEPREFIX="$T/pyc" python3 -m py_compile "$D/fase_c_run.py" \
  scripts/eval/run_fase_c_matrix.py
echo "Staged di $D: $(ls "$D" | tr '\n' ' ') ($(du -sh "$D" | cut -f1))"
kaggle kernels push -p "$D"
