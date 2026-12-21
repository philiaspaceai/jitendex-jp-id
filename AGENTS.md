# AGENTS.md — kontrak kerja untuk AI agent (Hermes, Codex, opencode, Claude Code, dll.)

Kamu adalah agent yang diminta memperbarui / memelihara **Jitendex JP-ID** (kamus Yomitan
Jepang→Indonesia, turunan dari Jitendex JP–EN). Baca file ini seluruhnya sebelum bertindak,
lalu `docs/UPDATE-GUIDE.md` untuk perintah konkretnya.

## 1. Sumber kebenaran

- **Patokan struktur & isi = zip Jitendex JP–EN upstream** (bukan repo ini, bukan ingatanmu).
  Revisi & sha256 yang berlaku tercatat di `upstream.lock.json`.
- Struktur entri (jumlah grup, jumlah sense, contoh, xref, sinonim/antonim, catatan, kotak
  penjelasan) **wajib cermin 1:1** dengan sumber. Satu-satunya pengecualian terdokumentasi:
  `registered-trademark` (span ®, lihat §5).
- Makna/gloss **direkonstruksi dari 4 kamus monolingual Jepang** di bundle (広辞苑, 旺文社国語辞典,
  三省堂国語辞典, 新明解国語辞典). **Bukan** terjemahan mentah EN. Jangan mengarang, jangan
  menyalin dari sumber lain yang tidak ada di bundle.
- Bentuk final kamus: Yomitan v3 (lihat `docs/draft-spec.md`, `docs/style-guide.md`).

## 2. Aturan keras

1. **Jangan pernah mengedit entri hasil (`*_built.json`, isi zip) secara langsung.** Semua perubahan
   lewat draft JSON (`docs/draft-spec.md`) → `scripts/pipeline/entry_builder.py`.
2. **Jangan mengubah struktur** (grup/sense) agar "lebih enak dibaca". Ikuti kerangka EN di brief.
   Entri redirect (`redirect-glossary`) otomatis dibuild tanpa LLM.
3. `examples[].src` harus dari `bundle.en.summary.examples_all`; `examples[].id` wajib terjemahan
   JP→ID (bukan kosong, bukan bahasa Inggris). `xrefs[].term` persis dari brief.
4. Kotak penjelasan sumber berlabel `Explanation` / `Literally` / `Figuratively` → field draft
   `explanation` / `literally` / `figuratively` (dan `*2` untuk dua kotak berlabel sama).
   Label Inggris tidak boleh bocor ke entri final.
5. **Jangan commit**: `work/`, `dist/`, `dictionaries/`, 4 kamus referensi, snapshot zip upstream,
   token/API key/`.env`. `.gitignore` sudah menutup itu.
6. Jangan menambah field / format di luar `docs/draft-spec.md` tanpa memperbarui spec + builder.
7. Jangan memakai model untuk hal deterministik (redirect, xref tanpa gloss, sinkron `.pos`).

## 3. Peta repo

- `index.json` — index Yomitan + field auto-update (`isUpdatable`, `indexUrl`, `downloadUrl`).
  URL selalu `.../releases/latest/download/...`; jangan ganti ke path branch.
- `upstream.lock.json` — provenance & ringkasan audit rilis aktif.
- `upstream/manifest.jsonl.gz` — manifest entri upstream terakhir (bahan diff).
- `assets/` — `styles.css`, `tag_bank_1.json` untuk zip.
- `scripts/pipeline/` — `fetch_entry.py` (bundle dari 4 kamus ref), `chunk_brief.py` (brief EN),
  `entry_builder.py` (draft→entri), `prepare_update.py` (diff→tasks/bundle/brief),
  `build_drafts.py` (draft→built).
- `scripts/update/` — `source_manifest.py`, `update_from_source.py`, `merge_into_zip.py`,
  `make_index.py`, `release.py`.
