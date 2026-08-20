# Kernel Kaggle: Kalibrasi Harness (Rex-Omni FP16 × COCO val2017)

> **Status: BELUM PERNAH DIPUSH ke Kaggle** (per permintaan user 2026-08-20 — mau
> jalan bertahap, review dulu sebelum kirim ke Kaggle). Folder ini isinya kode yang
> SUDAH SIAP push, bukan draft — tapi eksekusinya menunggu keputusan sadar untuk push.

## Apa yang dilakukan kernel ini

Menjalankan `scripts/eval/run_eval.py` (harness yang sama yang sudah dites lokal
lewat `scripts/eval/test_harness_local.py`) dengan model & dataset **sungguhan**:
Rex-Omni-3B FP16 pada **seluruh** COCO val2017 (5000 gambar) — ini adalah langkah
**kalibrasi harness** wajib di `docs/metopen-design.md` §8.1: membuktikan pipeline
evaluasi bisa mereproduksi angka resmi paper Rex-Omni (toleransi ≤0.5%) SEBELUM
subset dipakai untuk eksperimen kompresi di Fase 2.

Bukan salinan logic terpisah — kernel ini cuma clone repo proyek sendiri lalu
memanggil `run_eval.py` apa adanya (lihat komentar di `run_calibration.py`).

## ⚠️ Yang HARUS disiapkan dulu sebelum push

1. **Kaggle Secret `GITHUB_TOKEN`** — repo `Vlm-Edge-Pi` **private**, jadi kernel
   butuh token untuk `git clone`. Buat GitHub Personal Access Token (scope `repo`,
   read-only cukup) di https://github.com/settings/tokens, lalu tambahkan sebagai
   Kaggle Secret bernama persis `GITHUB_TOKEN` (Kaggle kernel editor → Add-ons →
   Secrets).
2. **Dataset di-attach**: `awsaf49/coco-2017-dataset` — sudah dicantumkan di
   `dataset_sources` pada kedua `kernel-metadata.*.json`, harusnya otomatis
   ter-attach saat push (tidak perlu langkah manual tambahan, tapi cek lagi di
   tab "Input" kernel setelah push pertama kali).
3. **(Direkomendasikan) Kaggle Secret `KAGGLE_USERNAME` + `KAGGLE_KEY`** — dipakai
   untuk **dua fitur sekaligus** (bukan cuma checkpoint seperti versi sebelumnya
   dokumen ini):
   - **Upload checkpoint berkala** ke Kaggle Dataset privat (metopen-design.md §8.2).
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
   `docs/panduan-raspberry-pi.md` §8, tapi itu angka Pi — di GPU Kaggle jauh lebih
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
