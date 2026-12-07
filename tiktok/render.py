#!/usr/bin/env python3
"""Le Dernier Habitant : fabrique un épisode TikTok vertical, 100 % gratuit et hors ligne.

    python tiktok/render.py N --voice fr_FR-tom-medium.onnx [--out sortie]

Produit sortie/episode-NN.mp4 (720x1280, < 9 Mo pour Discord) et sortie/episode-NN.txt (légende).
Le script de chaque épisode est dans saison1.txt (format décrit en tête du fichier).
"""
import argparse, json, math, os, re, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 720, 1280, 24
GROUND = int(H * .80)
BW, BH = int(W * 1.12), int(H * 1.12)
GYB = GROUND + (BH - H) // 2          # ligne du sol dans le décor
END = 2.2                               # durée du carton final (s)
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = next(f for f in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"] if os.path.exists(f))
TAGS = "#ledernierhabitant #histoire #mystere #storytime #animation #pourtoi #fyp"
SAY = [("POV", "pé o vé"), ("+1000", "plus mille"), ("3h33", "trois heures trente-trois"), ("PNJ", "pé enne ji"),
       ("3h34", "trois heures trente-quatre"), ("3h50", "trois heures cinquante"), ("3h58", "trois heures cinquante-huit"),
       ("4h00", "quatre heures"), ("4h", "quatre heures"), ("Nox", "Noxe")]
F = {}
def font(s):
    return F.setdefault(s, ImageFont.truetype(FONT, s))


# ---------- script ----------
def episode(n):
    txt = open(os.path.join(HERE, "saison1.txt"), encoding="utf-8").read()
    blocks = re.split(r"^# ", txt, flags=re.M)[1:]
    for b in blocks:
        head, *body = b.strip().split("\n")
        num, title = [s.strip() for s in head.split("|", 1)]
        if int(num) != n:
            continue
        ep = dict(n=n, last=len(blocks), title=title, caption="", segs=[])
        scene, act, props = "rue", "idle", {}
        for l in map(str.strip, body):
            if not l or l.startswith("//"):
                continue
            if l[0] == "@":
                tok = l[1:].split()
                scene, act, props = tok[0], (tok[1] if len(tok) > 1 else "idle"), {}
                for t in tok[2:]:
                    k, _, v = t[1:].partition("=")
                    props[k] = v.replace("_", " ")
            elif l[0] == ">":
                ep["caption"] += l[1:].strip() + "\n"
            else:
                ep["segs"].append(dict(text=l, scene=scene, act=act, props=dict(props)))
        return ep
    sys.exit(f"épisode {n} introuvable")


# ---------- son ----------
def tts(text, model, path):
    for k, v in SAY:
        text = text.replace(k, v)
    text = text.replace("«", "").replace("»", "").replace('"', "")
    subprocess.run([sys.executable, "-m", "piper", "-m", model, "-f", path, "--length-scale", "0.9",
                    "--sentence-silence", "0.15"], input=text.encode(), check=True, capture_output=True)
    with wave.open(path) as w:
        return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def music(n, sr, seed):
    rng, t = np.random.default_rng(seed), np.arange(n) / sr
    m = np.zeros(n)
    for f, a in [(55, .5), (110, .3), (130.81, .2), (164.81, .14), (196, .08), (261.6, .05)]:
        m += a * np.sin(2 * np.pi * f * t + rng.random() * 6) * (.6 + .4 * np.sin(2 * np.pi * t / (6 + rng.random() * 6)))
    X = np.fft.rfft(rng.standard_normal(n)); fr = np.fft.rfftfreq(n, 1 / sr)
    X /= 1 + (fr / 120) ** 2
    wind = np.fft.irfft(X, n); wind /= np.abs(wind).max() + 1e-9
    m += .5 * wind * (.5 + .5 * np.sin(2 * np.pi * t / 9))
    for k in np.arange(1.5, t[-1] - 1, 3.7):
        i = int(k * sr); s = np.arange(min(int(2 * sr), n - i)) / sr
        m[i:i + len(s)] += .1 * np.sin(2 * np.pi * rng.choice([659, 784, 880, 988, 1319]) * s) * np.exp(-s * 2.5)
    return m / np.abs(m).max()


def boom(sr):
    s = np.arange(int(2.5 * sr)) / sr
    return (np.sin(2 * np.pi * (60 - 15 * s) * s) * np.exp(-s * 1.8) + .3 * np.random.default_rng(1).standard_normal(len(s)) * np.exp(-s * 6))


def build_audio(ep, model, tmp):
    segs, pcm, t = ep["segs"], [], .35
    sr = json.load(open(model + ".json"))["audio"]["sample_rate"]
    pcm.append(np.zeros(int(t * sr)))
    for i, s in enumerate(segs):
        sr, a = tts(s["text"], model, f"{tmp}/l{i}.wav")
        s["t0"] = t; t += len(a) / sr; s["t1"] = t
        gap = .35 if i < len(segs) - 2 else .8
        pcm += [a, np.zeros(int(gap * sr))]; t += gap
    pcm.append(np.zeros(int(END * sr))); t += END
    voice = np.concatenate(pcm)
    mix = voice * .95 + music(len(voice), sr, ep["n"]) * .12
    b = boom(sr); i = int(segs[-1]["t0"] * sr); mix[i:i + len(b)] += .45 * b[:len(mix) - i]
    i = int((t - END) * sr); mix[i:i + len(b)] += .3 * b[:len(mix) - i]
    mix = np.int16(np.clip(mix / max(1, np.abs(mix).max() / .95), -1, 1) * 32767)
    with wave.open(f"{tmp}/mix.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(mix.tobytes())
    return t


# ---------- décors ----------
SKY = dict(rue=((6, 8, 26), (46, 30, 72)), toit=((8, 10, 32), (96, 50, 92)), metro=((4, 4, 8), (22, 20, 28)),
           interieur=((16, 15, 24), (32, 30, 44)), place=((8, 9, 30), (60, 38, 84)), tour=((5, 6, 22), (84, 44, 100)))


def grad(w, h, c1, c2):
    y = np.linspace(0, 1, h)[:, None, None]
    return Image.fromarray(np.repeat(np.array(c1) * (1 - y) + np.array(c2) * y, w, 1).astype(np.uint8))


def skyline(d, rng, base, hmin, hmax, col, lit, x0=-20, x1=BW):
    x = x0
    while x < x1:
        bw, bh = int(rng.integers(70, 170)), int(rng.integers(hmin, hmax))
        d.rectangle([x, base - bh, x + bw, base + 4], fill=col)
        if rng.random() < .3:
            d.line([x + bw // 2, base - bh, x + bw // 2, base - bh - 50], fill=col, width=3)
        for wy in range(base - bh + 16, base - 12, 28):
            for wx in range(x + 10, x + bw - 14, 22):
                r = rng.random()
                c = (255, 196, 105) if r < lit else tuple(min(255, v + 10) for v in col) if r < lit + .3 else None
                if c:
                    d.rectangle([wx, wy, wx + 10, wy + 15], fill=c)
        x += bw + int(rng.integers(0, 18))


def lattice(d, cx, top, bot, half, col, w=3):
    d.line([cx - half, bot, cx, top], fill=col, width=w + 3); d.line([cx + half, bot, cx, top], fill=col, width=w + 3)
    y = bot
    while y > top + 30:
        k = (y - top) / (bot - top); y2 = y - 70 * k - 10; k2 = (y2 - top) / (bot - top)
        d.line([cx - half * k, y, cx + half * k2, y2], fill=col, width=w)
        d.line([cx + half * k, y, cx - half * k2, y2], fill=col, width=w)
        d.line([cx - half * k2, y2, cx + half * k2, y2], fill=col, width=w); y = y2


def bloom(img):
    hi = img.point(lambda v: 0 if v < 150 else v).filter(ImageFilter.GaussianBlur(14))
    return ImageChops.screen(img, hi)


BG = {}
def background(scene, lit=False):
    key = (scene, lit)
    if key in BG:
        return BG[key]
    rng = np.random.default_rng(sum(map(ord, scene)))
    c1, c2 = SKY.get(scene, SKY["rue"])
    if lit:
        c2 = (150, 80, 60)
    img = grad(BW, BH, c1, c2); d = ImageDraw.Draw(img)
    L = .55 if lit else .015
    if scene in ("rue", "toit", "place", "tour"):
        mx, my, r = BW * .74, BH * .16, 46
        d.ellipse([mx - r, my - r, mx + r, my + r], fill=(225, 222, 205))
        for _ in range(120):
            x, y = rng.integers(0, BW), rng.integers(0, int(BH * .5))
            d.point((int(x), int(y)), fill=(200, 200, 230))
    if scene == "rue":
        skyline(d, rng, GYB - 60, 300, 720, (22, 22, 48), L)
        skyline(d, rng, GYB, 220, 560, (12, 12, 28), L)
        d.rectangle([0, GYB, BW, BH], fill=(20, 20, 27))
        for x in range(0, BW, 120):
            d.rectangle([x, GYB + 120, x + 60, GYB + 128], fill=(60, 60, 55))
        px = int(BW * .16); d.rectangle([px, GYB - 380, px + 8, GYB], fill=(30, 30, 38))
        d.line([px + 4, GYB - 380, px + 60, GYB - 400], fill=(30, 30, 38), width=7)
        d.ellipse([px + 48, GYB - 400, px + 78, GYB - 386], fill=(255, 230, 160) if lit else (60, 58, 50))
    elif scene == "toit":
        skyline(d, rng, int(BH * .72), 120, 420, (20, 20, 46), L)
        lattice(d, BW * .82, BH * .28, BH * .72, 40, (28, 24, 50)); d.ellipse([BW * .82 - 6, BH * .28 - 6, BW * .82 + 6, BH * .28 + 6], fill=(255, 60, 60))
        d.rectangle([0, GYB, BW, BH], fill=(26, 25, 36)); d.rectangle([0, GYB - 14, BW, GYB], fill=(38, 36, 50))
        d.rectangle([40, GYB - 230, 170, GYB - 60], fill=(18, 18, 28)); d.rectangle([60, GYB - 60, 70, GYB], fill=(18, 18, 28)); d.rectangle([140, GYB - 60, 150, GYB], fill=(18, 18, 28))
    elif scene == "metro":
        cx, cy = BW / 2, GYB - 260
        for i in range(9, 0, -1):
            k = i / 9; v = int(8 + 30 * (1 - k))
            d.rounded_rectangle([cx - 420 * k, cy - 420 * k, cx + 420 * k, GYB + 40 * k], radius=int(300 * k), fill=(v, v, v + 6))
        d.rectangle([0, GYB, BW, BH], fill=(30, 28, 32)); d.rectangle([0, GYB, BW, GYB + 10], fill=(200, 170, 40))
        for s in (-1, 1):
            d.line([cx + s * 30, GYB - 120, cx + s * 300, BH], fill=(70, 70, 80), width=6)
        d.rectangle([cx - 150, cy - 330, cx + 150, cy - 270], fill=(20, 40, 90)); d.text((cx, cy - 300), "SAINT-AUBE", font=font(34), fill=(230, 230, 240), anchor="mm")
        d.ellipse([cx - 14, cy - 400, cx + 14, cy - 380], fill=(220, 220, 180))
    elif scene == "interieur":
        d.rectangle([0, 0, BW, BH], fill=(28, 26, 38))
        wx0, wy0, wx1, wy1 = BW * .12, BH * .14, BW * .62, BH * .52
        win = grad(int(wx1 - wx0), int(wy1 - wy0), (8, 8, 30), (60, 36, 80)); dw = ImageDraw.Draw(win)
        skyline(dw, rng, win.height, 80, 300, (16, 16, 36), L, x1=win.width); img.paste(win, (int(wx0), int(wy0)))
        d.rectangle([wx0, wy0, wx1, wy1], outline=(50, 46, 60), width=14); d.line([(wx0 + wx1) / 2, wy0, (wx0 + wx1) / 2, wy1], fill=(50, 46, 60), width=8)
        d.rectangle([0, GYB, BW, BH], fill=(40, 32, 30))
        d.rectangle([BW * .64, GYB - 330, BW * .96, GYB - 140], fill=(10, 10, 14), outline=(40, 40, 46), width=8)
        d.rectangle([BW * .78, GYB - 140, BW * .82, GYB - 60], fill=(30, 28, 34)); d.rectangle([BW * .6, GYB - 70, BW, GYB], fill=(36, 30, 30))
    elif scene == "place":
        skyline(d, rng, GYB - 30, 200, 520, (18, 18, 42), L)
        cx = BW * .34; d.rectangle([cx - 70, GYB - 760, cx + 70, GYB], fill=(24, 22, 40)); d.polygon([(cx - 90, GYB - 760), (cx, GYB - 900), (cx + 90, GYB - 760)], fill=(24, 22, 40))
        cy = GYB - 640; d.ellipse([cx - 55, cy - 55, cx + 55, cy + 55], fill=(210, 205, 180), outline=(60, 50, 40), width=5)
        d.line([cx, cy, cx + 8, cy + 36], fill=(20, 20, 20), width=6); d.line([cx, cy, cx + 34, cy + 22], fill=(20, 20, 20), width=4)
        d.rectangle([0, GYB, BW, BH], fill=(34, 32, 40))
        fx = BW * .76; d.ellipse([fx - 140, GYB - 10, fx + 140, GYB + 50], fill=(46, 44, 56)); d.rectangle([fx - 14, GYB - 120, fx + 14, GYB + 10], fill=(46, 44, 56))
    elif scene == "tour":
        skyline(d, rng, GYB, 100, 300, (16, 14, 36), L)
        lattice(d, BW / 2, BH * .06, GYB, 230, (70, 56, 110), 5)
        d.ellipse([BW / 2 - 12, BH * .06 - 12, BW / 2 + 12, BH * .06 + 12], fill=(255, 70, 70))
        d.rectangle([0, GYB, BW, BH], fill=(22, 20, 30))
    img = bloom(img).convert("RGBA")
    BG[key] = img
    return img


# ---------- sprites ----------
def glow(r, col):
    y, x = np.mgrid[-r:r, -r:r]; a = np.clip(1 - np.hypot(x, y) / r, 0, 1) ** 2.2
    arr = np.zeros((2 * r, 2 * r, 4), np.uint8); arr[..., :3] = col; arr[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


GLOW = {}
def paste_glow(fr, x, y, r, col):
    r = max(4, int(r)); g = GLOW.setdefault((r, col), glow(r, col))
    fr.alpha_composite(g, (int(x - r), int(y - r)))


S, K = 280, 1.4
def nox(t, look=(0, 0), scared=False, glowk=1.0):
    im = Image.new("RGBA", (S, S)); d = ImageDraw.Draw(im)
    body, belly, dark = (46, 58, 116), (78, 96, 160), (20, 24, 50)
    sw = math.sin(t * 2.2) * 12
    pts = [((1 - u) ** 2 * 190 + 2 * (1 - u) * u * (250 + sw) + u * u * (232 + sw), (1 - u) ** 2 * 205 + 2 * (1 - u) * u * 190 + u * u * 112) for u in np.linspace(0, 1, 18)]
    for i, (x, y) in enumerate(pts):
        r = 13 - i * .35; d.ellipse([x - r, y - r, x + r, y + r], fill=body)
    ox, oy = pts[-1]
    drop = 30 if scared else 0
    d.polygon([(98, 140), (72 - drop / 2, 52 + drop), (132, 116)], fill=body); d.polygon([(182, 140), (208 + drop / 2, 52 + drop), (148, 116)], fill=body)
    d.polygon([(102, 130), (84 - drop / 2, 72 + drop), (124, 118)], fill=(150, 110, 170)); d.polygon([(178, 130), (196 + drop / 2, 72 + drop), (156, 118)], fill=(150, 110, 170))
    d.ellipse([84, 112, 196, 230], fill=body); d.ellipse([110, 160, 170, 226], fill=belly)
    d.ellipse([96, 216, 130, 236], fill=dark); d.ellipse([150, 216, 184, 236], fill=dark)
    blink = (t % 3.3) < .13
    for ex in (120, 160):
        if blink:
            d.line([ex - 16, 160, ex + 16, 160], fill=dark, width=4); continue
        d.ellipse([ex - 17, 140, ex + 17, 180], fill=(245, 245, 250))
        pr = 6 if scared else 10; px, py = ex + look[0], 162 + look[1]
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(16, 18, 40)); d.ellipse([px + 2, py - pr + 2, px + 7, py - pr + 7], fill=(255, 255, 255))
    if scared:
        d.ellipse([133, 190, 147, 204], fill=dark)
    else:
        d.arc([128, 184, 152, 200], 20, 160, fill=dark, width=3)
    d.ellipse([ox - 11, oy - 11, ox + 11, oy + 11], fill=(230, 255, 250))
    return im, (ox, oy)


def shadow_fig(h=520):
    im = Image.new("RGBA", (260, h)); d = ImageDraw.Draw(im)
    d.ellipse([80, 0, 180, 110], fill=(3, 3, 8, 255)); d.polygon([(60, 100), (200, 100), (250, h), (10, h)], fill=(3, 3, 8, 255))
    return im.filter(ImageFilter.GaussianBlur(3))


SHADOW = shadow_fig()
VIG = None
def vignette():
    y, x = np.mgrid[0:H, 0:W]; r = np.hypot((x - W / 2) / (W / 2), (y - H / 2) / (H / 2))
    a = np.zeros((H, W, 4), np.uint8); a[..., 3] = (np.clip((r - .55) / .9, 0, 1) ** 1.5 * 230).astype(np.uint8)
    return Image.fromarray(a, "RGBA")


# ---------- texte ----------
def chunks(text):
    words, out, cur = text.split(), [], []
    for w in words:
        cur.append(w)
        if len(" ".join(cur)) > 15 or w[-1] in ".?!,:":
            out.append(" ".join(cur)); cur = []
    if cur:
        out.append(" ".join(cur))
    return out


TXT = {}
def caption_img(s):
    if s in TXT:
        return TXT[s]
    size = 64
    while font(size).getlength(s) > W - 90 and size > 34:
        size -= 4
    f = font(size); w = int(f.getlength(s)) + 30
    im = Image.new("RGBA", (w, size + 40)); d = ImageDraw.Draw(im); x = 15
    for word in s.split():
        hot = any(c.isdigit() for c in word) or word[0] == "+" or (len(word.strip(".,!?:«»\"'")) > 1 and word.strip(".,!?:«»\"'").isupper())
        d.text((x, 18), word, font=f, fill=(255, 214, 40) if hot else (255, 255, 255), stroke_width=7, stroke_fill=(0, 0, 0))
        x += f.getlength(word + " ")
    TXT[s] = im
    return im


def big_text(fr, s, y, size, col, alpha=255):
    im = Image.new("RGBA", (W, size + 40)); d = ImageDraw.Draw(im)
    while font(size).getlength(s) > W - 60:
        size -= 3
    d.text((W / 2, size / 2 + 20), s, font=font(size), fill=col, anchor="mm", stroke_width=6, stroke_fill=(0, 0, 0))
    if alpha < 255:
        im.putalpha(im.getchannel("A").point(lambda v: v * alpha // 255))
    fr.alpha_composite(im, (0, int(y - size / 2 - 20)))


# ---------- image par image ----------
def draw_props(fr, p, t, u, rng):
    d = ImageDraw.Draw(fr)
    if "lune" in p:
        fr.alpha_composite(Image.new("RGBA", (W, H), (120, 0, 10, 50)))
        paste_glow(fr, W * .7, H * .17, 260, (255, 40, 40)); d.ellipse([W * .7 - 95, H * .17 - 95, W * .7 + 95, H * .17 + 95], fill=(200, 30, 30))
    if "pluie" in p:
        for _ in range(140):
            x, y = rng.integers(0, W), rng.integers(0, H)
            d.line([x, y, x - 6, y + 40], fill=(150, 160, 200, 90), width=2)
    if "phone" in p:
        x, y = W * .74, GROUND - 6; pulse = .6 + .4 * math.sin(t * 6)
        paste_glow(fr, x, y - 40, 90 * pulse + 30, (120, 220, 255))
        d.rounded_rectangle([x - 24, y - 84, x + 24, y], radius=8, fill=(20, 20, 26)); d.rectangle([x - 19, y - 76, x + 19, y - 8], fill=(190, 240, 255))
        if p["phone"]:
            d.text((x, y - 42), p["phone"][:3], font=font(14), fill=(200, 0, 0), anchor="mm")
    if "ombre" in p:
        a = int(170 + 85 * abs(math.sin(t * 9 + math.sin(t * 23))))
        sh = SHADOW.copy(); sh.putalpha(sh.getchannel("A").point(lambda v: v * a // 255))
        sx = int(W * .74 - 130 + math.sin(t * .7) * 10); fr.alpha_composite(sh, (sx, GROUND - SHADOW.height + 10))
        for ex in (sx + 110, sx + 150):
            paste_glow(fr, ex, GROUND - SHADOW.height + 62, 16, (255, 255, 255)); d.ellipse([ex - 4, GROUND - SHADOW.height + 58, ex + 4, GROUND - SHADOW.height + 66], fill=(255, 255, 255))
    if "reflet" in p:
        x0, y0, x1, y1 = W * .2, H * .38, W * .8, H * .72
        paste_glow(fr, W / 2, (y0 + y1) / 2, 330, (90, 170, 255))
        d.rounded_rectangle([x0 - 14, y0 - 14, x1 + 14, y1 + 14], radius=30, fill=(12, 12, 16)); d.rectangle([x0, y0, x1, y1], fill=(110, 170, 220))
        for i, (fx, fy) in enumerate([(.32, .5), (.5, .44), (.68, .52), (.42, .64), (.6, .66)]):
            cx, cy = x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy + math.sin(t * 2 + i) * 4; r = 34
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(70, 110, 160)); d.ellipse([cx - 14, cy - 6, cx - 6, cy + 4], fill=(240, 250, 255)); d.ellipse([cx + 6, cy - 6, cx + 14, cy + 4], fill=(240, 250, 255))
        hx = x0 + (x1 - x0) * .5 + math.sin(t * 3) * 20; d.ellipse([hx - 30, y0 + 20, hx + 30, y0 + 80], fill=(150, 190, 230))
    if "foule" in p:
        k = min(1, u * 1.6); rr = np.random.default_rng(7)
        for i in range(16):
            x = 30 + i * 44 + rr.integers(-10, 10); h = rr.integers(150, 230)
            if abs(x - W / 2) < 90:
                continue
            col = (8, 8, 14, int(255 * k)); d.ellipse([x - 16, GROUND - h, x + 16, GROUND - h + 32], fill=col); d.rounded_rectangle([x - 22, GROUND - h + 30, x + 22, GROUND], radius=12, fill=col)
    if "horloge" in p and (t * 3) % 1 > .15:
        big_text(fr, p["horloge"] or "03:33", H * .5, 150, (255, 40, 40))
    if "graffiti" in p:
        g = Image.new("RGBA", (W, 200)); gd = ImageDraw.Draw(g); s = p["graffiti"]; size = 70
        while font(size).getlength(s) > W - 70:
            size -= 4
        gd.text((W / 2, 100), s, font=font(size), fill=(220, 30, 40, 235), anchor="mm")
        g = g.rotate(-4, resample=Image.BICUBIC).crop((0, 0, int(W * min(1, u * 2.5 + .05)), 200)); fr.alpha_composite(g, (0, int(H * .5)))
    if "texte" in p:
        big_text(fr, p["texte"], H * .5, 90, (255, 214, 40), int(255 * min(1, u * 3)))


def render(ep, total, out_mp4, tmp):
    segs, rng = ep["segs"], np.random.default_rng(ep["n"])
    global VIG
    VIG = VIG or vignette()
    for i, s in enumerate(segs):
        s["s0"] = 0 if i == 0 else s["t0"]
        s["s1"] = segs[i + 1]["t0"] if i + 1 < len(segs) else total - END
        s["cap"] = [(c, len(c)) for c in chunks(s["text"])]
    dust = rng.random((70, 3))
    br = int(min(2000, 9.0 * 8e3 / total - 96))
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-i", f"{tmp}/mix.wav", "-c:v", "libx264", "-preset", "medium", "-b:v", f"{br}k", "-maxrate", f"{int(br * 1.3)}k", "-bufsize", f"{br * 2}k",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", out_mp4], stdin=subprocess.PIPE)
    for f in range(int(total * FPS)):
        t = f / FPS
        i = max([k for k, s in enumerate(segs) if s["s0"] <= t] or [0]); s = segs[i]; p, act = s["props"], s["act"]
        u = min(1, (t - s["s0"]) / max(.01, s["s1"] - s["s0"]))
        # caméra
        z = 1 + .07 * (u if i % 2 == 0 else 1 - u) + (.05 if act == "climb" else 0)
        pan = math.sin(t * .3 + i) * 25
        sh = (rng.normal(0, 7), rng.normal(0, 7)) if "tremble" in p or act == "scared" else (0, 0)
        cx, cy = BW / 2 + pan + sh[0], GYB + sh[1]
        box = (cx - W / 2 / z, cy - GROUND / z, cx + W / 2 / z, cy + (H - GROUND) / z)
        fr = background(s["scene"]).resize((W, H), Image.BILINEAR, box=box)
        if "lumiere" in p:
            fr = Image.blend(fr, background(s["scene"], True).resize((W, H), Image.BILINEAR, box=box), min(1, u * 1.4))
        draw_props(fr, p, t, u, rng)
        # Nox
        if act != "none":
            x, bob, tilt, look, gk = W / 2, math.sin(t * 2.5) * 4, 0, (0, 0), 1
            if act == "walk":
                x, bob, tilt = W * (.3 + .3 * u), -abs(math.sin(t * 7)) * 10, math.sin(t * 7) * 4
            elif act == "run":
                x, bob, tilt = W * (.12 + .7 * u), -abs(math.sin(t * 12)) * 18, -8
            elif act == "jump":
                bob = -abs(math.sin(t * 3)) * 160
            elif act == "look":
                look = (math.sin(t * 1.3) * 7, -6)
            elif act == "glow":
                gk = 1 + 3 * u
            elif act == "climb":
                bob, look = -u * 340 + math.sin(t * 8) * 6, (0, -8)
            elif act == "small":
                gk = max(.15, 1 - u)
            sp, (ox, oy) = nox(t, look, act == "scared", gk)
            sp = sp.resize((int(S * K), int(S * K)), Image.BICUBIC); ox, oy = ox * K, oy * K
            if tilt:
                sp = sp.rotate(tilt, resample=Image.BICUBIC)
            px, py = int(x - S * K / 2), int(GROUND - 236 * K + bob)
            if act != "climb":
                ImageDraw.Draw(fr).ellipse([x - 80, GROUND - 8, x + 80, GROUND + 12], fill=(0, 0, 0, 120))
            fl = .85 + .15 * math.sin(t * 5)
            paste_glow(fr, px + ox, py + oy, 70 * gk * fl, (150, 255, 235))
            fr.alpha_composite(sp, (px, py))
            if act == "glow":
                fr.alpha_composite(Image.new("RGBA", (W, H), (200, 255, 240, int(110 * u * u))))
        # poussière
        d = ImageDraw.Draw(fr)
        for a, b, c in dust:
            x, y = (a * W + t * 12 * (c - .5)) % W, (b * H - t * 18 * c) % H
            d.ellipse([x - 1.5, y - 1.5, x + 1.5, y + 1.5], fill=(255, 255, 255, int(60 + 80 * c)))
        if "glitch" in p and rng.random() < .5:
            arr = np.array(fr)
            for _ in range(5):
                y0, h = int(rng.integers(0, H - 60)), int(rng.integers(8, 60))
                arr[y0:y0 + h] = np.roll(arr[y0:y0 + h], int(rng.integers(-60, 60)), 1)
            fr = Image.fromarray(arr)
            r_, g_, b_, a_ = fr.split(); fr = Image.merge("RGBA", (ImageChops.offset(r_, 8, 0), g_, ImageChops.offset(b_, -8, 0), a_))
        fr.alpha_composite(VIG)
        if "noir" in p:
            fr.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * u))))
        if "flash" in p and t - s["s0"] < .5:
            fr.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(255 * (1 - (t - s["s0"]) / .5)))))
        if i > 0 and segs[i - 1]["scene"] != s["scene"] and t - s["s0"] < .3:
            fr.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1 - (t - s["s0"]) / .3)))))
        # sous-titres
        if s["t0"] <= t < s["t1"] + .3:
            tot = sum(n for _, n in s["cap"]); k = (t - s["t0"]) / (s["t1"] - s["t0"]) * tot; acc = 0
            for c, n in s["cap"]:
                acc += n
                if k < acc or c == s["cap"][-1][0]:
                    im = caption_img(c); fr.alpha_composite(im, (int(W / 2 - im.width / 2), int(H * .30)))
                    break
        big_text(fr, "LE DERNIER HABITANT", H * .125, 30, (235, 235, 240))
        big_text(fr, f"PARTIE {ep['n']}", H * .16, 30, (255, 214, 40))
        if t >= total - END:
            e = min(1, (t - total + END) / .4)
            fr.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(200 * e))))
            if ep["n"] < ep["last"]:
                big_text(fr, f"PARTIE {ep['n'] + 1}", H * .44, 110, (255, 214, 40), int(255 * e))
                big_text(fr, "demain, même heure", H * .53, 50, (255, 255, 255), int(255 * e))
                big_text(fr, "abonne-toi pour pas rater la suite", H * .60, 34, (200, 200, 210), int(255 * e))
            else:
                big_text(fr, "FIN DE LA SAISON 1", H * .47, 80, (255, 214, 40), int(255 * e))
        ff.stdin.write(fr.convert("RGB").tobytes())
    ff.stdin.close(); ff.wait()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("n", type=int); ap.add_argument("--voice", required=True); ap.add_argument("--out", default="sortie")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    ep = episode(a.n); name = os.path.join(a.out, f"episode-{a.n:02d}")
    with tempfile.TemporaryDirectory() as tmp:
        total = build_audio(ep, a.voice, tmp)
        render(ep, total, name + ".mp4", tmp)
    cap = f"Le Dernier Habitant · Partie {a.n}\n{ep['caption']}{TAGS}"
    open(name + ".txt", "w", encoding="utf-8").write(cap)
    print(f"{name}.mp4 ({total:.0f} s, {os.path.getsize(name + '.mp4') / 1e6:.1f} Mo)")


if __name__ == "__main__":
    main()
