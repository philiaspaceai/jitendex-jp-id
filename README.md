# Jitendex JP-ID

[![Situs](https://img.shields.io/badge/situs-philiaspaceai.github.io%2Fjitendex--jp--id-3fb950)](https://philiaspaceai.github.io/jitendex-jp-id/)
[![Rilis](https://img.shields.io/github/v/release/philiaspaceai/jitendex-jp-id?label=rilis)](https://github.com/philiaspaceai/jitendex-jp-id/releases/latest)
[![Lisensi data](https://img.shields.io/badge/data-CC%20BY--SA%204.0-lightgrey)](LICENSE)
[![Lisensi kode](https://img.shields.io/badge/kode-MIT-blue)](LICENSE-CODE)

**Kamus Jepang–Indonesia (Japanese–Indonesian dictionary) untuk Yomitan**, hasil lokalisasi
1:1 dari [Jitendex JP–EN](https://jitendex.org) (© Stephen Kraus, CC BY-SA 4.0).
437.367 entri · 219 term bank · 249 media · format Yomitan v3 (`sequenced: true`).
Situs panduan & FAQ: **https://philiaspaceai.github.io/jitendex-jp-id/**

- Makna tiap entri **direkonstruksi dari empat kamus monolingual Jepang** (広辞苑, 旺文社国語辞典,
  三省堂国語辞典, 新明解国語辞典) — bukan terjemahan mentah dari bahasa Inggris.
- Struktur (grup, sense, contoh, xref, catatan, kotak penjelasan) **dicerminkan dari Jitendex JP–EN**.
- Contoh kalimat Jepang dari Tatoeba, diterjemahkan langsung Jepang → Indonesia.

## Pasang di Yomitan

1. Buka **Yomitan → Settings → Dictionaries**.
2. **Import** dari URL zip rilis terbaru:

   ```
   https://github.com/philiaspaceai/jitendex-jp-id/releases/latest/download/jitendex-jp-id.zip
   ```

   (Bisa juga unduh zip-nya lewat browser lalu import file — tapi dengan import dari URL, update
   otomatis bisa dipakai.)
3. Setelah terpasang, klik **Check for updates** di halaman yang sama saat ada rilis baru.
   Yomitan membaca `indexUrl` di dalam `index.json`, membandingkan `revision`, lalu menawarkan
   tombol **Update** (unduh dari `downloadUrl`) tanpa perlu hapus-pasang manual.

## Versi & update

- `revision` = tanggal build `YYYY.MM.DD.N` (naik monoton).
- Tiap rilis = GitHub Release `v<revision>` berisi 2 aset: `jitendex-jp-id.zip` + `index.json`.
- Basis data yang dipakai dicatat di [`upstream.lock.json`](upstream.lock.json); riwayat di
  [`CHANGELOG.md`](CHANGELOG.md).

## Isi repo

```
index.json            index Yomitan (dengan field auto-update)
upstream.lock.json    provenance: revisi & sha256 Jitendex asli yang dipakai, ringkasan audit
upstream/manifest.jsonl.gz  manifest entri sumber untuk diff update berikutnya
assets/               styles.css, tag_bank_1.json (aset Yomitan)
schemas/              skema Yomitan v3 yang dipakai validator
scripts/pipeline/     fetch_entry, chunk_brief, entry_builder, prepare_update, build_drafts
scripts/update/       source_manifest, update_from_source, merge_into_zip, make_index, release
scripts/audit/        run_gates (gate rilis), + validator legacy
docs/                 ARCHITECTURE, UPDATE-GUIDE, AI-PLAYBOOK, draft-spec, style-guide, LICENSING
AGENTS.md             kontrak untuk AI agent (Hermes, Codex, opencode, Claude Code, dll.)
```

## Update dari Jitendex baru

Ikuti [`docs/UPDATE-GUIDE.md`](docs/UPDATE-GUIDE.md). Agent AI cukup membaca
[`AGENTS.md`](AGENTS.md) lalu `docs/UPDATE-GUIDE.md`. Ringkasnya:

1. `source_manifest.py` → `update_from_source.py` → `prepare_update.py` (bundle + brief).
2. Agent menulis draft untuk entri `changed`/`added` (aturan di `docs/AI-PLAYBOOK.md`);
   `build_drafts.py` merender draft jadi entri.
3. `merge_into_zip.py` merakit zip baru (entri tak berubah diambil dari zip rilis lama).
4. `run_gates.py` (wajib lulus) → `make_index.py` revision baru → `release.py`.

Butuh untuk update penuh: zip Jitendex baru + **4 kamus referensi** (tidak didistribusikan repo;
sediakan sendiri di `dictionaries/references/`). Tanpa itu, agent wajib berhenti — tidak boleh mengarang.

## Kredit & lisensi

Data kamus: **CC BY-SA 4.0** (lihat [`LICENSE`](LICENSE) & [`NOTICE.md`](NOTICE.md)).
Kode: **MIT** (lihat [`LICENSE-CODE`](LICENSE-CODE)). Cara memakai ulang: lihat [`docs/LICENSING.md`](docs/LICENSING.md).

Repo ini tidak berafiliasi resmi dengan Jitendex, EDRDG, Tatoeba, atau proyek Yomitan.
