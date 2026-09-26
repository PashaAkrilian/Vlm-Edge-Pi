# Dokumentasi Hardware — Jetson Nano (B01)

Datasheet & panduan resmi NVIDIA untuk perangkat target deployment skripsi
(Rex-Omni-3B compression, lihat `../docs/riset/desain-penelitian.md`). Semua file
diunduh langsung dari server resmi NVIDIA (`developer.download.nvidia.com`)
atau mirror distributor resmi (ASUS, SparkFun, OpenZeka) — bukan hasil
tebakan, sudah diverifikasi via `pdfinfo` (metadata Author: NVIDIA
Corporation, dsb).

| File | Kode dokumen | Tanggal | Hlm | Isi |
|---|---|---|---|---|
| `JetsonNano_DevKit_UserGuide_B01.pdf` | DA_09402_003 rev 1.2 | 17 Des 2019 | 26 | **Paling lengkap** — setup awal, tata letak carrier board, header J40/J41 GPIO, mode daya (5W/10W), pinout kamera CSI, spek power supply. Revisi 1.1 (Jul 2019) inilah yang menambahkan info carrier board B01. |
| `JetsonNano_Module_DataSheet.pdf` | DS-09366-001 v1.1 | Jun 2022 | 41 | Spesifikasi teknis modul/SoM (P3448) level chip: GPU Maxwell 128-core, CPU quad-core A57, LPDDR4 4GB, dimensi mekanis, electrical characteristics, thermal. |
| `JetsonNano_DevKit_Datasheet_JAN20update.pdf` | — | 15 Jan 2020 | 2 | Ringkasan 1 halaman (update pasca-rilis B01) — fitur kunci, performa (472 GFLOPS), konsumsi daya 5–10W. |
| `JetsonNano_DevKit_Datasheet.pdf` | — | 26 Mar 2019 | 2 | Versi awal ringkasan 1 halaman yang sama (rilis awal, pra-B01) — disimpan sbg pembanding riwayat revisi. |

## Yang TIDAK berhasil ditemukan/diunduh

Product Design Guide (DG-09502-001) dan Thermal Design Guide resmi — kedua
dokumen ini ADA (dirujuk di banyak tempat, termasuk dari dalam User Guide di
atas) tapi tidak berhasil ditemukan mirror publik yang bisa diunduh langsung
(hasil pencarian hanya mengarah ke Scribd/PDFCoffee yang butuh akun, atau
link CDN NVIDIA bertoken/kedaluwarsa). Kalau perlu keduanya secara spesifik
(misalnya untuk analisis batas termal saat menjalankan inferensi VLM lama),
beri tahu — bisa dicoba lagi dengan strategi pencarian lain, atau diminta
langsung dari forum resmi NVIDIA (`forums.developer.nvidia.com`, thread
"Jetson Nano Hardware Design Documentation" sudah mengonfirmasi
keberadaannya di Jetson Download Center).

## Relevansi ke skripsi

Spek kunci dari dokumen di atas yang relevan ke `desain-penelitian.md`:
- **RAM 4 GB LPDDR4** (dibagi CPU+GPU, unified memory) — batas keras untuk
  ukuran model + KV-cache saat inferensi.
- **GPU Maxwell 128-core** (bukan Ampere/Turing) — tidak semua kernel/operator
  quantized (mis. beberapa format INT4 modern) punya dukungan optimal.
- **Mode daya 5W/10W (MAXN)** — trade-off eksplisit clock GPU/CPU vs
  konsumsi daya, relevan utk pengukuran latensi yang adil (harus disebut
  mode daya mana yang dipakai saat benchmark).
- **microSD sbg storage utama** — I/O jauh lebih lambat dari SSD, relevan
  kalau model di-load dari disk tiap kali (bukan cuma sekali di awal).
