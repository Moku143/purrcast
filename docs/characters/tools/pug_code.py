"""Pug wardrobe drawn in code on the traced base pug (120x140 cells, 4 px each).
The head is the traced one; the body keeps the traced silhouette; every outfit, hat, scarf, prop and the umbrella
arm are painted here cell by cell."""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

INK = (6, 11, 44)
GW, GH = 120, 140
yy, xx = np.mgrid[0:GH, 0:GW].astype(float) + 0.5

BASE = np.array(Image.open('docs/characters/animals/h4-trace-pug.png').convert('RGBA'))[::4, ::4]
B_RGB = BASE[..., :3].astype(int)
B_A = BASE[..., 3] > 0
FUR, FUR_SH, FUR_DK = (232, 210, 175), (210, 184, 152), (165, 141, 118)


def hexc(h):
    if isinstance(h, tuple):
        return h
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def shade(c, f):
    c = hexc(c)
    return tuple(int(max(0, min(255, v * f))) for v in c)


def ell(cx, cy, rx, ry, p=2.0):
    return (np.abs((xx - cx) / rx) ** p + np.abs((yy - cy) / ry) ** p) <= 1.0


def rect(x0, y0, x1, y1):
    return (xx >= x0) & (xx < x1 + 1) & (yy >= y0) & (yy < y1 + 1)


def poly(pts):
    from PIL import ImageDraw
    im = Image.new('L', (GW, GH), 0)
    ImageDraw.Draw(im).polygon(pts, fill=255)
    return np.array(im) > 0


def capsule(x0, y0, x1, y1, r):
    dx, dy = x1 - x0, y1 - y0
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / (dx * dx + dy * dy), 0, 1)
    return (xx - (x0 + t * dx)) ** 2 + (yy - (y0 + t * dy)) ** 2 <= r * r


def dil(m, r=1):
    k = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]]) if r == 1 else np.ones((3, 3))
    return ndi.binary_dilation(m, structure=k)


def ring_of(m):
    return dil(m) & ~m


# ---- regions of the traced base ----
def cls_white(c):
    return c.min(-1) > 222


lum = B_RGB @ np.array([0.299, 0.587, 0.114])
isink = B_A & (B_RGB.max(-1) < 60)
W = B_A & cls_white(B_RGB)
NAVY = B_A & (B_RGB[..., 2] > B_RGB[..., 0] + 15) & (B_RGB[..., 2] > 80)
HEAD_ROWS = yy < 89.5
TEE = ndi.binary_closing(W & (yy >= 89) & (yy <= 117), iterations=2) & B_A & ~isink
TEE = (TEE | (W & (yy >= 89) & (yy <= 117)))
SLEEVE_ZONE = (yy < 104) & ((xx < 44) | (xx > 77))
TORSO_BOX = rect(41, 89, 79, 116)
SHORTS = ndi.binary_closing(NAVY & (yy >= 116), iterations=1) & B_A & (yy >= 116) & (yy <= 126)
ARM_L = B_A & ~isink & rect(28, 99, 40, 116) & ~TEE
ARM_R = B_A & ~isink & rect(80, 99, 92, 116) & ~TEE
LEGS = B_A & ~isink & rect(42, 127, 78, 133)
FEET = B_A & ~isink & rect(42, 134, 78, 137)


class Pug:
    def __init__(self):
        self.rgb = B_RGB.copy().astype(np.uint8)
        self.a = B_A.copy()
        self.front = None        # a layer painted over the head (hat, hood, scarf)
        self.sleeve = (FUR, FUR_SH, 'none')
        self.mitten = None

    def put(self, m, col):
        self.rgb[m] = hexc(col)
        self.a |= m

    def fill(self, m, col, sh=None, band=(0, 1), k=2, line=True):
        """fill + outline ring + a shadow band along one side (dx, dy)."""
        if line:
            self.put(ring_of(m), INK)
        self.put(m, col)
        if sh:
            dx, dy = band
            b = np.zeros_like(m)
            for i in range(1, k + 1):
                b |= m & ~np.roll(np.roll(m, -dy * i, 0), -dx * i, 1)
            self.put(b, sh)

    def image(self):
        a = (self.a * 255).astype(np.uint8)
        return Image.fromarray(np.dstack([self.rgb, a]), 'RGBA').resize((GW * 4, GH * 4), Image.NEAREST)


