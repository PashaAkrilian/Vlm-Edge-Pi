"""
Adapter InternVL3-2B -- pengganti LocateAnything-3B di set komparasi Fase A.

KENAPA MODEL INI (keputusan user 2026-09-26, lihat docs/riset/kandidat-model-jetson.md):
LocateAnything-3B dipensiunkan dari set aktif karena dua alasan yang saling menguatkan:
(1) over-generation parah (~340 box/kategori) membuat F1 Detection-nya 0.0335 -- angka
itu lebih mengukur patologi keluaran daripada kemampuan model; (2) arsitektur Parallel
Box Decoding-nya TIDAK punya jalur konversi GGUF, jadi ia otomatis tidak eligible jadi
pemenang dan tidak pernah ikut Fase B/C.

InternVL3-2B dipilih sebagai gantinya karena:
- **Didukung resmi llama.cpp** (diverifikasi 2026-09-26 ke https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal.md
  (dokumen UPSTREAM llama.cpp, bukan berkas lokal proyek ini):
  "InternVL 2.5 dan 3" ada di daftar dukungan; InternVL2 -- yang dipakai adapter
  internvl2.py -- TIDAK ada di daftar itu, hanya konversi komunitas).
- **Muat di Jetson Nano B01**: GGUF resmi Q4_K_M = 1.12 GB + mmproj Q8_0 = 0.34 GB
  => 1.46 GB total, jauh di bawah anggaran ~2.5 GB (4 GB dikurangi OS + KV-cache).
  Bandingkan Qwen2.5-VL-3B: 1.93 + 0.84 = 2.77 GB (mepet sekali).
- **Nilai ilmiahnya**: jadi perbandingan generasi langsung dengan InternVL2-2B yang
  sudah dievaluasi (A13-A16). Pertanyaan yang dijawab: apakah generasi 3 memperbaiki
  kegagalan grounding spasial InternVL2 (OCR F1=0.0000 -- teks terbaca benar tapi
  koordinat tidak pernah diberikan)? Itu temuan yang bernilai, bukan sekadar baris
  tambahan di tabel.

IMPLEMENTASI: subclass tipis dari InternVL2Adapter. InternVL3 memakai API yang sama
(AutoModel + trust_remote_code + .chat()) dan konvensi prompt grounding yang sama
(<ref>...</ref>), jadi SELURUH logika prompt/parser hasil debugging InternVL2 dipakai
ulang -- termasuk fix 2026-09-10 (satu kategori per query) yang dulu menaikkan F1 dari
0.0000. Menyalin-tempel file baru justru berisiko: perbaikan bug di satu file tidak
ikut di file lain.

⚠️ BELUM PERNAH DITES LIVE. Yang sudah diverifikasi baru: repo HF ada, GGUF resmi ada,
ukuran file nyata. Format keluaran grounding-nya DIASUMSIKAN sama dengan InternVL2
(berdasarkan kesamaan keluarga arsitektur) -- asumsi ini WAJIB dicek pada run pertama:
kalau pred_boxes kosong di banyak sampel sementara parse_failures juga 0, berarti format
keluarannya beda dan _parse_internvl_boxes() perlu disesuaikan (pola kegagalan yang
persis sama pernah terjadi di InternVL2 kernel v1).
"""

from __future__ import annotations

from .internvl2 import InternVL2Adapter


class InternVL3Adapter(InternVL2Adapter):
    name = "internvl3-2b"
    cache_key = "internvl3-2b"  # WAJIB beda dari internvl2-2b, lihat catatan di parent
    log_tag = "internvl3"

    def __init__(self, model_path: str = "OpenGVLab/InternVL3-2B", **kwargs):
        # [2026-10-08, A-fix] kwargs = max_tiles / num_beams / dtype / wording (lihat InternVL2Adapter); bawaan = Fase A.
        super().__init__(model_path=model_path, **kwargs)
