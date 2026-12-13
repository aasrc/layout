"""def2png.py -- draw a routed block from its DEF and its cells' LEF, without Magic or KLayout (needs Pillow).

    python def2png.py DIR [--scale PX_PER_UM] [--window X0,Y0,X1,Y1] [--out FILE]

DIR holds ring.def and the cells' LEF files (*.lef), as pnr.sh leaves them. Draws the die, the cells (outline from the
LEF, filler and tap cells lighter, the switch cells' pins in li1), the special nets, and every routed wire and via of the NETS section,
one color per layer. --window draws only that region (um), for a close-up. The drawing is of the DEF's abstract view: cell
interiors are the LEF's pins, not the transistors (Magic's GDS has those).
"""
import argparse
import glob
import os
import re

from PIL import Image, ImageDraw, ImageFont

LAYER = {   # color, drawn width (um): sky130 minimum widths, slightly widened to stay visible
    'li1': ((150, 90, 200), 0.17), 'met1': ((40, 110, 230), 0.14), 'met2': ((220, 60, 150), 0.14),
    'met3': ((40, 170, 80), 0.30), 'met4': ((240, 150, 30), 0.30), 'met5': ((120, 120, 120), 1.60)}
ORDER = ['li1', 'met1', 'met2', 'met3', 'met4', 'met5']
VIA = {'L1M1': 'met1', 'M1M2': 'met2', 'M2M3': 'met3', 'M3M4': 'met4', 'M4M5': 'met5'}


def read_lef(paths):
    """macro -> (w, h, [(layer, x0, y0, x1, y1)] pin rectangles), in um"""
    out = {}
    for p in paths:
        text = open(p, errors='replace').read()
        for m in re.finditer(r'MACRO (\S+)(.*?)END \1', text, re.S):
            body = m.group(2)
            s = re.search(r'SIZE ([\d.]+) BY ([\d.]+)', body)
            if not s:
                continue
            rects, layer = [], None
            for ln in body.splitlines():
                t = ln.split()
                if t[:1] == ['LAYER']:
                    layer = t[1]
                elif t[:1] == ['RECT'] and layer:
                    rects.append((layer, *map(float, t[1:5])))
            out[m.group(1)] = (float(s.group(1)), float(s.group(2)), rects)
    return out


def section(text, name):
    m = re.search(r'^%s \d+ ;(.*?)^END %s' % (name, name), text, re.S | re.M)
    return m.group(1) if m else ''


