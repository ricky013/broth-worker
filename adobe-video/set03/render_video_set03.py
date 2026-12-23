#!/usr/bin/env python3
"""
Adobe Stock Video Set 03 - seasonal Februari 2027 (brief papan baris 91,
koreksi mesin baris 93).

Render deterministik pure Python (Pillow) + ffmpeg. Tanpa kredensial,
tanpa aset eksternal, tanpa teks/kaligrafi/logo/orang.

Render final 4K dijalankan Broth di InstaBox (PaaS):
    python3 render_video_set03.py --all --outdir output
Syarat: python3, Pillow (pip install pillow), ffmpeg dengan libx264.

Spek per klip: 3840x2160, 12 detik, 30 fps, seamless loop
(semua gerak periodik 12 detik; frame t=12 identik frame t=0 sebelum grain),
grain halus anti-banding, encode target 32 Mbps (ffprobe >= 25 Mbps).

Opsi cek cepat:
    python3 render_video_set03.py --stills --outdir stills
    python3 render_video_set03.py --check-seam
    python3 render_video_set03.py --all --width 960 --height 540 --outdir preview
"""
import argparse
import hashlib
import math
import os
import random
import subprocess
import sys
from multiprocessing import Pool

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("Pillow belum terpasang. Jalankan: pip install pillow")

DURATION = 12.0
FPS = 30
DESIGN_W, DESIGN_H = 3840, 2160  # ruang desain; semua koordinat di skala ini

CLIPS = [
    "ramadan-fanous-lantern-loop-4k",
    "ramadan-crescent-arch-loop-4k",
    "eid-ketupat-weave-loop-4k",
    "lunar-red-lanterns-cloud-loop-4k",
    "lunar-plum-blossom-loop-4k",
]


# ---------------------------------------------------------------- utilitas
class Canvas:
    """Pembungkus ImageDraw dengan koordinat ruang desain 3840x2160."""

    def __init__(self, img):
        self.img = img
        self.d = ImageDraw.Draw(img, "RGBA")
        self.s = img.width / DESIGN_W

    def p(self, x, y):
        return (x * self.s, y * self.s)

    def pts(self, points):
        return [self.p(x, y) for x, y in points]

    def w(self, width):
        return max(1, int(round(width * self.s)))

    def poly(self, points, fill=None, outline=None, width=1):
        self.d.polygon(self.pts(points), fill=fill,
                       outline=outline, width=self.w(width))

    def line(self, points, fill, width=4, joint="curve"):
        self.d.line(self.pts(points), fill=fill, width=self.w(width), joint=joint)

    def ellipse(self, cx, cy, rx, ry, fill=None, outline=None, width=1):
        self.d.ellipse([self.p(cx - rx, cy - ry), self.p(cx + rx, cy + ry)],
                       fill=fill, outline=outline, width=self.w(width))

    def circle(self, cx, cy, r, fill=None, outline=None, width=1):
        self.ellipse(cx, cy, r, r, fill=fill, outline=outline, width=width)

    def arc(self, cx, cy, rx, ry, start, end, fill, width=4):
        self.d.arc([self.p(cx - rx, cy - ry), self.p(cx + rx, cy + ry)],
                   start=start, end=end, fill=fill, width=self.w(width))

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=1):
        self.d.rectangle([self.p(x0, y0), self.p(x1, y1)], fill=fill,
                         outline=outline, width=self.w(width))


_BG_CACHE = {}


def gradient(w, h, top, bottom):
    key = (w, h, top, bottom)
    if key in _BG_CACHE:
        return _BG_CACHE[key].copy()
    strip = Image.new("RGB", (1, 256))
    for i in range(256):
        f = i / 255
        strip.putpixel((0, i), tuple(int(top[c] + (bottom[c] - top[c]) * f)
                                      for c in range(3)))
    img = strip.resize((w, h)).convert("RGBA")
    _BG_CACHE[key] = img
    return img.copy()


def rot(x, y, cx, cy, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    dx, dy = x - cx, y - cy
    return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)


