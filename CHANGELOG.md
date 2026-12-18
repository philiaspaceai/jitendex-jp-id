# Changelog

Format: rilis diberi tag `v<revision>`; `revision` = tanggal build `YYYY.MM.DD.N` (angka naik monoton,
dibandingkan Yomitan per angka). Basis data dicatat di `upstream.lock.json`.

## 2026.12.18.0 — 2026-12-18

# Changelog

Format: rilis diberi tag `v<revision>`; `revision` = tanggal build `YYYY.MM.DD.N` (angka naik monoton,
dibandingkan Yomitan per angka). Basis data dicatat di `upstream.lock.json`.

## 2026.12.18.0 — 2026-12-18

Rilis publik pertama.

- 432.643 entri, 217 term bank, 249 media — diturunkan 1:1 dari Jitendex JP–EN rev 2026.06.06.0
  (sha256 `c27400a8…`), dilokalisasi ke bahasa Indonesia.
- Makna direkonstruksi dari 4 kamus monolingual Jepang; contoh kalimat Tatoeba diterjemahkan JP→ID.
- Audit: validasi skema 432.643/432.643 OK; 0 defisit struktur (kecuali 37 entri span ® yang
  terdokumentasi); 50.804 kotak contoh semuanya ber-terjemahan; bundle mismatch 0.
- Repo ini dilengkapi field auto-update Yomitan (`isUpdatable`, `indexUrl`, `downloadUrl`) dan
  panduan update berbasis AI di `AGENTS.md` + `docs/UPDATE-GUIDE.md`.

## 2026.12.18.0 — 2026-12-18

Rilis publik pertama.

- 432.643 entri, 217 term bank, 249 media — diturunkan 1:1 dari Jitendex JP–EN rev 2026.06.06.0
  (sha256 `c27400a8…`), dilokalisasi ke bahasa Indonesia.
- Makna direkonstruksi dari 4 kamus monolingual Jepang; contoh kalimat Tatoeba diterjemahkan JP→ID.
- Audit: validasi skema 432.643/432.643 OK; 0 defisit struktur (kecuali 37 entri span ® yang
  terdokumentasi); 50.804 kotak contoh semuanya ber-terjemahan; bundle mismatch 0.
- Repo ini dilengkapi field auto-update Yomitan (`isUpdatable`, `indexUrl`, `downloadUrl`) dan
  panduan update berbasis AI di `AGENTS.md` + `docs/UPDATE-GUIDE.md`.
