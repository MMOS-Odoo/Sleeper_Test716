import math, os, sys
from PIL import Image, ImageDraw, ImageFilter
S = 1024
OUT = sys.argv[1]
ink = (22, 32, 26); turf = (24, 46, 34); line = (38, 64, 48)
chalk = (242, 244, 239); orange = (255, 123, 63); deep_or = (200, 70, 14)
leather = (150, 74, 38); leather_d = (104, 48, 22); smoke = (147, 163, 154)

img = Image.new('RGB', (S, S), ink)
d = ImageDraw.Draw(img)
# turf gradient + yard lines
for y in range(S):
    t = y / S
    c = tuple(int(ink[i] * (1 - t) + turf[i] * t) for i in range(3))
    d.line([(0, y), (S, y)], fill=c)
for x in range(-S, 2 * S, 128):
    d.line([(x, S), (x + 300, 0)], fill=line, width=6)

# glow behind football
glow = Image.new('RGBA', (S, S), (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
g.ellipse([170, 90, 640, 520], fill=(255, 123, 63, 90))
glow = glow.filter(ImageFilter.GaussianBlur(70)); img.paste(glow, (0, 0), glow)

# factory
base_top = 640
# smokestack (right)
d.rectangle([700, 300, 820, 700], fill=chalk)
for yy in (350, 420):
    d.rectangle([700, yy, 820, yy + 26], fill=orange)
d.rectangle([688, 284, 832, 316], fill=chalk)
# sawtooth roof + body
teeth = 3; x0, x1 = 120, 760; w = (x1 - x0) / teeth
poly = [(x0, S)]
for i in range(teeth):
    poly += [(x0 + i * w, base_top), (x0 + (i + 1) * w, base_top - 150), (x0 + (i + 1) * w, base_top)]
poly += [(x1, base_top), (x1, S)]
d.polygon(poly, fill=chalk)
d.rectangle([x1 - 2, base_top, 904, S], fill=chalk)
# glowing windows
for i in range(teeth):
    cx = x0 + i * w + w * 0.55
    d.rectangle([cx - 46, 672, cx + 46, 752], fill=orange)
    d.line([(cx, 672), (cx, 752)], fill=deep_or, width=8)
    d.line([(cx - 46, 712), (cx + 46, 712)], fill=deep_or, width=8)
# big door with yard-line stripes
d.rectangle([790, 720, 880, S], fill=ink)
for yy in range(740, S, 40):
    d.line([(790, yy), (880, yy)], fill=(60, 80, 68), width=6)
# smoke trail arcing from the stack to the ball (drawn first, behind the ball)
for (cx, cy, r) in [(760, 250, 40), (712, 196, 44), (650, 160, 40), (586, 142, 34), (528, 140, 26)]:
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=smoke)
# football on its own layer, nose pointing up-left
F = Image.new('RGBA', (470, 300), (0, 0, 0, 0)); f = ImageDraw.Draw(F)
f.ellipse([14, 14, 456, 286], fill=leather_d)
f.ellipse([26, 26, 444, 274], fill=leather)
f.ellipse([80, 58, 290, 150], fill=(176, 96, 56))
for xx in (104, 366):
    f.line([(xx, 50), (xx, 250)], fill=chalk, width=16)
f.line([(165, 150), (305, 150)], fill=chalk, width=14)
for xx in range(178, 305, 28):
    f.line([(xx, 124), (xx, 176)], fill=chalk, width=11)
F = F.rotate(28, resample=Image.BICUBIC, expand=True)
img.paste(F, (70, 40), F)
# lettering on the factory wall
from PIL import ImageFont
font = ImageFont.truetype('/usr/share/fonts/truetype/ibm-plex/IBMPlexSansCondensed-Bold.ttf', 230)
txt = 'RFF'; bb = d.textbbox((0, 0), txt, font=font)
tx = 120 + (760 - 120 - (bb[2] - bb[0])) / 2 - bb[0]
d.text((tx, 805 - bb[1]), txt, font=font, fill=ink)
img.save(os.path.join(OUT, 'icon-1024.png'))
for size, name in [(180, 'apple-touch-icon.png'), (192, 'icon-192.png'), (512, 'icon-512.png'), (32, 'favicon-32.png')]:
    img.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, name), optimize=True)
print('ok')