- `scripts/audit/` — `run_gates.py` (gate rilis utama, berbasis zip), plus validator legacy
  (`validate_all.py`, `audit_struct.py`, `audit_examples.py`, `consistency.py`,
  `check_bundle_alignment.py`) yang butuh workdir penuh.
- `docs/` — `ARCHITECTURE.md`, `UPDATE-GUIDE.md`, `AI-PLAYBOOK.md`, `draft-spec.md`,
  `style-guide.md`, `LICENSING.md`.
- `site/` — situs GitHub Pages (SEO): `index.html`, `install.html` (JSON-LD FAQ/HowTo, OG),
  `robots.txt`, `sitemap.xml`, `llms.txt`, `og.png`; di-deploy oleh `.github/workflows/pages.yml`
  ke https://philiaspaceai.github.io/jitendex-jp-id/ . Saat rilis baru: perbarui teks revisi di
  `site/index.html` + `site/install.html` dan `lastmod` di `site/sitemap.xml`.
- `golden/`, `tests/` — smoke test.

## 4. Alur update singkat

```bash
# 0. siapkan state dasar
gh release download --repo philiaspaceai/jitendex-jp-id --pattern jitendex-jp-id.zip --dir work/base
mkdir -p work/upstream && cp /path/jitendex-baru.zip work/upstream/jitendex-new.zip
cp work/upstream/jitendex-new.zip dictionaries/jitendex.zip   # agar fetch_entry membaca sumber baru
# (dictionaries/references/*.zip = 4 kamus monolingual milikmu; tidak ada di repo)

# 1. diff + siapkan tugas
python3 scripts/update/source_manifest.py work/upstream/jitendex-new.zip \
    -o work/upstream/manifest.jsonl.gz --meta work/upstream/meta.json
python3 scripts/update/update_from_source.py --new-zip work/upstream/jitendex-new.zip \
    --old-manifest upstream/manifest.jsonl.gz --out work/updates/<rev>
python3 scripts/pipeline/prepare_update.py --new-zip work/upstream/jitendex-new.zip \
    --old-manifest upstream/manifest.jsonl.gz --out work/updates/<rev>

# 2. tulis draft untuk tiap task kind="draft" di work/updates/<rev>/drafts/
#    nama file: bank<b>_<i:04d>.json   (brief: work/updates/<rev>/briefs/…)

# 3. build + merge
python3 scripts/pipeline/build_drafts.py --workdir work/updates/<rev> \
    --drafts work/updates/<rev>/drafts --out work/updates/<rev>/built
python3 scripts/update/merge_into_zip.py --base-zip work/base/jitendex-jp-id.zip \
    --source-zip work/upstream/jitendex-new.zip --old-manifest upstream/manifest.jsonl.gz \
    --built-dir work/updates/<rev>/built --out dist/jitendex-jp-id.zip

# 4. gate (WAJIB lulus) — tanpa --skip-schema untuk rilis sungguhan
python3 scripts/audit/run_gates.py --zip dist/jitendex-jp-id.zip --source work/upstream/jitendex-new.zip

# 5. revision baru + rilis
cp work/upstream/manifest.jsonl.gz upstream/manifest.jsonl.gz
#    perbarui upstream.lock.json: upstream.revision/sha256/entries dari work/upstream/meta.json
python3 scripts/update/make_index.py --revision <YYYY.MM.DD.0>
GH_TOKEN=... python3 scripts/update/release.py --revision <YYYY.MM.DD.0> \
    --zip dist/jitendex-jp-id.zip --notes-file <catatan-rilis.md>
```

Detail lengkap + cara memeriksa hasil tiap langkah: `docs/UPDATE-GUIDE.md`.

## 5. Pengecualian yang diterima (dari rilis 2026.12.18.0)

- `registered-trademark`: 37 entri / 44 kotak. Di sumber, `®` adalah span di dalam teks gloss;
  builder menggabungkan gloss jadi string biasa. Jangan dianggap kegagalan gate.