def star8_points(cx, cy, r_out, r_in, ang=0.0):
    pts = []
    for i in range(16):
        r = r_out if i % 2 == 0 else r_in
        a = ang + i * math.pi / 8
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def star5_points(cx, cy, r_out, r_in, ang=-math.pi / 2):
    pts = []
    for i in range(10):
        r = r_out if i % 2 == 0 else r_in
        a = ang + i * math.pi / 5
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def sparkle(c, cx, cy, r, color):
    c.poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
            (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
            (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
            (cx - r * 0.22, cy - r * 0.22)], fill=color)


def phase(t):
    return 2 * math.pi * (t % DURATION) / DURATION


# ---------------------------------------------------------------- elemen
def draw_fanous(c, pivot_x, pivot_y, length, scale, ang):
    """Lentera fanous gantung; berayun dari titik gantung (pivot)."""
    def T(x, y):
        # koordinat lokal: x relatif sumbu, y ke bawah dari pivot
        return rot(pivot_x + x * scale, pivot_y + y * scale,
                   pivot_x, pivot_y, ang)

    gold = (212, 164, 55, 255)
    gold_dark = (122, 77, 18, 255)
    amber = (255, 184, 77, 255)
    amber_light = (255, 220, 150, 255)
    bronze = (150, 98, 28, 255)

    top = length  # y lokal awal badan lentera
    # rantai + cincin
    c.line([T(0, 0), T(0, top - 60)], gold_dark, width=10 * scale)
    for i in range(1, 6):
        yy = (top - 60) * i / 6
        c.circle(*T(0, yy), 16 * scale, outline=gold, width=7 * scale)
    ring = T(0, top - 30)
    c.circle(ring[0], ring[1], 34 * scale, outline=gold, width=12 * scale)

    # kubah atas
    c.poly([T(-70, top), T(70, top), T(150, top + 110), T(-150, top + 110)],
           fill=bronze, outline=gold_dark, width=6 * scale)
    c.poly([T(-150, top + 110), T(150, top + 110), T(190, top + 170),
            T(-190, top + 170)], fill=gold, outline=gold_dark, width=6 * scale)

    # badan: segi enam meruncing
    body = [T(-190, top + 170), T(190, top + 170), T(270, top + 420),
            T(190, top + 760), T(-190, top + 760), T(-270, top + 420)]
    c.poly(body, fill=amber, outline=gold_dark, width=10 * scale)
    # cahaya dalam
    inner = [T(-120, top + 230), T(120, top + 230), T(175, top + 420),
             T(120, top + 700), T(-120, top + 700), T(-175, top + 420)]
    c.poly(inner, fill=amber_light)
    # rusuk vertikal panel
    for fx in (-0.66, -0.33, 0.0, 0.33, 0.66):
        x_top = 190 * fx
        x_mid = 270 * fx
        x_bot = 190 * fx
        c.line([T(x_top, top + 170), T(x_mid, top + 420), T(x_bot, top + 760)],
               gold_dark, width=9 * scale)
    # pita horizontal
    for yy, half in ((top + 300, 228), (top + 420, 270), (top + 580, 232)):
        c.line([T(-half, yy), T(half, yy)], gold_dark, width=8 * scale)
    # bintang delapan di tengah badan
    ctr = T(0, top + 465)
    c.poly(star8_points(ctr[0], ctr[1], 105 * scale, 46 * scale),
           fill=(146, 64, 20, 255), outline=gold, width=6 * scale)

    # alas + finial + rumbai
    c.poly([T(-190, top + 760), T(190, top + 760), T(130, top + 840),
            T(-130, top + 840)], fill=gold, outline=gold_dark, width=6 * scale)
    fin = T(0, top + 920)
    c.poly([T(0, top + 840), T(46, top + 920), T(0, top + 1010),
            T(-46, top + 920)], fill=bronze, outline=gold_dark, width=6 * scale)
    for dx in (-60, -30, 0, 30, 60):
        c.line([T(dx, top + 1010), T(dx * 1.3, top + 1160)],
               gold, width=7 * scale)


