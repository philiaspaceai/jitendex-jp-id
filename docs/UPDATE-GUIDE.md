# UPDATE-GUIDE — memperbarui Jitendex JP-ID dari rilis Jitendex baru

Dokumen ini untuk agent AI **atau** manusia. Kontrak & larangan ada di `AGENTS.md` — baca dulu.
Semua perintah dijalankan dari root repo. Python 3.10+; `pip install fastjsonschema` (dipakai gate).

## 0. Persiapan

```bash
gh release download --repo philiaspaceai/jitendex-jp-id --pattern jitendex-jp-id.zip --dir work/base
mkdir -p work/upstream
# taruh zip Jitendex JP-EN baru di work/upstream/jitendex-new.zip
cp work/upstream/jitendex-new.zip dictionaries/jitendex.zip
```

- Butuh **4 kamus referensi** di `dictionaries/references/{koujien,oubunsha,sanseido,shinmeikai}.zip`
  (tidak ada di repo; sediakan salinan legalmu). Tanpa itu `prepare_update.py` gagal → berhenti.
- Cek sha256 zip baru dan catat. Revisi upstream ada di dalam zip (`index.json` sumber / meta).

## 1. Manifest & diff

```bash
python3 scripts/update/source_manifest.py work/upstream/jitendex-new.zip \
    -o work/upstream/manifest.jsonl.gz --meta work/upstream/meta.json
python3 scripts/update/update_from_source.py --new-zip work/upstream/jitendex-new.zip \
    --old-manifest upstream/manifest.jsonl.gz --out work/updates/<rev>
```

Keluaran: `work/updates/<rev>/{report.json,changed.jsonl,added.jsonl,removed.jsonl}`.
`<rev>` sebaiknya tanggal build baru, mis. `2027.01.02.0`.

## 2. Siapkan tugas + brief + bundle

```bash
python3 scripts/pipeline/prepare_update.py --new-zip work/upstream/jitendex-new.zip \
    --old-manifest upstream/manifest.jsonl.gz --out work/updates/<rev>
```

Keluaran: `tasks.jsonl` (satu baris per entri changed/added: `{"b","i","t","r","s","kind"}`),
`bundles/bank<b>/<i:04d>_bundle.json`, `briefs/bank<b>_<i:04d>.txt` (untuk `kind="draft"`).
`kind="redirect"` tidak butuh draft (dibuild otomatis}.

## 3. Tulis draft

Untuk tiap task `kind="draft"`: baca `briefs/bank<b>_<i:04d>.txt`, tulis draft JSON sesuai
`docs/draft-spec.md`, simpan di `work/updates/<rev>/drafts/bank<b>_<i:04d>.json`.
Aturan prompting, model, dan contoh: `docs/AI-PLAYBOOK.md`.

```bash
python3 scripts/pipeline/build_drafts.py --workdir work/updates/<rev> \
    --drafts work/updates/<rev>/drafts --out work/updates/<rev>/built
```

Kalau ada error (`build_errors.json`): perbaiki draft / ulangi. `build_drafts.py` memeriksa:
jumlah grup & sense = kerangka EN; `examples[].src` ada di `examples_all`; `id` tidak kosong; gloss terisi.

## 4. Rakit zip baru

```bash
python3 scripts/update/merge_into_zip.py --base-zip work/base/jitendex-jp-id.zip \
    --source-zip work/upstream/jitendex-new.zip --old-manifest upstream/manifest.jsonl.gz \
    --built-dir work/updates/<rev>/built --out dist/jitendex-jp-id.zip
```

Skrip mencocokkan entri sumber baru: hash tak berubah → ambil entri dari base zip (kunci
`term, reading, seq`); berubah/baru → ambil dari `--built-dir`; hilang → otomatis tidak ada.
Script gagal (`missing>0`) bila ada entri changed/added yang belum dibuild. Urutan bank mengikuti
zip sumber baru. `index.json` diambil dari root repo — pastikan revision sudah di-bump (langkah 6).

## 5. Gate

```bash
python3 scripts/audit/run_gates.py --zip dist/jitendex-jp-id.zip \
    --source work/upstream/jitendex-new.zip
```

