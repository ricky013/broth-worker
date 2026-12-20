# Adobe Stock Video di InstaBox

Pembagian kerja (keputusan user 20 Des 2026): InstaBox = render berat
klip Adobe Stock 4K. Altare tetap antrean/pengawas + render Facts/RClip
+ hosting pin Pinterest.

## Flow otomatis yang sudah jalan

1. **Riset** — Kantor Adobe Stock Divisi Video: kandidat konsep dari
   demand map skill `adobe-stock-video`, dicek ke riwayat penolakan
   (87 file per 20 Des 2026) + klip yang sudah ada.
2. **Produksi Set** — konsep terpilih jadi proyek video di Kantor
   (target 5 klip, sub-konsep beda nyata, bukan recolor).
3. **Render** — script di folder ini jalan di InstaBox `broth-render`
   (4 vCPU/8 GiB, ffmpeg): native 3840x2160, loop seamless, bitrate
   target 32 Mbps, ffprobe wajib >=25 Mbps sebelum delivery.
4. **Metadata** — CSV Adobe (Filename,Title,Keywords,Category,Releases)
   dibuat di Kantor, dibundel SATU ZIP dengan MP4-nya.
5. **Siap Upload** — set tercatat di Kantor; ZIP di folder goal Adobe.
6. **Portal** — upload file MP4 satu-satu (portal menolak ZIP) +
   metadata per file/CSV import + centang AI + Submit. Tidak ada API
   contributor; langkah ini lewat browser Broth atas izin user.

## Status 20 Des 2026

- Video Set 01: 4 klip In review, 1 ditolak Similar Content.
- Video Set 02 Soft Cellular: Siap Upload di Kantor (proyek 19, 5/5),
  ZIP 231 MB di folder goal, belum terlihat di portal per cek 20 Des —
  menunggu upload portal + Submit.
- Kandidat riset berikutnya: Prismatic Fintech Skyline Loop (tes render
  InstaBox), Solar Wind Current Landscape, Sido Mukti Wax-Dye,
  Idulfitri Archway, Cream Wall Botanical Shadow.

## Render di InstaBox

```bash
cd ~/broth-worker && git pull
bash adobe-video/render-prismatic.sh ~/adobe-out/prismatic-fintech-skyline-loop-4k.mp4
```

Catatan: InstaBox Free auto-pause 30 menit idle dan tidak punya port
publik tetap — render dijalankan sebagai batch saat mesin bangun,
hasil diambil lewat panel/terminal, bukan antrean selalu-nyala.
