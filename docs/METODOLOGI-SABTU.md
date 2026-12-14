# Survival Index — hasil uji live & metodologi terkunci, Sabtu 12 Des 2026

## Yang terbukti jalan
- Endpoint megafilter Analyst bekerja live (kuota tersisa ±499,6 ribu kredit saat dicek 10:33 WIB). Filter umur yang benar: `pool_created_hour_min` / `pool_created_hour_max` (jam).
- Sort yang tersedia hanya `pool_created_at_desc` (tidak ada ascending — terverifikasi HTTP 400). Volume pool Solana sangat tinggi (~2.000 pool/jam terindeks), jadi jendela umur lebar (mis. 24–72 jam) yang diambil dari halaman awal hanya menjangkau tepi termudanya. Itu terlihat di sampel pagi 07:37 WIB (jendela 1–6 jam hanya berisi umur 1,01–1,36 jam).

## Metodologi yang dikunci (dari data nyata, bukan asumsi)
1. **Titik umur, bukan kohort lebar:** jendela 1 jam mulai di umur target 0, 1, 6, 24, 72, 168 jam, halaman disebar 1/10/25/50/75/100 supaya sampel menyebar ke seluruh jam itu. Label dashboard menyebut titik umur + ukuran sampel apa adanya.
2. **Unit = token:** pool didedupe per base token (diambil pool reserve tertinggi), jadi token dengan banyak pool tidak terhitung dobel.
3. **"Mati" = aktivitas berhenti:** metrik utama % token tanpa transaksi sama sekali dalam 24 jam terakhir — hanya sebanding untuk umur ≥24 jam (untuk pool <24 jam, transaksi kelahiran ikut terhitung, hasilnya selalu 0%). Pendamping: % volume 24 jam < $10.
4. **Reserve = proksi likuiditas, bukan vonis:** dilaporkan terpisah sebagai % reserve < $1.000 (tipis) dan < $100 (habis) + median reserve. Bukan klaim rug/scam.
5. **GT Score tidak dilaporkan:** field itu tidak ada di respons megafilter (terverifikasi dari daftar field live); mengambilnya per token tidak sebanding biayanya untuk sampel ratusan.
6. **Multi-snapshot wajib:** dua snapshot hari ini berbeda cukup besar (lihat bawah) karena tiap titik umur adalah kohort yang lahir di jam berbeda. Dashboard Minggu harus menampilkan rata-rata + rentang dari ≥3 snapshot, bukan satu angka tunggal.

## Angka live snapshot terkunci (12 Des 10:33 WIB, `data/cohort-sample-20261212-0333Z.json`)
Sampel 60–120 token per titik umur, total 616 token.

| Umur | Sampel | Tanpa tx 24j | Vol 24j < $10 | Reserve < $1.000 | Reserve < $100 | Median reserve |
|---|---|---|---|---|---|---|
| <1 jam | 94 | — | 8,5% | 43,6% | 20,2% | $1.282 |
| 1 jam | 112 | — | 27,7% | 35,7% | 16,1% | $1.278 |
| 6 jam | 120 | — | 10,0% | 31,7% | 12,5% | $1.282 |
| 24 jam | 112 | 54,5% | 69,6% | 37,5% | 20,5% | $1.279 |
| 3 hari | 118 | 80,5% | 100% | 48,3% | 27,1% | $1.237 |
| 7 hari | 60 | 100% | 100% | 43,3% | 21,7% | $1.332 |

- Cerita utamanya konsisten dengan snapshot pagi: **kematian terlihat dari aktivitas yang berhenti, bukan reserve yang habis.** Di 3 hari, 80,5% token sampel tidak punya transaksi 24 jam terakhir dan 100% volumenya < $10, walau median reserve masih ±$1.237. Di 7 hari, 100% sampel (60 token) tanpa transaksi 24 jam.
- Median reserve datar ±$1.240–1.330 di semua umur — reserve bukan pembeda hidup/mati di populasi ini.
- pump-fun mendominasi semua titik umur (83–91% sampel).
- Sampel 7 hari hanya 60 token (halaman jauh kosong; rentang umur tercapai 168,0–168,4 jam) — ditampilkan apa adanya, tidak dipaksakan.
- Perbandingan snapshot pagi 07:37 WIB (metode jendela lebar, `data/cohort-sample-20261212-0037Z.json`): tanpa tx 24j di 24 jam 26,9% vs 54,5% siang ini; di 3 hari 88,1% vs 80,5%. Arah cerita sama, angka tunggal berayun — alasan aturan multi-snapshot di atas.

## Keterbatasan yang wajib ditulis di dashboard/README
- Sampel megafilter terindeks, bukan sensus semua token yang lahir; pool yang hilang dari indeks tidak terhitung.
- Cross-section per titik umur, bukan mengikuti token yang sama dari lahir sampai mati (longitudinal). Klaim dibatasi ke perbandingan antar-titik umur.
- Tiap titik umur lahir di jam/hari berbeda; kondisi pasar saat lahir ikut memengaruhi angka (terlihat dari ayunan antar-snapshot).
- Reserve adalah proksi likuiditas pool, bukan vonis rug/scam.
- Volume/transaksi 24 jam untuk pool <24 jam mencakup masa sejak lahir, jadi tidak sebanding langsung dengan pool tua.

## Artefak Sabtu
- `src/sample_cohorts.py` — pengambil data (dev lewat connector Muse; versi repo final baca `COINGECKO_API_KEY` dari environment). Kunci tidak pernah ditulis di file/repo/chat — terverifikasi grep bersih.
- `data/cohort-sample-20261212-0037Z.json` (pagi, jendela lebar) dan `data/cohort-sample-20261212-0333Z.json` (siang, metodologi terkunci).
- Direktori/repo terpisah dari AIDA Lens, tanpa kode/skor AIDA.

## Langkah berikutnya (sesuai jadwal)
- Minggu 13 Des: dashboard satu halaman + kartu share + generator teks laporan; ambil ≥3 snapshot untuk rata-rata + rentang; audit angka dan keterbatasan.
- Senin 14 Des: README, screenshot, rekaman demo, publish repo baru.
- Selasa 15 Des malam: submit manual oleh user, buffer ±12 jam sebelum deadline 16 Des 06:59 WIB.