def draw_red_lantern(c, pivot_x, pivot_y, length, scale, ang):
    def T(x, y):
        return rot(pivot_x + x * scale, pivot_y + y * scale,
                   pivot_x, pivot_y, ang)

    red = (217, 43, 32, 255)
    red_dark = (150, 22, 18, 255)
    gold = (232, 184, 75, 255)
    gold_dark = (146, 98, 24, 255)
    top = length
    c.line([T(0, 0), T(0, top)], gold_dark, width=9 * scale)
    # tutup atas
    c.poly([T(-120, top), T(120, top), T(170, top + 70), T(-170, top + 70)],
           fill=gold, outline=gold_dark, width=6 * scale)
    # badan oval
    ctr = T(0, top + 330)
    # gambar oval terotasi sebagai poligon
    pts = []
    for i in range(64):
        a = i * 2 * math.pi / 64
        pts.append(T(330 * math.cos(a), top + 330 + 265 * math.sin(a)))
    c.poly(pts, fill=red, outline=red_dark, width=8 * scale)
    # rusuk vertikal mengikuti kelengkungan badan
    for fx in (-0.8, -0.55, -0.28, 0.0, 0.28, 0.55, 0.8):
        if fx == 0:
            rib = [T(0, top + 70), T(0, top + 590)]
        else:
            rib = []
            for i in range(25):
                a = -math.pi / 2 + i * math.pi / 24
                rib.append(T(330 * fx * abs(math.cos(a)) ** 0.35,
                             top + 330 + 265 * math.sin(a)))
        c.line(rib, gold, width=7 * scale)
    # pita tengah
    band = [T(330 * math.cos(a), top + 330 + 265 * math.sin(a))
            for a in [i * 2 * math.pi / 64 for i in range(64)]]
    c.line(band + [band[0]], red_dark, width=5 * scale)
    # tutup bawah + rumbai
    c.poly([T(-170, top + 590), T(170, top + 590), T(120, top + 660),
            T(-120, top + 660)], fill=gold, outline=gold_dark, width=6 * scale)
    for dx in range(-90, 91, 30):
        c.line([T(dx, top + 660), T(dx * 1.15, top + 880)],
               (240, 200, 90, 255), width=8 * scale)
    bead = T(0, top + 700)
    c.circle(bead[0], bead[1], 26 * scale, fill=red_dark, outline=gold,
             width=5 * scale)


def draw_xiangyun(c, cx, cy, scale, color, width=16):
    """Motif awan xiangyun: spiral + ekor mengalir."""
    # spiral luar
    pts = []
    turns = 1.6
    steps = 60
    for i in range(steps + 1):
        f = i / steps
        a = f * turns * 2 * math.pi
        r = scale * (0.18 + 0.82 * f)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a) * 0.78))
    c.line(pts, color, width=width)
    # ekor mengalir ke kanan
    tail = []
    for i in range(31):
        f = i / 30
        tail.append((cx + scale * (0.7 + 2.1 * f),
                     cy + scale * 0.55 * math.sin(f * math.pi * 1.2) + scale * 0.35 * f))
    c.line(tail, color, width=width)
    # lengkung atas
    c.arc(cx + scale * 1.15, cy - scale * 0.25, scale * 0.85, scale * 0.6,
          180, 360, color, width=width)


def draw_blossom(c, cx, cy, r, petal, center=(240, 190, 70, 255), ang=0.0):
    for i in range(5):
        a = ang + i * 2 * math.pi / 5
        px, py = cx + r * 0.62 * math.cos(a), cy + r * 0.62 * math.sin(a)
        pts = []
        for j in range(20):
            b = j * 2 * math.pi / 20
            lx = r * 0.55 * math.cos(b)
            ly = r * 0.38 * math.sin(b)
            pts.append((px + lx * math.cos(a) - ly * math.sin(a),
                        py + lx * math.sin(a) + ly * math.cos(a)))
        c.poly(pts, fill=petal)
    c.circle(cx, cy, r * 0.22, fill=center)
    for i in range(7):
        a = i * 2 * math.pi / 7
        c.circle(cx + r * 0.34 * math.cos(a), cy + r * 0.34 * math.sin(a),
                 r * 0.07, fill=(190, 120, 30, 255))


