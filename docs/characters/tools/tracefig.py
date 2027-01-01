"""Code tracing: take one figure from the Higgsfield 30-animal sheet and redraw it on the app's 120x140 grid
(4 px cells, 480x560), with flat colours and the app's even dark-navy outline.
usage: trace.py SHEET COL ROW OUT [height_cells]"""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

INK = np.array([6, 11, 44])
GW, GH, S = 120, 140, 4
LINE_D, LINE_F = 35, 0.15


def figure_mask(a):
    h, w, _ = a.shape
    corners = np.concatenate([a[:8, :8].reshape(-1, 3), a[:8, -8:].reshape(-1, 3), a[-8:, :8].reshape(-1, 3), a[-8:, -8:].reshape(-1, 3)])
    bg = np.median(corners, 0)
    d = np.sqrt(((a.astype(float) - bg) ** 2).sum(-1))
    bglike = d < 14
    lab, _ = ndi.label(bglike)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    back = np.isin(lab, border[border > 0])
    fig = ~back
    fig = ndi.binary_opening(fig, iterations=2)
    lab, n = ndi.label(fig)
    if n > 1:
        sizes = ndi.sum(fig, lab, range(1, n + 1))
        fig = lab == (1 + int(np.argmax(sizes)))
    return ndi.binary_fill_holes(fig)


def figures(sheet, cols=6):
    """All figures on the sheet as (row, col) -> (crop, mask), found as separate blobs, sorted into the grid."""
    a = np.array(Image.open(sheet).convert('RGB'))
    m = figure_mask_all(a)
    lab, n = ndi.label(m)
    objs = ndi.find_objects(lab)
    sizes = ndi.sum(m, lab, range(1, n + 1))
    keep = [i for i in range(n) if sizes[i] > 0.2 * sizes.max()]
    boxes = [(objs[i], i + 1) for i in keep]
    boxes.sort(key=lambda b: (b[0][0].start + b[0][0].stop) / 2)
    rows = [boxes[i:i + cols] for i in range(0, len(boxes), cols)]
    out = {}
    for r, rb in enumerate(rows):
        rb.sort(key=lambda b: (b[0][1].start + b[0][1].stop) / 2)
        for c, (sl, li) in enumerate(rb):
            out[(r, c)] = (a[sl], lab[sl] == li)
    return out


def figure_mask_all(a):
    h, w, _ = a.shape
    bg = np.median(np.concatenate([a[:20].reshape(-1, 3), a[-20:].reshape(-1, 3)]), 0)
    d = np.sqrt(((a.astype(float) - bg) ** 2).sum(-1))
    lab, _ = ndi.label(d < 14)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    fig = ~np.isin(lab, border[border > 0])
    fig = ndi.binary_opening(fig, iterations=2)
    return ndi.binary_fill_holes(fig)


def trace(sheet, col, row, out, hc=99, ncol=18, cols=6, rows=5, dark_lum=40):
    crop, m = figures(sheet, cols)[(row, col)]
    m = ndi.binary_fill_holes(m)
    y0, x0 = 0, 0
    ys, xs = np.where(m)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    crop, mcrop = crop[y0:y1, x0:x1], m[y0:y1, x0:x1]
    # scale: figure height -> hc cells (without the outline ring added later)
    k = 8
    hcells = hc - 2
    wcells = max(1, round((x1 - x0) / (y1 - y0) * hcells))
    big = np.array(Image.fromarray(crop).resize((wcells * k, hcells * k), Image.LANCZOS)).astype(int)
    bm = np.array(Image.fromarray((mcrop * 255).astype(np.uint8)).resize((wcells * k, hcells * k), Image.BILINEAR)) > 127
    blocks = big.reshape(hcells, k, wcells, k, 3).transpose(0, 2, 1, 3, 4).reshape(hcells, wcells, k * k, 3)
    bmb = bm.reshape(hcells, k, wcells, k).transpose(0, 2, 1, 3).reshape(hcells, wcells, k * k)
    cov = bmb.mean(-1)
    # thin drawn lines: pixels much darker than their surroundings
    L = big @ np.array([0.299, 0.587, 0.114])
    med = ndi.median_filter(L, size=13)
    linepx = (L < med - LINE_D) & bm
    lineb = linepx.reshape(hcells, k, wcells, k).transpose(0, 2, 1, 3).reshape(hcells, wcells, k * k).mean(-1)
    linecell = lineb >= LINE_F
    sil = cov > 0.5
    # per cell: the median colour of the figure pixels in it (crisper than an average)
    grid = np.zeros((hcells, wcells, 3), np.uint8)
    for j in range(hcells):
        for i in range(wcells):
            px = blocks[j, i][bmb[j, i]] if bmb[j, i].any() else blocks[j, i]
            grid[j, i] = np.median(px, 0)
    # flat colours: one small palette for the whole figure
    small = Image.fromarray(grid)
    q = small.quantize(ncol, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert('RGB')
    g = np.array(q).astype(int)
    lum = g @ np.array([0.299, 0.587, 0.114])
    # place on the app grid: centred, feet on row 137
    rgb = np.zeros((GH, GW, 3), np.uint8)
    a = np.zeros((GH, GW), bool)
    oy = 137 - hcells + 1
    ox = 60 - wcells // 2
    rgb[oy:oy + hcells, ox:ox + wcells][sil] = g[sil]
    a[oy:oy + hcells, ox:ox + wcells] = sil
    dark = np.zeros((GH, GW), bool)
    dark[oy:oy + hcells, ox:ox + wcells] = sil & (lum < dark_lum)
    rgb[dark] = INK
    lc = np.zeros((GH, GW), bool)
    lc[oy:oy + hcells, ox:ox + wcells] = sil & linecell
    rgb[lc] = INK
    # even outline: the silhouette's own edge cell plus one cell outside
    edge = a & ~ndi.binary_erosion(a, structure=np.ones((3, 3)))
    ring = ndi.binary_dilation(a, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])) & ~a
    rgb[edge | ring] = INK
    a |= ring
    img = Image.fromarray(np.dstack([rgb, (a * 255).astype(np.uint8)]), 'RGBA').resize((GW * S, GH * S), Image.NEAREST)
    img.save(out)
    return img


if __name__ == '__main__':
    sheet, col, row, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    hc = int(sys.argv[5]) if len(sys.argv) > 5 else 99
    trace(sheet, col, row, out, hc)
    print(out)
