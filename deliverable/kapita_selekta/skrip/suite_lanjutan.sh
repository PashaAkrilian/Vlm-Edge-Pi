#!/usr/bin/env bash
# Kit lanjutan di Jetson Nano B01 (5 W, CPU). Semua fase bisa dihentikan (Ctrl-C) dan dilanjutkan dengan perintah yang sama.
#
#   bash suite_lanjutan.sh preflight   # cek perangkat/berkas (menit); JALANKAN DULU
#   bash suite_lanjutan.sh yolo        # pembanding YOLO kecil (menit)           butuh YOLO_ONNX
#   bash suite_lanjutan.sh untuned     # Q4_K_M untuned, 110 gambar (~28 jam)     <- menutup celah klaim kausal (40 pertama = uji awal; Ctrl-C lalu lanjutkan bila perlu)
#   bash suite_lanjutan.sh tuned       # model tuned pada 110 gambar yang sama (~28 jam); opsional: hasil run 4096 sudah ada sbg pembanding
#   bash suite_lanjutan.sh guard       # 3 keluaran degenerat + batas token (~1-2 jam)
#   bash suite_lanjutan.sh lowres      # masukan 448x448 (~6-8 jam)
#   bash suite_lanjutan.sh repeat      # 12 gambar x 3 kali (~9 jam)
#   bash suite_lanjutan.sh status      # progres tiap direktori hasil
#   bash suite_lanjutan.sh all         # yolo, untuned, tuned, guard, lowres, repeat berurutan
#
# Jalankan di tmux/screen (sesi SSH putus tidak boleh mematikan run):  tmux new -s lanjutan
# Estimasi jam berasal dari latensi run 4096 (subset_manifest.json); ukur ulang setelah gambar pertama selesai.
# Semua variabel di bawah bisa ditimpa lewat lingkungan, mis.  UNTUNED_MODEL=/path/model.gguf bash suite_lanjutan.sh untuned
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PY:-python3}"
ROOT="${ROOT:-$HOME/lanjutan}"
COCO="${COCO:-$HOME/coco}"
REX_DIR="${REX_DIR:-$HOME/Rex-Omni}"
IMG_CACHE="${IMG_CACHE:-$HOME/eval_jetson_4096/images}"
LLAMA_SERVER_BIN="${LLAMA_SERVER_BIN:-$HOME/llama.cpp/build/bin/llama-server}"
TUNED_DIR="${TUNED_DIR:-$HOME/deploy/gguf-tuned-person}"
TUNED_MODEL="${TUNED_MODEL:-$TUNED_DIR/model-q4_km.gguf}"
TUNED_MMPROJ="${TUNED_MMPROJ:-$TUNED_DIR/mmproj-q8_0.gguf}"
# mmproj tidak disentuh QLoRA (adapter hanya di model bahasa), jadi baseline untuned memakai mmproj yang sama (verifikasi sha256 bila ada dua berkas).
UNTUNED_MODEL="${UNTUNED_MODEL:-$HOME/deploy/gguf-untuned-q4km/model-q4_km.gguf}"
UNTUNED_MMPROJ="${UNTUNED_MMPROJ:-$TUNED_MMPROJ}"
YOLO_ONNX="${YOLO_ONNX:-$HOME/deploy/yolov8n.onnx}"
GUARD_TOKENS="${GUARD_TOKENS:-600}"      # ~100 kotak (5 token per kotak) + overhead
LOWRES_PIXELS="${LOWRES_PIXELS:-200704}" # 448x448
export LLAMA_SERVER_BIN
mkdir -p "$ROOT"

stop_server() { pkill -f "llama-server -m" 2>/dev/null; sleep 3; }
start_server() {   # $1 model, $2 mmproj
  stop_server
  MODEL="$1" MMPROJ="$2" CTX=2048 THREADS=4 nohup bash "$HERE/serve_llama.sh" >> "$ROOT/llama-server.log" 2>&1 &
  for _ in $(seq 1 240); do curl -sf http://127.0.0.1:8080/health >/dev/null && { echo "[suite] server siap"; return 0; }; sleep 5; done
  echo "[suite] SERVER TIDAK SIAP dalam 20 menit; lihat $ROOT/llama-server.log (kemungkinan kehabisan RAM = temuan, catat)"; return 1
}
run_eval() {       # $1 direktori keluaran, sisanya argumen tambahan eval
  local out="$1"; shift
  "$PY" "$HERE/eval_person_jetson.py" --coco "$COCO" --rex-dir "$REX_DIR" --n 300 --seed 42 --image-cache "$IMG_CACHE" \
        --ctx 2048 --threads 4 --out-dir "$out" "$@"
}

