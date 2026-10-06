#!/usr/bin/env python3
"""Peluncur `convert_hf_to_gguf.py` llama.cpp dengan TOKENIZER LAMBAT (use_fast=False) -- wajib utk Rex-Omni.

Kenapa (diuji 2026-10-06, llama.cpp d89651a, transformers 4.51.3): Rex-Omni memakai ulang 1000 ID kosakata BPE (150643..151642)
utk token koordinat <0>..<999>. `AutoTokenizer` bawaan (cepat) menggeser 1022 token ke UJUNG: <0>=151643, <|im_start|>=152644,
<|image_pad|>=152655, ID maks 152664 > vocab_size 151936. Konverter asli menegaskan `max(vocab) < vocab_size` -> AssertionError
(konversi gagal). Tokenizer lambat memberi ID resmi (<0>=150643, <|im_start|>=151644). Lihat juga
scripts/tuning/qlora_finetune.py::load_processor (bug yang sama di jalur latih).

Pakai: python scripts/gguf/convert_slow_tokenizer.py <konverter.py> <argumen konverter...>
mis.:  python scripts/gguf/convert_slow_tokenizer.py /tmp/llama.cpp/convert_hf_to_gguf.py MODEL_DIR --outfile m.gguf --outtype f16
"""
import runpy
import sys

import transformers

_orig = transformers.AutoTokenizer.from_pretrained.__func__


def _slow(cls, *a, **kw):
    kw.setdefault("use_fast", False)
    tok = _orig(cls, *a, **kw)
    if not hasattr(tok, "vocab"):          # tokenizer lambat (transformers 4.51.3) hanya punya get_vocab(); konverter memakai .vocab
        tok.vocab = tok.get_vocab()
    return tok


transformers.AutoTokenizer.from_pretrained = classmethod(_slow)
script, *argv = sys.argv[1:]
sys.argv = [script, *argv]
sys.path.insert(0, str(__import__("pathlib").Path(script).resolve().parent))
runpy.run_path(script, run_name="__main__")
