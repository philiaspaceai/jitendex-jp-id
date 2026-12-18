# Draft Spec — format output drafter

Drafter menulis **satu file JSON** (`work/draft_<term>.json`) dengan bentuk **persis** di bawah.
Skrip `scripts/entry_builder.py` akan mengubahnya menjadi entri Yomitan v3 final.

## Bentuk JSON

```json
{
  "term": "掛ける",
  "reading": "かける",
  "concept": "1 kalimat konsep bahasa Indonesia — wajib.",
  "kanji_box": {"label": "Kanji", "content": "掛 = …; 懸 = …"} ,
  "groups": [
    {
      "pos": ["v1", "vt", "uk"],
      "senses": [
        {
          "glosses": ["menggantung (mis. mantel)", "memasang (di dinding)"],
          "note": null,
          "examples": [{"src": "224960", "id": "Gantung mantelmu di hanger."}],
          "xrefs": [{"term": "壁にかける", "gloss": "menggantungkan sesuatu di dinding"}],
          "antonyms": [{"term": "外す", "gloss": "melepas"}],
          "explanation": null
        }
      ]
    }
  ]
}
```

## Aturan field
- `term`, `reading`: persis dari bundle (`bundle.en.entry_raw[0]`, `[1]`).
- `concept`: string, wajib. Lihat style-guide §2.
- `kanji_box`: `null` bila tidak relevan. `label` default "Kanji".
- `groups[].pos`: daftar kode POS **ambil dari bundle** (`bundle.en.summary.groups[].pos[].code`). Boleh menyusun ulang grup, tapi kode harus berasal dari entri tsb. Grup suffiks (kode `suf`, `n-suf`, dsb.) tetap dibuat sebagai grup terpisah di akhir (seperti sumber).
- `groups[].senses[]`:
  - `glosses`: array 1–4 string singkat (style-guide §3). Wajib.
  - `note`: string atau null. Style-guide §6.
  - `examples`: array; tiap item `{"src": "<id dari bundle>", "id": "<terjemahan JP→ID>"}`. Hanya pakai `src` yang ada di `bundle.en.summary.examples_all`. Maks. 1 contoh per sense (kecuali perlu 2). Boleh kosong.
  - `xrefs`: array; tiap item `{"term": "<persis dari bundle>", "gloss": "<padanan singkat>"}`. Kosongkan bila tidak ada di bundle.
  - `antonyms`: **wajib bila bundle sense punya `antonyms`** — salin `term` persis, terjemahkan `gloss` ke ID. Kosong = kotak antonim disalin apa adanya (glossary Inggris bocor + masuk review queue).
  - `explanation`: terjemahan isi kotak "Explanation" dari sumber (info-gloss). `null` bila tidak ada.
  - `literally`: terjemahan kotak "Literally" dari sumber; `null` bila tidak ada.
  - `figuratively`: terjemahan kotak "Figuratively" dari sumber; `null` bila tidak ada.
  - `explanation2` / `literally2` / `figuratively2`: untuk sense yang punya >1 kotak berlabel sama (jarang; urutan sesuai sumber).

## Kotak yang disalin otomatis (tanpa field draft)
- `lang-source` (asal kata; label + nama bahasa diterjemahkan otomatis).
- `graphic` (gambar + atribusi; apa adanya).
- Span level-sense (`span_codes` di bundle, mis. `arch`/`derog`) disalin & diterjemahkan otomatis.
- `token span_codes` boleh ditimpa lewat `tags: ["arch", ...]` bila perlu koreksi manual.


## Yang tidak boleh dilakukan
- Menambah field baru / mengganti nama field.
- Menulis teks Inggris di gloss/terjemahan.
- Mengarang `src` contoh atau `term` xref di luar bundle.
- Menulis penjelasan/markdown di luar JSON. Output = **JSON murni** (boleh di dalam pagar ```json, builder akan membersihkan).

## Rujukan silang cepat
- Bundle berisi: `en.summary` (glosses & struktur EN per sense), `en.summary.examples_all` (JP + EN + src), `refs.koujien/oubunsha/sanseido/shinmeikai[].flat` (teks kamus monolingual), `en.xref_pairs` (term + gloss + href).

## Langkah produksi (worker)
```bash
cd ~/STORAGE3/Project/jitendex-jp-id
python3 scripts/fetch_entry.py <term> [--reading <reading>]     # -> work/bundle_<term>.json
# tulis work/draft_<term>.json sesuai spec ini
python3 scripts/entry_builder.py work/draft_<term>.json --bundle work/bundle_<term>.json --out shards/<term>.json
.venv/bin/python scripts/validate.py shards/<term>.json          # wajib "X/X entri OK"
```

## Aturan toolchain (wajib)
- **Pakai script resmi apa adanya.** Jangan membuat salinan/fork script sendiri (fetch/frame/parser) — hasil fork tidak bisa diverifikasi.
- Kalau script resmi gagal: **jangan menambal sendiri**; catat error + lanjut dengan data yang ada, lalu laporkan di ringkasan akhir (pemilik repo akan memperbaiki).
- Sumber kebenaran data = `work/bundle_<term>.json` hasil `fetch_entry.py` + `.venv/bin/python scripts/validate.py`.

