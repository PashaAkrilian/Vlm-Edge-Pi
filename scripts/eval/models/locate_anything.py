"""
Adapter untuk LocateAnything-3B (NVIDIA). Pembanding akurasi utama (bobot publik
sejak Mei 2026, lihat .agent/MEMORY.md) -- TAPI arsitekturnya (Parallel Box Decoding,
bukan next-token autoregresif biasa) membuatnya sulit dikonversi ke GGUF/llama.cpp,
jadi ditandai "riset saja, tidak deployable Pi" (desain-penelitian.md §2.1).

Kode di sini diadaptasi dari `LocateAnythingWorker` -- class contoh resmi yang
diambil VERBATIM dari README model card `nvidia/LocateAnything-3B` (2026-08-20,
lihat .agent/HANDOFF.md), BUKAN ditulis dari nol/tebakan. Method `parse_boxes` khususnya
disalin persis (termasuk regex-nya).

⚠️ BELUM PERNAH DITES LIVE. Lihat catatan serupa di models/qwen25vl.py.

⚠️ KETERBATASAN PENTING soal output multi-kategori: contoh resmi NVIDIA untuk
`detect()` (deteksi banyak kategori sekaligus dalam satu prompt) TIDAK punya
mekanisme jelas untuk menandai box mana milik kategori mana -- `parse_boxes`
cuma menangkap SEMUA box dari teks, tanpa asosiasi ke label. Supaya evaluasi
per-kategori tetap valid (setiap box HARUS jelas kategorinya untuk dicocokkan
ke ground-truth), predict_detection() di sini SENGAJA memanggil model SATU KALI
PER KATEGORI (bukan satu panggilan untuk semua kategori sekaligus) -- lebih
lambat (N forward pass untuk N kategori), tapi tidak ambigu. Kalau nanti
ditemukan cara resmi NVIDIA untuk multi-kategori dengan asosiasi label yang
jelas, ini bisa dioptimasi.
"""

from __future__ import annotations

import re
import subprocess
import sys
from typing import Any

from PIL import Image

# torch SENGAJA di-import di dalam fungsi (bukan di sini) -- lihat catatan
# serupa di models/internvl2.py soal kenapa.

from .accelerator import detect_accelerator
from .base import ModelAdapter
from .kaggle_cache import save_to_cache, try_download_cached


def _ensure_installed() -> None:
    pip = f"{sys.executable} -m pip"
    # ⚠️ [FIX 2026-09-10, run_fase_a.py v1 kernel] decord+lmdb WAJIB -- terverifikasi
    # live: tanpa ini, `AutoModel.from_pretrained(..., trust_remote_code=True)` gagal
    # ImportError ("This modeling file requires the following packages that were not
    # found in your environment: decord, lmdb"). Modeling code custom LocateAnything
    # (trust_remote_code, dari HF) butuh keduanya secara tak bersyarat saat import,
    # walau task kita (Detection, gambar statis) sebenarnya tidak pakai fitur video
    # apapun -- kemungkinan besar dependency itu untuk task lain (mis. video
    # grounding) yang dibundel jadi satu modeling file. Scenario A9 (Fase A, kernel
    # v1) gagal krn ini SEBELUM fix, dicatat 'in_progress' (bukan 'done') di
    # scenario_registry -- retry otomatis skip A1/A5/A13/A17 yg sudah selesai.
    subprocess.run(
        f"{pip} install -q transformers==4.51.3 accelerate==1.10.1 kagglehub "
        "decord lmdb",
        shell=True, check=True,
    )