def crescent(c, cx, cy, r, color, bg_hint=None):
    """Bulan sabit: lingkaran dikurangi lingkaran offset (mask)."""
    size = int(r * 2 * c.s) + 8
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([0, 0, size, size], fill=255)
    off = int(r * 0.42 * c.s)
    md.ellipse([off, -int(r * 0.18 * c.s), size + off,
                size - int(r * 0.18 * c.s)], fill=0)
    layer = Image.new("RGBA", (size, size), color)
    c.img.paste(layer, (int((cx - r) * c.s), int((cy - r) * c.s)), mask)
    c.d = ImageDraw.Draw(c.img, "RGBA")


# ---------------------------------------------------------------- adegan
def scene_fanous(w, h, t):
    img = gradient(w, h, (4, 46, 38), (10, 92, 70))
    c = Canvas(img)
    p = phase(t)
    # bintang delapan besar berputar lambat di latar (sisi kiri/kanan)
    for cx, cy, r, direction in ((620, 1080, 540, 1), (3220, 1080, 540, -1)):
        c.poly(star8_points(cx, cy, r, r * 0.62, direction * p / 2),
               outline=(212, 164, 55, 70), width=10)
        c.poly(star8_points(cx, cy, r * 0.72, r * 0.45, direction * p / 2 + 0.2),
               outline=(212, 164, 55, 45), width=7)
    # taburan bintang kecil deterministik, tengah dibiarkan lapang (copy space)
    rng = random.Random(11)
    for _ in range(90):
        x, y = rng.uniform(0, DESIGN_W), rng.uniform(0, DESIGN_H)
        if 1300 < x < 2540 and 650 < y < 1650:
            continue
        tw = 0.55 + 0.45 * math.sin(p * 2 + rng.uniform(0, 6.28))
        sparkle(c, x, y, rng.uniform(10, 26),
                (255, 220, 150, int(150 * tw)))
    # lentera kiri/kanan berayun, tengah kosong untuk teks
    draw_fanous(c, 620, -40, 300, 1.05, 0.045 * math.sin(p))
    draw_fanous(c, 3220, -40, 300, 1.05, 0.045 * math.sin(p + math.pi))
    draw_fanous(c, 1230, -60, 170, 0.62, 0.06 * math.sin(p + 1.2))
    draw_fanous(c, 2610, -60, 170, 0.62, 0.06 * math.sin(p + 1.2 + math.pi))
    # lantai geometris bawah
    for i in range(13):
        x = 160 + i * 293
        c.poly(star8_points(x, 2050, 62, 28, p / 2),
               outline=(212, 164, 55, 110), width=6)
    return img


def scene_crescent_arch(w, h, t):
    img = gradient(w, h, (5, 34, 52), (11, 64, 74))
    c = Canvas(img)
    p = phase(t)
    gold = (226, 183, 84, 255)
    # taburan bintang
    rng = random.Random(23)
    for _ in range(130):
        x, y = rng.uniform(0, DESIGN_W), rng.uniform(0, DESIGN_H)
        tw = 0.5 + 0.5 * math.sin(p * 2 + rng.uniform(0, 6.28))
        sparkle(c, x, y, rng.uniform(8, 22), (255, 230, 170, int(160 * tw)))
    # bingkai lengkung geometris (pointed arch) ganda
    def arch_points(half_w, top_y, base_y):
        pts = [(1920 - half_w, base_y), (1920 - half_w, top_y + 640)]
        for i in range(1, 25):
            f = i / 24  # sisi kiri ke puncak
            x = 1920 - half_w * math.cos(f * math.pi / 2)
            y = top_y + 640 - 640 * math.sin(f * math.pi / 2) ** 0.8
            pts.append((x, y))
        for i in range(1, 25):
            f = i / 24  # puncak ke sisi kanan
            x = 1920 + half_w * math.sin(f * math.pi / 2)
            y = top_y + 640 * (1 - math.cos(f * math.pi / 2)) ** 0.8
            pts.append((x, y))
        pts.append((1920 + half_w, base_y))
        return pts

    # panel dalam lengkung sedikit lebih terang
    panel = arch_points(980, 170, 2160)
    c.poly(panel, fill=(13, 80, 88, 255))
    c.line(arch_points(980, 170, 2160), gold, width=30)
    c.line(arch_points(880, 260, 2160), (226, 183, 84, 170), width=10)
    # ornamen bintang delapan di sepanjang lengkung
    for i in range(9):
        f = i / 8
        a = math.pi * (1 - f)
        x = 1920 + 1030 * math.cos(a)
        y = 810 - 640 * math.sin(a) ** 0.9
        c.poly(star8_points(x, y, 58, 26, p / 2), fill=gold)
    # bulan sabit + bintang gantung, berayun halus dari puncak lengkung
    ang = 0.035 * math.sin(p)
    pivot = (1920, 210)
    hook = rot(1920, 640, pivot[0], pivot[1], ang)
    c.line([pivot, hook], gold, width=9)
    crescent(c, hook[0], hook[1] + 190, 265, gold)
    star_c = rot(1920 + 210, 700, pivot[0], pivot[1], ang)
    c.poly(star8_points(star_c[0], star_c[1], 120, 54, p / 3), fill=gold)
    # partikel emas naik di dalam lengkung (wrap periodik)
    rng = random.Random(37)
    for _ in range(70):
        x0 = rng.uniform(1050, 2790)
        cycles = rng.choice((1, 1, 2))  # siklus bulat agar seam identik
        y = 2160 - ((rng.uniform(0, 2160) + t / DURATION * 2160 * cycles) % 2160)
        sway = 26 * math.sin(p * 2 + x0)
        r = rng.uniform(6, 17)
        alpha = int(90 + 120 * (y / 2160))
        c.circle(x0 + sway, y, r, fill=(255, 214, 120, alpha))
    # copy space tengah-bawah dibiarkan bersih; alas geometris
    for i in range(11):
        x = 470 + i * 300
        c.poly(star8_points(x, 2035, 54, 24, -p / 2),
               outline=(226, 183, 84, 130), width=6)
    return img


