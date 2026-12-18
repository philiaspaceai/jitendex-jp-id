# AI-PLAYBOOK — aturan menulis draft (entri changed/added)

Dokumen ini melengkapi `docs/draft-spec.md` + `docs/style-guide.md`. Semua aturan di sana berlaku.
Di sini fokus ke hal yang terbukti penting saat agent (Hermes / Claude Code / opencode / dll.)
menulis draft lewat LLM.

## Model & konfigurasi yang terbukti

- Penulis draft: model reasoning kuat (`muse-ember-1.1` saat produksi), `max_tokens` ≥ **32000**.
  Model thinking bisa membalas **kosong** bila `max_tokens` 1–2k — reasoning menghabiskan budget.
- Terjemahan pendek / memendekkan teks / tugas mekanis: model cepat (mis. `deepseek-v4.1-flash`),
  `max_tokens` ≥ 8000.
- Jangan satu panggilan untuk puluhan entri sekaligus; 1 entri per panggilan (atau ikuti `--limit`
  kecil) lebih aman untuk draft panjang. Selalu parse ulang JSON dan validasi struktur sebelum
  disimpan.

## Prompt inti (adaptasi dari pipeline produksi)

```
Kamu penulis drafter kamus Jitendex JP-ID (Jepang→Indonesia), format Yomitan v3.
Tulis SATU draft JSON untuk entri di bawah berdasarkan BRIEF.

ATURAN WAJIB:
1. Output HANYA JSON draft, tanpa penjelasan lain.
2. Bentuk: {"term": str, "reading": str, "concept": str, "kanji_box": null|{...},
   "groups":[{"pos":[kode...],"senses":[{"glosses":[str...],"note":str|null,
   "examples":[{"src":str,"id":str}],"xrefs":[{"term":str,"gloss":str}],
   "antonyms":[{"term":str,"gloss":str}],"explanation":str|null}]}]}
3. STRUKTUR WAJIB PERSIS seperti kerangka EN di brief: jumlah grup dan jumlah sense per grup.
   JANGAN menggabung atau menghapus sense.
4. groups[].pos = kode pos dari baris "gN pos: ..." di brief.
5. glosses 1–4 string pendek Indonesia; ≥2 sinonim/frasa bila mungkin; rekonstruksi makna dari
   4 kamus di brief — JANGAN terjemahan mentah bahasa Inggris.
6. note wajib bila brief memuat info pemakaian/register/etimologi/表記.
7. examples: hanya src yang ada di brief; id = terjemahan JP→ID langsung; jangan kosong.
8. xrefs: term persis dari brief, gloss singkat Indonesia. antonyms/explanation sesuai brief.
9. Kotak sumber: field explanation / literally / figuratively (+ *2 untuk dua kotak berlabel sama).
10. Jangan mengarang src atau term di luar brief.

BRIEF:
<isi briefs/bank<b>_<i:04d>.txt>
```

Simpan hasil ke `work/updates/<rev>/drafts/bank<b>_<i:04d>.json`.
`build_drafts.py` akan mengecek & membuild; perbaiki dari `build_errors.json`.

## Kasus khusus

- **Redirect**: task `kind="redirect"` tidak perlu draft. Jangan menulis apa pun.
- **Contoh**: model kadang menulis teks JP ke `src` — `src` harus angka dari `[src]` di brief.
  Kalau `examples_all` kosong, kosongkan `examples` (jangan mengarang contoh).
- **Sense hilang / struktur beda** → draft ditolak `build_drafts.py`; jangan "menyesuaikan" dengan
  mengurangi sense. Ikuti kerangka EN.
- **Labelling**: label Inggris (`Explanation`, `Literally`, `Figuratively`, `Note`) tidak boleh
  muncul di entri final; builder yang memberi label Indonesia.
- **Concept** wajib bahasa Indonesia (bukan salinan gloss EN). Panjang wajar ≤ ~250 karakter.
- **Gloss** hindari kalimat panjang > 90 karakter (gaya; bukan kegagalan gate).
- **Kata Inggris** di gloss/terjemahan hanya untuk proper noun, wasei-eigo, judul, singkatan.

## Skala

Diff upstream biasa: puluhan–ribuan entri `changed` (bukan 432k). `prepare_update.py` membuatkan
bundle & brief; kerjakan per batch kecil, commit/checkpoint hasil draft di `work/` (tidak ikut git).
Jangan menjalankan ulang pipeline produksi penuh untuk update kecil.