def _parse_boxes(answer: str, image_width: int, image_height: int) -> list[tuple[float, float, float, float]]:
    """VERBATIM dari method statis `LocateAnythingWorker.parse_boxes` di README
    resmi nvidia/LocateAnything-3B (2026-08-20) -- regex & rescaling 1000-scale
    JANGAN diubah tanpa cek ulang ke sumber resminya."""
    boxes = []
    for m in re.finditer(r"<box><(\d+)><(\d+)><(\d+)><(\d+)></box>", answer):
        x1, y1, x2, y2 = (int(g) for g in m.groups())
        boxes.append(
            (
                x1 / 1000 * image_width,
                y1 / 1000 * image_height,
                x2 / 1000 * image_width,
                y2 / 1000 * image_height,
            )
        )
    return boxes


def _parse_points(answer: str, image_width: int, image_height: int) -> list[tuple[float, float]]:
    """[BARU 2026-09-12] VERBATIM dari README resmi nvidia/LocateAnything-3B
    (dicek via WebFetch): model TIDAK punya tag `<point>` terpisah -- reuse tag
    `<box>` yang SAMA dgn Detection, cuma 2 angka bukan 4:
    `<box><x><y></box>`. JANGAN diubah tanpa cek ulang ke sumber resminya."""
    points = []
    for m in re.finditer(r"<box><(\d+)><(\d+)></box>", answer):
        x, y = (int(g) for g in m.groups())
        points.append((x / 1000 * image_width, y / 1000 * image_height))
    return points


def _parse_boxes_with_text(
    answer: str, image_width: int, image_height: int
) -> list[tuple[str, tuple[float, float, float, float]]]:
    """[BARU 2026-09-13, utk OCR] Pasangkan tiap `<box>` dgn TEKS yang mendahuluinya.

    `_parse_boxes()` resmi sengaja tidak disentuh (verbatim README NVIDIA, dipakai
    Detection) -- fungsi ini terpisah karena OCR butuh sesuatu yang memang tidak
    disediakan contoh resmi: string bacaannya, bukan cuma koordinat.

    Teks diambil dari potongan jawaban antara box SEBELUMNYA dan box ini, lalu
    SEMUA tag `<...>` dibuang. Dengan begitu dua pola output yang sama-sama masuk
    akal tertangani: `TEKS<box>...</box>` dan `<ref>TEKS</ref><box>...</box>`.
    Regex naif `([^<>]*?)<box>` HANYA menangani pola pertama -- pola kedua akan
    menghasilkan teks kosong & seluruh prediksi terbuang (F1=0.0000 tanpa jejak).
    Dibuat tahan dua-duanya karena adapter ini BELUM bisa dites live sebelum
    kernel jalan, dan satu tebakan salah = 1 skenario GPU penuh terbuang (pola
    kegagalan nyata InternVL2, .agent/HANDOFF.md 2026-09-10/12).

    Potongan itu juga dibersihkan dari *scaffolding* percakapan (kalimat pembuka
    "Here are the texts:", penomoran daftar "1.", pemisah koma/baris baru) --
    tanpa ini, teks terbaca jadi "Here are the texts: HELLO" dan setelah
    normalisasi (`metrics.normalize_ocr_text`) berubah jadi "herearethetextshello"
    yang tidak akan pernah cocok dgn GT "hello". Yang dibuang HANYA scaffolding.

    ⚠️ Frasa multi-kata TIDAK dipotong jadi kata terakhir, walau GT TotalText
    semuanya satu kata (diverifikasi: 0 dari 2063 kunci GT mengandung spasi).
    Godaannya nyata -- memotong "Thank You For Visiting" jadi "Visiting" akan
    MENAIKKAN F1 -- tapi itu memodifikasi jawaban model supaya cocok ke GT, alias
    menggarap metrik, bukan mengukurnya. Ketidakcocokan word-level vs phrase-level
    adalah karakteristik protokol yang SAH untuk dilaporkan: prediksi resmi
    Rex-Omni sendiri pun 585 dari 1535 berupa frasa, dan itulah sebabnya protokol
    resmi cuma menghasilkan F1 0.354 di file ini (lihat datasets/ocr_totaltext.py).

    Box tanpa teks (mis. model cuma mengeluarkan koordinat) SENGAJA dibuang:
    matching OCR berbasis string teks, box tanpa bacaan tidak bisa dinilai.
    """
    results: list[tuple[str, tuple[float, float, float, float]]] = []
    prev_end = 0
    for m in re.finditer(r"<box><(\d+)><(\d+)><(\d+)><(\d+)></box>", answer):
        text = re.sub(r"<[^>]*>", " ", answer[prev_end:m.start()])
        text = text.split("\n")[-1]          # daftar 1 item per baris -> ambil baris terakhir
        text = text.rsplit(":", 1)[-1]       # "Here are the texts: HELLO" -> " HELLO"
        text = re.sub(r"^\s*\d+\s*[.)]\s*", "", text)  # penomoran daftar "1." / "2)"
        text = text.strip().strip(":;,.-\u2014 ").strip()
        prev_end = m.end()
        if not text:
            continue
        x1, y1, x2, y2 = (int(g) for g in m.groups())
        results.append((text, (
            x1 / 1000 * image_width,
            y1 / 1000 * image_height,
            x2 / 1000 * image_width,
            y2 / 1000 * image_height,
        )))
    return results


