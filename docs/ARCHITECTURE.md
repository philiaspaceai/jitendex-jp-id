# ARCHITECTURE — peta repo & alur data

## Tiga lapisan

1. **Git repo (kecil)** — kode, dokumen, `index.json`, `upstream.lock.json`,
   `upstream/manifest.jsonl.gz`, schema, aset.
2. **GitHub Releases (artefak)** — per rilis `v<revision>`: `jitendex-jp-id.zip` + `index.json`.
   Yomitan membaca `indexUrl` (selalu `releases/latest/download/index.json`) → banding `revision` →
   unduh `downloadUrl`.
3. **Data besar / referensi (tidak dipublikasikan)** — `work/`, `dictionaries/references/*.zip`
   (4 kamus monolingual), snapshot zip upstream. Disiapkan lokal oleh pemilik/agent.

## Aliran update

```
Jitendex baru (zip)
   │ source_manifest.py
   ▼
manifests → update_from_source.py → changed/added/removed
   │ prepare_update.py
   ▼
bundles (fetch_entry.py; butuh 4 kamus referensi) + briefs (chunk_brief.py) + tasks.jsonl
   │ agent menulis draft JSON (docs/AI-PLAYBOOK.md, docs/draft-spec.md)
   ▼
build_drafts.py → entry_builder.py → built entry per (bank,index)
   │ merge_into_zip.py (base zip rilis lama + source zip baru + built baru)
   ▼
dist/jitendex-jp-id.zip (index.json dari repo)
   │ run_gates.py — semua gate wajib pass
   │ make_index.py (revision baru) + update lock/changelog/manifest
   ▼
release.py → GitHub Release v<revision> → Yomitan update
```

## Kenapa zip rilis lama jadi state

`work/` berisi 432k draft/built (GB-an) dan tidak masuk git. Update inkremental cukup mengganti
entri yang berubah: entri yang hash sumbernya sama diambil dari zip rilis lama berdasarkan kunci
identitas `(term, reading, seq)`; yang berubah/baru dari `build_drafts.py`. `merge_into_zip.py`
menyusun ulang array bank mengikuti urutan zip sumber baru, lalu menyalin media
(`jitendex/HanaMinA/*.svg` dll.) dari zip sumber.

## Peta scripts

- `pipeline/`: `fetch_entry.py` (bundle 4 kamus ref + ekstrak summary EN), `chunk_brief.py`
  (brief kerangka EN), `entry_builder.py` (draft → entri Yomitan), `prepare_update.py`,
  `build_drafts.py`.
- `update/`: `source_manifest.py`, `update_from_source.py`, `merge_into_zip.py`, `make_index.py`,
  `release.py`.
- `audit/`: `run_gates.py` (gate rilis berbasis zip). Validator legacy (`audit_struct.py`,
  `audit_examples.py`, `validate_all.py`, `consistency.py`, `check_bundle_alignment.py`) tetap
  disertakan; semuanya butuh workdir penuh `work/bank*/*_built.json`.

## Format index

`index.json` root = sumber kebenaran untuk zip (build/merge membaca file ini). Field auto-update
Yomitan: `isUpdatable: true`, `indexUrl`, `downloadUrl` (lihat `make_index.py`).
Field lain: `title`, `format: 3`, `revision`, `sequenced`, `author`, `url`, `description`,
`attribution`, `sourceLanguage`, `targetLanguage`.

## Provenance

`upstream.lock.json` menyimpan: revisi & sha256 zip Jitendex asli, jumlah entri/bank/media,
ringkasan audit (termasuk pengecualian yang diterima). `upstream/manifest.jsonl.gz` = manifest
entri upstream terakhir (baris `{"b","i","t","r","s","h"}`; `h` = sha1 JSON entri kompak).
