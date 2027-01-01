"""Pug sprites from the two pug sheets (own 15 outfits; the same 15 with the arm raised for the umbrella), fitted to the
app's rules in code: 1 px drawing (no cell grid), one size for the set, feet on y 555, legs centred on x 240, the
app's dark outline, and for the umbrella the app's shared canopy with the shaft in front of the face.
usage: pugfinal.py OUTDIR"""
import sys, os
import numpy as np
import cv2
from PIL import Image
from scipy import ndimage as ndi
import pugset as P

INK = np.array([6, 11, 44])
H, W = 560, 480
YY, XX = np.mgrid[0:H, 0:W]
TARGET_H = 405          # the cats: feet 555, head top ~150
CANOPY = np.array(Image.open('/home/claude/dogs/canopy-sky.png').convert('RGBA')).astype(int)


def canopy_knob_x():
    a = CANOPY[..., 3] > 0
    top = np.where(a.any(1))[0].min()
    xs = np.where(a[top:top + 6].any(0))[0]
    return (xs.min() + xs.max()) / 2


KNOB_X = canopy_knob_x()
CAN_A = CANOPY[..., 3] > 0
CAN_BOTTOM = np.where(CAN_A.any(1))[0].max()
CAN_TOP = np.where(CAN_A.any(1))[0].min()


def warp(sheet, sl, mask, s, ax, foot):
    """sheet region -> 480x560 sprite: scale s, sheet x ax -> 240, sheet y foot -> 555."""
    M = np.array([[s, 0, 240 - ax * s], [0, s, 555 - foot * s]], np.float32)
    full_mask = np.zeros(sheet.shape[:2], np.uint8)
    full_mask[sl][mask] = 255
    rgb = cv2.warpAffine(sheet.astype(np.uint8), M, (W, H), flags=cv2.INTER_AREA)
    al = cv2.warpAffine(full_mask, M, (W, H), flags=cv2.INTER_AREA)
    # colour of edge pixels: undo the mixing with the sheet background by pulling from inside
    return rgb.astype(int), al > 127


def flatten(rgb, al, ncol=96):
    px = rgb[al].astype(np.uint8)[None]
    q = Image.fromarray(px).quantize(ncol, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).convert('RGB')
    out = rgb.copy()
    out[al] = np.array(q)[0]
    return out


def outline(rgb, al, r=4):
    ring = ndi.binary_dilation(al, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]]), iterations=r) & ~al
    rgb = rgb.copy()
    rgb[ring] = INK
    # pale fringe pixels on the edge (sheet background mixed in) -> ink
    edge = al & ~ndi.binary_erosion(al, iterations=2)
    pale = edge & (rgb.min(-1) > 200) & ((rgb.max(-1) - rgb.min(-1)) < 25)
    rgb[pale] = INK
    return rgb, al | ring


def to_img(rgb, al):
    return Image.fromarray(np.dstack([rgb.astype(np.uint8), (al * 255).astype(np.uint8)]), 'RGBA')