class LocateAnythingAdapter(ModelAdapter):
    name = "locateanything-3b"

    def __init__(self, model_path: str = "nvidia/LocateAnything-3B"):
        self.model_path = model_path
        self._model = None
        self._tokenizer = None
        self._processor = None
        self.accelerator: str | None = None

    def load(self) -> None:
        _ensure_installed()
        import torch

        accel, xla_device = detect_accelerator()
        self.accelerator = accel
        print(f"[locateanything] Accelerator: {accel}")

        local_model_dir = try_download_cached("locateanything-3b")
        if local_model_dir is None:
            from huggingface_hub import snapshot_download

            print(f"[locateanything] Cache miss, download dari HF: {self.model_path}")
            local_model_dir = snapshot_download(repo_id=self.model_path)
            # "other" -- NVIDIA non-commercial research license, BUKAN lisensi OSI
            # standar. Lihat docs/riset/pemilihan-model.md §1.1.
            save_to_cache("locateanything-3b", local_model_dir, license_name="other")

        from transformers import AutoModel, AutoProcessor, AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(local_model_dir, trust_remote_code=True)
        self._processor = AutoProcessor.from_pretrained(local_model_dir, trust_remote_code=True)

        device = "cuda" if accel == "cuda" else (xla_device if accel == "tpu" else "cpu")
        self._model = AutoModel.from_pretrained(
            local_model_dir,
            torch_dtype=torch.bfloat16,
            trust_remote_code=True,
            attn_implementation="sdpa",
        ).to(device).eval()

        # ⚠️ [FIX 2026-09-10, terverifikasi via traceback live] `attn_implementation=
        # "sdpa"` di atas TIDAK diwariskan ke submodule bersarang -- traceback Fase A
        # kernel v2/v4 (300/300 sampel) menunjukkan crash di
        # `self.language_model(...)` (sub-model Qwen2 custom TERPISAH di dalam
        # LocateAnything, file modeling_qwen2.py hasil trust_remote_code) dengan
        # `NotImplementedError: self._attn_implementation='eager'` -- sub-model itu
        # resolve ke default 'eager' sendiri, bukan mewarisi 'sdpa' dari model
        # induk. Workaround umum utk kelas bug ini (nested custom model,
        # attn_implementation tidak propagate): paksa set atribut itu di SEMUA
        # submodule yang punya, setelah model selesai di-load.
        for module in self._model.modules():
            if hasattr(module, "_attn_implementation"):
                module._attn_implementation = "sdpa"

    def predict_detection(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        w, h = image.size
        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        raw_outputs = []

        # Satu panggilan model PER KATEGORI -- lihat penjelasan di docstring modul
        # soal kenapa (ambiguitas asosiasi box<->label di output multi-kategori resmi).
        for cat in categories:
            prompt = f"Locate all the instances that match the following description: {cat}."
            answer = self._generate(image, prompt)
            raw_outputs.append(f"[{cat}] {answer}")
            cat_boxes = _parse_boxes(answer, w, h)
            if cat_boxes:
                boxes[cat] = cat_boxes

        return {"raw_output": "\n".join(raw_outputs), "boxes": boxes}

    def predict_pointing(self, image: Image.Image, categories: list[str]) -> dict[str, Any]:
        """[BARU 2026-09-12] Prompt & parser VERBATIM dari README resmi (dicek
        via WebFetch): "Point to: {phrase}." -> `<box><x><y></box>` (BUKAN tag
        `<point>` terpisah -- model reuse tag `<box>` yg sama dgn Detection,
        cuma 2 angka). `_generate()` sudah pakai max_new_tokens=512 (fix
        over-generation runaway Detection, lihat komentar di situ) -- risiko
        yg sama (generate() model ini tanpa repetition_penalty) BERPOTENSI
        muncul lagi di sini, cap token yg sama jadi jaring pengaman."""
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        w, h = image.size
        points: dict[str, list[tuple[float, float]]] = {}
        raw_outputs = []

        for cat in categories:
            prompt = f"Point to: {cat}."
            answer = self._generate(image, prompt)
            raw_outputs.append(f"[{cat}] {answer}")
            cat_points = _parse_points(answer, w, h)
            if cat_points:
                points[cat] = cat_points

        return {"raw_output": "\n".join(raw_outputs), "points": points}

    def predict_visual_prompting(
        self, image: Image.Image, example_boxes: dict[str, list[tuple[float, float, float, float]]]
    ) -> dict[str, Any]:
        """⚠️ HASIL LIVE (Fase A kernel v9, A11): F1=0.0314 dari 236 sampel --
        pola kerusakan SAMA PERSIS dengan Detection-nya (A9, F1=0.0335), yaitu
        over-generation: 28.514 box untuk 236 sampel (~121 box/gambar) dengan
        TP=538 vs FP=28.776. Di satu sampel, box degenerate yang menutupi hampir
        seluruh gambar ([0, 0, 375, 998]) diulang ~70 kali berturut-turut.
        Menguatkan temuan yang sudah dicatat: `repetition_penalty` memang
        DIABAIKAN oleh `generate()` custom model ini, dan cap `max_new_tokens=512`
        cuma membatasi panjang, bukan pengulangannya. Dilaporkan apa adanya
        sebagai limitasi model (keputusan user 2026-09-12), bukan ditutup dengan
        post-processing NMS yang tidak dipakai model lain.
[BARU 2026-09-13] Box contoh disampaikan lewat TEKS dgn format tag
        `<box><x1><y1><x2><y2></box>` (skala 1000) -- format koordinat NATIF model
        ini (lihat `_parse_boxes`, verbatim README resmi), jadi lebih besar
        peluang dikenali drpd format asing. Nama kategori SENGAJA tidak disebut.
        BELUM diverifikasi live. `_generate()` sudah cap max_new_tokens=512."""
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        w, h = image.size
        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        raw_outputs = []
        for cat, examples in example_boxes.items():
            ex_tags = "".join(
                f"<box><{round(x0 / w * 1000)}><{round(y0 / h * 1000)}>"
                f"<{round(x1 / w * 1000)}><{round(y1 / h * 1000)}></box>"
                for x0, y0, x1, y1 in examples
            )
            prompt = (
                f"Here are example boxes of one object category: {ex_tags}. "
                f"Locate all the OTHER instances of the SAME category in this image."
            )
            answer = self._generate(image, prompt)
            raw_outputs.append(f"[{cat}] {answer}")
            cat_boxes = _parse_boxes(answer, w, h)
            if cat_boxes:
                boxes[cat] = cat_boxes

        return {"raw_output": "\n".join(raw_outputs), "boxes": boxes}

    def predict_ocr(self, image: Image.Image) -> dict[str, Any]:
        """[BARU 2026-09-13] OCR. `_parse_boxes` (verbatim README resmi) HANYA
        mengambil KOORDINAT `<box>...</box>`, tanpa teksnya -- untuk OCR kita butuh
        pasangan teks+box, jadi teks diambil dari potongan kalimat SEBELUM tiap tag
        `<box>` (lihat `_parse_boxes_with_text`). BELUM diverifikasi live -- kalau
        hasil live 0 semua, cek `raw_output` dulu (otomatis tersimpan saat prediksi
        kosong, lihat run_eval.py) sebelum menyalahkan modelnya."""
        if self._model is None:
            raise RuntimeError("Panggil .load() dulu sebelum predict")

        w, h = image.size
        answer = self._generate(
            image, "Detect all the text in this image and recognize each of them."
        )
        boxes: dict[str, list[tuple[float, float, float, float]]] = {}
        for text, box in _parse_boxes_with_text(answer, w, h):
            boxes.setdefault(text, []).append(box)
        return {"raw_output": answer, "boxes": boxes}

    def _generate(self, image: Image.Image, question: str) -> str:
        import torch

        messages = [
            {
                "role": "user",
                "content": [{"type": "image", "image": image}, {"type": "text", "text": question}],
            }
        ]
        text = self._processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        images, videos = self._processor.process_vision_info(messages)
        inputs = self._processor(
            text=[text], images=images, videos=videos, return_tensors="pt"
        ).to(self._model.device)

        response = self._model.generate(
            pixel_values=inputs["pixel_values"].to(torch.bfloat16),
            input_ids=inputs["input_ids"],
            attention_mask=inputs["attention_mask"],
            image_grid_hws=inputs.get("image_grid_hws"),
            tokenizer=self._tokenizer,
            # ⚠️ [FIX 2026-09-11/12, terverifikasi live + cek source resmi]
            # Fase A kernel v5: 300 sampel jadi >9 jam (vs ~20-30 menit model lain)
            # -- 1 sampel nyata ditemukan predict **~340 box per kategori**
            # (backpack/bicycle/handbag/umbrella persis 340-341, "car"/"person"/
            # "traffic light" 340) utk gambar yg wajarnya cuma beberapa objek --
            # model terjebak generate koordinat berulang sampai mentok token limit.
            #
            # `repetition_penalty` BUKAN solusinya di sini -- dicek langsung ke
            # source resmi `modeling_locateanything.py` (WebFetch ke HF): custom
            # `generate()` model ini TIDAK PERNAH memakai kwarg itu (masuk
            # **generate_kwargs, diam-diam diabaikan) -- BEDA dari Rex-Omni/
            # InternVL2 yang generate()-nya standar HF GenerationMixin.
            # Stopping model ini murni berbasis token spesial (`im_end_token_id`,
            # `box_end_token_id`) + mode switching MTP<->AR (`generation_mode`),
            # TIDAK ADA mekanisme anti-repetisi sama sekali di levelnya.
            #
            # Satu-satunya jaring pengaman yang BENAR-BENAR efektif: turunkan
            # max_new_tokens 2048->512 (membatasi kerusakan/durasi kalau kejadian
            # lagi, TIDAK memperbaiki KUALITAS/akurasi -- box berlebih yang
            # ter-generate dalam batas 512 token tetap akan jadi false positive
            # masif, cuma tidak akan makan waktu berjam-jam lagi per sampel).
            max_new_tokens=512,
            use_cache=True,
            generation_mode="hybrid",
            do_sample=False,  # deterministik, desain-penelitian.md §6 -- override contoh
            # resmi NVIDIA yang pakai temperature=0.7/do_sample=True (itu untuk demo
            # interaktif, bukan evaluasi yang butuh reproducibility).
        )
        return response[0] if isinstance(response, tuple) else response

    def unload(self) -> None:
        import gc

        import torch

        self._model = None
        self._tokenizer = None
        self._processor = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
