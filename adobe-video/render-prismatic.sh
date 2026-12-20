#!/usr/bin/env bash
# Adobe Stock 4K motion-graphics renderer (pure ffmpeg, no deps beyond ffmpeg).
# Concept: Prismatic Fintech Skyline Loop — candidate #1 from Kantor Divisi
# Video research 2026-12-18. Native 3840x2160, 12s seamless loop, 30fps.
# Every motion period divides 12s, so frame(t=12) == frame(t=0).
# Encode recipe from adobe-stock-video skill: fine grain + 32 Mbps target,
# ffprobe bitrate must be >=25 Mbps before portal upload.
set -euo pipefail
OUT="${1:-prismatic-fintech-skyline-loop-4k.mp4}"
DUR=12; FPS=30; W=3840; H=2160

# Glass columns on the right, copy space on the left.
# Heights oscillate with integer cycles per loop (seamless).
FILTER=""
COLS=16
for i in $(seq 0 $((COLS-1))); do
  X=$((2050 + i*105))
  BASE=$((620 + (i*137) % 780))
  AMP=$((90 + (i*53) % 140))
  CYC=$((1 + i % 3))
  PHASE=$(awk "BEGIN{printf \"%.3f\", $i*0.7}")
  case $((i % 4)) in
    0) COLOR="0x6366F1@0.55";;
    1) COLOR="0xD946EF@0.48";;
    2) COLOR="0xC7D2FE@0.42";;
    3) COLOR="0x818CF8@0.52";;
  esac
  FILTER="${FILTER}drawbox=x=${X}:y='2160-(${BASE}+${AMP}*sin(2*PI*${CYC}*t/12+${PHASE}))':w=72:h='${BASE}+${AMP}*sin(2*PI*${CYC}*t/12+${PHASE})':color=${COLOR}:t=fill,"
  # bright cap line riding the column top
  FILTER="${FILTER}drawbox=x=${X}:y='2160-(${BASE}+${AMP}*sin(2*PI*${CYC}*t/12+${PHASE}))-10':w=72:h=10:color=0xFFFFFF@0.85:t=fill,"
done
# horizon glow line + soft vignette feel via darkened bottom band
FILTER="${FILTER}drawbox=x=0:y=2148:w=3840:h=12:color=0xA5B4FC@0.35:t=fill"
FILTER="[0:v]${FILTER},gblur=sigma=2,noise=alls=4:allf=t,eq=brightness=0.02:saturation=1.15,format=yuv420p[v]"

ffmpeg -y -f lavfi -i "gradients=s=${W}x${H}:c0=0x1E1B4B:c1=0x4C1D95:c2=0x701A75:c3=0x111827:x0=0:y0=0:x1=${W}:y1=${H}:speed=0.008:d=${DUR}:r=${FPS}" \
  -filter_complex "$FILTER" -map "[v]" -t "$DUR" -r "$FPS" \
  -c:v libx264 -preset veryfast -b:v 32M -minrate 28M -maxrate 45M -bufsize 60M \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
  -movflags +faststart -an "$OUT"

echo "== ffprobe =="
ffprobe -v error -select_streams v:0 \
  -show_entries stream=codec_name,width,height,r_frame_rate \
  -show_entries format=duration,bit_rate,size -of default=nw=1 "$OUT"
