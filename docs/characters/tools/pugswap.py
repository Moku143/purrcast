"""Pug on the capybara's sprites, pixel for pixel: the capybara's body, clothes, hats and umbrella are kept exactly
as drawn in the app; only its head is swapped for the pug head (cut from the chosen 30-animal sheet, scaled to the
capybara's head size) and its visible fur (paws, legs, feet, neck) is recoloured to fawn.
usage: pugswap.py OUTDIR"""
import sys, os
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
import cv2

A = '/home/claude/purrcast/Shared/SharedAssets.xcassets/'
SRC = 'capy'
INK = np.array([1, 1, 12])
H, W = 560, 480
YY, XX = np.mgrid[0:H, 0:W]


def load(n):
    return np.array(Image.open(A + f'{n}.imageset/{n}.png').convert('RGBA')).astype(int)


# ---------- the capybara's head area (from a plain stage with no hat, scarf or collar over it) ----------
S2 = load(f'{SRC}-stand-2-none')
a2 = S2[..., 3] > 128
CHIN_Y = 342
# head = everything of the plain sprite above the neck, plus the chin below it down to the chin line in the middle
neck_y = 320
head2 = a2 & (YY < neck_y)
lower = a2 & (YY >= neck_y) & (YY <= CHIN_Y)
# the chin part: cells between the two head outlines (x range of the head at the neck row, narrowing)
xs = np.where(a2[neck_y])[0]
hx0, hx1 = xs.min(), xs.max()
HEAD_CX = (hx0 + hx1) / 2
chin = lower & (XX > hx0 + 4) & (XX < hx1 - 4) & (np.abs(XX - HEAD_CX) < (hx1 - hx0) / 2 - (YY - neck_y) * 1.6)
HEAD2 = ndi.binary_fill_holes(head2 | chin)
HEAD_ZONE = ndi.binary_dilation(HEAD2, iterations=10)


