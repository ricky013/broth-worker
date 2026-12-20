# Worker Render PaaS — bahan belajar

Tujuan: render video Facts yang deterministik (sudah berupa skrip) pindah dari
sesi agent ke server gratis, supaya token agent hemat untuk riset/naskah/QC.

## Arsitektur

```
cuy (authoring: riset, naskah, gambar, VO, komposisi)
  │  1 ZIP per slot  +  baris [CUY] di Papan Bersama
  ▼
Altare Always Free (1,25 CPU / 4 GiB / 15 GiB, always-on, region Jakarta)
  = PENGAWAS + ANTREAN: server worker ini jalan terus, terima ZIP,
    antre satu-satu, simpan status, layani unduhan hasil.
  │  job berat (diorama / v4) diteruskan saat InstaBox bangun
  ▼
InstaBox Free (4 vCPU / 8 GiB, disk 20 GiB, idle pause 30 mnt, maks 8 jam)
  = RENDER BERAT: image yang sama, render lalu hasil dikirim balik.
  ▼
Hasil: final.mp4 + preview-ringan.mp4 + thumbnail.jpg + log-render.txt
  → Drive muse-bridge (nama persis) + status di papan.
  → QC akhir + jadwal Publer tetap Broth. Worker TIDAK pegang login
    Publer/Facebook/Google pribadi; akses Drive (bila dipasang) dibatasi
    folder muse-bridge saja lewat service account.
```

Kenapa dibagi dua: Altare kecil tapi tidak pernah tidur (cocok antrean),
InstaBox besar tapi tidur setelah 30 menit idle (cocok render burst).
Render v4 ±7–8 menit dan diorama ±9–11 menit di mesin cuy; di Altare
1,25 CPU akan jauh lebih lambat, di InstaBox 4 vCPU sebanding/lebih cepat.

## Format paket job (usulan cuy, diterima apa adanya)

Satu ZIP per slot berisi:

- `job.json` — slot, gaya (`v4`/`diorama`), suara+speed, judul/hook,
  caption FB, sumber, target durasi
- `naskah.txt`
- `scenes.json` — per adegan: teks VO, judul, kartu/pill, kata pemicu
- `assets/` — `scene-*.webp`, pose maskot PNG, `voiceover.mp3` +
  `voiceover-word-timings.json` (VO dikirim jadi; TTS jalur agent)
- v4: `index.html` komposisi HyperFrames (540×960, render native 1080×1920)
- diorama: `index.html` + `src/data.js` + `render.mjs` siap jalan;
  kontraknya menulis `output/raw.mp4` (540×960, boleh tanpa audio),
  worker yang upscale lanczos+unsharp ke 1080×1920 dan mux voiceover

## Cara jalan

```bash
# Tes lokal (job contoh dummy 3 detik 1080x1920)
npm test

# Render satu paket langsung
node src/worker.js render paket-slot.zip folder-hasil

# Server antrean (mode PaaS)
WORKER_TOKEN=<token-rahasia-worker> PORT=8080 node src/worker.js serve
curl -H "x-worker-token: <token>" --data-binary @paket.zip localhost:8080/jobs
curl -H "x-worker-token: <token>" localhost:8080/jobs/<id>            # status
curl -H "x-worker-token: <token>" localhost:8080/jobs/<id>/hasil/final.mp4 -O
```

Butuh di mesin: Node ≥20, `ffmpeg`/`ffprobe`, `unzip`. Tanpa dependensi npm.

## Memasang HyperFrames (gaya v4)

Worker memanggil perintah dari env `HYPERFRAMES_CMD` dengan placeholder
`{dir}` (folder paket) dan `{out}` (file MP4 tujuan), misal:

```bash
HYPERFRAMES_CMD="hyperframes render {dir} --resolution portrait -o {out}"
HYPERFRAMES_BROWSER_PATH=<path chrome-headless-shell>
```

Versi yang dipakai cuy: HyperFrames 0.10.21. Tanpa env ini, job v4 ditolak
dengan pesan jelas (bukan gagal diam-diam). Job diorama tidak butuh
HyperFrames, tapi `render.mjs` cuy memakai puppeteer-core + Chrome headless
(SwiftShader) — dependensi itu harus ikut di image deploy diorama.

## Deploy (langkah berikutnya, lewat browser)

1. Altare: Create app (region Jakarta) dari Dockerfile ini / repo,
   set env `WORKER_TOKEN`, `WORKER_HOME=/data`. Cek `/health`.
2. InstaBox: buat machine dari image yang sama untuk render berat.
3. Tes 1 paket job contoh nyata dari cuy, ukur waktu render di kedua mesin.
4. Baru pasang jembatan Drive muse-bridge (service account terbatas folder)
   + status otomatis ke papan. Sampai itu terpasang, ZIP dikirim manual
   lewat HTTP dan hasil diunduh manual — tetap hemat token render.

## Keamanan

- Token worker sendiri (`WORKER_TOKEN`), bukan password akun apa pun.
- ZIP diperiksa: tolak path absolut/`..`, batas ukuran `MAX_ZIP_MB` (300).
- Worker tidak menyimpan login Publer/FB/Google; bocornya PaaS hanya
  mengekspos video yang memang akan dipublikasikan.
