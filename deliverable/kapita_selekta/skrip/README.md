# Deploy VLM di Jetson Nano (llama.cpp + ROS 2)

> **Kit lanjutan (2026-11-07):** untuk run tambahan di Jetson (untuned, guard, lowres, repeat, yolo) lihat `README_LANJUTAN.md` dan `suite_lanjutan.sh`. `eval_person_jetson_run4096.py` = skrip persis seperti dipakai pada run 300 gambar yang dilaporkan; `eval_person_jetson.py` menambah opsi (`--ids-file --image-cache --max-pixels --extra-json`) dan kolom catatan token/swap/klok.

Panduan operasional untuk folder ini. Sumber rencana lengkap: `docs/panduan/persiapan-deploy-jetson.md`.

## Komponen

| Berkas | Fungsi |
|---|---|
| `serve_llama.sh` | Menjalankan `llama-server` (CPU, `-t 4`, `--cache-type-k q8_0`) |
| `vlm_client.py` | Klien HTTP ke `llama-server`, stdlib + Pillow saja |
| `ros2_camera_node.py` | Publisher kamera CSI → `/image_raw` (`sensor_msgs/Image`, `rgb8`) |
| `ros2_vlm_node.py` | Subscriber `/image_raw` → inferensi → `/vlm/result` |
| `kaggle_stream_download.py` | Unduh GGUF dari Kaggle secara streaming (CLI Kaggle OOM di 4 GB) |

## Prasyarat

- ROS 2 Foxy terpasang: `/opt/ros/foxy/setup.bash`
- `llama-server` build dari commit `d89651a7b`: `~/llama.cpp/build/bin/llama-server`
- Model di `~/deploy/gguf-tuned-person/`: `model-q4_km.gguf` dan `mmproj-q8_0.gguf`

Di setiap terminal ROS:
```
source /opt/ros/foxy/setup.bash
export LD_LIBRARY_PATH=/opt/ros/foxy/lib:$LD_LIBRARY_PATH
```
`cv_bridge` tidak dipakai karena gagal diinisialisasi di perangkat ini.

## Urutan menjalankan

1. **Server model** (terminal 1):
   ```
   MODEL=~/deploy/gguf-tuned-person/model-q4_km.gguf \
   MMPROJ=~/deploy/gguf-tuned-person/mmproj-q8_0.gguf \
   CTX=2048 scripts/jetson/serve_llama.sh
   ```
   Tunggu sampai `listening on`. Cek dengan `curl http://127.0.0.1:8080/health`.

2. **Node VLM** (terminal 2):
   ```
   python3 scripts/jetson/ros2_vlm_node.py --ros-args \
     -p image_topic:=/image_raw -p prompt:="Describe the main object."
   ```

3. **Kamera** (terminal 3). Jalankan hanya setelah koneksi Jetson dipastikan aman (lihat bagian keselamatan):
   ```
   timeout 30 python3 scripts/jetson/ros2_camera_node.py
   ```

## Uji kamera pertama (aman)

- Gunakan `timeout` supaya proses berhenti sendiri.
- Jalankan dari layar lokal Jetson atau sesi yang tidak akan putus.
- Default: `sensor_id=0` (indeks Argus; hanya satu sensor terikat, yaitu `8-0010` di CSI kedua), 640×480, 5 fps.
- Lihat frame di topik: `ros2 topic hz /image_raw`.

## Evaluasi person di Jetson

Syarat: `llama-server` berjalan (`serve_llama.sh`, dengan `--special`), anotasi `~/coco/annotations/instances_val2017.json`, dan repo Rex-Omni di `~/Rex-Omni`.

```
.venv/bin/python scripts/jetson/eval_person_jetson.py --n 300 --seed 42 --max-tokens 4096 \
    --out-dir ~/eval_jetson_4096
.venv/bin/python scripts/jetson/visualize_predictions.py --out-dir ~/eval_jetson_4096
```

- Hasil per gambar: `per_sample.jsonl` (termasuk koordinat box, `attempts`, `max_tokens`). Run bisa dihentikan dan dilanjutkan dengan perintah yang sama.
- Ringkasan akhir: `summary.json` (precision, recall, F1, latensi, `n_excluded`, `excluded_image_ids`).
- Gambar prediksi: `vis/` dan `index.md` (hijau = ground truth, merah = prediksi).
- Timeout: server dimatikan, dinyalakan ulang, dan gambar dicoba sekali lagi. Jika tetap gagal, gambar dicatat sebagai `excluded`.
- Estimasi waktu: ±9–11 menit per gambar di CPU, jadi 300 gambar sekitar 2,5–3 hari.
- Tanpa internet: semua gambar sample harus sudah ada di `~/eval_jetson/images/`. Cek dengan kedua skrip sebelum memutus koneksi.

## Deteksi satu gambar

```
.venv/bin/python scripts/jetson/detect_person.py --image FOTO.jpg --out HASIL.jpg
```

Menampilkan jumlah person dan kotak pixel `[x0, y0, x1, y1]` pada gambar asli. Jika `--out` diisi, kotak hijau digambar ke berkas hasil. Butuh `llama-server` berjalan.

## GUI web (opsional)

```
.venv/bin/python scripts/jetson/gui_detect.py --port 8000
```

Buka `http://127.0.0.1:8000` di Jetson, atau `http://IP_JETSON:8000` dari perangkat lain di jaringan yang sama. Gambar diunggah lewat halaman, lalu hasilnya tampil dengan kotak. Pemrosesan berjalan di background karena di CPU bisa beberapa menit. Tidak ada autentikasi, jadi hanya untuk jaringan lokal tepercaya. Status: skrip sudah dikompilasi, pengujian dengan model belum dilakukan.

## Catatan

- Inferensi di CPU sekitar 2 menit per gambar. Node VLM membuang frame saat inferensi sebelumnya masih berjalan.
- Model tuned belum punya angka akurasi terverifikasi. Gerbang ekuivalensi merge masih terbuka.
- Hapus akses sudo sementara setelah selesai: `sudo rm /etc/sudoers.d/99-claude-temp`.
- Kredensial Kaggle yang disalin ke `~/.kaggle-*` juga perlu dihapus bila tidak dipakai lagi.