preflight() {
  local bad=0
  chk() { if eval "$2" 2>/dev/null; then echo "  OK   $1"; else echo "  GAGAL $1"; bad=1; fi; }
  warn() { if eval "$2" 2>/dev/null; then echo "  OK   $1"; else echo "  CATATAN $1"; fi; }
  echo "== perangkat"; nvpmodel -q 2>/dev/null | sed -n 1,2p
  chk "mode daya 5W (hasil harus sebanding dengan run 4096)" 'nvpmodel -q 2>/dev/null | grep -q "5W"'
  echo "  governor/klok CPU0: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null) $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null) kHz"
  free -m | sed -n 1,3p
  warn "RAM tersedia >= 3000 MB sebelum server dinyalakan" '[ "$(awk "/MemAvailable/{print int(\$2/1024)}" /proc/meminfo)" -ge 3000 ]'
  echo "== berkas"
  chk "llama-server ada" "[ -x '$LLAMA_SERVER_BIN' ]"
  warn "llama-server commit d89651a" "'$LLAMA_SERVER_BIN' --version 2>&1 | grep -q d89651a"
  chk "model tuned" "[ -f '$TUNED_MODEL' ]"; chk "mmproj" "[ -f '$TUNED_MMPROJ' ]"
  warn "model untuned (dibutuhkan fase untuned): $UNTUNED_MODEL" "[ -f '$UNTUNED_MODEL' ]"
  warn "ONNX YOLO (dibutuhkan fase yolo): $YOLO_ONNX" "[ -f '$YOLO_ONNX' ]"
  chk "anotasi COCO" "[ -f '$COCO/annotations/instances_val2017.json' ]"
  chk "parser Rex-Omni" "[ -f '$REX_DIR/rex_omni/parser.py' ]"
  chk "subset_ids/loop_ids/repeat_ids" "[ -f '$HERE/subset_ids.txt' ] && [ -f '$HERE/loop_ids.txt' ] && [ -f '$HERE/repeat_ids.txt' ]"
  local miss=0; for id in $(cat "$HERE"/subset_ids.txt "$HERE"/loop_ids.txt); do [ -f "$IMG_CACHE/$(printf %012d "$id").jpg" ] || miss=$((miss+1)); done
  chk "semua gambar subset+loop ada di $IMG_CACHE (hilang: $miss)" "[ $miss -eq 0 ]"
  chk "python: PIL dan numpy" "'$PY' -c 'import PIL, numpy'"
  warn "python: cv2 (hanya untuk fase yolo)" "'$PY' -c 'import cv2'"
  df -h "$HOME" | sed -n 1,2p
  [ $bad -eq 0 ] && echo "PREFLIGHT LULUS" || { echo "PREFLIGHT GAGAL: perbaiki baris GAGAL"; return 1; }
}

status() {
  for d in "$ROOT"/*/; do
    [ -f "$d/per_sample.jsonl" ] || continue
    echo "$(basename "$d"): $(wc -l < "$d/per_sample.jsonl") gambar selesai$( [ -f "$d/summary.json" ] && echo ' (summary.json ada)')"
  done
}

case "${1:-}" in
  preflight) preflight ;;
  status) status ;;
  yolo) stop_server; "$PY" "$HERE/eval_yolo_person.py" --onnx "$YOLO_ONNX" --coco "$COCO" --ids-file "$HERE/subset_ids.txt" \
          --image-cache "$IMG_CACHE" --out-dir "$ROOT/yolo_$(basename "$YOLO_ONNX" .onnx)" ;;
  untuned) start_server "$UNTUNED_MODEL" "$UNTUNED_MMPROJ" || exit 1
          run_eval "$ROOT/untuned_q4km" --model "$UNTUNED_MODEL" --mmproj "$UNTUNED_MMPROJ" --ids-file "$HERE/subset_ids.txt" --max-tokens 4096; stop_server ;;
  tuned) start_server "$TUNED_MODEL" "$TUNED_MMPROJ" || exit 1
          run_eval "$ROOT/tuned_rerun" --model "$TUNED_MODEL" --mmproj "$TUNED_MMPROJ" --ids-file "$HERE/subset_ids.txt" --max-tokens 4096; stop_server ;;
  guard) start_server "$TUNED_MODEL" "$TUNED_MMPROJ" || exit 1
          run_eval "$ROOT/guard" --model "$TUNED_MODEL" --mmproj "$TUNED_MMPROJ" --ids-file "$HERE/loop_ids.txt" --max-tokens "$GUARD_TOKENS"; stop_server ;;
  lowres) start_server "$TUNED_MODEL" "$TUNED_MMPROJ" || exit 1
          run_eval "$ROOT/lowres448" --model "$TUNED_MODEL" --mmproj "$TUNED_MMPROJ" --ids-file "$HERE/subset_ids.txt" --max-tokens 4096 --max-pixels "$LOWRES_PIXELS"; stop_server ;;
  repeat) start_server "$TUNED_MODEL" "$TUNED_MMPROJ" || exit 1
          for k in 1 2 3; do run_eval "$ROOT/repeat_r$k" --model "$TUNED_MODEL" --mmproj "$TUNED_MMPROJ" --ids-file "$HERE/repeat_ids.txt" --max-tokens 4096; done; stop_server ;;
  all) for ph in yolo untuned tuned guard lowres repeat; do echo "[suite] fase $ph"; bash "${BASH_SOURCE[0]}" "$ph" || echo "[suite] fase $ph berakhir dengan kode $?"; done; status ;;
  *) sed -n 2,14p "${BASH_SOURCE[0]}"; exit 2 ;;
esac
