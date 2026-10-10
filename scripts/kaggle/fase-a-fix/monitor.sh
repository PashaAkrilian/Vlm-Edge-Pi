#!/usr/bin/env bash
# Monitor sesi A-fix (diag/main) + kuota 3 akun. Pakai: monitor.sh [akun] [kind]
set -u
cd "$(dirname "$0")/../../.."
AKUN="${1:-2}"
KIND="${2:-diag}"
echo "=== $(date -u '+%Y-%m-%d %H:%M UTC') | akun $AKUN | kind $KIND ==="
python3 scripts/kaggle/fase-a-fix/launch.py status --akun "$AKUN" --kind "$KIND" 2>&1 | grep -v "Reset\|GPU:\|TPU:\|^\s*$"
python3 scripts/kaggle/fase-a-fix/launch.py quota 2>&1 | grep -E "akun |SISA"
ST=$(python3 scripts/kaggle/fase-a-fix/launch.py status --akun "$AKUN" --kind "$KIND" 2>/dev/null | grep -o '"[A-Za-z.]*"' | tail -1)
if [[ "$ST" == *"COMPLETE"* || "$ST" == *"ERROR"* || "$ST" == *"CANCEL"* ]]; then
  echo "--- LOG AKHIR ---"
  python3 scripts/kaggle/fase-a-fix/launch.py logs --akun "$AKUN" --kind "$KIND" 2>&1 | tail -40
fi
