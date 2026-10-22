#!/usr/bin/env python3
"""Probe kapabilitas akun Kaggle ke-2 (2026-10-08): apakah sesi ini mendapat GPU dan INTERNET? (<1 menit; tanpa rahasia)."""
import socket
import subprocess
import sys

print("python", sys.version.split()[0])
print("nvidia-smi -L ->", subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout.strip() or "(tidak ada GPU)")
for host in ("github.com", "pypi.org", "huggingface.co", "api.kaggle.com"):
    try:
        print("DNS", host, "->", socket.gethostbyname(host))
    except Exception as e:
        print("DNS", host, "GAGAL:", type(e).__name__, e)
