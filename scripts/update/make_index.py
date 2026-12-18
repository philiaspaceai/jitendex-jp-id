#!/usr/bin/env python3
"""make_index.py — tulis `index.json` Jitendex JP-ID dengan field auto-update Yomitan.

Field yang dipakai Yomitan saat "Check for updates":
  revision     : angka dipisah titik (YYYY.MM.DD.N) — dibanding per angka
  isUpdatable  : true
  indexUrl     : URL index.json mentah rilis terbaru (lokasi cek versi)
  downloadUrl  : URL zip rilis terbaru

Pakai:
  python3 scripts/update/make_index.py --revision 2026.12.18.0
  python3 scripts/update/make_index.py --revision 2026.12.18.0 --repo philiaspaceai/jitendex-jp-id
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_REPO = "philiaspaceai/jitendex-jp-id"

DESCRIPTION = (
    "Versi Jepang→Indonesia dari Jitendex. Makna tiap entri direkonstruksi dari empat kamus "
    "monolingual Jepang (広辞苑, 旺文社国語辞典, 三省堂国語辞典, 新明解国語辞典); struktur identik "
    "dengan Jitendex JP-EN. Kalimat contoh Jepang bersumber dari Tatoeba; terjemahan Indonesia "
    "dibuat khusus untuk kamus ini."
)

ATTRIBUTION = (
    "Berdasarkan Jitendex © Stephen Kraus (CC BY-SA 4.0, https://jitendex.org). "
    "Data JMdict © Electronic Dictionaries Research Group (edrdg.org). "
    "Kalimat contoh dari Tatoeba (CC BY 2.0 FR). Glyph HanaMinA © Hanazono Font License / OFL. "
    "Makna & terjemahan Indonesia © 2026 proyek Jitendex JP-ID, dilisensikan CC BY-SA 4.0. "
    "Lihat NOTICE.md."
)


def make_index(revision, repo=DEFAULT_REPO):
    if not re.fullmatch(r"\d+(?:\.\d+){1,3}", revision):
        raise SystemExit(f"revision harus angka dipisah titik, mis. 2026.12.18.0 — dapat: {revision!r}")
    base = f"https://github.com/{repo}/releases/latest/download"
    return {
        "title": "Jitendex JP-ID",
        "format": 3,
        "revision": revision,
        "sequenced": True,
        "author": "Ren (philiaspaceai) — proyek Jitendex JP-ID",
        "url": f"https://github.com/{repo}",
        "description": DESCRIPTION,
        "attribution": ATTRIBUTION,
        "sourceLanguage": "ja",
        "targetLanguage": "id",
        "isUpdatable": True,
        "indexUrl": f"{base}/index.json",
        "downloadUrl": f"{base}/jitendex-jp-id.zip",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--revision", required=True)
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--out", default=os.path.join(ROOT, "index.json"))
    a = ap.parse_args()
    idx = make_index(a.revision, a.repo)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"wrote {a.out} revision={a.revision}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
