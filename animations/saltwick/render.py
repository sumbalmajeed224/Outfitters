#!/usr/bin/env python3
"""Saltwick harbor - 6 s, 24 fps animated shot rendered from source.png.

Video: smooth forward glide + gentle tilt down (hillside rooftops -> harbor
lamp near centre), diagonal rain, three gulls gliding left to right, wet
slate shimmer, lane lamps popping on in sequence, chimney woodsmoke, boats
rocking gently.  Audio: rain, surf, gull cries, lamp pops, sparse piano +
strings, narration (flite TTS).

Usage:  python3 render.py   (needs numpy, Pillow, ffmpeg with libflite)
"""
import math, os, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "source.png")
OUT = os.path.join(HERE, "saltwick_harbor.mp4")
FPS, DUR = 24, 6.0
N = int(FPS * DUR)
W, H = 1920, 1080
SR = 48000
rng = np.random.default_rng(7)

src = Image.open(SRC).convert("RGB")
SW, SH = src.size
base = np.asarray(src).astype(np.float32) / 255.0
yy, xx = np.mgrid[0:SH, 0:SW].astype(np.float32)


def smooth(t):  # gentle ease in/out for a smooth glide
    return t * t * t * (t * (6 * t - 15) + 10)


def gauss(cx, cy, r):
    return np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))


def blur(a, r):
    """Gaussian blur of a float HxW or HxWx3 array via Pillow."""
    if a.ndim == 2:
        im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8), "L")
        return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255
    return np.stack([blur(a[..., c], r) for c in range(3)], -1)



# ---------------------------------------------------------------- gulls
# Lift the painted gulls out of the sky so they can fly.
GULLS = [(948, 56, 1014, 88), (1018, 126, 1072, 152), (1333, 136, 1388, 164),
         (1415, 42, 1447, 66)]
sky_blur = blur(base, 6)
plate = base.copy()
sprites = []
for (x0, y0, x1, y1) in GULLS:
    pad = 6
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    patch = base[y0:y1, x0:x1]
    diff = np.abs(patch - sky_blur[y0:y1, x0:x1]).max(-1)
    m = np.clip((diff - 0.06) / 0.08, 0, 1)
    to_f = lambda im: np.asarray(im).astype(np.float32) / 255
    m_l = Image.fromarray((m * 255).astype(np.uint8), "L")
    hole_m = to_f(m_l.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(1.2)))
    m = to_f(m_l.filter(ImageFilter.GaussianBlur(0.6)))
    sprites.append((patch.copy(), m, x0, y0))
    # normalised-convolution fill of the hole
    hole = np.zeros((SH, SW), np.float32)
    hole[y0:y1, x0:x1] = hole_m
    keep = 1 - hole
    num = blur(plate * keep[..., None], 9)
    den = blur(keep, 9)[..., None] + 1e-4
    fill = num / den
    plate = plate * keep[..., None] + fill * hole[..., None]
base = plate
lum = base @ np.array([0.299, 0.587, 0.114], np.float32)

# ---------------------------------------------------------------- lamps
# (x, y, core radius, time it pops on); lamps not listed stay lit.
LAMPS = [(90, 190, 26, 0.30), (245, 445, 14, 0.80), (340, 440, 14, 1.10),
         (462, 510, 16, 1.50), (548, 555, 14, 1.90), (652, 590, 14, 2.30),
         (845, 685, 14, 2.80), (1012, 762, 14, 3.30), (1145, 630, 16, 4.05)]
warm = np.clip((base[..., 0] - base[..., 2] - 0.05) / 0.35, 0, 1) * np.clip((lum - 0.35) / 0.4, 0, 1)
lamp_masks = []
for (x, y, r, t0) in LAMPS:
    g = gauss(x, y, r * 1.6)
    lamp_masks.append((np.clip(warm * g * 1.4, 0, 1)[..., None], gauss(x, y, r * 3.2)[..., None], t0))


def lamp_level(t, t0):
    """0 = off, ramps to 1 in ~0.12 s with a brief flicker."""
    if t < t0:
        return 0.0
    d = t - t0
    v = min(1.0, d / 0.12)
    if d < 0.35:
        v *= 0.82 + 0.18 * math.cos(d * 70)
    return v