def draw_ketupat(c, cx, cy, size, ang=0.0):
    """Ketupat: belah ketupat anyaman kotak-kotak miring + daun janur."""
    # janur di atas
    for dx, lean in ((-70, -0.5), (0, 0.0), (70, 0.5)):
        pts = []
        for i in range(21):
            f = i / 20
            x = cx + dx + lean * 260 * f * f
            y = cy - size - 430 * f + 130 * f * f
            pts.append((x, y))
        c.line(pts, (46, 158, 91, 255), width=34)
        c.line(pts, (120, 200, 110, 255), width=12)
    # badan: mask belah ketupat, isi anyaman (di-cache per ukuran)
    s = c.s
    box = int(size * 2 * s) + 8
    cache_key = ("ketupat", box)
    if cache_key in _BG_CACHE:
        weave, mask = _BG_CACHE[cache_key]
        _paste_ketupat(c, weave, mask, cx, cy, size, ang)
        return
    mask = Image.new("L", (box, box), 0)
    md = ImageDraw.Draw(mask)
    md.polygon([(box / 2, 0), (box, box / 2), (box / 2, box), (0, box / 2)],
               fill=255)
    weave = Image.new("RGBA", (box, box), (20, 102, 58, 255))
    wd = ImageDraw.Draw(weave)
    cell = box / 7
    greens = [(30, 122, 70, 255), (46, 158, 91, 255), (120, 190, 90, 255),
              (212, 184, 90, 255)]
    for row in range(-2, 10):
        for col in range(-2, 10):
            cxp = (col + (0.5 if row % 2 else 0)) * cell
            cyp = row * cell * 0.5
            pts = [(cxp, cyp - cell * 0.5), (cxp + cell * 0.5, cyp),
                   (cxp, cyp + cell * 0.5), (cxp - cell * 0.5, cyp)]
            wd.polygon(pts, fill=greens[(row + col) % 4],
                       outline=(10, 70, 40, 255), width=max(2, int(6 * s)))
    _BG_CACHE[cache_key] = (weave, mask)
    _paste_ketupat(c, weave, mask, cx, cy, size, ang)
    return