# ---- garment building blocks ----
def bare_body(p):
    """the traced tee and shorts become fur (the naked pug), lines between limbs stay."""
    p.put(TEE, FUR)
    p.put(TEE & (xx > 70), FUR_SH)
    p.put(SHORTS, FUR)
    p.put(SHORTS & (yy > 123), FUR_SH)


def top(p, col, sh, sleeves='short', hem=116, wide=0):
    """a top over the torso. sleeves: none / short / long. hem: last row. wide: extra cells each side below row 104."""
    t = TEE & (yy <= hem)
    if sleeves == 'none':
        t = t & ~SLEEVE_ZONE
        t &= ~((yy < 97) & ((xx < 47) | (xx > 73)))
    body = t | (TORSO_BOX & (yy <= hem) & (yy >= 97))
    if sleeves == 'none':
        body |= (rect(46, 89, 50, 97) | rect(70, 89, 74, 97)) & ~HEAD_ROWS
    if hem > 116:
        body |= rect(42 - wide, 116, 78 + wide, hem) & ~((yy > 126) & (xx >= 59) & (xx <= 61) & (hem < 128))
    if wide:
        body |= rect(41 - wide, 104, 79 + wide, min(hem, 126)) & ~ARM_L & ~ARM_R
    p.sleeve = (hexc(col), hexc(sh), sleeves)
    sl = None
    if sleeves == 'long':
        sl = (ARM_L | ARM_R) & (yy <= 111)
    p.fill(body & ~HEAD_ROWS, col, sh, band=(0, 1), k=2)
    if sl is not None:
        p.fill(sl, col, sh, band=(1, 0), k=1)
        # cuffs
        p.put(sl & (yy >= 110) & (yy <= 111), sh)
    # neck line: the chin overlaps the top
    p.put(isink & HEAD_ROWS & (yy >= 86), INK)
    return body


def bottoms(p, col, sh, kind='shorts'):
    m = SHORTS.copy()
    if kind == 'pants':
        m |= LEGS & (yy <= 132)
    p.fill(m, col, sh, band=(0, 1), k=1)
    p.put(m & (yy >= 117) & (yy <= 117.9), sh)          # waistband
    if kind == 'pants':
        p.put(m & (yy >= 131) & (yy <= 132), sh)         # turn-ups


def stripes(p, m, col, period=3, width=1, y0=0):
    p.put(m & (((yy - y0).astype(int) % period) < width), col)