# ---------- the pug head ----------
def pug_head(target_h=190):
    im = np.array(Image.open('/home/claude/dogs/pug-head-hi.png').convert('RGBA')).astype(int)
    al = im[..., 3] > 0
    h, w = al.shape
    y, x = np.mgrid[0:h, 0:w]
    rgb = im[..., :3]
    sat = rgb.max(-1) - rgb.min(-1)
    # drop the shoulder lines and the shirt shadow under the chin
    drop = (y > 300) & ((x < 120) | (x > 345))
    drop |= (y > 295) & (sat < 25) & (rgb.min(-1) > 150)
    al &= ~drop
    al = ndi.binary_opening(al, iterations=1)
    lab, n = ndi.label(al)
    al = lab == lab[150, w // 2]
    al = ndi.binary_fill_holes(al)
    s = target_h / h
    nw, nh = round(w * s), round(h * s)
    rgbs = cv2.resize(rgb.astype(np.uint8), (nw, nh), interpolation=cv2.INTER_AREA)
    als = cv2.resize(al.astype(np.uint8) * 255, (nw, nh), interpolation=cv2.INTER_AREA) > 127
    return rgbs.astype(int), als


PH_RGB, PH_A = pug_head()
ph_h, ph_w = PH_A.shape


def place_head():
    """pug head on the 480x560 frame: chin on CHIN_Y, centred on the capybara's head."""
    rgb = np.zeros((H, W, 3), int)
    al = np.zeros((H, W), bool)
    y0 = CHIN_Y + 2 - ph_h
    x0 = int(round(HEAD_CX - ph_w / 2))
    rgb[y0:y0 + ph_h, x0:x0 + ph_w][PH_A] = PH_RGB[PH_A]
    al[y0:y0 + ph_h, x0:x0 + ph_w] = PH_A
    # the app's thick outline: 4 px of ink round the head
    ring = ndi.binary_dilation(al, structure=np.ones((3, 3)), iterations=4) & ~al
    return rgb, al, ring


HEAD_RGB, HEAD_A, HEAD_RING = place_head()

# ---------- fur recolour: the capybara's orange-brown -> fawn ----------
CAPY_FUR = np.array([[232, 144, 80], [200, 112, 72], [150, 80, 50], [110, 60, 40]])
PUG_FUR = np.array([[235, 212, 176], [212, 186, 150], [170, 142, 112], [120, 98, 78]])


def _fur_refs():
    yb = (YY > 470) & a2 & (S2[..., :3].max(-1) > 80)
    px = S2[..., :3][yb].astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, _, cen = cv2.kmeans(px, 6, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    hp = S2[..., :3][HEAD2 & (S2[..., :3].max(-1) > 120)].astype(np.float32)
    _, _, cen2 = cv2.kmeans(hp, 4, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    c = np.vstack([cen, cen2]).astype(int)
    keep = (c[:, 0] > c[:, 1]) & (c[:, 1] > c[:, 2]) & (c[:, 0] - c[:, 2] > 60)
    return c[keep]


FUR_REFS = _fur_refs()


def near_fur(rgb, tol):
    d = np.min(np.stack([np.abs(rgb - c).sum(-1) for c in FUR_REFS]), 0)
    return d < tol


def fur_mask_old(rgb, al):
    r, g, b = rgb[..., 0].astype(float), rgb[..., 1].astype(float), rgb[..., 2].astype(float)
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    hsv = cv2.cvtColor(rgb.astype(np.uint8)[None].reshape(H, W, 3), cv2.COLOR_RGB2HSV).astype(int)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return al & (hue >= 6) & (hue <= 16) & (sat >= 95) & (sat <= 200) & (val >= 90) & (val <= 240)


def recolour_fur(rgb, m):
    # map by brightness onto the fawn ramp
    L = rgb[m] @ np.array([0.299, 0.587, 0.114])
    cl = CAPY_FUR @ np.array([0.299, 0.587, 0.114])
    out = np.zeros((m.sum(), 3))
    for i, l in enumerate(L):
        pass
    t = np.clip((L[:, None] - cl[None, :]), None, None)
    # piecewise-linear interpolation along the ramp (cl is descending)
    order = np.argsort(cl)
    clo, pco = cl[order], PUG_FUR[order]
    for ch in range(3):
        out[:, ch] = np.interp(L, clo, pco[:, ch])
    rgb = rgb.copy()
    rgb[m] = out.astype(int)
    return rgb


def swap(name):
    S = load(name)
    rgb, al = S[..., :3].copy(), S[..., 3] > 128
    # what lies over the head in this picture: anything in the head zone that is not the plain head
    best = np.full((H, W), 10 ** 6)
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            sh = np.roll(np.roll(S2, dy, 0), dx, 1)
            d = np.abs(rgb - sh[..., :3]).sum(-1) + np.where(sh[..., 3] > 128, 0, 999)
            best = np.minimum(best, d)
    dif = best > 60
    over = al & dif & (HEAD_ZONE | (YY < 200)) & ~near_fur(rgb, 40)
    lab, n = ndi.label(over)
    if n:
        sz = ndi.sum(over, lab, range(1, n + 1))
        over = np.isin(lab, 1 + np.where(sz >= 150)[0])
    # hat / canopy outlines: dark pixels next to what is kept
    dark = al & (rgb.max(-1) < 70) & (HEAD_ZONE | (YY < 200))
    over |= dark & ndi.binary_dilation(over, iterations=5) & dif
    over = ndi.binary_opening(over, iterations=1) | (over & dark)
    # light slivers left from the capybara's head edge
    wh = over & (rgb.min(-1) > 225) & ((rgb.max(-1) - rgb.min(-1)) < 20)
    lab, n = ndi.label(wh)
    if n:
        sz = ndi.sum(wh, lab, range(1, n + 1))
        over &= ~np.isin(lab, 1 + np.where(sz < 300)[0])
    # umbrella shaft: behind the pug's head (it would cross the eye)
    if name.endswith('umbrella'):
        satu = rgb.max(-1) - rgb.min(-1)
        shaft = over & (XX >= 180) & (XX <= 206) & (YY > 150) & (YY < 346) & (satu < 30)
        shaft &= ndi.binary_dilation(HEAD_A, iterations=4)
        over &= ~shaft
    NECK = 322
    body = al & ~HEAD2 & ~over & ~(HEAD_ZONE & (YY < NECK))
    # holes the capybara's head used to hide below the neck line and the pug head does not cover: fill from the clothes
    hole = HEAD2 & ~HEAD_A & ~HEAD_RING & (YY >= NECK) & ~over
    limbs = ((YY > 322) & (YY < 368) & (np.abs(XX - 240) < 62)) | (YY > 470) | ((YY > 330) & ((XX < 165) | (XX > 315))) | (((XX - 195) ** 2 + (YY - 372) ** 2) < 48 ** 2)
    nf = near_fur(rgb, 42)
    probe = body & (XX > 185) & (XX < 295) & (YY > 370) & (YY < 450)
    if nf[probe].mean() > 0.25:      # the clothes are fur-coloured: only where the plain capybara shows fur and nothing changed
        s2fur = ndi.binary_dilation(near_fur(S2[..., :3], 42) & a2 & (YY > 330), iterations=2)
        same = np.abs(rgb - S2[..., :3]).sum(-1) < 45
        fm = (body & nf & s2fur & same & limbs) | (body & nf & (YY > 474)) | (body & (YY > 515) & near_fur(rgb, 80))
    else:
        fm = body & limbs & (nf | ((YY > 515) & near_fur(rgb, 80)))
    rgb = recolour_fur(rgb, fm)
    out = np.zeros((H, W, 4), np.uint8)
    out[body, :3] = rgb[body]
    out[body, 3] = 255
    if hole.any():
        src = out[..., :3].copy()
        filled = cv2.inpaint(src, (hole * 255).astype(np.uint8), 5, cv2.INPAINT_TELEA)
        out[hole, :3] = filled[hole]
        out[hole, 3] = 255
    # body edges the capybara's head used to cover get an outline too
    bm = out[..., 3] > 0
    nring = ndi.binary_dilation(bm, iterations=4) & ~bm & (YY > 280) & (YY < NECK + 30) & ~ndi.binary_dilation(HEAD_A, iterations=4)
    nring &= ndi.binary_dilation(HEAD2, iterations=6)
    out[nring, :3] = INK
    out[nring, 3] = 255
    out[HEAD_RING, :3] = INK
    out[HEAD_RING, 3] = 255
    out[HEAD_A, :3] = HEAD_RGB[HEAD_A]
    out[HEAD_A, 3] = 255
    out[over, :3] = rgb[over]
    out[over, 3] = 255
    return Image.fromarray(out, 'RGBA')


if __name__ == '__main__':
    od = sys.argv[1]
    os.makedirs(od, exist_ok=True)
    for kind in ('none', 'umbrella'):
        sheet = Image.new('RGBA', (480 * 5, 560 * 3), (238, 241, 246, 255))
        for k in range(15):
            im = swap(f'{SRC}-stand-{k}-{kind}')
            im.save(f'{od}/pug-stand-{k}-{kind}.png')
            sheet.alpha_composite(im, ((k % 5) * 480, (k // 5) * 560))
        sheet.convert('RGB').save(f'{od}/sheet-{kind}.png')
        sheet.convert('RGB').resize((1200, 840), Image.LANCZOS).save(f'{od}/prev-{kind}.png')
    print('ok')
