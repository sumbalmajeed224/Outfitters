#!/usr/bin/env python3
"""Junia at the top of the hill - 8 s, 24 fps animated shot from source.png.

Junia's face and pose are held exactly as painted. Around her:
  0-2.5 s  camera locked; the coach pulls away up the road into the mist,
           tail lights and their red road reflections fade.
  2.5-8 s  slow push-in toward Junia; a visible breath at ~2.6 s.
Throughout: rain, wind gusts lifting her loose braid and coat edge, puddle
ripples, mist drifting over the town and hills, a gentle sea shimmer.
Audio: diesel engine receding, coach creaks, rain, wind, a soft boot scuff,
the piano line continuing with one low string note joining, and the
narration if narration.wav/.mp3/.m4a is next to this script.

Usage:  python3 render.py          (needs numpy, Pillow, ffmpeg)
        python3 render.py preview 0 60 191   (writes _preview_*.png)
"""
import math, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "source.png")
OUT = os.path.join(HERE, "junia_hilltop.mp4")
FPS, DUR = 24, 8.0
N = int(FPS * DUR)
W, H = 1920, 1080
SR = 48000
rng = np.random.default_rng(11)

src = Image.open(SRC).convert("RGB")
SW, SH = src.size
base = np.asarray(src).astype(np.float32) / 255.0
yy, xx = np.mgrid[0:SH, 0:SW].astype(np.float32)


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * t * (t * (6 * t - 15) + 10)


def to_f(im):
    return np.asarray(im).astype(np.float32) / 255


def _box(a, r, axis):
    c = np.cumsum(np.pad(a, [(r + 1, r) if i == axis else (0, 0) for i in range(a.ndim)], mode="edge"), axis=axis)
    hi = np.take(c, np.arange(2 * r + 1, c.shape[axis]), axis=axis)
    lo = np.take(c, np.arange(0, c.shape[axis] - 2 * r - 1), axis=axis)
    return (hi - lo) / (2 * r + 1)


def blur(a, r):
    """Float Gaussian-like blur (three box passes), no 8-bit rounding."""
    b = max(1, int(round(r * 0.8)))
    out = a.astype(np.float32)
    for _ in range(3):
        out = _box(_box(out, b, 0), b, 1)
    return out


def poly_mask(pts, r):
    im = Image.new("L", (SW, SH), 0)
    ImageDraw.Draw(im).polygon(pts, fill=255)
    return to_f(im.filter(ImageFilter.GaussianBlur(r))) if r else to_f(im)


def fill_hole(img, hole):
    """Coarse-to-fine normalised-convolution fill of a masked area."""
    out = img.copy()
    keep = 1 - hole
    for r in (200, 100, 50, 24, 10):
        num = blur(img * keep[..., None], r)
        den = blur(keep, r)[..., None]
        w = np.clip(den * 6, 0, 1)
        fill = num / (den + 1e-6)
        out = img * keep[..., None] + hole[..., None] * (w * fill + (1 - w) * out)
    return out


# ------------------------------------------------------------------ coach
BUS_POLY = [(140, 140), (170, 98), (400, 96), (480, 158), (497, 225), (494, 335),
            (445, 388), (170, 390), (126, 348)]