# ---------------------------------------------------------------- shimmer
hp = np.clip(lum - blur(lum, 3), 0, 1)
shimmer_mask = (np.clip(hp * 6, 0, 1) * np.clip((lum - 0.12) / 0.5, 0, 1))[..., None]
noise_small = rng.random((SH // 8 + 2, SW // 8 + 2)).astype(np.float32)


def moving_noise(t):
    ox, oy = t * 9.0, t * 23.0
    ix, iy = (xx / 8 + ox) % (noise_small.shape[1] - 1), (yy / 8 + oy) % (noise_small.shape[0] - 1)
    x0, y0 = ix.astype(int), iy.astype(int)
    fx, fy = ix - x0, iy - y0
    n = noise_small
    a = n[y0, x0] * (1 - fx) + n[y0, x0 + 1] * fx
    b = n[y0 + 1, x0] * (1 - fx) + n[y0 + 1, x0 + 1] * fx
    return a * (1 - fy) + b * fy


# ---------------------------------------------------------------- water / boats
# Only the water moves: masks traced around the harbor basin and open sea so
# houses, quays, breakwater and rocks stay perfectly still.
HARBOR = [(840, 430), (930, 402), (1100, 400), (1300, 420), (1400, 428), (1500, 440),
          (1610, 455), (1672, 455), (1672, 520), (1590, 535), (1500, 590), (1240, 622),
          (1100, 612), (1000, 588), (900, 540), (840, 500), (815, 462)]
SEA = [(900, 176), (1672, 170), (1672, 430), (1615, 428), (1580, 372), (1300, 336),
       (1130, 322), (1100, 268), (900, 262)]

def poly_mask(pts, r):
    im = Image.new("L", (SW, SH), 0)
    ImageDraw.Draw(im).polygon(pts, fill=255)
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255


water_m = poly_mask(HARBOR, 6)
sea_m = poly_mask(SEA, 6) * np.clip((xx - 900) / 280, 0, 1)  # fade in, no seam


def warp(img, t):
    dy = (water_m * 1.3 * np.sin(2 * math.pi * 0.45 * t + xx * 0.012 + yy * 0.004)
          + sea_m * 0.9 * np.sin(2 * math.pi * 0.7 * t + xx * 0.05 - yy * 0.09))
    dx = water_m * 0.5 * np.sin(2 * math.pi * 0.35 * t + yy * 0.02)
    sx = np.clip(xx + dx, 0, SW - 1.001)
    sy = np.clip(yy + dy, 0, SH - 1.001)
    x0, y0 = sx.astype(int), sy.astype(int)
    fx, fy = (sx - x0)[..., None], (sy - y0)[..., None]
    a = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    b = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return a * (1 - fy) + b * fy


# ---------------------------------------------------------------- smoke
CHIMNEYS = [(205, 70), (292, 128), (397, 250), (512, 262), (1095, 628),
            (1018, 612), (1236, 595), (1458, 590), (608, 368)]
smoke_parts = []
for (cx, cy) in CHIMNEYS:
    for k in range(26):
        smoke_parts.append((cx, cy, rng.uniform(-3, 6), rng.uniform(0, 1), rng.uniform(0.7, 1.3)))


def draw_smoke(t):
    layer = Image.new("L", (SW, SH), 0)
    d = ImageDraw.Draw(layer)
    for (cx, cy, ph, off, sc) in smoke_parts:
        life = ((t / 3.2 + off) % 1.0)
        age = life * 3.2
        x = cx - age * 14 * sc + 3 * math.sin(age * 2 + ph)
        y = cy - 4 - age * 18 * sc
        r = 2 + age * 5 * sc
        a = int(55 * math.sin(math.pi * life) ** 1.5)
        d.ellipse([x - r, y - r, x + r, y + r], fill=a)
    layer = layer.filter(ImageFilter.GaussianBlur(4))
    return np.asarray(layer).astype(np.float32)[..., None] / 255 * 0.35


SMOKE_COL = np.array([0.62, 0.60, 0.62], np.float32)

# ---------------------------------------------------------------- camera
# crop centre & width in source px
C0, C1 = (700.0, 405.0, 1400.0), (1145.0, 600.0, 984.0)


def camera(t):
    s = smooth(t / DUR) * 0.85 + (t / DUR) * 0.15
    cx = C0[0] + (C1[0] - C0[0]) * s
    cy = C0[1] + (C1[1] - C0[1]) * s
    cw = C0[2] * (C1[2] / C0[2]) ** s  # exponential zoom reads as a constant glide
    return cx, cy, cw


# ---------------------------------------------------------------- gull flight
GULL_PATH = [  # sprite index, start x, y, speed px/s, bob phase
    (0, 860, 80, 75, 0.0), (1, 760, 150, 58, 1.7), (2, 1180, 165, 52, 3.1)]

# ---------------------------------------------------------------- rain (screen space)
RAIN = []
for layer, n, ln, sp, al in [(0, 700, 16, 1400, 70), (1, 380, 34, 2300, 95), (2, 90, 70, 3300, 70)]:
    for _ in range(n):
        RAIN.append((rng.uniform(-300, W + 100), rng.uniform(0, H), ln * rng.uniform(0.7, 1.3),
                     sp * rng.uniform(0.85, 1.15), al * rng.uniform(0.6, 1.2), layer))
ANG = math.radians(14)  # falls down and to the left
RDX, RDY = -math.sin(ANG), math.cos(ANG)


def rain_layer(t):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for (x, y, ln, sp, al, li) in RAIN:
        span = H + 200
        p = (y + sp * t) % span - 100
        px = x + RDX / RDY * (p - y)
        px = (px + 300) % (W + 400) - 300
        d.line([(px, p), (px + RDX * ln, p + RDY * ln)], fill=(200, 210, 225, int(al)), width=1 + (li == 2))
    return lay.filter(ImageFilter.GaussianBlur(0.6))


# ---------------------------------------------------------------- render
def render_frame(i):
    t = i / FPS
    img = warp(base, t)
    # lamps off->on
    for (core, glow, t0) in lamp_masks:
        lv = lamp_level(t, t0)
        img = img * (1 - core * 0.72 * (1 - lv)) + glow * np.array([1.0, 0.62, 0.25], np.float32) * 0.10 * lv
    # wet slate shimmer
    nz = moving_noise(t)[..., None]
    img = img * (1 + shimmer_mask * (nz - 0.5) * 0.30)
    # smoke
    sm = draw_smoke(t)
    img = img * (1 - sm) + SMOKE_COL * sm
    # gulls
    for (si, gx, gy, sp, ph) in GULL_PATH:
        patch, m, sx0, sy0 = sprites[si]
        x = gx + sp * t
        y = gy + 4 * math.sin(t * 1.6 + ph) - 0.06 * sp * t * 0.3
        xi, yi = int(round(x - patch.shape[1] / 2)), int(round(y - patch.shape[0] / 2))
        h_, w_ = patch.shape[:2]
        if xi < 0 or yi < 0 or xi + w_ >= SW or yi + h_ >= SH:
            continue
        reg = img[yi:yi + h_, xi:xi + w_]
        img[yi:yi + h_, xi:xi + w_] = reg * (1 - m[..., None]) + patch * m[..., None]
    img = np.clip(img, 0, 1)
    frame = Image.fromarray((img * 255 + 0.5).astype(np.uint8))
    # camera
    cx, cy, cw = camera(t)
    ch = cw * H / W
    sc = cw / W
    frame = frame.transform((W, H), Image.AFFINE, (sc, 0, cx - cw / 2, 0, sc, cy - ch / 2),
                            resample=Image.BICUBIC)
    frame = frame.convert("RGBA")
    frame.alpha_composite(rain_layer(t))
    return frame.convert("RGB")


# ================================================================= audio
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
    # rain on slate: two decorrelated band-limited noises + tiny droplet ticks
    for ch in range(2):
        r = fft_filter(rng.standard_normal(n), 900, 9000) * 0.05
        r += fft_filter(rng.standard_normal(n), 200, 1500) * 0.03
        ticks = np.zeros(n); idx = rng.integers(0, n, 2600); ticks[idx] = rng.uniform(-1, 1, 2600)
        r += fft_filter(ticks, 2500, 12000) * 0.25
        mix[:, ch] += r
    # distant surf: slow swells of low noise
    for ch in range(2):
        s = fft_filter(rng.standard_normal(n), 60, 500)
        env = 0.55 + 0.45 * np.sin(2 * math.pi * t / 4.2 + ch * 0.4 - 1.0)
        mix[:, ch] += s / np.abs(s).max() * 0.09 * env
    # gull cries (FM chirps) as the gulls cross, panned left -> right
    for (tc, pan, f0) in [(0.7, -0.5, 1650), (2.1, 0.0, 1500), (3.4, 0.45, 1750)]:
        for k in range(2):
            st = tc + k * 0.32
            L = int(0.26 * SR); tt = np.arange(L) / SR
            f = f0 * (1 + 0.35 * np.sin(math.pi * tt / 0.26)) * (1 - 0.25 * tt / 0.26)
            ph = 2 * math.pi * np.cumsum(f) / SR
            sig = (np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.15 * np.sin(3 * ph + 2 * np.sin(ph * 0.5)))
            sig *= np.sin(math.pi * tt / 0.26) ** 2 * 0.045 * (0.8 if k else 1)
            a = int(st * SR)
            mix[a:a + L, 0] += sig * (1 - pan) / 2 * 1.4
            mix[a:a + L, 1] += sig * (1 + pan) / 2 * 1.4
    # lamp pops: soft filtered clicks timed with the lamps, panned by screen x
    for (x, y, r, t0) in LAMPS:
        a = int(t0 * SR); L = int(0.09 * SR); tt = np.arange(L) / SR
        click = fft_filter(rng.standard_normal(L), 300, 3000) * np.exp(-tt * 70) * 0.10
        click += np.sin(2 * math.pi * 180 * tt) * np.exp(-tt * 40) * 0.04
        cx, cy, cw = camera(t0)
        pan = np.clip((x - cx) / (cw / 2), -1, 1)
        mix[a:a + L, 0] += click * (1 - pan) / 2
        mix[a:a + L, 1] += click * (1 + pan) / 2
    # music: low sparse piano line + soft string pad
    def piano(freq, start, dur, vel):
        L = int(dur * SR); tt = np.arange(L) / SR
        s = sum(np.sin(2 * math.pi * freq * h * tt * (1 + 0.0004 * h)) * (0.55 ** (h - 1)) * np.exp(-tt * (1.4 + h * 0.6))
                for h in range(1, 7))
        s *= np.minimum(1, tt / 0.004) * vel
        a = int(start * SR); e = min(n, a + L)
        mix[a:e, 0] += s[:e - a] * 1.05; mix[a:e, 1] += s[:e - a] * 0.95
    notes = [(0.15, 110.00, 0.07), (1.0, 164.81, 0.05), (1.9, 146.83, 0.05), (2.9, 130.81, 0.055),
             (3.8, 98.00, 0.06), (4.6, 123.47, 0.045), (5.2, 110.00, 0.05)]
    for (st, f, v) in notes:
        piano(f, st, DUR - st, v)
    env = np.clip(t / 1.5, 0, 1) * np.clip((DUR - t) / 0.6, 0, 1)
    for ch in range(2):
        pad = np.zeros(n)
        for f in (220.0, 261.63, 329.63, 196.0):
            vib = 1 + 0.003 * np.sin(2 * math.pi * (5 + ch * 0.3) * t + f)
            ph = 2 * math.pi * np.cumsum(f * vib) / SR
            saw = sum(np.sin(k * ph) / k for k in range(1, 9))
            pad += saw
        pad = fft_filter(pad, 120, 1800)
        mix[:, ch] += pad / np.abs(pad).max() * 0.035 * env
    return mix


def build_voice(path):
    txt = "Saltwick sat at the very end of a road that bus drivers did not like."
    raw = path + ".raw.wav"
    # Prefer a real recording: drop narration.mp3/.wav/.m4a next to this script.
    rec = next((os.path.join(HERE, f"narration.{e}") for e in ("wav", "mp3", "m4a")
                if os.path.exists(os.path.join(HERE, f"narration.{e}"))), None)
    if rec:
        # trim edge silence, gently speed up only if needed to end by ~5.6 s
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", rec, "-af",
                        "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                        "silenceremove=start_periods=1:start_threshold=-45dB,areverse,aresample=48000",
                        "-ac", "1", raw], check=True)
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                  "-of", "csv=p=0", raw], capture_output=True, text=True).stdout)
        tempo = max(1.0, d / 5.0)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af",
                        f"atempo={tempo:.4f},highpass=f=80,aecho=0.8:0.5:40|75:0.10|0.06,"
                        "adelay=600|600,apad=whole_dur=6,atrim=0:6,pan=stereo|c0=c0|c1=c0,"
                        "loudnorm=I=-16:TP=-2", path], check=True)
        os.remove(raw)
        return
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"flite=text='{txt}':voice=slt", raw], check=True)
    # slow slightly, warm EQ, small room reverb, pad to start at 0.6 s
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af",
                    "aresample=48000,atempo=0.93,asetrate=48000*0.94,aresample=48000,"
                    "highpass=f=90,lowpass=f=6500,equalizer=f=220:t=q:w=1:g=3,"
                    "aecho=0.8:0.6:45|80:0.18|0.10,adelay=600|600,apad=whole_dur=6,"
                    "atrim=0:6,pan=stereo|c0=c0|c1=c0,volume=1.6", path], check=True)
    os.remove(raw)


def main():
    tmp = os.path.join(HERE, "_build")
    os.makedirs(tmp, exist_ok=True)
    amb = os.path.join(tmp, "amb.wav"); vo = os.path.join(tmp, "vo.wav")
    save_wav(amb, build_audio())
    build_voice(vo)
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", amb, "-i", vo,
         "-filter_complex", "[1:a]apad[amb];[2:a]apad,asplit=2[v1][v2];[amb][v1]sidechaincompress=threshold=0.05:ratio=3:release=300[duck];"
         "[duck][v2]amix=inputs=2:normalize=0,alimiter=limit=0.9,apad,atrim=0:6[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart", OUT],
        stdin=subprocess.PIPE)
    for i in range(N):
        enc.stdin.write(render_frame(i).tobytes())
        if i % 24 == 0:
            print(f"frame {i}/{N}", flush=True)
    enc.stdin.close(); enc.wait()
    for f in (amb, vo):
        os.remove(f)
    os.rmdir(tmp)
    print("wrote", OUT)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "preview":
        for i in map(int, sys.argv[2:]):
            render_frame(i).save(os.path.join(HERE, f"_preview_{i:03d}.png"))
    else:
        main()
