"""
Normalisasi LABEL keluaran VLM generatif -> kategori yang diminta (perbaikan validitas Fase A, "A-fix", 2026-10-08).

MASALAH: adaptor Qwen2.5-VL mencocokkan label teks bebas dengan kategori lewat string PERSIS (huruf besar/kecil dan bentuk
jamak berpengaruh); kotak berlabel lain tidak dihitung (bukan FP, tidak tersimpan). Skor Qwen Fase A = batas bawah
(docs/riset/desain-penelitian.md "Catatan validitas Fase A"). Jalur ketat tetap dilaporkan sebagai hasil PRA-REGISTRASI;
jalur ternormalisasi di sini = pembanding (kriteria dibekukan di berkas ini SEBELUM data uji A-fix dilihat).

TINGKAT (kumulatif; makin tinggi makin longgar):
  strict   : string persis (perilaku Fase A) -- TIDAK diimplementasikan di sini; itu jalur lama di run_eval.
  official : protokol RESMI Rex-Omni `normalize_category_name` (repo IDEA-Research/Rex-Omni, evaluation/metrics/other_metric.py):
             huruf kecil + buang semua karakter non-huruf ("Traffic-Light" == "traffic_light" == "traffic light").
  plural   : official + bentuk jamak Inggris REGULER dua arah (cars~car, buses~bus, babies~baby, skis~ski).

SENGAJA TIDAK ADA: tabel sinonim buatan tangan ("tv"~"television", "couch"~"sofa"), kecocokan kata-kepala ("red car"~"car"),
atau pencocokan kabur. Sinonim/hipernim adalah kesalahan model yang SAH (model tidak menyebut kategori yang diminta); menambah
tabel akan menyetel penilaian pada data uji. Bila uji dev menunjukkan kebutuhan tingkat lain, tingkat itu ditambahkan lewat
adendum pra-registrasi bertanggal SEBELUM menjalankan data uji.

ATURAN PENUGASAN: label L (yang BUKAN persis salah satu kategori) ditugaskan ke kategori C bila cocok pada tingkat yang dipilih
dan cocok TEPAT SATU kategori; kecocokan resmi (official) lebih diutamakan daripada jamak; ambigu -> tidak ditugaskan.
"""

from __future__ import annotations

from collections.abc import Iterable

TIERS = ("official", "plural")


def key_official(text: str) -> str:
    """Salinan setia `normalize_category_name` resmi Rex-Omni untuk task deteksi umum: huruf kecil, hanya karakter alfabet."""
    return "".join(c.lower() for c in str(text) if c.isalpha())


def _singular_forms(k: str) -> set[str]:
    out: set[str] = set()
    if k.endswith("ies") and len(k) > 4:
        out.add(k[:-3] + "y")
    if k.endswith("es") and len(k) > 3:
        out.add(k[:-2])
    if k.endswith("s") and len(k) > 2:
        out.add(k[:-1])
    return out


def plural_equal(a: str, b: str) -> bool:
    """a, b = kunci tingkat `official`. Sama bila identik, atau salah satunya bentuk jamak reguler dari yang lain."""
    return a == b or b in _singular_forms(a) or a in _singular_forms(b)


def assign_labels(labels: Iterable[str], categories: Iterable[str], tier: str) -> dict[str, str | None]:
    """-> {label: kategori | None}. Hanya label yang BUKAN persis kategori yang perlu dipetakan (yang persis sudah tercakup jalur ketat),
    tetapi label persis tetap dipetakan ke dirinya bila diberikan (idempoten)."""
    if tier not in TIERS:
        raise ValueError(f"tingkat tidak dikenal: {tier} (pilihan: {TIERS})")
    cats = sorted(set(categories))
    cat_keys = {c: key_official(c) for c in cats}
    out: dict[str, str | None] = {}
    for lab in labels:
        if lab in cat_keys:
            out[lab] = lab
            continue
        k = key_official(lab)
        if not k:
            out[lab] = None
            continue
        exact = [c for c in cats if cat_keys[c] == k]
        if len(exact) == 1:
            out[lab] = exact[0]
            continue
        if len(exact) > 1:
            out[lab] = None          # ambigu pada tingkat official
            continue
        if tier == "plural":
            near = [c for c in cats if cat_keys[c] and plural_equal(cat_keys[c], k)]
            out[lab] = near[0] if len(near) == 1 else None
        else:
            out[lab] = None
    return out