- Lint heuristik "kata Inggris di gloss/contoh" (~3.720 entri) **false positive** untuk proper noun,
  wasei-eigo, judul, singkatan (`AND (operator logika)`, `City of London`, `not seperdelapan`).
  Jangan rewrite massal. Yang wajib 0: defisit struktur, kotak contoh kosong, label Inggris bocor,
  `KERANGKA EN`, skema invalid.
- `audit_struct`/`validate_all` legacy boleh menunjukkan sisa hanya jika sama dengan daftar di
  `upstream.lock.json`; pengecualian baru harus dicatat di lock & CHANGELOG.

## 6. Jebakan teknis yang sudah terbukti

- Di Jitendex ada **duplikat (term, reading)**. Bundle harus dibangun dari **slot sumber (bank,index)
  yang benar** (jangan lookup "match pertama" untuk `changed`); `prepare_update.py` sudah begitu.
  Jangan pakai `fetch()` sendirian untuk menentukan isi `en` — selalu override `en` dari slot.
- Model thinking (`muse-ember-1.1`) membalas **kosong** bila `max_tokens` kecil (1–2k): reasoning
  menghabiskan budget. Pakai `max_tokens` ≥ 8000 untuk edit kecil, 32000 untuk draft penuh.
  `deepseek-v4.1-flash` cukup untuk menerjemahkan/memendekkan teks.
- Teks referensi 4 kamus dipotong 1200 char/hit di brief (`TEXT_CAP`); bundle lengkap tetap ada.
- Sekuens `seq` (entry[6]) dipakai untuk urutan bank & identitas; jangan mengubahnya.
- Build zip harus streaming per bank; jangan load 432k entri sekaligus (OOM ±4 GB).
- Semua entri harus lolos skema `schemas/dictionary-term-bank-v3-schema.json` (validator memanggil
  `vs([e])` — schema berbentuk array). Jangan dedupe (term,reading): sumber punya duplikat.

## 7. Definition of Done

1. `run_gates.py` **pass** (tanpa `--skip-schema` untuk rilis) — 0 failure, pengecualian hanya yang
   tercatat di `upstream.lock.json`.
2. `upstream.lock.json` diperbarui (upstream rev/sha256/entries, counts, audit) dan
   `upstream/manifest.jsonl.gz` = manifest sumber baru.
3. `index.json` revision naik (angka bertitik) dan sama dengan `index.json` di dalam zip.
4. `CHANGELOG.md` punya bagian untuk revision baru.
5. `release.py` selesai → `https://github.com/philiaspaceai/jitendex-jp-id/releases/latest/download/index.json`
   berisi revision baru; asset zip ada.
6. Tidak ada file terlarang yang ter-commit (`git status` bersih; cek `.gitignore`).

## 8. Kalau tidak bisa lanjut

Berhenti dan tulis laporan jelas (apa yang kurang) bila: 4 kamus referensi tidak ada, zip sumber
tidak cocok sha256, `run_gates` gagal dan penyebabnya tidak jelas, atau perubahan akan melanggar
struktur. **Jangan** menebak/mengarang isi gloss atau contoh.

## 9. Alur update klasifikasi (sejak rilis 2026.12.21.0)

- Diff → `classify_update.py` (kind task + `identity_fix.jsonl`) → `mechanical_build.py` untuk
  semua task non-LLM → `prepare_llm_update.py` hanya untuk task `draft-*` → draft worker →
  `build_llm_drafts.py` → `merge_into_zip.py` v2 (pool base berbasis identitas + assert
  identitas output) → `run_gates.py`. Detail di `docs/UPDATE-GUIDE.md` §9.
- Jangan pakai `merge_into_zip.py` lama: urutan bank base zip (di-sort `seq` oleh `build_final.py`)
  ≠ urutan manifest; pool `(b,i)` akan menukar entri.
- Draft JP-ID boleh punya sense lebih banyak dari sumber (rekonstruksi 4 kamus); gate hanya
  menolak defisit.