def routes(body, dbu):
    """[(layer, [(x, y), ...])] wires, [(via name, x, y)], [(layer, x0, y0, x1, y1)] patches, in um"""
    wires, vias, rects = [], [], []
    for stmt in body.split(';'):
        if 'ROUTED' not in stmt and 'FIXED' not in stmt and 'COVER' not in stmt:
            continue
        toks = re.findall(r'\(|\)|[^\s()]+', stmt[stmt.index('+ ') if '+ ' in stmt else 0:])
        i, layer, pts, last = 0, None, [], (0, 0)
        while i < len(toks):
            t = toks[i]
            if t in ('ROUTED', 'FIXED', 'COVER', 'NEW', 'SHIELD'):
                if layer and len(pts) > 1:
                    wires.append((layer, pts))
                pts, layer = [], None
                if i + 1 < len(toks) and toks[i + 1] in LAYER:
                    layer = toks[i + 1]
                    i += 1
            elif t == '(':
                j = toks.index(')', i)
                v = toks[i + 1:j]
                if len(v) >= 2 and toks[i - 1] != 'RECT':
                    x = last[0] if v[0] == '*' else int(v[0]) / dbu
                    y = last[1] if v[1] == '*' else int(v[1]) / dbu
                    last = (x, y)
                    pts.append(last)
                elif len(v) == 4 and layer:
                    a = [int(q) / dbu for q in v]
                    rects.append((layer, last[0] + a[0], last[1] + a[1], last[0] + a[2], last[1] + a[3]))
                i = j
            elif layer and re.match(r'[A-Z][A-Z0-9]*M\d', t) and '_' in t:
                vias.append((t, *last))
            i += 1
        if layer and len(pts) > 1:
            wires.append((layer, pts))
    return wires, vias, rects


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('--scale', type=float, default=20.0, help='pixels per um (default 20)')
    ap.add_argument('--window', help='X0,Y0,X1,Y1 in um: draw only this region')
    ap.add_argument('--out', help='output file (default DIR/ring.png, or ring_window.png with --window)')
    a = ap.parse_args()
    text = open(os.path.join(a.dir, 'ring.def'), errors='replace').read()
    dbu = int(re.search(r'UNITS DISTANCE MICRONS (\d+)', text).group(1))
    die = [int(v) / dbu for v in re.search(r'DIEAREA \( (\d+) (\d+) \) \( (\d+) (\d+) \)', text).groups()]
    lef = read_lef(glob.glob(os.path.join(a.dir, '*.lef')))
    x0, y0, x1, y1 = [float(v) for v in a.window.split(',')] if a.window else die
    S = a.scale
    W, H = int((x1 - x0) * S) + 1, int((y1 - y0) * S) + 1
    im = Image.new('RGB', (W, H), 'white')
    dr = ImageDraw.Draw(im)

    def P(x, y):
        return ((x - x0) * S, (y1 - y) * S)

    def box(xa, ya, xb, yb, **kw):
        (u0, v0), (u1, v1) = P(min(xa, xb), max(ya, yb)), P(max(xa, xb), min(ya, yb))
        if u1 >= 0 and v1 >= 0 and u0 <= W and v0 <= H:
            dr.rectangle([u0, v0, max(u0, u1), max(v0, v1)], **kw)

    box(*die, outline=(0, 0, 0))
    ncell = 0
    for m in re.finditer(r'- (\S+) (\S+)\s.*?\+ (?:PLACED|FIXED) \( (-?\d+) (-?\d+) \) (\S+)', section(text, 'COMPONENTS')):
        name, macro, cx, cy, orient = m.groups()
        if macro not in lef:
            continue
        w, h, rects = lef[macro]
        cx, cy = int(cx) / dbu, int(cy) / dbu
        flipx, flipy = orient in ('FN', 'S'), orient in ('FS', 'S')
        light = macro.startswith(('aa_fill', 'aa_tap'))
        box(cx, cy, cx + w, cy + h, fill=(246, 246, 246) if light else (228, 232, 238), outline=(200, 200, 200))
        if not light:
            ncell += 1
            for lay, ra, rb, rc, rd in rects:
                if lay != 'li1':
                    continue
                xa, xb = (w - rc, w - ra) if flipx else (ra, rc)
                ya, yb = (h - rd, h - rb) if flipy else (rb, rd)
                box(cx + xa, cy + ya, cx + xb, cy + yb, fill=LAYER['li1'][0])
    wires, vias, rects = routes(section(text, 'SPECIALNETS') + ';' + section(text, 'NETS'), dbu)
    for lay in ORDER:
        col, wd = LAYER[lay]
        px = max(1, round(wd * S))
        for l2, pts in wires:
            if l2 == lay:
                dr.line([P(*q) for q in pts], fill=col, width=px)
        for l2, ra, rb, rc, rd in rects:
            if l2 == lay:
                box(ra, rb, rc, rd, fill=col)
    for name, x, y in vias:
        top = next((VIA[k] for k in VIA if name.startswith(k)), 'met1')
        r = 0.09
        box(x - r, y - r, x + r, y + r, fill=tuple(c // 2 for c in LAYER[top][0]))
    try:
        font = ImageFont.truetype('arial.ttf', max(12, W // 90))
    except OSError:
        font = ImageFont.load_default()
    used = ['li1'] + [l for l in ORDER[1:] if any(w[0] == l for w in wires)]      # li1: the cells' pins
    key = '   '.join(used)
    dr.rectangle([4, 4, 12 + font.getlength(key) + 10 * len(used), 8 + font.size + 6], fill='white')
    u = 8
    for l in used:
        dr.rectangle([u, 8, u + font.size, 8 + font.size], fill=LAYER[l][0])
        dr.text((u + font.size + 4, 6), l, fill='black', font=font)
        u += font.size + 10 + font.getlength(l + '   ')
    out = a.out or os.path.join(a.dir, 'ring_window.png' if a.window else 'ring.png')
    im.save(out, optimize=True)
    print(f'{out}: {W} x {H} px, {ncell} cells, {len(wires)} wire pieces, {len(vias)} vias; die {die[2]:.1f} x {die[3]:.1f} um')


if __name__ == '__main__':
    main()
