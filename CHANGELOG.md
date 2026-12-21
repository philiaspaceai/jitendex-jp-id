# Changelog

Format: rilis diberi tag `v<revision>`; `revision` = tanggal build `YYYY.MM.DD.N` (angka naik monoton,
dibandingkan Yomitan per angka). Basis data dicatat di `upstream.lock.json`.

## 2026.12.21.0 — 2026-12-21

Update basis data ke Jitendex JP–EN revisi **2026.11.23.0** (sebelumnya 2026.06.06.0).

- **437.367 entri** (dari 432.643; +4.724), **219 term bank** (dari 217), 249 media — 1:1 dengan sumber.
- Diff sumber: 5.450 entri baru (2.708 redirect), 726 dihapus, 54.966 berubah:
  - 51.451 perubahan mekanis field (skor/urutan 51.415; tags/rules 36) — tanpa draft ulang;
  - 3.515 definisi berubah: 751 struktur (697 menambah sense; mis. 参る 5→13 sense), 1.487 edit konten
    (gloss/xref/note/contoh), 1.107 mekanis (forms/POS/span), 132 redirect-target;
  - 4.980 entri di-draft/ditulis ulang (2.742 baru + 751 struktur + 1.487 edit).
- Koreksi identitas: 360 entri `(term, reading)` rilis sebelumnya yang berbeda dari sumber dikoreksi
  (355 via identity-fix; sisanya ikut rebuild/removed).
- Tooling: `classify_update.py` (klasifikasi + `identity_fix.jsonl`), `mechanical_build.py`
  (build non-LLM), `prepare_llm_update.py` / `build_llm_drafts.py`, `merge_into_zip.py` v2
  (pool base berbasis identitas + assert tiap slot); alur didokumentasikan di `docs/UPDATE-GUIDE.md` §9.
- Audit: validasi skema 437.367/437.367 OK; 0 defisit struktur (kecuali 37 entri / 44 kotak span ®
  terdokumentasi); 51.386 kotak contoh semuanya ber-terjemahan; 0 label Inggris bocor; bundle mismatch 0.
- Golden: 参る (13 sense, 16 contoh), 掛ける (16 contoh), キャリア (1 contoh) OK.

## 2026.12.18.0 — 2026-12-18

Rilis publik pertama.

- 432.643 entri, 217 term bank, 249 media — diturunkan 1:1 dari Jitendex JP–EN rev 2026.06.06.0
  (sha256 `c27400a8…`), dilokalisasi ke bahasa Indonesia.
- Makna direkonstruksi dari 4 kamus monolingual Jepang; contoh kalimat Tatoeba diterjemahkan JP→ID.
- Audit: validasi skema 432.643/432.643 OK; 0 defisit struktur (kecuali 37 entri span ® yang
  terdokumentasi); 50.804 kotak contoh semuanya ber-terjemahan; bundle mismatch 0.
- Repo ini dilengkapi field auto-update Yomitan (`isUpdatable`, `indexUrl`, `downloadUrl`) dan
  panduan update berbasis AI di `AGENTS.md` + `docs/UPDATE-GUIDE.md`.
