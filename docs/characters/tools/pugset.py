"""Pug wardrobe trial: figures from the outfit sheet -> app sprites; a guide sheet for the umbrella arm; umbrella
sprites = traced arm picture + the cats' canopy (sky blue) with its knob at x 195.5 and the shaft behind the head."""
import sys, json
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
import tracefig as T
import trace2 as T2

HATS = {0, 12, 13, 14}
TIP_X, PAW_Y, PAW_R = 195.5, 378, 21


def figs_with_offsets(path, cols=5):
    a = np.array(Image.open(path).convert('RGB'))
    m = T.figure_mask_all(a)
    lab, n = ndi.label(m)
    objs = ndi.find_objects(lab)
    sizes = ndi.sum(m, lab, range(1, n + 1))
    keep = [i for i in range(n) if sizes[i] > 0.2 * sizes.max()]
    boxes = sorted([(objs[i], i + 1) for i in keep], key=lambda b: (b[0][0].start + b[0][0].stop) / 2)
    out = []
    for r in range(0, len(boxes), cols):
        row = sorted(boxes[r:r + cols], key=lambda b: (b[0][1].start + b[0][1].stop) / 2)
        for sl, li in row:
            out.append((sl, ndi.binary_fill_holes(lab[sl] == li), a[sl]))
    return a, out


def row_scales(figs, cols=5):
    cpps = {}
    for r in range(len(figs) // cols):
        hs = [figs[r * cols + c][1].shape[0] for c in range(cols) if r * cols + c not in HATS]
        cpps[r] = 100 / np.median(hs)
    return cpps


def transform(sl, mask, cpp):
    """sheet px -> sprite px for one figure, as trace2.render places it."""
    ys, xs = np.where(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    hcells = max(1, round((y1 - y0) * cpp))
    ax = T2.legs_cx(mask) - x0
    oy = 137 - hcells + 1
    ox = int(round(60 - ax * cpp))
    sy0, sx0 = sl[0].start + y0, sl[1].start + x0

    def inv(X, Y):   # sprite px -> sheet px
        cx, cy = X / 4, Y / 4
        return sx0 + (cx - ox) / cpp, sy0 + (cy - oy) / cpp
    return inv


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'guide':
        sheet, out = sys.argv[2], sys.argv[3]
        a, figs = figs_with_offsets(sheet)
        cpps = row_scales(figs)
        im = Image.fromarray(a)
        d = ImageDraw.Draw(im)
        for i, (sl, m, _) in enumerate(figs):
            cpp = cpps[i // 5]
            inv = transform(sl, m, cpp)
            x, y0 = inv(TIP_X, 336)
            _, y1 = inv(TIP_X, 425)
            px, py = inv(TIP_X, PAW_Y)
            r = PAW_R / 4 / cpp
            w = max(6, int(3 / 4 / cpp * 4))
            d.line([(x, y0), (x, y1)], fill=(255, 0, 0), width=w)
            d.ellipse([px - r, py - r, px + r, py + r], outline=(255, 0, 0), width=w)
        im.save(out)
        json.dump({str(k): v for k, v in cpps.items()}, open('pug-scale.json', 'w'))
        print(out)