def _paste_ketupat(c, weave, mask, cx, cy, size, ang):
    s = c.s
    if ang:
        weave = weave.rotate(math.degrees(ang), resample=Image.BICUBIC,
                             expand=False)
        mask = mask.rotate(math.degrees(ang), resample=Image.BICUBIC,
                           expand=False)
    c.img.paste(weave, (int((cx - size) * s), int((cy - size) * s)), mask)
    c.d = ImageDraw.Draw(c.img, "RGBA")
    diamond = [(cx, cy - size), (cx + size, cy), (cx, cy + size),
               (cx - size, cy)]
    if ang:
        diamond = [rot(x, y, cx, cy, ang) for x, y in diamond]
    c.line(diamond + [diamond[0]], (212, 184, 90, 255), width=16)
    # ekor janur bawah
    for dx in (-46, 0, 46):
        pts = [(cx + dx + 40 * math.sin(i / 4), cy + size + i * 26)
               for i in range(11)]
        c.line(pts, (46, 158, 91, 255), width=22)


def scene_ketupat(w, h, t):
    img = gradient(w, h, (16, 84, 50), (10, 64, 40))
    c = Canvas(img)
    p = phase(t)
    # latar anyaman belah ketupat bergelombang
    greens = [(24, 110, 64, 255), (34, 134, 78, 255), (20, 96, 56, 255),
              (40, 148, 86, 255)]
    tile_w, tile_h = 480, 480
    for row in range(-1, 11):
        for col in range(-1, 10):
            cx = col * tile_w + (tile_w / 2 if row % 2 else 0)
            cy = row * tile_h * 0.5 + 120
            wave = 30 * math.sin(p + col * 0.75 + row * 0.55)
            pulse = 1 + 0.035 * math.sin(p + col * 0.6 - row * 0.4)
            hw, hh = tile_w / 2 * pulse, tile_h / 2 * pulse
            cy += wave
            pts = [(cx, cy - hh), (cx + hw, cy), (cx, cy + hh), (cx - hw, cy)]
            c.poly(pts, fill=(212, 184, 90, 255))
            inset = 0.965
            pts = [(cx, cy - hh * inset), (cx + hw * inset, cy),
                   (cx, cy + hh * inset), (cx - hw * inset, cy)]
            c.poly(pts, fill=greens[(row + col) % 4])
            inner = [(cx, cy - hh * 0.55), (cx + hw * 0.55, cy),
                     (cx, cy + hh * 0.55), (cx - hw * 0.55, cy)]
            c.line(inner + [inner[0]], (240, 220, 150, 90), width=5)
    # panel tengah krem lapang untuk copy space
    panel = [(1920, 330), (2760, 1080), (1920, 1830), (1080, 1080)]
    c.poly(panel, fill=(247, 238, 214, 235), outline=(212, 184, 90, 255),
           width=14)
    inner_panel = [(1920, 430), (2630, 1080), (1920, 1730), (1210, 1080)]
    c.poly(inner_panel, outline=(30, 122, 70, 160), width=7)
    # ketupat gantung kiri/kanan berayun berlawanan
    draw_ketupat(c, 560, 1180 + 26 * math.sin(p), 400)
    draw_ketupat(c, 3280, 1180 + 26 * math.sin(p + math.pi), 400)
    draw_ketupat(c, 1920, 1080 + 18 * math.sin(p + math.pi / 2), 300)
    return img


def scene_red_lanterns(w, h, t):
    img = gradient(w, h, (74, 10, 16), (140, 29, 24))
    c = Canvas(img)
    p = phase(t)
    # awan xiangyun emas mengalir (wrap horizontal periodik)
    flow = (t / DURATION) * 1500
    for row, (y, scale, alpha) in enumerate(
            ((420, 150, 120), (980, 190, 90), (1560, 160, 110),
             (1980, 200, 80))):
        offset = (flow * (1 if row % 2 == 0 else -1)) % 1500
        for i in range(-1, 4):
            x = i * 1500 + offset - 300
            draw_xiangyun(c, x, y, scale, (232, 184, 75, alpha), width=15)
    # lentera merah berayun
    draw_red_lantern(c, 760, -30, 260, 1.12, 0.04 * math.sin(p))
    draw_red_lantern(c, 3080, -30, 260, 1.12, 0.04 * math.sin(p + math.pi))
    draw_red_lantern(c, 1920, -40, 150, 0.8, 0.05 * math.sin(p + math.pi / 2))
    # kelopak/konfeti emas kecil melayang
    rng = random.Random(53)
    for _ in range(46):
        x = rng.uniform(0, DESIGN_W) + 60 * math.sin(p + rng.uniform(0, 6.28))
        y = rng.uniform(200, DESIGN_H)
        y += 30 * math.sin(p * 2 + x * 0.01)
        c.circle(x, y, rng.uniform(6, 14), fill=(255, 214, 120, 130))
    return img