BX0, BY0, BX1, BY1 = 115, 85, 505, 400
VP = (430.0, 238.0)  # where the road disappears up the hill
bus_hard = poly_mask(BUS_POLY, 0)
bus_alpha = poly_mask(BUS_POLY, 2.5)
plate = fill_hole(base, np.clip(blur(bus_hard, 3) * 1.4, 0, 1))
# the road behind the coach, lost in rain haze: darker trees/buildings above,
# a wet strip of road narrowing to the vanishing point, mottled fog texture
haze = np.array([0.30, 0.27, 0.27], np.float32)
hz = poly_mask(BUS_POLY, 18)[..., None]
_r = np.random.default_rng(3)
_n = _r.random((SH // 24 + 2, SW // 24 + 2)).astype(np.float32)
mottle = to_f(Image.fromarray((_n * 255).astype(np.uint8)).resize((SW + 48, SH + 48), Image.BICUBIC))[:SH, :SW]
upper = np.clip((330 - yy) / 160, 0, 1)
road_w = np.clip(1 - np.abs(xx - (VP[0] - (yy - VP[1]) * 0.55)) / (20 + (yy - VP[1]).clip(0) * 1.4), 0, 1) * (yy > VP[1])
road_col = np.array([0.42, 0.30, 0.20], np.float32)
plate = plate * (1 - 0.15 * hz) + haze * 0.15 * hz
plate = plate * (1 - hz * upper[..., None] * 0.5)
plate = plate + hz * road_w[..., None] * road_col * 0.35 * np.clip((yy - 250) / 140, 0, 1)[..., None]
plate = plate * (1 + hz * (mottle[..., None] - 0.5) * 0.35)
bus_rgb = base[BY0:BY1, BX0:BX1].copy()
bus_a = bus_alpha[BY0:BY1, BX0:BX1].copy()
# tail lights: red highlights inside the coach
red = np.clip((base[..., 0] - 0.5 * (base[..., 1] + base[..., 2]) - 0.25) / 0.3, 0, 1) * bus_hard
red_s = red[BY0:BY1, BX0:BX1]


def coach_state(t):
    """scale, opacity, tail light level of the departing coach."""
    p = smooth(t / 5.0)
    s = 1.0 - 0.24 * p
    op = 1.0 - 0.75 * smooth((t - 0.8) / 4.2)
    lights = 1.0 - smooth((t - 0.3) / 3.8)
    return s, op, lights


# spray and mist that swallow the coach as it goes
FOG_E = np.exp(-(((xx - 315) / 260) ** 2 + ((yy - 245) / 200) ** 2) ** 1.3).astype(np.float32)
FOG_COL = np.array([0.44, 0.38, 0.36], np.float32)
fog_tex = None  # built after fractal() is defined
# Junia (and her backpack) stand in front of all the mist
JUNIA = [(640, 0), (905, 0), (915, 300), (965, 941), (400, 941), (358, 700), (372, 455),
         (420, 378), (500, 300), (575, 238), (628, 175)]
front = 1 - poly_mask(JUNIA, 3)


def coach_fog(t):
    lvl = 0.12 + 0.62 * smooth((t - 0.4) / 4.0)
    off = int(t * 30)
    tex = fog_tex[:, off:off + SW]
    return (np.clip(0.55 + (tex - 0.5) * 1.6, 0, 1) * FOG_E * front * lvl)[..., None]


# red reflections on the wet road fade with the lights
ROAD_POLY = [(90, 385), (440, 385), (375, 470), (360, 760), (440, 941), (280, 941),
             (200, 700), (110, 560)]
refl_m = poly_mask([(70, 380), (450, 380), (460, 680), (60, 680)], 20) * (1 - bus_hard)
redness = np.clip(base[..., 0] - 0.5 * (base[..., 1] + base[..., 2]), 0, 1) * refl_m

# ------------------------------------------------------------------ wind / water warps
BRAID = [(690, 222), (726, 215), (760, 330), (776, 470), (762, 503), (736, 497), (740, 452),
         (736, 362), (702, 300)]
braid_m = poly_mask(BRAID, 5) * np.clip((yy - 250) / 240, 0, 1)
hand_m = poly_mask([(645, 350), (738, 350), (738, 460), (645, 460)], 6)
braid_m *= (1 - hand_m)
COAT_R = [(865, 470), (935, 470), (955, 941), (860, 941)]
coat_r_m = poly_mask(COAT_R, 10) * np.clip((yy - 470) / 470, 0, 1)
COAT_L = [(420, 780), (480, 780), (470, 941), (405, 941)]
coat_l_m = poly_mask(COAT_L, 8) * np.clip((yy - 780) / 160, 0, 1)
road_m = poly_mask(ROAD_POLY, 8) * (1 - bus_hard)
WALK = [(900, 720), (1050, 790), (1150, 941), (905, 941)]
walk_m = poly_mask(WALK, 8)
SEA = [(1450, 250), (1672, 250), (1672, 700), (1580, 700), (1500, 520), (1430, 400)]
sea_m = poly_mask(SEA, 10)


def gust(t):
    return 0.45 + 0.55 * (math.exp(-((t - 2.6) / 0.9) ** 2) + math.exp(-((t - 5.6) / 1.1) ** 2))


def warp(img, t):
    g = gust(t)
    dx = (braid_m * 2.6 * g * np.sin(2 * math.pi * 0.6 * t - yy * 0.018)
          + coat_r_m * 3.0 * g * np.sin(2 * math.pi * 0.5 * t - yy * 0.012)
          + coat_l_m * 1.8 * g * np.sin(2 * math.pi * 0.55 * t + 1.3 - yy * 0.015)
          + sea_m * 0.5 * np.sin(2 * math.pi * 0.35 * t + yy * 0.05))
    dy = (road_m * 0.8 * np.sin(2 * math.pi * 1.3 * t + xx * 0.09 + yy * 0.05)
          + walk_m * 0.7 * np.sin(2 * math.pi * 1.1 * t + xx * 0.08 - yy * 0.06)
          + sea_m * 0.8 * np.sin(2 * math.pi * 0.6 * t + xx * 0.04 - yy * 0.1)
          - braid_m * 0.8 * g * (0.5 + 0.5 * np.sin(2 * math.pi * 0.6 * t)))
    sx = np.clip(xx + dx, 0, SW - 1.001)
    sy = np.clip(yy + dy, 0, SH - 1.001)
    x0, y0 = sx.astype(int), sy.astype(int)
    fx, fy = (sx - x0)[..., None], (sy - y0)[..., None]
    a = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    b = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return a * (1 - fy) + b * fy


# ------------------------------------------------------------------ mist
def fractal(h, w, scales, seed):
    r = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    for s, amp in scales:
        small = r.random((h // s + 2, w // s + 2)).astype(np.float32)
        acc += amp * to_f(Image.fromarray((small * 255).astype(np.uint8)).resize((w + 2 * s, h + 2 * s), Image.BICUBIC))[:h, :w]
    return acc / sum(a for _, a in scales)


MIST_W = SW * 2
mist_tex = fractal(SH, MIST_W, [(160, 1.0), (60, 0.6), (24, 0.3)], 5)
mist_band = (poly_mask([(870, 130), (1672, 100), (1672, 360), (1300, 330), (870, 380)], 40) * 0.9
             + poly_mask([(870, 380), (1672, 300), (1672, 520), (870, 560)], 50) * 0.35
             )
MIST_COL = np.array([0.62, 0.58, 0.64], np.float32)
fog_tex = fractal(SH, SW + 400, [(90, 1.0), (36, 0.6), (14, 0.3)], 9)


def mist(t):
    off = int(t * 22) % SW
    tex = mist_tex[:, off:off + SW]
    return (np.clip((tex - 0.42) * 2.2, 0, 1) * mist_band * 0.32)[..., None]


# ------------------------------------------------------------------ puddle rings
RINGS = []
road_pts = [(x, y) for x, y in zip(rng.uniform(90, 460, 4000), rng.uniform(390, 940, 4000))
            if road_m[int(y), int(x)] > 0.9]
road_pts += [(x, y) for x, y in zip(rng.uniform(900, 1150, 1500), rng.uniform(720, 940, 1500))
             if walk_m[int(y), int(x)] > 0.9]
for _ in range(260):
    x, y = road_pts[rng.integers(len(road_pts))]
    RINGS.append((x, y, rng.uniform(-0.6, DUR), rng.uniform(0.45, 0.8)))


def rings(t):
    lay = Image.new("L", (SW, SH), 0)
    d = ImageDraw.Draw(lay)
    for (x, y, t0, life) in RINGS:
        a = t - t0
        if not (0 <= a < life):
            continue
        k = a / life
        depth = 0.4 + 0.6 * (y - 380) / 560  # nearer rings are larger
        rx = (2 + 13 * k) * depth
        ry = rx * 0.35
        d.ellipse([x - rx, y - ry, x + rx, y + ry], outline=int(120 * (1 - k)))
    return to_f(lay.filter(ImageFilter.GaussianBlur(0.5)))[..., None]


# ------------------------------------------------------------------ breath
BREATH = (2.5, 4.4)  # start, end
breath_parts = [(rng.uniform(-6, 6), rng.uniform(-4, 4), rng.uniform(0, 0.35), rng.uniform(0.8, 1.2)) for _ in range(18)]


def breath(t):
    if not (BREATH[0] <= t <= BREATH[1] + 0.2):
        return None
    lay = Image.new("L", (SW, SH), 0)
    d = ImageDraw.Draw(lay)
    for (ox, oy, delay, sc) in breath_parts:
        a = t - BREATH[0] - delay
        if a < 0:
            continue
        life = a / (BREATH[1] - BREATH[0] - delay)
        if life >= 1:
            continue
        x = 834 + ox + 40 * a * sc + 9 * math.sin(a * 3 + ox)
        y = 234 + oy + 14 * a * sc - 6 * a * a
        r = 4 + 20 * life * sc
        alpha = int(230 * math.sin(math.pi * min(1, life * 1.6)) * (1 - life))
        d.ellipse([x - r, y - r, x + r, y + r], fill=max(alpha, 0))
    return to_f(lay.filter(ImageFilter.GaussianBlur(6)))[..., None] * 0.85


BREATH_COL = np.array([0.86, 0.80, 0.74], np.float32)

# ------------------------------------------------------------------ camera
PUSH_START = 2.5
C0 = (SW / 2, SH / 2, float(SW))
C1 = (800.0, 418.0, SW / 1.16)


def camera(t):
    s = smooth((t - PUSH_START) / (DUR - PUSH_START)) * 0.6 + max(0.0, (t - PUSH_START) / (DUR - PUSH_START)) * 0.4
    cx = C0[0] + (C1[0] - C0[0]) * s
    cy = C0[1] + (C1[1] - C0[1]) * s
    cw = C0[2] * (C1[2] / C0[2]) ** s
    return cx, cy, cw


# ------------------------------------------------------------------ rain
RAIN = []
for layer, n, ln, sp, al in [(0, 650, 18, 1500, 60), (1, 360, 36, 2400, 85), (2, 80, 72, 3400, 60)]:
    for _ in range(n):
        RAIN.append((rng.uniform(-300, W + 100), rng.uniform(0, H), ln * rng.uniform(0.7, 1.3),
                     sp * rng.uniform(0.85, 1.15), al * rng.uniform(0.6, 1.2), layer))
ANG = math.radians(9)
RDX, RDY = math.sin(ANG), math.cos(ANG)  # wind from the left


def rain_layer(t):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for (x, y, ln, sp, al, li) in RAIN:
        p = (y + sp * t) % (H + 200) - 100
        px = x + RDX / RDY * (p - y)
        px = (px + 300) % (W + 400) - 300
        d.line([(px, p), (px + RDX * ln, p + RDY * ln)], fill=(205, 205, 215, int(al)), width=1 + (li == 2))
    return lay.filter(ImageFilter.GaussianBlur(0.6))


# ------------------------------------------------------------------ frame
def render_frame(i):
    t = i / FPS
    s, op, lights = coach_state(t)
    img = plate.copy()
    # departing coach, shrinking toward the vanishing point
    bw, bh = BX1 - BX0, BY1 - BY0
    nw, nh = max(2, int(bw * s)), max(2, int(bh * s))
    nx = VP[0] + (BX0 - VP[0]) * s
    ny = VP[1] + (BY0 - VP[1]) * s
    rgb = bus_rgb * (1 - red_s[..., None] * (1 - lights) * 0.85)
    crgb = to_f(Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).resize((nw, nh), Image.LANCZOS))
    ca = to_f(Image.fromarray((bus_a * 255).astype(np.uint8)).resize((nw, nh), Image.LANCZOS))
    # the further away, the more the rain haze swallows it
    crgb = crgb * s + haze * (1 - s)
    xi, yi = int(round(nx)), int(round(ny))
    a = (ca * op)[..., None]
    img[yi:yi + nh, xi:xi + nw] = img[yi:yi + nh, xi:xi + nw] * (1 - a) + crgb * a
    # tail light glow
    if lights > 0.01:
        for lx, ly in ((152, 290), (385, 290)):
            gx = VP[0] + (lx - VP[0]) * s
            gy = VP[1] + (ly - VP[1]) * s
            g = np.exp(-((xx - gx) ** 2 + (yy - gy) ** 2) / (2 * (10 * s + 3) ** 2))[..., None]
            img = img + g * np.array([0.9, 0.08, 0.05], np.float32) * 0.35 * lights * op
    # Junia + everything outside the coach is the original image
    keep_orig = 1 - bus_alpha
    img = img * (1 - keep_orig[..., None]) + base * keep_orig[..., None]
    # wet road reflections lose their red as the lights go
    fade = (redness * (1 - lights) * keep_orig)[..., None]
    img = img - fade * np.array([0.55, -0.06, 0.04], np.float32)
    cf = coach_fog(t)
    img = img * (1 - cf) + FOG_COL * cf
    img = warp(img, t)
    img = img + rings(t) * np.array([0.9, 0.8, 0.65], np.float32) * 0.35
    m = mist(t)
    img = img * (1 - m) + MIST_COL * m
    b = breath(t)
    if b is not None:
        img = img * (1 - b) + BREATH_COL * b
    img = np.clip(img, 0, 1)
    frame = Image.fromarray((img * 255 + 0.5).astype(np.uint8))
    cx, cy, cw = camera(t)
    ch = cw * H / W
    sc = cw / W
    frame = frame.transform((W, H), Image.AFFINE, (sc, 0, cx - cw / 2, 0, sc, cy - ch / 2), resample=Image.BICUBIC)
    frame = frame.convert("RGBA")
    frame.alpha_composite(rain_layer(t))
    return frame.convert("RGB")


# ================================================================== audio
def save_wav(path, data):
    data = np.clip(data, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((data * 32767).astype(np.int16).tobytes())


def fft_filter(x, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = np.clip((f - lo) / (lo * 0.5 + 1), 0, 1) * np.clip((hi - f) / (hi * 0.5) + 1, 0, 1)
    return np.fft.irfft(X * g, len(x))


def build_audio():
    n = int(SR * DUR)
    t = np.arange(n) / SR
    mix = np.zeros((n, 2))
    # rain
    for ch in range(2):
        r = fft_filter(rng.standard_normal(n), 900, 9000) * 0.05
        r += fft_filter(rng.standard_normal(n), 200, 1500) * 0.03
        ticks = np.zeros(n); idx = rng.integers(0, n, 3200); ticks[idx] = rng.uniform(-1, 1, 3200)
        r += fft_filter(ticks, 2500, 12000) * 0.25
        mix[:, ch] += r
    # wind gusts
    genv = np.array([gust(x) for x in t[::480]])
    genv = np.interp(t, t[::480], genv)
    for ch in range(2):
        w = fft_filter(rng.standard_normal(n), 150, 1100)
        mix[:, ch] += w / np.abs(w).max() * 0.07 * (genv - 0.35)
    # diesel engine receding (pans from left toward centre, fades, darkens)
    f0 = 34 + 10 * np.clip(t / 2.0, 0, 1) - 3 * np.clip((t - 2) / 3, 0, 1)
    ph = 2 * math.pi * np.cumsum(f0) / SR
    dist = np.clip(1 - np.array([smooth(x / 5.0) for x in t[::480]]), 0, 1)
    dist = np.interp(t, t[::480], dist)
    eng = np.zeros(n)
    for h in range(1, 14):
        eng += np.sin(h * ph + h * 0.7) / h * (dist ** (0.2 * h))  # high harmonics fade first
    eng *= 1 + 0.25 * np.sin(ph * 0.5)  # cylinder lumpiness
    rumble = fft_filter(rng.standard_normal(n), 30, 300) * 0.6
    eng = (eng / np.abs(eng).max() + rumble / np.abs(rumble).max() * 0.4) * 0.22 * dist ** 1.3
    eng *= np.clip(t / 0.15, 0, 1)
    pan = -0.55 + 0.4 * np.clip(t / 4, 0, 1)
    mix[:, 0] += eng * (1 - pan) / 2
    mix[:, 1] += eng * (1 + pan) / 2
    # coach creaks
    for st, f in ((0.25, 640), (0.85, 520), (1.6, 700)):
        L = int(0.35 * SR); tt = np.arange(L) / SR
        fr = f * (1 + 0.15 * np.sin(2 * math.pi * 3 * tt))
        sig = np.sign(np.sin(2 * math.pi * np.cumsum(fr) / SR)) * 0.5
        sig = fft_filter(sig, 400, 2500) * np.sin(math.pi * tt / 0.35) ** 2 * 0.025 * (1 - st / 2.5)
        a = int(st * SR)
        mix[a:a + L, 0] += sig * 0.75; mix[a:a + L, 1] += sig * 0.25
    # wet boot scuff as she shifts toward the town
    a = int(5.5 * SR); L = int(0.3 * SR); tt = np.arange(L) / SR
    sc = fft_filter(rng.standard_normal(L), 250, 3500) * np.sin(math.pi * tt / 0.3) ** 1.5 * 0.05
    sc += fft_filter(rng.standard_normal(L), 1500, 7000) * np.exp(-tt * 25) * 0.03
    mix[a:a + L, 0] += sc * 0.6; mix[a:a + L, 1] += sc * 0.4

    # music: the piano line continues + one low string note joins
    def piano(freq, start, vel):
        L = n - int(start * SR); tt = np.arange(L) / SR
        s = sum(np.sin(2 * math.pi * freq * h * tt * (1 + 0.0004 * h)) * (0.55 ** (h - 1)) * np.exp(-tt * (1.4 + h * 0.6))
                for h in range(1, 7))
        s *= np.minimum(1, tt / 0.004) * vel
        mix[int(start * SR):, 0] += s * 1.05; mix[int(start * SR):, 1] += s * 0.95
    for (st, f, v) in [(0.2, 110.00, 0.05), (1.3, 130.81, 0.045), (2.4, 123.47, 0.045),
                       (3.6, 98.00, 0.055), (4.9, 110.00, 0.05), (6.1, 146.83, 0.04), (7.0, 130.81, 0.04)]:
        piano(f, st, v)
    s_env = np.clip((t - 3.4) / 1.6, 0, 1) * np.clip((DUR - t) / 0.7, 0, 1)
    for ch in range(2):
        vib = 1 + 0.004 * np.sin(2 * math.pi * (5.2 + 0.3 * ch) * t)
        ph = 2 * math.pi * np.cumsum(55.0 * vib) / SR
        saw = sum(np.sin(k * ph) / k for k in range(1, 16))
        cello = fft_filter(saw, 40, 900)
        mix[:, ch] += cello / np.abs(cello).max() * 0.06 * s_env
    return mix


def build_voice(path):
    """Narration from narration.wav/.mp3/.m4a; returns False if none."""
    rec = next((os.path.join(HERE, f"narration.{e}") for e in ("wav", "mp3", "m4a")
                if os.path.exists(os.path.join(HERE, f"narration.{e}"))), None)
    if not rec:
        return False
    raw = path + ".raw.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", rec, "-af",
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,aresample=48000",
                    "-ac", "1", raw], check=True)
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", raw], capture_output=True, text=True).stdout)
    tempo = max(1.0, d / 7.1)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af",
                    f"atempo={tempo:.4f},highpass=f=80,aecho=0.8:0.5:40|75:0.10|0.06,"
                    f"adelay=500|500,apad=whole_dur={DUR},atrim=0:{DUR},pan=stereo|c0=c0|c1=c0,"
                    "loudnorm=I=-16:TP=-2", path], check=True)
    os.remove(raw)
    return True


def main():
    tmp = os.path.join(HERE, "_build")
    os.makedirs(tmp, exist_ok=True)
    amb = os.path.join(tmp, "amb.wav"); vo = os.path.join(tmp, "vo.wav")
    save_wav(amb, build_audio())
    has_vo = build_voice(vo)
    inputs = ["-i", amb] + (["-i", vo] if has_vo else [])
    if has_vo:
        fc = ("[1:a]apad[amb];[2:a]apad,asplit=2[v1][v2];[amb][v1]sidechaincompress=threshold=0.05:ratio=3:release=300[duck];"
              f"[duck][v2]amix=inputs=2:normalize=0,alimiter=limit=0.9,apad,atrim=0:{DUR}[a]")
    else:
        fc = f"[1:a]apad,alimiter=limit=0.9,atrim=0:{DUR}[a]"
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-"] + inputs +
        ["-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart", OUT],
        stdin=subprocess.PIPE)
    for i in range(N):
        enc.stdin.write(render_frame(i).tobytes())
        if i % 24 == 0:
            print(f"frame {i}/{N}", flush=True)
    enc.stdin.close(); enc.wait()
    for f in (amb, vo):
        if os.path.exists(f):
            os.remove(f)
    os.rmdir(tmp)
    print("wrote", OUT, "(with narration)" if has_vo else "(no narration file found)")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "preview":
        out = os.environ.get("PREVIEW_DIR", HERE)
        for i in map(int, sys.argv[2:]):
            render_frame(i).save(os.path.join(out, f"_preview_{i:03d}.png"))
    else:
        main()
