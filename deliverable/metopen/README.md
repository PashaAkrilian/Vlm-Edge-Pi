# Tugas Individu — Metodologi Penelitian SSD

**[REVISI TOTAL]** Draf ini menuliskan metodologi **skripsi yang sedang
berjalan** (proyek Kompresi Model Vision-Language untuk Deployment Edge —
Rex-Omni-3B di Jetson Nano B01), diambil langsung dari `../docs/riset/desain-penelitian.md`,
`../docs/riset/skema-evaluasi.md`, `../docs/riset/pemilihan-model.md`, dan
`../docs/riset/pilihan-judul.md` — **bukan** riset baru yang dirancang dari nol.
Termasuk hasil **preliminer yang sudah benar-benar diperoleh** (Fase 0
kalibrasi + Fase A seleksi model, bukan hipotesis), lihat Bab III §3.3.

## Isi & cara pakai

| File | Isi |
|---|---|
| `latex/main.tex` | Sumber LaTeX (format menyerupai skripsi UNNES di `../reference/`) |
| `latex/main.pdf` | **Hasil kompilasi LaTeX** — 46 halaman (revisi 2026-10-06; sebelumnya 39) |
| `latex/referensi.bib` | Bibliografi BibTeX, **47 entri** (termasuk 8 tambahan 2026-10-06) — **impor langsung ke Zotero/Mendeley** (File → Import) |
| `latex/unnes_logo.png` | Logo diekstrak dari salah satu contoh proposal di `../reference/` |
| `docs/proposal/proposal.md` | Sumber Markdown (konten identik dgn `main.tex`, untuk jalur Word) |
| `docs/proposal/proposal.docx` | **Hasil akhir Word** — A4, sitasi APA otomatis dari `referensi.bib` |
| `docs/proposal/proposal.pdf` | **Hasil PDF dari proposal.docx** (bukan dari LaTeX — lihat catatan di bawah), 22 halaman |
| `docs/proposal/reference-a4.docx` | Template referensi pandoc (ukuran A4 + margin) — bagian dari build, jangan dihapus |
| `docs/tabel-bab4/` | Kumpulan tabel Bab 4: `Dokumen_Tabel_Bab4_Lengkap.{tex,pdf}` (gabungan) + `Tabel_Bab4_Fase{0,A,B,C,D}.{tex,pdf}` (pecahan per fase) |
| `docs/proposal/Tinjauan_Pustaka_5_Artikel.docx` | Tinjauan pustaka 5 artikel Scopus (Word) |
| `article/*.pdf` | 5 artikel Scopus asli yang disitasi (bukan 16 — 11 lainnya sudah ada di `../article/`, lihat di bawah) |

**Ada 2 file PDF** dengan tata letak berbeda (sesuai permintaan): satu dari
jalur LaTeX (`latex/main.pdf`, gaya akademik presisi), satu dari jalur Word
(`docs/proposal/proposal.pdf`, lebih mudah diedit lanjut di Word). Isinya sama.

### Membangun ulang setelah mengedit teks

```bash
# Jalur LaTeX
cd latex && pdflatex main.tex && biber main && pdflatex main.tex && pdflatex main.tex

# Jalur Word (edit docs/proposal/proposal.md, BUKAN langsung .docx)
cd docs/proposal
pandoc proposal.md --citeproc \
  --csl=/usr/share/texlive/texmf-dist/tex/latex/citation-style-language/styles/apa.csl \
  --reference-doc=reference-a4.docx -o proposal.docx
soffice --headless --convert-to pdf proposal.docx
```

## 16 referensi (5 Scopus + 11 fondasi teknis proyek yang sudah ada)