def checks(p, m, c1, c2, period=3):
    a = ((xx.astype(int) // period) % 2 == 0)
    b = ((yy.astype(int) // period) % 2 == 0)
    p.put(m & a & b, c2)
    p.put(m & (a ^ b), c1)


def buttons(p, x, ys, col=INK):
    for y in ys:
        p.put(rect(x, y, x, y), col)


def scarf(p, col, sh, tail_x=66, tail_len=14, stripe=None):
    band = ell(60, 90.5, 24, 4.2) & ~ell(60, 85.5, 19, 4.5)
    band &= (yy >= 86)
    tail = rect(tail_x, 90, tail_x + 6, 90 + tail_len)
    m = band | tail
    p.fill(m, col, sh, band=(0, 1), k=1)
    if stripe:
        p.put(tail & (((yy.astype(int)) % 4) == 0), stripe)
    p.put(tail & (yy >= 90 + tail_len - 1), sh)          # fringe
    p.put(rect(tail_x + 1, 90 + tail_len, tail_x + 1, 90 + tail_len) | rect(tail_x + 3, 90 + tail_len, tail_x + 3, 90 + tail_len) | rect(tail_x + 5, 90 + tail_len, tail_x + 5, 90 + tail_len), col)
    return m


def mittens(p, col):
    p.mitten = hexc(col)
    for arm in (ARM_L, ARM_R):
        m = arm & (yy >= 109)
        p.fill(m, col, shade(col, 0.8), band=(0, 1), k=1)


def head_mask():
    return B_A & HEAD_ROWS


HEAD = head_mask()
HEAD_FILLED = ndi.binary_fill_holes(HEAD)
FACE = ell(60, 69, 17.5, 17)          # eyes, mask and muzzle stay visible inside this


# ---- the 15 outfits ----
def o0(p):
    bare_body(p)
    top(p, '#8FD9B6', '#6DBB97', 'none', hem=115)
    bottoms(p, '#FFFFFF', '#DCDDE6')
    # bucket hat: crown + wide brim over the forehead, ears peeking under the brim
    crown = ell(60, 41, 21, 10) & (yy <= 47)
    brim = ell(60, 48, 33, 5.2)
    p.fill(brim, '#F2C94C', '#D8A92E', band=(0, 1), k=1)
    p.fill(crown, '#F2C94C', '#D8A92E', band=(1, 0), k=2)
    p.put(crown & (yy >= 45) & (yy < 46.5), '#D8A92E')      # band
    # watermelon ice bar in the right paw (viewer-left), stick down into the paw
    bar = rect(24, 88, 30, 99)
    p.fill(bar, '#F2627A', '#D94A62', band=(1, 0), k=1)
    p.put(rect(24, 98, 30, 99), '#7BC96F')
    p.put(rect(24, 97, 30, 97), '#FFFFFF')
    for x, y in ((26, 91), (28, 93), (26, 95)):
        p.put(rect(x, y, x, y), INK)
    p.fill(rect(26, 100, 28, 106), '#E8C28A', None)
    p.fill(ARM_L & (yy >= 104) & (yy <= 112) | ell(33, 106, 4, 4), FUR, FUR_SH, band=(1, 1), k=1)


def o1(p):
    bare_body(p)
    t = top(p, '#FFFFFF', '#E3E3EC', 'none', hem=115)
    stripes(p, t & (yy > 92), '#F08A3C', period=4, width=2)
    bottoms(p, '#C8B48C', '#A8946E')
    # small handheld fan on the viewer-left
    blade = ell(28, 92, 6, 6)
    p.fill(blade, '#7FD3D0', '#5DB3B0')
    for a in range(6):
        ang = a * np.pi / 3
        p.put(capsule(28, 92, 28 + 5 * np.cos(ang), 92 + 5 * np.sin(ang), 0.6), '#4A9A98')
    p.put(ell(28, 92, 1.4, 1.4), INK)
    p.fill(rect(27, 98, 29, 106), '#5DB3B0')
    p.fill(ell(33, 106, 4, 4), FUR, FUR_SH, band=(1, 1), k=1)


def o2(p):
    bare_body(p)
    t = top(p, '#F3C542', '#D9A82C', 'short')
    bottoms(p, '#7D8B4E', '#626F3B')
    bone = rect(56, 102, 64, 103) | ell(56, 101.6, 1.5, 1.4) | ell(56, 104, 1.5, 1.4) | ell(64, 101.6, 1.5, 1.4) | ell(64, 104, 1.5, 1.4)
    p.fill(bone, '#FFFFFF', None)


def o3(p):
    bare_body(p)
    t = top(p, '#FFFFFF', '#D5DEEF', 'short')
    checks(p, t & ~ring_of(t), '#9DB9E8', '#4F7FD0', period=2)
    # collar + placket
    col = poly([(50, 88), (60, 95), (70, 88), (66, 94), (60, 97), (54, 94)])
    p.fill(col & ~HEAD_ROWS, '#FFFFFF', '#D5DEEF')
    p.put(rect(60, 96, 60, 115), INK)
    buttons(p, 61, (100, 105, 110), '#FFFFFF')
    bottoms(p, '#E2CFA6', '#C4B088')


def o4(p):
    bare_body(p)
    t = top(p, '#BFDDF5', '#98C0E2', 'short')
    p.put(rect(60, 95, 60, 115), '#98C0E2')
    buttons(p, 61, (100, 105, 110), '#FFFFFF')
    col = poly([(50, 88), (59, 94), (55, 96), (49, 90)]) | poly([(70, 88), (61, 94), (65, 96), (71, 90)])
    p.fill(col & ~HEAD_ROWS, '#FFFFFF', '#DDE6F0')
    bow = poly([(53, 90), (60, 93), (53, 96)]) | poly([(67, 90), (60, 93), (67, 96)])
    p.fill(bow, '#E0453E', '#B8302B')
    p.fill(rect(59, 92, 61, 94), '#E0453E', None)
    bottoms(p, '#9FA4AE', '#80858F')


def o5(p):
    bare_body(p)
    t = top(p, '#B7BBC4', '#979BA6', 'long')
    # hood bunched behind the neck + drawstrings + kangaroo pocket + paw print
    hood = (ell(44, 91, 5, 4) | ell(76, 91, 5, 4)) & ~HEAD_FILLED
    p.fill(hood, '#C6CAD2', '#A3A7B1')
    p.put(rect(56, 93, 56, 99) | rect(64, 93, 64, 99), '#FFFFFF')
    p.put(rect(56, 100, 56, 100) | rect(64, 100, 64, 100), INK)
    pocket = poly([(49, 106), (71, 106), (74, 114), (46, 114)])
    p.put(ring_of(pocket) & t, '#8C909A')
    p.put(ell(71, 101, 2.0, 1.6) | ell(68.8, 98.4, 0.9, 0.9) | ell(71, 97.6, 0.9, 0.9) | ell(73.2, 98.4, 0.9, 0.9), '#8A5A2E')
    bottoms(p, '#2F4678', '#22355E', 'pants')


def o6(p):
    bare_body(p)
    t = top(p, '#F3E6CC', '#D9C9A8', 'long')
    # argyle diamonds on the two fronts, a white tee in the middle, buttons
    for cx0 in (48, 72):
        for cy0 in (100, 108):
            d = (np.abs(xx - cx0) / 4 + np.abs(yy - cy0) / 4) <= 1
            p.put(d & t, '#B58A5E')
    tee = rect(56, 90, 64, 116) & t
    p.put(tee, '#FFFFFF')
    p.put(rect(55, 90, 55, 116) & t, INK)
    p.put(rect(65, 90, 65, 116) & t, INK)
    buttons(p, 53, (98, 104, 110), '#7A5632')
    bottoms(p, '#2B2A33', '#1F1E26', 'pants')


def o7(p):
    bare_body(p)
    t = top(p, '#B98A5A', '#9A6E42', 'long')
    for x in range(44, 78, 2):
        p.put(rect(x, 96, x, 116) & t, '#A77B4C')       # corduroy wales
    tee = poly([(55, 89), (65, 89), (64, 116), (56, 116)]) & t
    p.put(tee, '#FFFFFF')
    p.put(ring_of(tee) & t, INK)
    lap = poly([(49, 89), (55, 89), (56, 100), (52, 98)]) | poly([(71, 89), (65, 89), (64, 100), (68, 98)])
    p.fill(lap & t, '#C99A68', '#9A6E42')
    p.put(rect(47, 104, 52, 104) | rect(68, 104, 73, 104), INK)      # chest pockets
    bottoms(p, '#5B4634', '#46362A', 'pants')


def o8(p):
    bare_body(p)
    t = top(p, '#D8B27A', '#BD955D', 'long', hem=125, wide=1)
    lap = poly([(48, 89), (57, 89), (60, 100), (52, 98)]) | poly([(72, 89), (63, 89), (60, 100), (68, 98)])
    p.fill(lap & t, '#EACB9E', '#BD955D', band=(0, 1), k=1)
    p.put(rect(41, 108, 79, 109) & t, '#A8834D')           # belt
    p.fill(rect(57, 107, 63, 110), '#D8B27A', '#A8834D')
    buttons(p, 54, (101, 105), '#7A5A30')
    buttons(p, 66, (101, 105), '#7A5A30')
    p.put(rect(60, 111, 60, 125) & t, '#BD955D')
    p.put(LEGS & (yy <= 133), FUR)


def o9(p):
    bare_body(p)
    t = top(p, '#2F4A86', '#22376A', 'long')
    p.put(rect(60, 92, 60, 116) & t, '#C9CEDA')           # zip
    p.put(rect(47, 108, 52, 108) | rect(68, 108, 73, 108), '#22376A')
    bottoms(p, '#2B2F2A', '#1E211D', 'pants')
    scarf(p, '#F2B234', '#D4931E', tail_x=67, tail_len=15)


def o10(p):
    bare_body(p)
    t = top(p, '#D2453F', '#AF302B', 'long', hem=124, wide=1)
    # tartan: dark lines both ways + thin light lines
    tt = t & ~ring_of(t)
    p.put(tt & ((xx.astype(int) % 6) == 0), '#8E2320')
    p.put(tt & ((yy.astype(int) % 6) == 0), '#8E2320')
    p.put(tt & ((xx.astype(int) % 6) == 3) & ((yy.astype(int) % 2) == 0), '#F0B34A')
    # toggles
    for y in (100, 106, 112):
        p.fill(rect(57, y, 60, y + 1), '#C99A5B', None)
        p.put(rect(61, y, 62, y), INK)
    p.put(LEGS & (yy <= 133), FUR)
    scarf(p, '#F3E6C8', '#D8C6A0', tail_x=66, tail_len=13)


def o11(p):
    bare_body(p)
    t = top(p, '#F2B83A', '#D69A22', 'long')
    for y in (99, 105, 111):
        p.put(rect(41, y, 79, y) & t, '#C98D1A')           # puffer baffles
    p.put(rect(60, 92, 60, 116) & t, '#C98D1A')
    bottoms(p, '#2A3558', '#1E2743', 'pants')
    mittens(p, '#8A5A34')
    scarf(p, '#2C3E73', '#1E2C57', tail_x=66, tail_len=14)


def o12(p):
    bare_body(p)
    t = top(p, '#6E8A46', '#566E34', 'long')
    for y in (99, 105, 111):
        p.put(rect(41, y, 79, y) & t, '#4E6530')
    p.put(rect(60, 92, 60, 116) & t, '#4E6530')
    bottoms(p, '#5B4634', '#46362A', 'pants')
    scarf(p, '#F3E6C8', '#D8C6A0', tail_x=52, tail_len=13)
    # trapper hat: red crown over the head top, cream fur brim, ear flaps down the sides
    crown = ell(60, 46, 27, 12) & (yy <= 49)
    brim = ell(60, 49, 27, 4.2) & ~ell(60, 52, 19, 3)
    flapL = ell(34, 60, 5.5, 12)
    flapR = ell(86, 60, 5.5, 12)
    p.fill(flapL | flapR, '#F3E6C8', '#D8C6A0', band=(0, 1), k=1)
    p.put(ell(34, 70, 4.5, 2) | ell(86, 70, 4.5, 2), '#D8C6A0')
    p.fill(crown, '#D2453F', '#AF302B', band=(1, 0), k=2)
    p.fill(brim, '#F3E6C8', '#D8C6A0')


def o13(p):
    bare_body(p)
    t = top(p, '#2C3E73', '#1E2C57', 'long', hem=129, wide=2)
    for y in (100, 107, 114, 121):
        p.put(rect(39, y, 81, y) & t, '#22335F')
    p.put(rect(60, 92, 60, 129) & t, '#22335F')
    p.put(LEGS & (yy > 129), FUR)
    # knit balaclava: covers the head and ears, opening round the face
    shape = ell(60, 63, 29, 26.5)
    p.a[HEAD_ROWS & ~shape & ~dil(shape)] = False
    bal = shape & ~FACE & (yy < 90)
    p.fill(bal, '#F2B234', '#D4931E', band=(1, 1), k=2)
    p.put(bal & (yy > 86) & (yy < 90), '#D4931E')
    p.put(bal & ((xx.astype(int) % 3) == 0) & (yy < 50), '#E0A22A')
    p.put(ring_of(FACE) & bal, INK)


def o14(p):
    bare_body(p)
    t = top(p, '#4A4E57', '#383B42', 'long', hem=129, wide=2)
    for y in (100, 107, 114, 121):
        p.put(rect(39, y, 81, y) & t, '#3A3D45')
    p.put(rect(60, 92, 60, 129) & t, '#3A3D45')
    p.put(LEGS & (yy > 129), FUR)
    mittens(p, '#D2453F')
    # hood up: dark hood round the head, cream fur trim framing the face
    hood = ell(60, 63, 30, 28) & (yy < 92)
    p.a[HEAD_ROWS & ~hood & ~dil(hood)] = False
    trim = ell(60, 68, 22, 21.5) & ~FACE
    p.fill(hood & ~ell(60, 68, 22, 21.5), '#4A4E57', '#383B42', band=(1, 1), k=2)
    p.fill(trim, '#EFE3CC', '#D2C3A6', band=(0, 1), k=1)
    rough = trim & ((xx.astype(int) + yy.astype(int)) % 3 == 0)
    p.put(rough, '#D2C3A6')
    p.put(ring_of(FACE) & trim, INK)
    scarf(p, '#D2453F', '#AF302B', tail_x=64, tail_len=14)


def umbrella(k, canopy):
    p = Pug()
    OUTFITS[k](p)
    if k in (0, 1):            # the umbrella replaces the ice bar / fan: redraw without the prop
        p = Pug()
        bare_body(p)
        if k == 0:
            top(p, '#8FD9B6', '#6DBB97', 'none', hem=115); bottoms(p, '#FFFFFF', '#DCDDE6')
            crown = ell(60, 41, 21, 10) & (yy <= 47); brim = ell(60, 48, 33, 5.2)
            p.fill(brim, '#F2C94C', '#D8A92E', band=(0, 1), k=1); p.fill(crown, '#F2C94C', '#D8A92E', band=(1, 0), k=2)
            p.put(crown & (yy >= 45) & (yy < 46.5), '#D8A92E')
        else:
            t = top(p, '#FFFFFF', '#E3E3EC', 'none', hem=115)
            stripes(p, t & (yy > 92), '#F08A3C', period=4, width=2); bottoms(p, '#C8B48C', '#A8946E')
    col, sh, kind = p.sleeve
    # take the viewer-left arm away
    gone = (xx < 40.5) & (yy >= 89.5) & (yy < 127)
    p.a[gone] = False
    edge = (xx >= 40) & (xx < 41) & (yy >= 89.5) & (yy < 127) & np.roll(p.a, -1, 1)
    p.put(edge, INK)
    # shaft (in front of the body from the chin down, hidden behind the head above)
    X0 = 47
    shaft = rect(X0, 86, X0 + 3, 106) & ~(HEAD_ROWS & p.a & (yy < 89))
    p.put(shaft & ((xx < X0 + 1) | (xx >= X0 + 3)), INK)
    p.put(shaft & (xx >= X0 + 1) & (xx < X0 + 2), (200, 203, 216))
    p.put(shaft & (xx >= X0 + 2) & (xx < X0 + 3), (150, 156, 174))
    p.put(rect(X0, 106, X0 + 3, 106), INK)
    # raised arm: upper arm down the side, forearm up to the paw at the chest
    up = capsule(42, 97, 39.5, 104, 3.6)
    fore = capsule(39.5, 104, 47.5, 96.5, 3.4)
    arm = up | fore
    sleeve_col = col if kind != 'none' else FUR
    sleeve_sh = sh if kind != 'none' else FUR_SH
    p.fill(arm, sleeve_col, sleeve_sh, band=(0, 1), k=1)
    if kind == 'short':
        p.put(fore & (xx > 43.5), FUR)
        p.put(fore & (xx > 42.5) & (xx <= 43.5), sleeve_sh)
    paw = ell(48.9, 95.2, 3.3, 3.1)
    pc = p.mitten or FUR
    p.fill(paw, pc, shade(pc, 0.86), band=(1, 1), k=1)
    p.put(rect(48, 95, 48, 96) | rect(50, 95, 50, 96), shade(pc, 0.7))       # fingers round the shaft
    outer = dil(p.a) & ~p.a
    p.put(outer, INK)
    im = p.image()
    lay = Image.open(canopy).convert('RGBA')
    im.alpha_composite(lay)
    return im


OUTFITS = [o0, o1, o2, o3, o4, o5, o6, o7, o8, o9, o10, o11, o12, o13, o14]


def draw(k):
    p = Pug()
    OUTFITS[k](p)
    # one clean outer outline round the whole figure
    outer = dil(p.a) & ~p.a
    p.put(outer, INK)
    return p


if __name__ == '__main__':
    import os
    os.makedirs('/home/claude/dogs/pugc', exist_ok=True)
    ims = []
    for k in range(15):
        im = draw(k).image()
        im.save(f'/home/claude/dogs/pugc/pug-stand-{k}-none.png')
        ims.append(im)
    s = Image.new('RGBA', (480 * 5, 560 * 3), (238, 241, 246, 255))
    for i, im in enumerate(ims):
        s.alpha_composite(im, ((i % 5) * 480, (i // 5) * 560))
    s.convert('RGB').save('/home/claude/dogs/pugc/outfits.png')
    s.convert('RGB').resize((1200, 840)).save('/home/claude/dogs/pugc/outfits-prev.png')
    u = Image.new('RGBA', (480 * 5, 560 * 3), (238, 241, 246, 255))
    for k in range(15):
        im = umbrella(k, '/home/claude/dogs/canopy-sky.png')
        im.save(f'/home/claude/dogs/pugc/pug-stand-{k}-umbrella.png')
        u.alpha_composite(im, ((k % 5) * 480, (k // 5) * 560))
    u.convert('RGB').save('/home/claude/dogs/pugc/umbrella.png')
    u.convert('RGB').resize((1200, 840)).save('/home/claude/dogs/pugc/umbrella-prev.png')
    print('ok')
