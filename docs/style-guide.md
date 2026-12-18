# Style Guide — Jitendex JP-ID

Panduan gaya bahasa & mutu untuk seluruh entri kamus JP→ID. **Wajib dibaca setiap worker.**

## 1. Prinsip inti
- Makna **direkonstruksi dari 4 kamus monolingual** (koujien, oubunsha, sanseido, shinmeikai), **bukan terjemahan dari bahasa Inggris Jitendex**. EN hanya dipakai sebagai kerangka struktur & pemetaan sense.
- Setiap klaim makna harus punya dasar di kamus JP. Tanpa dasar → buang.
- Bahasa Indonesia natural (bukan KBBI-kaku, bukan gaya mesin). Boleh tetap pakai istilah Jepang (kanji, kana, furigana, 送り仮名).

## 2. Konsep (kotak hijau paling atas)
- **1 kalimat**, memadukan (unify) makna dari seluruh kamus + seluruh sense.
- Singkat, padat, jelas; **tidak ambigu**; **tidak kependekan**; jangan cuma mengulang satu sense.
- Gaya: menjelaskan "apa yang dilakukan kata ini terhadap objeknya" secara netral, bukan daftar sinonim.
- Contoh disetujui (掛ける):
  > "Menautkan atau mengenakan sesuatu pada tumpuan, pihak, atau alat lain sehingga menjadi tertahan, tertutup, terbebani, aktif, atau menimbulkan keadaan baru."
- Checklist: (a) mencakup pemakaian utama & turunan, (b) tidak menyebut padanan EN, (c) tidak mengandung daftar.

## 3. Gloss per sense
- Bentuk: frasa singkat bahasa Indonesia. Verba mulai dengan **bentuk dasar** ("menggantung", bukan "to hang"/"digantung").
- 1 sense = 1–4 gloss pendek; sinonim dipisah `; ` (mis. "menyita; menagih (pajak)"). Kurung untuk memperjelas domain/pelaku: "menutupi (mis. selimut)".
- Maksimum ±60 karakter per gloss. Kalau lebih, pecah jadi gloss terpisah atau ringkas.
- **Tidak boleh ada sisa kata Inggris** (kecuali istilah yang memang notasi, mis. "kanji", "kana", "go (permainan)").
- Pembagian sense mengikuti bukti kamus: pecah kalau maknanya benar-benar beda (mis. transitif vs intransitif, arti konkret vs idiomatik), gabung kalau hanya nuansa.

## 4. Pemanfaatan 4 kamus
- **Koujien** — inti makna klasik & sejarah; pembagian ❶❷❸ bisa jadi kerangka grup.
- **Sanseido / Shinmeikai** — pemakaian modern, pembedaan nuansa, contoh kolokasi (「〜を掛ける」).
- **Oubunsha** — pembeda penulisan kanji (使い分け: 掛/懸/賭/架).
- Aturan bukti: sense inti ≥ 2 kamus; sense langka ≥ 1 kamus + contoh sah. Bila kamus berbeda, ikuti: klasik (Koujien) untuk inti, modern (Sanseido/Shinmeikai) untuk pemakaian kini, Oubunsha untuk kanji.

## 5. Contoh kalimat
- Sumber: contoh Tatoeba **kalimat Jepang** dari entri Jitendex (field `examples_all` di bundle, pakai `src` sebagai id).
- Terjemahkan **langsung JP→ID** oleh drafter. **Jangan** memakai/menyalin terjemahan Inggris; jangan pula menerjemahkan dari teks Inggris.
- Terjemahan natural & idiomatis, tetap setia pada kalimat Jepang; jangan menambah keterangan yang tidak ada.
- Pilih contoh yang benar-benar menggambarkan sense tempat ia diletakkan.

## 6. Kotak kanji (使い分け) & catatan
- Kotak kanji: dipakai bila satu entri memiliki beberapa kanji dengan makna berbeda (contoh 掛/懸/賭/架). Format ringkas: `掛 = …; 懸 = …; …`.
- Catatan sense (kotak kuning "Catatan"): penjelasan register/pemakaian penting saja (mis. keigo, kiasan, larangan). Jangan mengulang gloss.

## 7. Xref (Lihat juga)
- Gloss xref = padanan singkat istilah tujuan (bukan kalimat).
- Term xref harus **persis** salah satu term dari bundle (lihat `summaries.groups[..].senses[..].xrefs`), supaya href-nya dapat.

## 8. Larangan mutlak
- ❌ Menerjemahkan dari teks Inggris.
- ❌ Menambah sense yang tak berdasar kamus mana pun.
- ❌ Meninggalkan teks Inggris di output.
- ❌ Menyalin contoh: kalimat contoh harus JP asli + terjemahan ID sendiri.
- ❌ Mengubah struktur JSON draft (lihat draft-spec.md).

## 9. Checklist akhir sebelum output
1. Konsep: 1 kalimat, unify, tidak ambigu. 
2. Semua sense punya ≥2 gloss pendek; tidak ada EN.
3. Contoh hanya dari bundle (id `src` benar) & sudah diterjemahkan JP→ID.
4. Xref hanya dari bundle (term persis).
5. JSON valid sesuai draft-spec.