**5 artikel Scopus** (memenuhi syarat tugas "≥5 artikel jurnal
internasional", dibaca lengkap, dikatalogkan di Bab II Tabel 2.1):

1. Kong et al. (2026) — *Scientific Reports* — DOI: [10.1038/s41598-026-36862-y](https://doi.org/10.1038/s41598-026-36862-y)
2. Rojas-Carrasco & Guinaldo (2026) — *Applied Sciences* — DOI: [10.3390/app16083679](https://doi.org/10.3390/app16083679)
3. Maulana & Ramasamy (2026) — *Computers* — DOI: [10.3390/computers15010069](https://doi.org/10.3390/computers15010069)
4. Okutan & Baykara (2026) — *Applied Sciences* — DOI: [10.3390/app16104637](https://doi.org/10.3390/app16104637)
5. Park, Kim & Ko (2025) — *Frontiers in Robotics and AI* — DOI: [10.3389/frobt.2025.1693988](https://doi.org/10.3389/frobt.2025.1693988)

**11 fondasi teknis proyek** (arXiv, lembaga riset industri — IDEA Research,
NVIDIA, Alibaba/Qwen, MIT — **bukan** Scopus, tapi ini arsitektur/metode yang
skripsi ini benar-benar kembangkan, sudah dikumpulkan sejak Fase 1 studi
literatur di `../article/README.md`, bukan dicari baru untuk tugas ini):
Rex-Omni, Qwen2.5-VL, LocateAnything, YOLO-World, InternVL2, GPTQ, AWQ,
"Which Quantization Should I Use?" (evaluasi GGUF `llama.cpp` — landasan
LANGSUNG desain Fase B), Rethinking Small VLM Quantization, VLM-Edge-Networks
Survey, dan Hendrycks & Dietterich (ImageNet-C, landasan Fase D).

## Isi yang direvisi total (bukan cuma tempel referensi)

- **Judul**: diambil dari `docs/riset/pilihan-judul.md` (keputusan 2026-08-24 yang
  SUDAH dibuat user), bukan judul baru.
- **RQ1–RQ7 & H0₁–H0₇**: persis dari `desain-penelitian.md` §3/§5, bukan
  dirumuskan ulang.
- **Kajian Teori**: 5 model nyata (Rex-Omni-3B, Qwen2.5-VL-3B, YOLO-World S,
  LocateAnything-3B, InternVL2-2B) + 4 task nyata (Detection/Pointing/Visual
  Prompting/OCR) dgn formula metrik persis dari `Schema.md` (tervalidasi ke
  source code resmi Rex-Omni), bukan model/task generik.
- **Metode** *(diperbarui 2026-09-30)*: struktur 5 fase nyata (Fase 0–D, 86 skenario
  total), protokol checkpoint 2-level, analisis daya a priori berujuk (N=300 → efek
  terkecil terdeteksi d_z 0,166; N=500 di Fase B), metode komparasi dua bagian (skor QC
  + gerbang kelayakan, Abdelkader 2026 — menggantikan $U(x)$ Pareto), rencana
  kontinjensi — semua dari `desain-penelitian.md`.
- **BARU — Bab III §3.3 "Hasil Awal yang Telah Diperoleh"**: melaporkan
  angka NYATA yang sudah didapat sesi ini — Fase 0 kalibrasi (F1=68,16% vs
  paper 72,0%) dan Fase A (F1 5 model × 3 task, termasuk catatan kegagalan
  genuine LocateAnything/InternVL2/YOLO-World dgn penjelasan teknis). Ini
  yang membedakan draf ini dari proposal hipotetis biasa.

## Revisi 2026-10-06 (mengikuti strategi publikasi VP-NAV)

`latex/main.tex` + `latex/referensi.bib` diperbarui; **hanya jalur LaTeX**. Perubahan: kemajuan disinkronkan (Fase A 40/40, jalur konversi Fase B terbukti, ukuran terukur); kerangka
persepsi-navigasi + kelompok literatur keempat (Tabel 2.2; 8 rujukan baru, PDF di `../../article/7-vp-nav-ivc/`); RQ4 dan RQ7 diperluas (komponen model, level bit-rendah, kondisi nyata);
Batasan Masalah (validasi fisik terbatas Nano, Fase C → pengembangan lanjutan, kajian eksploratif); domain BDD100K sebagai analisis tambahan; jadwal Okt–Des 2026 (Tabel 3.2, gerbang 14 Nov);
koreksi kontradiksi lama (mmproj "tidak dikuantisasi", "74 skenario"). Semua pekerjaan baru ditulis sebagai **rencana**, dan akan didaftarkan lewat adendum pra-registrasi
(`../../docs/riset/desain-penelitian.md` §14, USULAN). Kompilasi: 0 error, 0 *overfull*.

**Belum disinkronkan (sengaja):** `docs/proposal/proposal.md/.docx/.pdf` (jalur Word, sudah lama tertinggal) dan salinan bernama NIM di folder ini
(`2404220026_…pdf`, bertanggal 2026-10-05) — keduanya BUKAN hasil revisi ini.

## ⚠️ Yang WAJIB dilengkapi sebelum dikumpulkan

- **NIM** — placeholder kosong di halaman sampul kedua format.
- **Nama Program Studi** — ditulis "Statistika dan Sains Data" mengikuti
  nama mata kuliah di soal tugas; sesuaikan bila nama resmi program studi
  Anda berbeda.
- Kelola `referensi.bib` di Zotero/Mendeley bila dosen mensyaratkan bukti
  eksplisit (mis. tangkapan layar library) — file ini dibuat manual dengan
  metadata terverifikasi langsung dari PDF/README masing-masing artikel,
  bukan diekspor dari aplikasi reference manager.
- **Tabel 3.4 (hasil Fase A) akan berubah** begitu OCR selesai & Fase A
  penuh 4/4 task — cek `../docs/riset/desain-penelitian.md` §12.1 untuk versi
  terbaru sebelum menyalin angka ke laporan akhir.

**2026-11-02:** `latex/main.tex` + `latex/referensi.bib` direvisi (hanya jalur LaTeX): klaim streaming/real-time di Nano dihapus, diganti pola kueri asinkron berdasar pengukuran 868 s/gambar; sitasi tren VLM-robot ditambahkan. `docs/proposal/proposal.md` belum disinkronkan.

**2026-11-07 (catatan, `latex/main.tex` BELUM diubah):** naskah menyebut 868 s/gambar = rata-rata seluruh run termasuk 7 gambar yang latensinya memuat percobaan ulang. Angka bersih satu-percobaan (n = 293): median 712 s, rata-rata 792 s; median seluruh run 716 s. Pertimbangkan menyinkronkan (lihat `../../.agent/HANDOFF.md` 2026-11-07).

**2026-11-02 (sore):** `latex/main.tex` — subbab "Peran ROS 2" dihapus, prosa dirapikan, kalimat status QLoRA diperbarui. Beberapa PDF di `docs/` masih memakai desain Fase C 2×2 dan perlu diarsipkan atau diperbarui (lihat `.agent/STATUS.md`).