def scene_plum(w, h, t):
    img = gradient(w, h, (250, 240, 220), (243, 217, 200))
    c = Canvas(img)
    p = phase(t)
    # matahari merah pucat kanan atas
    c.circle(3050, 520, 430, fill=(232, 150, 135, 120))
    c.circle(3050, 520, 430, outline=(201, 42, 58, 90), width=8)
    # awan xiangyun tipis krem-emas
    flow = (t / DURATION) * 1400  # sama dengan periode motif: seam identik
    for row, y in enumerate((360, 1760)):
        offset = (flow * (1 if row == 0 else -1)) % 1400
        for i in range(-1, 4):
            draw_xiangyun(c, i * 1400 + offset - 200, y, 130,
                          (201, 140, 80, 90), width=13)
    # ranting utama diagonal + cabang
    branch = [(-80, 420), (700, 560), (1500, 760), (2350, 1080),
              (3200, 1420), (3920, 1700)]
    c.line(branch, (74, 44, 32, 255), width=86)
    c.line(branch, (96, 60, 42, 255), width=44)
    branches = [
        [(700, 560), (1050, 300), (1500, 180)],
        [(1500, 760), (1850, 480), (2300, 380)],
        [(2350, 1080), (2700, 820), (3150, 760)],
        [(1500, 760), (1750, 1080), (2050, 1280)],
        [(3200, 1420), (3450, 1150), (3750, 1080)],
    ]
    for b in branches:
        c.line(b, (74, 44, 32, 255), width=42)
        c.line(b, (96, 60, 42, 255), width=20)
    # bunga plum di sepanjang ranting
    rng = random.Random(67)
    spots = [(420, 500), (900, 620), (1250, 700), (1700, 840), (2100, 980),
             (2600, 1180), (3000, 1330), (3450, 1520), (1200, 330),
             (1650, 240), (2050, 500), (2550, 430), (2900, 880),
             (3350, 800), (1850, 1150), (3600, 1120), (700, 430),
             (2300, 1050)]
    petals = [(231, 84, 128, 255), (201, 42, 58, 255), (244, 140, 165, 255)]
    for i, (x, y) in enumerate(spots):
        r = rng.uniform(95, 150) * (1 + 0.03 * math.sin(p * 2 + i))
        draw_blossom(c, x, y, r, petals[i % 3], ang=rng.uniform(0, 6.28))
        # kuncup
        bx, by = x + rng.uniform(-190, 190), y + rng.uniform(-150, 150)
        c.circle(bx, by, rng.uniform(30, 46), fill=(201, 42, 58, 255),
                 outline=(150, 30, 44, 255), width=5)
    # kelopak jatuh loop (wrap vertikal periodik)
    rng = random.Random(71)
    for _ in range(38):
        x0 = rng.uniform(0, DESIGN_W)
        cycles = rng.choice((1, 1, 2))  # siklus bulat agar seam identik
        y = (rng.uniform(0, DESIGN_H) + t / DURATION * DESIGN_H * cycles) % DESIGN_H
        x = x0 + 90 * math.sin(p * 2 + x0 * 0.01)
        ang = p * 2 + x0
        r = rng.uniform(26, 48)
        pts = []
        for j in range(16):
            b = j * 2 * math.pi / 16
            lx, ly = r * math.cos(b), r * 0.55 * math.sin(b)
            pts.append((x + lx * math.cos(ang) - ly * math.sin(ang),
                        y + lx * math.sin(ang) + ly * math.cos(ang)))
        c.poly(pts, fill=(244, 140, 165, 215))
    return img


SCENES = {
    CLIPS[0]: scene_fanous,
    CLIPS[1]: scene_crescent_arch,
    CLIPS[2]: scene_ketupat,
    CLIPS[3]: scene_red_lanterns,
    CLIPS[4]: scene_plum,
}


