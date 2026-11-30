"""Share cards (1200x630) for the city and each area page, and the 512 px logo. Run after build_data.py.
The logo comes from the committed files in assets/brand (made by brand_logos.py on the Mac)."""
import json, os, re, statistics as st
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
NAVY, NAVY2, LAV, BLUSH, WHITE = (35, 41, 70), (18, 22, 41), (184, 193, 236), (255, 163, 182), (255, 255, 254)   # BLUSH = site.css --blush (1 Dec 2026)
SUP = '/System/Library/Fonts/Supplemental/'
SERIF = SUP + 'Georgia Bold.ttf' if os.path.exists(SUP + 'Georgia Bold.ttf') else SUP + 'Arial Bold.ttf'
SANS_B, SANS = SUP + 'Arial Bold.ttf', SUP + 'Arial.ttf'
if not os.path.exists(SANS):   # 29 Nov 2026: the server (Linux) has no Mac fonts; free DejaVu fonts, share images only
    DJ = '/usr/share/fonts/truetype/dejavu/'
    SERIF, SANS_B, SANS = DJ + 'DejaVuSerif-Bold.ttf', DJ + 'DejaVuSans-Bold.ttf', DJ + 'DejaVuSans.ttf'
F = lambda p, s: ImageFont.truetype(p, s)
OFFER = {'Room in shared flat', 'Whole flat for rent', 'PG / co-living'}
slug = lambda s: re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', s.lower())).strip('-')


BRAND = f'{HERE}/assets/brand'   # 1 Dec 2026: the logo files of brand_logos.py (Young Serif "hi", site pink), committed


def logo(im, x, y, h):
    """Pink "hi" + white "flatmate" (the committed brand file), ink height h, top left at (x, y)."""
    lk = Image.open(f'{BRAND}/hiflatmate-lockup-white.png').convert('RGBA')
    lk = lk.resize((round(lk.width * h / lk.height), h), Image.LANCZOS)
    im.paste(lk, (x, y), lk)


def card(path, title, line):
    im = Image.new('RGB', (1200, 630), NAVY); d = ImageDraw.Draw(im)
    d.rectangle([0, 600, 1200, 630], fill=BLUSH)
    logo(im, 70, 72, 52)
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
    # the Organization logo of the schema (build_site.py): the 1:1 brand logo, smaller
    Image.open(f'{BRAND}/hiflatmate-logo-square-1200.png').convert('RGB').resize((512, 512), Image.LANCZOS).save(
        f'{HERE}/assets/logo-512.png', optimize=True)
    print('og cards', len(os.listdir(out)))


if __name__ == '__main__':
    main()