def build(od):
    os.makedirs(od, exist_ok=True)
    a1, f1 = P.figs_with_offsets('/home/claude/dogs/hf/pug-outfits-v1.png')
    a2, f2 = P.figs_with_offsets('/home/claude/dogs/hf/pug-umb-v1.png')
    rows = {}
    for r in range(3):
        hs = [f1[r * 5 + c][1].shape[0] for c in range(5) if r * 5 + c not in P.HATS]
        rows[r] = TARGET_H / np.median(hs)
    sheets = {k: Image.new('RGBA', (480 * 5, 560 * 3), (238, 241, 246, 255)) for k in ('none', 'umbrella')}
    for k in range(15):
        sl, m, _ = f1[k]
        s = rows[k // 5]
        ys, xs = np.where(m)
        foot = ys.max() + sl[0].start
        ax = P.T2.legs_cx(m) + sl[1].start if hasattr(P, 'T2') else None
        import trace2 as T2
        ax = T2.legs_cx(m) + sl[1].start
        rgb, al = warp(a1, sl, m, s, ax, foot)
        rgb = flatten(rgb, al)
        rgbo, alo = outline(rgb, al)
        im = to_img(rgbo, alo)
        im.save(f'{od}/pug-stand-{k}-none.png')
        sheets['none'].alpha_composite(im, ((k % 5) * 480, (k // 5) * 560))

        # ---- umbrella ----
        sl2, m2, _ = f2[k]
        urgb, ual = warp(a2, sl2, m2, s, ax, foot)
        urgb = flatten(urgb, ual)
        # neck: narrowest row of the outfit sprite between 280 and 400
        w = np.array([al[y].sum() if al[y].any() else 999 for y in range(H)])
        neck = 280 + int(np.argmin(w[280:400]))
        # the generated canopy in the umbrella sheet: drop everything above the head top of the outfit sprite
        head_top = np.where(al.any(1))[0].min()
        # left part below the neck comes from the umbrella sprite (raised arm, paw, shaft, the side where the arm was)
        R = ((XX < 252) & (YY > neck - 4) & (YY < 478)) | ((XX < 125) & (YY > 285) & (YY < 478))
        crgb, cal = rgb.copy(), al.copy()
        crgb[R] = urgb[R]
        cal[R] = ual[R]
        # shaft x: the grey shaft in the umbrella sprite just under the canopy, over the face
        sat = urgb.max(-1) - urgb.min(-1)
        grey = ual & (sat < 28) & (urgb.mean(-1) > 120) & (urgb.mean(-1) < 235)
        band = grey[head_top + 30:neck, 120:300]
        cols = band.sum(0)
        sx = 120 + int(np.argmax(cols)) if cols.max() > 10 else 190
        # refine: centre of the grey run in that column area
        cand = np.where(cols > cols.max() * 0.5)[0]
        sx = 120 + (cand.min() + cand.max()) / 2
        lab, n = ndi.label(cal)
        if n > 1:
            sz = ndi.sum(cal, lab, range(1, n + 1))
            cal = lab == (1 + int(np.argmax(sz)))
        crgb, cal = outline(crgb, cal)
        # shaft in front of the face, from the canopy down to the neck (the paw and the rest come from the umbrella picture)
        top_fig = np.where(cal.any(1))[0].min()
        cb = int(np.clip(top_fig + 30, 150, CAN_BOTTOM))
        dy = cb - CAN_BOTTOM
        x0 = int(round(sx - 6))
        shaft = (XX >= x0) & (XX < x0 + 12) & (YY >= cb - 10) & (YY < neck + 6)
        crgb[shaft & ((XX < x0 + 3) | (XX >= x0 + 9))] = INK
        crgb[shaft & (XX >= x0 + 3) & (XX < x0 + 6)] = (214, 218, 228)
        crgb[shaft & (XX >= x0 + 6) & (XX < x0 + 9)] = (160, 166, 184)
        cal |= shaft
        # the app's canopy, knob over the shaft
        dx = int(round(sx - KNOB_X))
        can = np.roll(np.roll(CANOPY, dy, 0), dx, 1)
        if dx > 0:
            can[:, :dx] = 0
        elif dx < 0:
            can[:, dx:] = 0
        if dy < 0:
            can[dy:, :] = 0
        ca = can[..., 3] > 0
        crgb[ca] = can[..., :3][ca]
        cal |= ca
        im = to_img(crgb, cal)
        im.save(f'{od}/pug-stand-{k}-umbrella.png')
        sheets['umbrella'].alpha_composite(im, ((k % 5) * 480, (k // 5) * 560))
        print(k, 'neck', neck, 'head top', head_top, 'shaft x', round(sx, 1), 'canopy dx', dx, 'dy', dy)
    for kind, sh in sheets.items():
        sh.convert('RGB').save(f'{od}/sheet-{kind}.png')
        sh.convert('RGB').resize((1200, 840), Image.LANCZOS).save(f'{od}/prev-{kind}.png')


if __name__ == '__main__':
    build(sys.argv[1])
