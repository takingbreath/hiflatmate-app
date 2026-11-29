"""Share cards (1200x630) for the city and each area page, and the 512 px logo. Run after build_data.py."""
import json, os, re, statistics as st
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
NAVY, NAVY2, LAV, BLUSH, WHITE = (35, 41, 70), (18, 22, 41), (184, 193, 236), (238, 187, 195), (255, 255, 254)
SUP = '/System/Library/Fonts/Supplemental/'
SERIF = SUP + 'Georgia Bold.ttf' if os.path.exists(SUP + 'Georgia Bold.ttf') else SUP + 'Arial Bold.ttf'
SANS_B, SANS = SUP + 'Arial Bold.ttf', SUP + 'Arial.ttf'
if not os.path.exists(SANS):   # 29 Nov 2026: the server (Linux) has no Mac fonts; free DejaVu fonts, share images only
    DJ = '/usr/share/fonts/truetype/dejavu/'
    SERIF, SANS_B, SANS = DJ + 'DejaVuSerif-Bold.ttf', DJ + 'DejaVuSans-Bold.ttf', DJ + 'DejaVuSans.ttf'
F = lambda p, s: ImageFont.truetype(p, s)
OFFER = {'Room in shared flat', 'Whole flat for rent', 'PG / co-living'}
slug = lambda s: re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', s.lower())).strip('-')


def logo_mark(d, x, y, h):
    w = int(h * 1.25)
    d.rounded_rectangle([x, y, x + w, y + h], radius=int(h * .38), fill=BLUSH)
    d.rectangle([x, y + h - int(h * .38), x + int(h * .38), y + h], fill=BLUSH)
    d.text((x + w / 2, y + h / 2 - h * .04), 'hi', font=F(SERIF, int(h * .62)), fill=NAVY, anchor='mm')
    return w


def card(path, title, line):
    im = Image.new('RGB', (1200, 630), NAVY); d = ImageDraw.Draw(im)
    d.rectangle([0, 600, 1200, 630], fill=BLUSH)
    w = logo_mark(d, 70, 64, 64)
    d.text((70 + w + 14, 96), 'flatmate', font=F(SERIF, 46), fill=WHITE, anchor='lm')
    size = 76 if len(title) < 26 else 62
    words, lines, cur = title.split(), [], ''
    for wd in words:
        t = (cur + ' ' + wd).strip()
        if d.textlength(t, font=F(SERIF, size)) > 1060: lines.append(cur); cur = wd
        else: cur = t
    lines.append(cur)
    y = 210
    for l in lines[:3]:
        d.text((70, y), l, font=F(SERIF, size), fill=WHITE); y += int(size * 1.18)
    d.text((70, y + 24), line, font=F(SANS_B, 34), fill=LAV)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, optimize=True)


def main():
    rows = [r for r in json.load(open(f'{HERE}/data.json'))['rows'] if r['kind'] in OFFER]
    out = f'{HERE}/assets/og'
    card(f'{out}/bangalore.png', 'Rooms, flats and flatmates in Bangalore', 'Free to search · photos, rent, move-in date, metro')
    by = {}
    for r in rows:
        if r.get('loc'): by.setdefault(r['loc'], []).append(r)
    for a, rs in by.items():
        if len(rs) < 3: continue
        rooms = [r['rent'] for r in rs if r['kind'] == 'Room in shared flat' and r.get('rent')]
        line = f'Single rooms from ₹{min(rooms):,} a month' if rooms else 'Rooms, flats and PGs'
        card(f'{out}/{slug(a)}.png', f'Flatmates and rooms in {a}', line)
    im = Image.new('RGB', (512, 512), NAVY); d = ImageDraw.Draw(im)
    logo_mark(d, 96, 146, 220)
    im.save(f'{HERE}/assets/logo-512.png', optimize=True)
    print('og cards', len(os.listdir(out)))


if __name__ == '__main__':
    main()
