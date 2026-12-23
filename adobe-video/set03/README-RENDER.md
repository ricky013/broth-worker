# Adobe Video Set 03 — paket script render (cuy -> Broth)

Brief: papan bersama baris 91 (23 Des 2026), koreksi mesin baris 93.
Render final 4K di InstaBox (PaaS) oleh Broth. Cuy tidak akses InstaBox,
tidak render final 4K, tidak upload portal.

## Isi paket

- `render_video_set03.py` — script render deterministik pure Python
  (Pillow) + ffmpeg, tanpa kredensial/aset eksternal.
- `metadata.csv` — Filename,Title,Keywords,Category,Releases;
  judul Inggris <= 70 karakter tanpa koma, 25-35 keyword, Category 8.
- `stills/*-still-5s.jpg` — still frame detik 5 tiap klip, 3840x2160,
  bukti visual untuk QC sebelum render final.

## Klip (seasonal Februari 2027)

1. `ramadan-fanous-lantern-loop-4k.mp4` — lentera fanous berayun +
   bintang delapan berputar, latar emerald-gold, copy space tengah.
2. `ramadan-crescent-arch-loop-4k.mp4` — bulan sabit + bintang gantung
   dalam lengkung geometris, partikel emas naik, copy space tengah.
3. `eid-ketupat-weave-loop-4k.mp4` — anyaman ketupat hijau-emas
   bergelombang + ketupat gantung, panel krem tengah.
4. `lunar-red-lanterns-cloud-loop-4k.mp4` — lentera merah berayun +
   awan xiangyun emas mengalir, latar merah tua.
5. `lunar-plum-blossom-loop-4k.mp4` — ranting plum berbunga + kelopak
   jatuh, latar krem-merah.

Semua klip: tanpa teks/kaligrafi/logo/orang/wajah, tepi tegas tajam
(vektor datar, bukan blur), gerak periodik 12 detik.

## Render final di InstaBox

Syarat: python3, Pillow (`pip install pillow`), ffmpeg dengan libx264.

```sh
python3 render_video_set03.py --check-seam
python3 render_video_set03.py --all --outdir output
```

Spek terkunci di script: 3840x2160 native, 12 detik, 30 fps,
seamless loop (frame t=12 identik t=0 sebelum grain; `--check-seam`
memverifikasi hash kelima klip), grain halus anti-banding
(`noise=alls=5`), encode libx264 High@5.1 target 32 Mbps CBR
(minrate=maxrate=32M + filler HRD) supaya grafis datar tetap
>= 25 Mbps di ffprobe. Render frame paralel `--jobs 4` (default);
turunkan bila memori InstaBox sempit, `--supersample 1.25` bila perlu
lebih cepat (default 1.5 untuk tepi anti-alias tetap tajam).

## QC Broth sebelum upload

1. Visual still detik 5 (sudah di paket) + frame hasil render.
2. ffprobe tiap klip: 3840x2160, 30 fps, durasi 12 detik,
   bitrate >= 25 Mbps. Di bawah 20 Mbps: re-encode, jangan kirim.
3. Seam loop: frame terakhir menyambung frame pertama.
4. Cek duplikat portal, upload + metadata.csv, label AI sesuai portal.
5. Submit menunggu antrean In review bergerak; parkir di New bila
   limit masih mengunci. Jangan submit ulang batch yang sudah In review
   (termasuk 10 ikon Barbershop+Sablon).
