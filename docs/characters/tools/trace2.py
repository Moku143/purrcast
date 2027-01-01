"""Trace figures from a sheet onto the app grid with a shared scale (cells per source pixel) and a body anchor, so a
whole wardrobe (and its umbrella versions) keeps one size. Built on tracefig.py."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
import tracefig as T

GW, GH, S = 120, 140, 4
INK = np.array([6, 11, 44])


def legs_cx(mask, frac=0.18):
    """x of the legs' centre: the middle of the figure in its lowest rows."""
    ys, xs = np.where(mask)
    y1 = ys.max()
    sel = ys >= y1 - frac * (y1 - ys.min())
    return (xs[sel].min() + xs[sel].max()) / 2


def render(crop, mask, cpp, anchor_x, foot_row=137, cx=60, ncol=40, line_d=45, line_f=0.3, dark_lum=40, k=8):
    mask = ndi.binary_fill_holes(mask)
    ys, xs = np.where(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    crop, mask = crop[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    anchor_x -= x0
    hcells = max(1, round((y1 - y0) * cpp))
    wcells = max(1, round((x1 - x0) * cpp))
    big = np.array(Image.fromarray(crop).resize((wcells * k, hcells * k), Image.LANCZOS)).astype(int)
    bm = np.array(Image.fromarray((mask * 255).astype(np.uint8)).resize((wcells * k, hcells * k), Image.BILINEAR)) > 127
    blocks = big.reshape(hcells, k, wcells, k, 3).transpose(0, 2, 1, 3, 4).reshape(hcells, wcells, k * k, 3)
    bmb = bm.reshape(hcells, k, wcells, k).transpose(0, 2, 1, 3).reshape(hcells, wcells, k * k)
    sil = bmb.mean(-1) > 0.5
    L = big @ np.array([0.299, 0.587, 0.114])
    med = ndi.median_filter(L, size=13)
    linepx = (L < med - line_d) & bm
    linecell = linepx.reshape(hcells, k, wcells, k).transpose(0, 2, 1, 3).reshape(hcells, wcells, k * k).mean(-1) >= line_f
    grid = np.zeros((hcells, wcells, 3), np.uint8)
    for j in range(hcells):
        for i in range(wcells):
            sel = bmb[j, i]
            px = blocks[j, i][sel] if sel.any() else blocks[j, i]
            grid[j, i] = np.median(px, 0)
    g = np.array(Image.fromarray(grid).quantize(ncol, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).convert('RGB')).astype(int)
    lum = g @ np.array([0.299, 0.587, 0.114])
    g[sil & ((lum < dark_lum) | linecell)] = INK
    # place: feet on foot_row, anchor on cx (clip what falls outside the 120x140 frame)
    oy = foot_row - hcells + 1
    ox = int(round(cx - anchor_x * cpp))
    rgb = np.zeros((GH, GW, 3), np.uint8)
    a = np.zeros((GH, GW), bool)
    for j in range(hcells):
        yy = oy + j
        if not 0 <= yy < GH:
            continue
        for i in range(wcells):
            xx = ox + i
            if 0 <= xx < GW and sil[j, i]:
                rgb[yy, xx] = g[j, i]
                a[yy, xx] = True
    edge = a & ~ndi.binary_erosion(a, structure=np.ones((3, 3)), border_value=1)
    ring = ndi.binary_dilation(a, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])) & ~a
    rgb[edge | ring] = INK
    a |= ring
    return Image.fromarray(np.dstack([rgb, (a * 255).astype(np.uint8)]), 'RGBA').resize((GW * S, GH * S), Image.NEAREST)


def sheet_figures(path, cols):
    return T.figures(path, cols)
