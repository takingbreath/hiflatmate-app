"""HiFlatmate logo set (1 Dec 2026, owner: "our ads dont have good logo, can you fix it"; then "bubble is not needed,
we can have clear hi in our font on our pink colour").

The logo is the word "hi" in the site's display font (Young Serif), navy, on the site pink (assets/site.css --blush).
No bubble. The letters are SVG outlines (fontTools + HarfBuzz kerning), so every renderer shows the same shape; PNG
files come from rsvg-convert. Run on the Mac (needs fontTools, brotli, hb-shape and rsvg-convert from Homebrew); the
outputs are committed. The server build does not run this file: og.py only copies and resizes the committed PNGs.

Outputs (hfsite/assets/brand/ unless noted):
  hiflatmate-logo-square.svg, hiflatmate-logo-square-1200.png        1:1, pink, navy "hi" (Google Ads business logo;
                                                                      the letters stay inside a round crop)
  hiflatmate-logo-landscape.svg, hiflatmate-logo-landscape-1200x300.png          4:1, pink, navy "hiflatmate"
  hiflatmate-logo-landscape-dark.svg, hiflatmate-logo-landscape-dark-1200x300.png  4:1, navy, pink "hi" + white name
  hiflatmate-lockup-white.png                                    pink "hi" + white name, transparent (og.py cards)
  ../favicon.svg, ../favicon.ico (16, 32, 48), ../apple-touch-icon.png (180)
Usage: python3 hfsite/brand_logos.py
"""
import io, json, os, subprocess, tempfile
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = f'{HERE}/assets/brand'
FONT = f'{HERE}/assets/fonts/young-serif-latin.woff2'
NAVY, PINK, WHITE = '#232946', '#ffa3b6', '#ffffff'   # site.css --navy, --blush

_font = TTFont(FONT)
_font.flavor = None
_ttf = tempfile.NamedTemporaryFile(suffix='.ttf', delete=False).name
_font.save(_ttf)
UPM = _font['head'].unitsPerEm
GLYPHS = _font.getGlyphSet()


def shape(text):
    """Glyph names and x positions (font units) with the font's own kerning (HarfBuzz)."""
    out = subprocess.run(['hb-shape', _ttf, text, '--output-format=json'], capture_output=True, text=True, check=True).stdout
    x, res = 0, []
    for g in json.loads(out):
        res.append((g['g'], x + g.get('dx', 0)))
        x += g['ax']
    return res, x


def text_path(text, size, x0, baseline):
    """SVG path data for `text` at font size `size`, origin (x0, baseline); returns (d, ink box x0, y0, x1, y1)."""
    s = size / UPM
    pen = SVGPathPen(GLYPHS)
    xs, ys = [], []
    for name, gx in shape(text)[0]:
        g = GLYPHS[name]
        g.draw(TransformPen(pen, (s, 0, 0, -s, x0 + gx * s, baseline)))
        bp = BoundsPen(GLYPHS); g.draw(bp)
        if bp.bounds:
            a, b, c, d = bp.bounds
            xs += [x0 + (gx + a) * s, x0 + (gx + c) * s]; ys += [baseline - d * s, baseline - b * s]
    return pen.getCommands(), (min(xs), min(ys), max(xs), max(ys))


def centred(parts, cx, cy, size):
    """parts = [(text, colour)] set one after the other at `size`; the ink box of the whole is centred on (cx, cy)."""
    x, runs = 0, []
    for text, col in parts:
        runs.append((text, col, x)); x += shape(text)[1] * size / UPM
    boxes = [text_path(t, size, rx, 0)[1] for t, _, rx in runs]
    a, b = min(bx[0] for bx in boxes), min(bx[1] for bx in boxes)
    c, d = max(bx[2] for bx in boxes), max(bx[3] for bx in boxes)
    dx, base = cx - (a + c) / 2, cy - (b + d) / 2
    svg = ''.join(f'<path d="{text_path(t, size, rx + dx, base)[0]}" fill="{col}"/>' for t, col, rx in runs)
    return svg, (a + dx, b + base, c + dx, d + base)


def ink_size(parts, size):
    _, (a, b, c, d) = centred(parts, 0, 0, size)
    return c - a, d - b


def fit(parts, max_w, max_h):
    """Largest font size whose ink box fits max_w x max_h."""
    w, h = ink_size(parts, 1000)
    return 1000 * min(max_w / w, max_h / h)


def svg_doc(W, H, body, bg=None, rx=0):
    rect = f'<rect width="{W}" height="{H}" rx="{rx}" fill="{bg}"/>' if bg else ''
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">{rect}{body}</svg>\n'


def png(svg_text, path, w, h):
    r = subprocess.run(['rsvg-convert', '-w', str(w), '-h', str(h), '-f', 'png'], input=svg_text.encode(),
                       capture_output=True, check=True)
    im = Image.open(io.BytesIO(r.stdout)); im.load()
    if path: im.save(path, optimize=True)
    return im


def square(W, rx=0):
    """Navy "hi" on pink. Ink box at most 62 % wide, 56 % high: its corners stay inside the round crop."""
    hi = [('hi', NAVY)]
    body, _ = centred(hi, W / 2, W / 2, fit(hi, W * 0.62, W * 0.56))
    return svg_doc(W, W, body, PINK, rx)


def main():
    os.makedirs(OUT, exist_ok=True)
    sq = square(1200)
    open(f'{OUT}/hiflatmate-logo-square.svg', 'w').write(sq)
    png(sq, f'{OUT}/hiflatmate-logo-square-1200.png', 1200, 1200).convert('RGB').save(
        f'{OUT}/hiflatmate-logo-square-1200.png', optimize=True)
    # 4:1: ink at most 80 % wide and 52 % high (margin of 10 % or more on every side)
    for name, bg, parts in (('hiflatmate-logo-landscape', PINK, [('hiflatmate', NAVY)]),
                            ('hiflatmate-logo-landscape-dark', NAVY, [('hi', PINK), ('flatmate', WHITE)])):
        body, _ = centred(parts, 600, 150, fit(parts, 960, 156))
        doc = svg_doc(1200, 300, body, bg)
        open(f'{OUT}/{name}.svg', 'w').write(doc)
        png(doc, None, 1200, 300).convert('RGB').save(f'{OUT}/{name}-1200x300.png', optimize=True)
    # pink "hi" + white name, transparent, for the share cards (og.py pastes it)
    parts = [('hi', PINK), ('flatmate', WHITE)]
    w, h = ink_size(parts, 200)
    W, H = int(w + 8), int(h + 8)
    body, _ = centred(parts, W / 2, H / 2, 200)
    png(svg_doc(W, H, body), f'{OUT}/hiflatmate-lockup-white.png', W, H)
    # favicon: pink tile with round corners; the ico and the apple icon come from the same drawing
    fav = square(64, rx=12)
    open(f'{HERE}/favicon.svg', 'w').write(fav)
    png(fav, None, 256, 256).save(f'{HERE}/favicon.ico', sizes=[(16, 16), (32, 32), (48, 48)])
    # apple-touch-icon: iOS rounds the corners itself, so a full square without transparency
    png(sq, None, 180, 180).convert('RGB').save(f'{HERE}/apple-touch-icon.png', optimize=True)
    print('brand logos written to', OUT)


if __name__ == '__main__':
    main()
