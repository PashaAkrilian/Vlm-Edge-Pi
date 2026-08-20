#!/usr/bin/env bash
# Helper push kernel Kaggle dengan pilihan accelerator (gpu/tpu).
#
# Kenapa perlu ini: Kaggle hanya baca satu file "kernel-metadata.json" per
# folder saat push, tapi kuota GPU & TPU mingguan Kaggle TERPISAH. Kalau
# kuota GPU habis, kernel yang SAMA bisa dipush ulang pakai accelerator TPU
# tanpa ubah kode Python-nya sama sekali (script sudah auto-detect device).
#
# Cara pakai:
#   ./scripts/kaggle/push.sh gpu scripts/kaggle/rex-omni-baseline
#   ./scripts/kaggle/push.sh tpu scripts/kaggle/rex-omni-baseline
#
# Setelah push, pantau status:
#   kaggle kernels status <id-dari-output-push>
# Ambil hasil (log + file output) setelah selesai:
#   kaggle kernels output <id> -p ./hasil/

set -euo pipefail

ACCEL="${1:-}"
DIR="${2:-}"

if [[ "$ACCEL" != "gpu" && "$ACCEL" != "tpu" ]]; then
  echo "Usage: $0 <gpu|tpu> <path-ke-folder-kernel>" >&2
  exit 1
fi

if [[ -z "$DIR" || ! -d "$DIR" ]]; then
  echo "Folder kernel tidak ditemukan: $DIR" >&2
  exit 1
fi

SRC="$DIR/kernel-metadata.$ACCEL.json"
DST="$DIR/kernel-metadata.json"

if [[ ! -f "$SRC" ]]; then
  echo "Tidak ada $SRC — pastikan file kernel-metadata.$ACCEL.json ada di folder ini." >&2
  exit 1
fi

cp "$SRC" "$DST"
echo "Memakai konfigurasi: $SRC -> $DST"
kaggle kernels push -p "$DIR"
