# Kernel Kaggle: Kalibrasi Harness (Rex-Omni FP16 × COCO val2017)

> **Status (update 2026-09-07): sudah beberapa kali dipush & dieksekusi, SEMUA GAGAL
> sejauh ini** — bukan lagi menunggu keputusan push (itu sudah lama terjadi 2026-09-02),
> tapi masih terblokir prasyarat kredensial. Lihat `.agent/HANDOFF.md` untuk kronologi lengkap.

## Apa yang dilakukan kernel ini

Menjalankan `scripts/eval/run_eval.py` (harness yang sama yang sudah dites lokal
lewat `scripts/eval/test_harness_local.py`) dengan model & dataset **sungguhan**:
Rex-Omni-3B FP16 pada **seluruh** COCO val2017 (5000 gambar) — ini adalah langkah
**kalibrasi harness** wajib di `docs/riset/desain-penelitian.md` §8.1: membuktikan pipeline
evaluasi bisa mereproduksi angka resmi paper Rex-Omni (toleransi ≤0.5%) SEBELUM
subset dipakai untuk eksperimen kompresi di Fase 2.

Bukan salinan logic terpisah — kernel ini cuma clone repo proyek sendiri lalu
memanggil `run_eval.py` apa adanya (lihat komentar di `run_calibration.py`).

## ⚠️ Yang HARUS disiapkan dulu sebelum push

1. **⚠️ [BERUBAH 2026-09-07] Kredensial (`GITHUB_TOKEN`, `KAGGLE_USERNAME`,
   `KAGGLE_KEY`) via Kaggle Dataset privat, BUKAN Kaggle Secrets lagi** —
   Kaggle Secret yang di-attach interaktif lewat UI **terbukti tidak terbawa**
   saat kernel di-push lewat CLI (`kaggle kernels push`), menyebabkan
   `UserSecretsClient().get_secret()` gagal dengan "Connection error trying to
   communicate with service" walau secret sudah tercentang & di-save
   (bug/keterbatasan Kaggle terdokumentasi, lihat
   https://www.kaggle.com/product-feedback/467871). Karena workflow proyek ini
   push berulang lewat CLI (bukan klik manual di browser tiap kali), jalur
   Secrets **tidak reliable** dipakai sebagai jalur utama lagi.

   **Ganti ke Dataset privat** `dimaspashaakrilian/vlm-edge-pi-credentials`
   (satu file `credentials.json` berisi ketiga kredensial) — dataset attachment
   di `kernel-metadata.json` (`dataset_sources`) TIDAK kena bug ini, aman
   dibawa CLI push berulang. Kode `run_resume.py` (`get_credential()`) sudah
   cek Dataset ini DULU, baru fallback ke Kaggle Secrets kalau Dataset tidak
   ada (jaga-jaga untuk run manual via UI). Cara buat dataset ini ada di
   `.agent/HANDOFF.md` (dilakukan user sendiri — nilai kredensial tidak pernah lewat
   AI assistant).
2. **Dataset di-attach**: `awsaf49/coco-2017-dataset` — sudah dicantumkan di
   `dataset_sources` pada kedua `kernel-metadata.*.json`, harusnya otomatis
   ter-attach saat push (tidak perlu langkah manual tambahan, tapi cek lagi di
   tab "Input" kernel setelah push pertama kali).
3. **(Direkomendasikan, sudah dipenuhi lewat Dataset di poin 1) `KAGGLE_USERNAME`
   + `KAGGLE_KEY`** — dipakai untuk **dua fitur sekaligus**:
   - **Upload checkpoint berkala** ke Kaggle Dataset privat (desain-penelitian.md §8.2).
     Kalau tidak diisi: evaluasi tetap jalan normal, checkpoint tetap tersimpan
     sebagai file JSONL di `/kaggle/working` (ambil manual lewat
     `kaggle kernels output`), cuma tidak ada upload otomatis berkala.
   - **Caching model ke Kaggle Model privat** (`scripts/eval/models/kaggle_cache.py`,
     lewat `kagglehub`) — setelah download pertama dari HF, model disimpan sebagai
     Kaggle Model privat di akunmu supaya run berikutnya **tidak download ulang
     dari HF** (lebih cepat, hemat kuota internet kernel). Kalau tidak diisi:
     evaluasi tetap jalan normal, cuma model didownload ulang dari HF tiap run.
   - Kalau mau fitur checkpoint dipakai: buat dataset Kaggle privat kosong SEKALI
     secara manual dulu dengan slug `dimaspashaakrilian/vlm-edge-pi-checkpoints`
     (`kaggle datasets create -p <folder kosong>`) — `kaggle datasets version`
     tidak bisa auto-create dataset baru dari dalam kernel. Fitur caching model
     TIDAK butuh setup manual serupa — `kagglehub.model_upload()` auto-create.
4. **Estimasi waktu**: 5000 gambar × ekspektasi ~30-90 detik/gambar (lihat
   `docs/panduan/jetson-nano.md`, tapi itu angka perangkat edge — di GPU Kaggle jauh lebih
   cepat, order-of-magnitude belum diukur) — **coba dulu dengan `n_samples` kecil**
   (edit langsung di `run_calibration.py`, cari `n_samples=5000`) untuk estimasi
   waktu real sebelum commit ke run penuh 5000 gambar.
5. **Belum diimplementasikan**: perbandingan otomatis angka F1 hasil kalibrasi vs
   angka resmi paper Rex-Omni (lihat TODO di akhir `run_calibration.py`) — perlu
   angka rujukan resmi dari paper/repo Rex-Omni dulu, belum dicari.

## Cara push (SETELAH semua di atas siap & disetujui)

```bash
./scripts/kaggle/push.sh gpu scripts/kaggle/eval-calibration
# atau kalau kuota GPU habis:
./scripts/kaggle/push.sh tpu scripts/kaggle/eval-calibration
```

## Kenapa belum dipush sekarang

User minta jalan bertahap: bangun & tes harness secara lokal dulu (sudah — lihat
`scripts/eval/test_harness_local.py`, 21/21 test PASS 2026-08-20), review dulu apa
yang akan dikirim ke Kaggle (dokumen ini), baru putuskan push kapan siap.
