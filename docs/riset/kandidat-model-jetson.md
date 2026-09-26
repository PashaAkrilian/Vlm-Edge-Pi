# Kandidat Model VLM yang Muat di Jetson Nano B01

> Disusun 2026-09-26. **Ukuran file di bawah adalah angka NYATA** dari repo GGUF resmi
> `ggml-org` di Hugging Face (dibaca lewat HF API), **bukan estimasi** dari jumlah
> parameter. Ini yang membedakannya dari perkiraan kasar di `docs/panduan/jetson-nano.md`.

## Anggaran memori perangkat

| Komponen | Besaran |
|---|---|
| RAM total Jetson Nano B01 | 4,0 GB (LPDDR4, **shared** CPU+GPU) |
| OS Ubuntu 18.04 *headless* | ~1,0 GB |
| Cadangan KV-cache + overhead runtime | ~0,5 GB |
| **Sisa untuk (model + mmproj)** | **≈ 2,5 GB** ← ambang $R_{\text{perangkat}}$ |

Ambang ini dipakai sebagai **kendala keras** pada aturan keputusan Fase B — lihat
`docs/riset/desain-penelitian.md` §9 poin 5 (optimasi berkendala, bukan suku berbobot).

## Hasil pengukuran

| Model | Q4_K_M | mmproj f16 | mmproj Q8_0 | **Total (Q8_0)** | Muat? |
|---|---|---|---|---|---|
| SmolVLM-500M | ~0,3 | 0,20 | 0,11 | **~0,4 GB** | ✅ sangat lega |
| InternVL3-1B | ~0,7 | 0,62 | 0,33 | **~1,0 GB** | ✅ sangat lega |
| **InternVL3-2B** | 1,12 | 0,63 | 0,34 | **1,46 GB** | ✅ lega |
| SmolVLM2-2.2B | 1,11 | 0,87 | 0,59 | **1,70 GB** | ✅ lega |
| Qwen2-VL-2B | 0,99 | 1,33 | 0,71 | **1,70 GB** | ✅ lega |
| **Qwen2.5-VL-3B** | 1,93 | 1,34 | 0,84 | **2,77 GB** | ⚠️ **mepet / melanggar** |
| Moondream2 | ❌ tak ada Q4 resmi (f16: 2,84) | 0,91 | — | 3,75 GB (f16) | ❌ perlu konversi manual |

### Dua temuan yang mengubah desain penelitian

**1. Kelas 3B berada di ambang kendala.** Qwen2.5-VL-3B — yang merupakan **arsitektur
dasar Rex-Omni**, pemenang Fase A — butuh **3,27 GB** bila mmproj tetap FP16
(1,93 + 1,34), yaitu **MELANGGAR** $R_{\text{perangkat}}$. Baru lolos bila mmproj ikut
dikuantisasi ke Q8_0 (2,77 GB), itupun nyaris tanpa sisa. Konsekuensinya: kemungkinan
"pemenang Fase A tidak lolos kendala perangkat" adalah **hasil penelitian yang sah**
(menjawab RQ6 dari sisi kelayakan), bukan kegagalan eksperimen.

**2. Kuantisasi mmproj jadi penentu, bukan detail teknis.** Selisih mmproj FP16 → Q8_0
adalah ~0,5 GB — persis selisih antara muat dan tidak muat. Karena itu asumsi lama
"encoder visual jangan dikuantisasi" (§3.7.2 proposal) **diubah dari keputusan tetap
menjadi variabel yang diuji** (skenario B29–B32, Tabel B1c).

## Status dukungan `llama.cpp` (diverifikasi ke [dokumen multimodal llama.cpp upstream](https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal.md))

**Didukung resmi + GGUF siap pakai**: Gemma 3 & 4, SmolVLM, Pixtral, Qwen2-VL,
Qwen2.5-VL, Mistral Small 3.1, **InternVL 2.5 & 3**, Llama 4 Scout, Moondream2.

**TIDAK didukung** (⚠️ menjebak — akan mengulang kegagalan LocateAnything):
- **PaliGemma / PaliGemma 2** — tidak ada di daftar dukungan
- **Florence-2** — arsitektur *seq2seq*, bukan *decoder-only*

⚠️ Perhatikan: adapter `internvl2.py` memakai **InternVL2** yang **TIDAK ada** di daftar
dukungan resmi itu (hanya konversi komunitas). Kalau nanti InternVL2-2B jadi kandidat
*deploy* (mis. karena 3B tidak muat), jalur konversinya **wajib diverifikasi ulang**
sebelum diandalkan — inilah salah satu alasan InternVL3-2B ditambahkan.

## Cara mengulang pengukuran ini

```bash
curl -s "https://huggingface.co/api/models/ggml-org/<REPO>/tree/main" \
  | python3 -c "import json,sys; [print(f\"{f['path']:52s} {f['size']/1e9:.2f} GB\")
      for f in json.load(sys.stdin) if f['path'].endswith('.gguf')]"
```