Wajib `"pass": true`. Memeriksa: index.json (field auto-update), jumlah per bank = sumber,
defisit struktur (kecuali registered-trademark), semua kotak contoh punya `lang=id`,
tidak ada label Inggris bocor / `KERANGKA EN`, dan skema seluruh entri (lambat; untuk cepat
tambahkan `--skip-schema`, tapi rilis sungguhan harus tanpa itu). Simpan output: `--out work/gates-<rev>.json`.

## 6. Revision, provenance, changelog

```bash
python3 scripts/update/make_index.py --revision <rev>     # tulis index.json (field update ikut)
cp work/upstream/manifest.jsonl.gz upstream/manifest.jsonl.gz
```

- `upstream.lock.json`: perbarui `dictionary.revision`, `upstream.{revision,sha256,size_bytes,entries}`,
  `counts`, `audits` (hasil gate). `released_at` diisi otomatis oleh `release.py`.
- `CHANGELOG.md`: tambahkan bagian `## <rev> — YYYY-MM-DD` (release.py juga bisa menambah dari `--notes-file`).
- **Zip harus memuat index.json baru**: zip dirilis harus dirakit setelah `make_index.py`
  (merge_into_zip.py membacanya saat merakit; kalau index diubah setelah merge, rakit ulang
  atau rebuild). `release.py` menolak bila index di zip ≠ index repo.

## 7. Rilis

```bash
GH_TOKEN=<token philiaspaceai> python3 scripts/update/release.py --revision <rev> \
    --zip dist/jitendex-jp-id.zip --notes-file work/notes-<rev>.md
```

`release.py`: commit + push, `gh release create v<rev>` dengan asset zip + index.json,
lalu memverifikasi `https://github.com/philiaspaceai/jitendex-jp-id/releases/latest/download/index.json`
menunjuk revision baru. Syarat: release **bukan draft/prerelease** (gh default), tag `v<rev>`,
nama asset persis `jitendex-jp-id.zip` dan `index.json`.

## 7b. Situs (SEO) setelah rilis

Perbarui `site/index.html` (teks "Revisi terbaru"), `site/install.html`, dan `lastmod` di
`site/sitemap.xml`, commit & push (workflow `pages` auto-deploy). Setelah situs hidup, kirim ulang
IndexNow (key file `site/<key>.txt`; POST `https://api.indexnow.org/indexnow` dengan `host`
`philiaspaceai.github.io`, `key`, `keyLocation`, `urlList`). Google menyerap lewat sitemap/tautan;
submit manual di Search Console bila perlu.

## 8. Cek manual cepat

```bash
curl -sL https://github.com/philiaspaceai/jitendex-jp-id/releases/latest/download/index.json | python3 -m json.tool
curl -sIL https://github.com/philiaspaceai/jitendex-jp-id/releases/latest/download/jitendex-jp-id.zip | head -20
python3 tests/test_golden.py --zip dist/jitendex-jp-id.zip
```

## 9. Alur klasifikasi (dipakai rilis 2026.12.21.0+)

Update besar (banyak perubahan skor/tags) tidak perlu draft ulang semua:

1. `scripts/update/classify_update.py` — klasifikasi `changed`/`added` →
   `classified.jsonl` (kind: `patch-fields`, `rebuild`, `redirect`, `draft-new`,
   `draft-structure`, `draft-edit`) + `identity_fix.jsonl` (entri base yang
   `(term, reading)`-nya beda dari sumber).
2. `scripts/update/mechanical_build.py` — built untuk kind non-LLM (patch field,
   rebuild dari draft lama, redirect, identity-fix) → `built/`.
3. `scripts/pipeline/prepare_llm_update.py` — bundle/brief hanya untuk task `draft-*`;
   resumable (`--bank-mod/--bank-rem` untuk shard paralel).
4. Worker menulis draft; `scripts/pipeline/build_llm_drafts.py` — build draft LLM
   (longgar: jumlah sense draft >= sumber, gloss tidak kosong, `src` contoh valid).
5. `scripts/update/merge_into_zip.py` v2 — pool base dari identitas entri base
   (base zip diurut per bank berdasarkan `seq`, bukan urutan `(b,i)` manifest),
   hemat memori, dan assert identitas `(term, reading, seq)` tiap entri output.
6. Gate seperti biasa (`scripts/audit/run_gates.py`, tanpa `--skip-schema`).

Catatan: draft JP-ID boleh punya sense LEBIH banyak dari sumber (rekonstruksi 4 kamus);
gate hanya menolak defisit struktur.
