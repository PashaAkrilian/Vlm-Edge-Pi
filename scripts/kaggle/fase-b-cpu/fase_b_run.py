#!/usr/bin/env python3
"""
[DISEMPELKAN 2026-10-16] Kernel lama "fase-b-cpu" -- TIDAK berlaku lagi.

File ini sebelumnya IDENTIK dgn fase-b-gpu/fase_b_run.py versi lama (menjalankan
scripts/gguf/run_fase_b.py -- jalur disingkirkan audit). Pembagian peran yang benar:
  - KONVERSI model-*.gguf + mmproj-*.gguf  -> scripts/kaggle/fase-b-convert/
  - EVALUASI 32 skenario Fase B            -> scripts/kaggle/fase-b-gpu/
Kernel ini sengaja hanya mencetak catatan lalu berhenti supaya tidak ada yang
meng-`push` jalur lama tanpa sadar.
"""

print(__doc__)