# ---------------------------------------------------------------- render
def render_frame(name, t, width, height, supersample=1.5):
    """Satu frame RGBA pada resolusi supersample, lalu turun ke target."""
    sw = int(width * supersample)
    sh = int(height * supersample)
    img = SCENES[name](sw, sh, t)
    if supersample != 1.0:
        img = img.resize((width, height), Image.BICUBIC)
    return img.convert("RGB")


def check_seam(width=960, height=540):
    ok = True
    for name in CLIPS:
        a = render_frame(name, 0.0, width, height, supersample=1.0)
        b = render_frame(name, DURATION, width, height, supersample=1.0)
        ha = hashlib.sha256(a.tobytes()).hexdigest()[:12]
        hb = hashlib.sha256(b.tobytes()).hexdigest()[:12]
        same = ha == hb
        ok = ok and same
        print(f"seam {name}: t=0 {ha} t=12 {hb} {'IDENTIK' if same else 'BEDA!'}")
    return ok


def _frame_bytes(job):
    name, i, width, height, supersample = job
    return render_frame(name, i / FPS, width, height, supersample).tobytes()


def render_clip(name, outdir, width=3840, height=2160, supersample=1.5,
                jobs=4):
    os.makedirs(outdir, exist_ok=True)
    out_path = os.path.join(outdir, name + ".mp4")
    frames = int(DURATION * FPS)
    # Encode CBR-ish 32 Mbps: minrate=maxrate + filler HRD agar flat
    # graphics yang mudah dikompresi tetap >= 25 Mbps di ffprobe.
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(FPS), "-i", "-",
        "-vf", "noise=alls=5:allf=t+u,format=yuv420p",
        "-c:v", "libx264", "-profile:v", "high", "-level", "5.1",
        "-preset", "veryfast",
        "-b:v", "32M", "-minrate", "32M", "-maxrate", "32M",
        "-bufsize", "32M",
        "-x264-params", "nal-hrd=cbr:force-cbr=1",
        "-movflags", "+faststart",
        "-frames:v", str(frames),
        out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        job_list = [(name, i, width, height, supersample)
                    for i in range(frames)]
        if jobs and jobs > 1:
            with Pool(jobs) as pool:
                for i, data in enumerate(pool.imap(_frame_bytes, job_list,
                                                   chunksize=2)):
                    proc.stdin.write(data)
                    if i % 60 == 0:
                        print(f"{name}: frame {i}/{frames}", flush=True)
        else:
            for i, job in enumerate(job_list):
                proc.stdin.write(_frame_bytes(job))
                if i % 60 == 0:
                    print(f"{name}: frame {i}/{frames}", flush=True)
    finally:
        proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"ffmpeg gagal untuk {name} (rc={rc})")
    print(f"selesai: {out_path}")
    return out_path


def save_stills(outdir, width=3840, height=2160):
    os.makedirs(outdir, exist_ok=True)
    for name in CLIPS:
        frame = render_frame(name, 5.0, width, height)
        path = os.path.join(outdir, name + "-still-5s.jpg")
        frame.save(path, quality=92)
        print(f"still: {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--all", action="store_true", help="render kelima klip")
    ap.add_argument("--clip", choices=CLIPS, help="render satu klip")
    ap.add_argument("--stills", action="store_true",
                    help="simpan still frame detik 5 tiap klip")
    ap.add_argument("--check-seam", action="store_true",
                    help="verifikasi frame t=12 identik t=0")
    ap.add_argument("--outdir", default="output")
    ap.add_argument("--width", type=int, default=3840)
    ap.add_argument("--height", type=int, default=2160)
    ap.add_argument("--supersample", type=float, default=1.5)
    ap.add_argument("--jobs", type=int, default=4,
                    help="proses paralel render frame (1 = serial)")
    args = ap.parse_args()

    if args.check_seam:
        sys.exit(0 if check_seam() else 1)
    if args.stills:
        save_stills(args.outdir, args.width, args.height)
    names = CLIPS if args.all else ([args.clip] if args.clip else [])
    for name in names:
        render_clip(name, args.outdir, args.width, args.height,
                    args.supersample, args.jobs)
    if not (args.stills or names):
        ap.print_help()


if __name__ == "__main__":
    main()
