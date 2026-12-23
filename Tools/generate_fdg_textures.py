"""Procedural photo-referenced texture set for the Forte do Golf AAA map.

Run with Blender (uses Blender's bundled numpy + image writer):
  blender --background --factory-startup --python Tools/generate_fdg_textures.py -- <out_dir> [preview.png]

All arrays are (H, W, C) float32 in sRGB 0..1 with row 0 = BOTTOM of the image (Blender/Unity UV v=0).
"""
import math
import os
import sys

import bpy
import numpy as np

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGS[0] if ARGS else os.path.join(os.getcwd(), "Assets", "Resources", "TheDrs", "Maps", "Textures")
PREVIEW = ARGS[1] if len(ARGS) > 1 else None
os.makedirs(OUT, exist_ok=True)


def C(r, g, b):
    return np.array([r, g, b], dtype=np.float32) / 255.0


# ----------------------------------------------------------------------------------------------
# Noise helpers (all tileable)
# ----------------------------------------------------------------------------------------------
def value_noise(size, cx, cy, seed):
    rng = np.random.default_rng(seed)
    g = rng.random((cy, cx)).astype(np.float32)
    xs = np.arange(size, dtype=np.float32) * cx / size
    ys = np.arange(size, dtype=np.float32) * cy / size
    x0 = np.floor(xs).astype(int); fx = xs - x0; x1 = (x0 + 1) % cx; x0 %= cx
    y0 = np.floor(ys).astype(int); fy = ys - y0; y1 = (y0 + 1) % cy; y0 %= cy
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    a = g[np.ix_(y0, x0)]; b = g[np.ix_(y0, x1)]
    c = g[np.ix_(y1, x0)]; d = g[np.ix_(y1, x1)]
    top = a + (b - a) * fx[None, :]
    bot = c + (d - c) * fx[None, :]
    return top + (bot - top) * fy[:, None]


def fbm(size, cx, cy, octaves, seed, gain=0.5):
    acc = np.zeros((size, size), np.float32)
    amp, norm = 1.0, 0.0
    for o in range(octaves):
        acc += value_noise(size, cx << o, cy << o, seed + o * 101) * amp
        norm += amp
        amp *= gain
    return acc / norm


def voronoi(size, n, seed, jitter=0.9):
    rng = np.random.default_rng(seed)
    jx = rng.random((n, n)).astype(np.float32) * jitter + (1 - jitter) * 0.5
    jy = rng.random((n, n)).astype(np.float32) * jitter + (1 - jitter) * 0.5
    p = (np.arange(size, dtype=np.float32) + 0.5) * n / size
    px = np.broadcast_to(p[None, :], (size, size))
    py = np.broadcast_to(p[:, None], (size, size))
    cx = np.floor(px).astype(int); cy = np.floor(py).astype(int)
    f1 = np.full((size, size), 9.0, np.float32); f2 = np.full((size, size), 9.0, np.float32)
    cid = np.zeros((size, size), np.int64)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            nx = cx + ox; ny = cy + oy
            wx = nx % n; wy = ny % n
            dx = nx + jx[wy, wx] - px
            dy = ny + jy[wy, wx] - py
            d = np.sqrt(dx * dx + dy * dy)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            cid = np.where(closer, wy * n + wx, cid)
            f1 = np.where(closer, d, f1)
    return f1, f2, cid


def save(name, arr):
    h, w, c = arr.shape
    if c == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1), np.float32)], axis=2)
    arr = np.clip(arr, 0.0, 1.0).astype(np.float32)
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(arr.ravel())
    path = os.path.join(OUT, name + ".png")
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    print("Saved", path, w, h)
    return arr


# ----------------------------------------------------------------------------------------------
# Leaf / blade painters (RGBA canvas, painter's algorithm)
# ----------------------------------------------------------------------------------------------
def stamp_leaf(cv, cx, cy, half_len, half_w, ang, col, shade=1.0, pointy=0.8, midrib=True, wrap=False):
    H, W = cv.shape[:2]
    r = int(math.ceil(max(half_len, half_w))) + 2
    ca, sa = math.cos(ang), math.sin(ang)
    offsets = [(0, 0)]
    if wrap:
        offsets = [(ox, oy) for ox in (-W, 0, W) for oy in (-H, 0, H)]
    for ox, oy in offsets:
        x0 = int(cx + ox) - r; x1 = int(cx + ox) + r + 1
        y0 = int(cy + oy) - r; y1 = int(cy + oy) + r + 1
        if x1 <= 0 or y1 <= 0 or x0 >= W or y0 >= H:
            continue
        xa, xb = max(0, x0), min(W, x1); ya, yb = max(0, y0), min(H, y1)
        xx, yy = np.meshgrid(np.arange(xa, xb) - (cx + ox), np.arange(ya, yb) - (cy + oy))
        u = (xx * ca + yy * sa) / max(half_len, 1e-3)
        v = (-xx * sa + yy * ca) / max(half_w, 1e-3)
        prof = np.clip(np.cos(np.clip(u, -1, 1) * math.pi * 0.5), 0, 1) ** pointy
        inside = (np.abs(u) <= 1.0) & (np.abs(v) <= prof)
        if not inside.any():
            continue
        vn = np.where(prof > 1e-3, v / np.maximum(prof, 1e-3), 0)
        light = shade * (0.82 + 0.22 * (-vn) + 0.10 * (u))
        if midrib:
            light = light * np.where(np.abs(vn) < 0.10, 0.80, 1.0)
        edge = np.where(np.abs(vn) > 0.82, 0.78, 1.0)
        rgb = col[None, None, :] * (light * edge)[..., None]
        sub = cv[ya:yb, xa:xb]
        m = inside[..., None]
        sub[..., :3] = np.where(m, rgb, sub[..., :3])
        sub[..., 3:4] = np.where(m, 1.0, sub[..., 3:4])


def stroke_blade(cv, base, ctrl, tip, w0, w1, col_base, col_tip, stripe=None, steps=None):
    """Curved tapered blade drawn as overlapping discs along a quadratic bezier."""
    H, W = cv.shape[:2]
    length = math.dist(base, ctrl) + math.dist(ctrl, tip)
    steps = steps or max(8, int(length / 1.6))
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * base[0] + 2 * (1 - t) * t * ctrl[0] + t * t * tip[0]
        y = (1 - t) ** 2 * base[1] + 2 * (1 - t) * t * ctrl[1] + t * t * tip[1]
        rad = w0 + (w1 - w0) * t
        col = col_base + (col_tip - col_base) * t
        r = int(math.ceil(rad)) + 1
        xa, xb = max(0, int(x) - r), min(W, int(x) + r + 1)
        ya, yb = max(0, int(y) - r), min(H, int(y) + r + 1)
        if xa >= xb or ya >= yb:
            continue
        xx, yy = np.meshgrid(np.arange(xa, xb) - x, np.arange(ya, yb) - y)
        d = np.sqrt(xx * xx + yy * yy) / max(rad, 0.5)
        inside = d <= 1.0
        shade = (0.86 + 0.18 * (1 - d))
        rgb = col[None, None, :] * shade[..., None]
        if stripe is not None:
            rgb = np.where((d > 0.55)[..., None], stripe[None, None, :] * shade[..., None], rgb)
        sub = cv[ya:yb, xa:xb]
        m = inside[..., None]
        sub[..., :3] = np.where(m, rgb, sub[..., :3])
        sub[..., 3:4] = np.where(m, 1.0, sub[..., 3:4])


def dilate_rgb_under_alpha(cv, iters=6):
    """Bleed leaf colours into transparent texels so mip-mapped edges don't go dark/halo."""
    rgb = cv[..., :3].copy(); a = cv[..., 3] > 0.5
    filled = a.copy()
    for _ in range(iters):
        acc = np.zeros_like(rgb); cnt = np.zeros(a.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sr = np.roll(rgb, (dy, dx), (0, 1)); sf = np.roll(filled, (dy, dx), (0, 1))
            acc += sr * sf[..., None]; cnt += sf
        newf = (~filled) & (cnt > 0)
        rgb[newf] = acc[newf] / cnt[newf][:, None]
        filled |= newf
    cv[..., :3] = np.where(a[..., None], cv[..., :3], rgb)


# ----------------------------------------------------------------------------------------------
# 1. Pedra portuguesa (cream/tan mosaic sidewalks — video frames 3519/3520)
# ----------------------------------------------------------------------------------------------
def tex_pedra_portuguesa(size=1024, n=40):
    f1, f2, cid = voronoi(size, n, 11, 0.95)
    rng = np.random.default_rng(12)
    k = rng.random(n * n)
    pal = np.where(k[:, None] < 0.52, C(228, 217, 194),
          np.where(k[:, None] < 0.80, C(201, 176, 139),
          np.where(k[:, None] < 0.93, C(240, 236, 226), C(176, 150, 116))))
    pal = pal * (0.92 + 0.12 * rng.random((n * n, 1))).astype(np.float32)
    stone = pal[cid]
    edge = f2 - f1
    bevel = 0.80 + 0.22 * np.clip((edge - 0.06) / 0.25, 0, 1)
    grout = edge < 0.075
    grain = 0.94 + 0.10 * fbm(size, 96, 96, 2, 13)
    dirt = 0.90 + 0.10 * fbm(size, 4, 4, 4, 14)
    col = stone * (bevel * grain)[..., None]
    col = np.where(grout[..., None], C(128, 112, 90)[None, None, :] * (0.85 + 0.2 * grain[..., None]), col)
    return col * dirt[..., None]


# ----------------------------------------------------------------------------------------------
# 2. Piso intertravado (grey concrete pavers on the internal Alameda)
# ----------------------------------------------------------------------------------------------
def tex_intertravado(size=1024, rows=24, per_row=12):
    rng = np.random.default_rng(21)
    y = (np.arange(size) + 0.5) / size * rows
    x = (np.arange(size) + 0.5) / size * per_row
    X, Y = np.meshgrid(x, y)
    row = np.floor(Y).astype(int)
    Xs = X + (row % 2) * 0.5
    col_i = np.floor(Xs).astype(int) % per_row
    fy = Y - row; fx = Xs - np.floor(Xs)
    bid = row * per_row + col_i
    tint = (0.86 + 0.18 * rng.random(rows * per_row)).astype(np.float32)[bid]
    warm = (rng.random(rows * per_row) < 0.18).astype(np.float32)[bid]
    base = C(132, 130, 124)[None, None, :] * tint[..., None]
    base = base * (1 - 0.08 * warm[..., None]) + C(150, 132, 112)[None, None, :] * 0.08 * warm[..., None]
    jw_x = 0.035; jw_y = 0.07
    ex = np.minimum(fx, 1 - fx); ey = np.minimum(fy, 1 - fy)
    joint = (ex < jw_x) | (ey < jw_y)
    bevel = 0.86 + 0.16 * np.clip(np.minimum(ex / 0.12, ey / 0.22), 0, 1)
    grain = 0.90 + 0.14 * fbm(size, 128, 128, 2, 22)
    stains = 0.86 + 0.14 * fbm(size, 6, 6, 4, 23)
    col = base * (bevel * grain * stains)[..., None]
    col = np.where(joint[..., None], C(70, 68, 64)[None, None, :] * stains[..., None], col)
    return col


# ----------------------------------------------------------------------------------------------
# 3. Placas de pedra (large beige slabs in front of the tower lobbies — frame 3520_13)
# ----------------------------------------------------------------------------------------------
def tex_piso_placa(size=1024, rows=6, per_row=4):
    rng = np.random.default_rng(31)
    y = (np.arange(size) + 0.5) / size * rows
    x = (np.arange(size) + 0.5) / size * per_row
    X, Y = np.meshgrid(x, y)
    row = np.floor(Y).astype(int)
    Xs = X + (row % 2) * 0.5
    col_i = np.floor(Xs).astype(int) % per_row
    fy = Y - row; fx = Xs - np.floor(Xs)
    bid = row * per_row + col_i
    tint = (0.92 + 0.10 * rng.random(rows * per_row)).astype(np.float32)[bid]
    vein = fbm(size, 8, 8, 5, 32)
    vein = 1.0 - 0.10 * np.clip(1 - np.abs(vein - 0.5) * 18, 0, 1)
    mott = 0.93 + 0.09 * fbm(size, 24, 24, 3, 33)
    base = C(222, 206, 182)[None, None, :] * (tint * vein * mott)[..., None]
    ex = np.minimum(fx, 1 - fx) * per_row; ey = np.minimum(fy, 1 - fy) * rows
    joint = (ex < 0.025) | (ey < 0.025)
    return np.where(joint[..., None], C(150, 136, 116)[None, None, :], base)


# ----------------------------------------------------------------------------------------------
# 4. Gramado (lush Esmeralda lawn)
# ----------------------------------------------------------------------------------------------
def tex_gramado(size=1024):
    blades = fbm(size, 256, 256, 2, 41)
    streak = value_noise(size, 512, 64, 42) * 0.5 + value_noise(size, 64, 512, 43) * 0.5
    mid = fbm(size, 24, 24, 3, 44)
    patch = fbm(size, 4, 4, 4, 45)
    dark = C(46, 96, 30); light = C(118, 172, 58); dry = C(150, 160, 70)
    t = np.clip(0.25 + 0.55 * blades + 0.25 * (streak - 0.5) + 0.30 * (mid - 0.5), 0, 1)
    col = dark[None, None, :] + (light - dark)[None, None, :] * t[..., None]
    dryness = np.clip((patch - 0.58) * 3.0, 0, 1) * 0.45
    col = col * (1 - dryness[..., None]) + dry[None, None, :] * dryness[..., None]
    speck = value_noise(size, 300, 300, 46) > 0.86
    col = np.where(speck[..., None], col * 0.72, col)
    # Short, overlapping blades remain visible between the animated leaves
    # and beyond their draw distance. Wrap both axes for seamless tiling.
    rng = np.random.default_rng(510)
    count = size*size // 42
    x, y = rng.uniform(0, size, (2, count))
    angle = rng.uniform(0, 2*math.pi, count)
    length = rng.uniform(.012, .041, count)*size
    bend = rng.uniform(-.35,.35,count)
    dx,dy = np.cos(angle),np.sin(angle)
    color = rng.uniform(.8,1.17,(count,1))
    for t in np.linspace(0,1,36):
        cx = x + length * (dx*t - dy*bend*t*t)
        cy = y + length * (dy*t + dx*bend*t*t)
        shade = color * (C(38,84,29)*(1-t) + C(120,166,67)*t)
        for side in (-1,0,1):
            width = side * (1.45 - 1.35*t)
            u = np.floor(cx-dy*width).astype(int)%size
            v = np.floor(cy+dx*width).astype(int)%size
            col[v,u] = col[v,u]*.18 + shade*(.82 + .065*side)
    return col


# ----------------------------------------------------------------------------------------------
# 5. Casca de árvore (dark fissured bark with pale lichen — frame 3520_16)
# ----------------------------------------------------------------------------------------------
def tex_casca(size=512):
    fis = fbm(size, 22, 3, 4, 51, 0.55)
    ridge = 1.0 - np.abs(fis * 2 - 1)
    ridge = ridge ** 1.6
    grain = fbm(size, 90, 12, 2, 52)
    col = C(52, 45, 40)[None, None, :] + (C(124, 114, 100) - C(52, 45, 40))[None, None, :] * (ridge * 0.85 + grain * 0.15)[..., None]
    lichen = fbm(size, 5, 5, 4, 53)
    lm = np.clip((lichen - 0.56) * 5.0, 0, 1) * (0.55 + 0.45 * ridge)
    col = col * (1 - lm[..., None]) + C(168, 170, 150)[None, None, :] * (0.85 + 0.15 * grain)[..., None] * lm[..., None]
    return col


def tex_casca_palmeira(size=512, rings=10):
    y = (np.arange(size) + 0.5) / size
    wob = (fbm(size, 8, 2, 3, 61) - 0.5) * 0.06
    ring = np.abs(((y[:, None] + wob) * rings) % 1.0 - 0.5) * 2.0
    ring_line = np.clip((ring - 0.82) * 6.0, 0, 1)
    crack = fbm(size, 48, 6, 3, 62)
    base = C(134, 128, 116)[None, None, :] * (0.82 + 0.25 * crack)[..., None]
    col = base * (1 - 0.42 * ring_line)[..., None]
    moss = np.clip((fbm(size, 4, 4, 3, 63) - 0.62) * 4, 0, 1) * 0.35
    return col * (1 - moss[..., None]) + C(96, 104, 80)[None, None, :] * moss[..., None]


# ----------------------------------------------------------------------------------------------
# 6. Concreto liso (skate bowl / curbs), Terra (red Brazilian soil beds)
# ----------------------------------------------------------------------------------------------
def tex_concreto(size=512):
    m = fbm(size, 6, 6, 5, 71)
    fine = fbm(size, 128, 128, 2, 72)
    col = C(186, 184, 178)[None, None, :] * (0.86 + 0.12 * m + 0.06 * fine)[..., None]
    crack = np.clip(1 - np.abs(fbm(size, 3, 3, 5, 73) - 0.5) * 70, 0, 1) * 0.25
    return col * (1 - crack[..., None])


def tex_terra(size=512):
    base = fbm(size, 16, 16, 4, 81)
    col = C(112, 66, 44)[None, None, :] * (0.75 + 0.45 * base)[..., None]
    f1, f2, cid = voronoi(size, 48, 82, 1.0)
    rng = np.random.default_rng(83)
    pebble = (f1 < 0.22) & (rng.random(48 * 48)[cid] < 0.25)
    col = np.where(pebble[..., None], C(170, 150, 128)[None, None, :] * (0.8 + 0.3 * (0.22 - f1) / 0.22)[..., None], col)
    leaf = (value_noise(size, 90, 90, 84) > 0.80)
    return np.where(leaf[..., None], C(120, 92, 50)[None, None, :], col)


# ----------------------------------------------------------------------------------------------
# 7. Sebe (dense clipped hedge — opaque, tileable)
# ----------------------------------------------------------------------------------------------
def tex_sebe(size=512):
    cv = np.zeros((size, size, 4), np.float32)
    cv[..., :3] = C(22, 46, 20); cv[..., 3] = 1.0
    rng = np.random.default_rng(91)
    for i in range(2600):
        x, y = rng.random() * size, rng.random() * size
        g = rng.random()
        col = C(40, 82, 30) * (1 - g) + C(96, 146, 52) * g
        stamp_leaf(cv, x, y, rng.uniform(7, 11), rng.uniform(4, 6), rng.uniform(0, math.tau), col,
                   shade=0.65 + 0.45 * i / 2600, wrap=True)
    return cv[..., :3]


# ----------------------------------------------------------------------------------------------
# 8. Vegetation atlas (2048², RGBA cut-out)
#    v 0.00-0.50 : u 0.0-0.5 broadleaf cluster | u 0.5-1.0 flowering shrub cluster
#    v 0.50-0.75 : palm frond (rachis along u, leaflets across v)
#    v 0.75-1.00 : u .00-.25 strappy clump | .25-.50 lawn tuft | .50-.75 agave blade | .75-1 bromeliad blade
# ----------------------------------------------------------------------------------------------
def paint_leaf_cluster(size, seed, n, leaf_len, leaf_w, greens, flowers=0, round_leaf=False):
    cv = np.zeros((size, size, 4), np.float32)
    rng = np.random.default_rng(seed)
    c = size * 0.5
    R = size * 0.47
    # twigs
    for k in range(9):
        a = rng.uniform(0, math.tau)
        L = R * rng.uniform(0.45, 0.85)
        stroke_blade(cv, (c, c), (c + math.cos(a + 0.3) * L * 0.5, c + math.sin(a + 0.3) * L * 0.5),
                     (c + math.cos(a) * L, c + math.sin(a) * L), 3.2, 1.2, C(70, 52, 36), C(92, 72, 50))
    pts = []
    for i in range(n):
        # clumpy distribution: pick a sub-cluster centre then jitter
        a = rng.uniform(0, math.tau)
        r = R * (rng.random() ** 0.55)
        x, y = c + math.cos(a) * r, c + math.sin(a) * r
        pts.append((rng.random(), x, y, a))
    pts.sort()
    for k, (_, x, y, a) in enumerate(pts):
        g = rng.random()
        col = greens[0] * (1 - g) + greens[1] * g
        if rng.random() < 0.06:
            col = greens[2]
        ang = a + rng.uniform(-0.9, 0.9)
        L = leaf_len * rng.uniform(0.8, 1.2)
        Wd = leaf_w * rng.uniform(0.8, 1.2)
        stamp_leaf(cv, x, y, L, Wd, ang, col, shade=0.55 + 0.55 * k / n, pointy=0.5 if round_leaf else 0.85)
    for i in range(flowers):
        a = rng.uniform(0, math.tau); r = R * (rng.random() ** 0.4) * 0.95
        x, y = c + math.cos(a) * r, c + math.sin(a) * r
        col = C(226, 60, 138) if rng.random() < 0.6 else C(244, 120, 176)
        for p in range(5):
            pa = p * math.tau / 5 + rng.uniform(0, 1)
            stamp_leaf(cv, x + math.cos(pa) * 5, y + math.sin(pa) * 5, 6, 4.5, pa, col, shade=1.0, pointy=0.4, midrib=False)
        stamp_leaf(cv, x, y, 2.5, 2.5, 0, C(250, 230, 120), midrib=False)
    return cv


def paint_palm_frond(w=2048, h=512, seed=101):
    cv = np.zeros((h, w, 4), np.float32)
    rng = np.random.default_rng(seed)
    x0, x1 = 30, w - 30
    yc = h * 0.5
    n = 150
    for side in (1, -1):
        for i in range(n):
            t = i / (n - 1)
            x = x0 + (x1 - x0) * t
            L = (40 + 200 * math.sin(math.pi * min(1.0, t * 1.08)) ** 0.65) * rng.uniform(0.9, 1.08)
            ang = math.radians(rng.uniform(38, 52))
            dx, dy = math.cos(ang) * L, side * math.sin(ang) * L
            tipc = C(150, 168, 70) if rng.random() < 0.85 else C(150, 120, 60)
            stroke_blade(cv, (x, yc), (x + dx * 0.5, yc + dy * 0.55), (x + dx, yc + dy * 0.92),
                         5.5 * (1 - 0.5 * t) + 1.5, 0.8, C(54, 104, 36) * rng.uniform(0.9, 1.1), tipc, steps=int(L / 2.2) + 6)
    stroke_blade(cv, (x0, yc), ((x0 + x1) / 2, yc), (x1, yc), 7, 2, C(120, 120, 60), C(130, 130, 70))
    return cv


def paint_strappy_clump(size=512, seed=111, variegated=True):
    cv = np.zeros((size, size, 4), np.float32)
    rng = np.random.default_rng(seed)
    base = (size * 0.5, 6)
    for i in range(90):
        a = math.radians(rng.uniform(-62, 62))
        L = size * rng.uniform(0.55, 0.95)
        tip = (base[0] + math.sin(a) * L * 0.9, base[1] + math.cos(a) * L * 0.95)
        ctrl = (base[0] + math.sin(a) * L * 0.35, base[1] + L * 0.75)
        g = rng.random()
        cb = C(38, 86, 34) * (1 - g) + C(80, 132, 52) * g
        stripe = C(196, 200, 120) if (variegated and rng.random() < 0.55) else None
        stroke_blade(cv, (base[0] + rng.uniform(-30, 30), base[1]), ctrl, tip, 6.0, 1.0, cb * 0.75, cb * 1.15, stripe=stripe)
    return cv


def paint_grass_tuft(size=512, seed=121):
    cv = np.zeros((size, size, 4), np.float32)
    rng = np.random.default_rng(seed)
    for i in range(220):
        bx = size * 0.5 + rng.normal(0, size * 0.16)
        L = size * rng.uniform(0.35, 0.92)
        lean = rng.normal(0, size * 0.10)
        g = rng.random()
        cb = C(40, 92, 28) * (1 - g) + C(70, 128, 40) * g
        stroke_blade(cv, (bx, 2), (bx + lean * 0.3, L * 0.6), (bx + lean, L), 3.6, 0.7, cb * 0.7, C(140, 186, 72) * (0.85 + 0.2 * g))
    return cv


def paint_solid_blade(size, base_col, mid_col, tip_col, seed, margin_col=None):
    v = (np.arange(size, dtype=np.float32) + 0.5) / size
    u = (np.arange(size, dtype=np.float32) + 0.5) / size
    t = v[:, None]
    col = np.where((t < 0.5)[..., None],
                   base_col[None, None, :] + (mid_col - base_col)[None, None, :] * (t / 0.5)[..., None],
                   mid_col[None, None, :] + (tip_col - mid_col)[None, None, :] * ((t - 0.5) / 0.5)[..., None])
    col = np.broadcast_to(col, (size, size, 3)).copy()
    stripes = 0.92 + 0.10 * value_noise(size, 40, 2, seed)
    col *= stripes[..., None]
    edge = np.minimum(u, 1 - u)[None, :]
    col *= (0.78 + 0.22 * np.clip(edge / 0.25, 0, 1))[..., None]
    if margin_col is not None:
        m = (edge < 0.05)[..., None]
        col = np.where(m, margin_col[None, None, :], col)
    return np.concatenate([col, np.ones((size, size, 1), np.float32)], axis=2)


def tex_atlas():
    S = 2048
    atlas = np.zeros((S, S, 4), np.float32)
    atlas[0:1024, 0:1024] = paint_leaf_cluster(1024, 201, 1100, 20, 9,
                                               (C(48, 96, 34), C(116, 162, 58), C(150, 160, 60)))
    atlas[0:1024, 1024:2048] = paint_leaf_cluster(1024, 202, 1300, 15, 10,
                                                  (C(34, 78, 30), C(80, 128, 46), C(60, 110, 40)), flowers=170, round_leaf=True)
    atlas[1024:1536, 0:2048] = paint_palm_frond()
    atlas[1536:2048, 0:512] = paint_strappy_clump()
    atlas[1536:2048, 512:1024] = paint_grass_tuft()
    atlas[1536:2048, 1024:1536] = paint_solid_blade(512, C(76, 104, 92), C(110, 142, 130), C(132, 158, 146), 131, margin_col=C(170, 160, 96))
    atlas[1536:2048, 1536:2048] = paint_solid_blade(512, C(64, 104, 44), C(126, 40, 70), C(156, 64, 96), 141)
    dilate_rgb_under_alpha(atlas, 8)
    return atlas


# ----------------------------------------------------------------------------------------------
# 9. Alambrado (chain-link diamond mesh, white wire tinted per fence in Unity)
# ----------------------------------------------------------------------------------------------
def tex_alambrado(size=256, cells=4):
    x = (np.arange(size) + 0.5) / size * cells
    X, Y = np.meshgrid(x, x)
    a = np.abs(((X + Y) % 1.0) - 0.5)
    b = np.abs(((X - Y) % 1.0) - 0.5)
    wire_w = 0.045
    da = np.abs(a - 0.5 + wire_w)  # distance to diagonal line
    ma = np.clip(1 - (0.5 - a) / wire_w, 0, 1)
    mb = np.clip(1 - (0.5 - b) / wire_w, 0, 1)
    weave = 0.75 + 0.25 * np.sin((X + Y) * math.pi * 2)
    weave2 = 0.75 + 0.25 * np.cos((X - Y) * math.pi * 2)
    alpha = np.maximum(ma, mb)
    shade = np.where(ma >= mb, weave, weave2)
    col = np.ones((size, size, 3), np.float32) * (0.62 + 0.38 * shade)[..., None]
    return np.concatenate([col, alpha[..., None]], axis=2)


def make_preview(items, path):
    thumb = 256
    cols = 4
    rows = (len(items) + cols - 1) // cols
    sheet = np.full((rows * thumb, cols * thumb, 4), 0.25, np.float32)
    sheet[..., 3] = 1
    for i, arr in enumerate(items):
        h, w = arr.shape[:2]
        step = max(1, max(h, w) // thumb)
        small = arr[::step, ::step]
        sh, sw = min(thumb, small.shape[0]), min(thumb, small.shape[1])
        r = rows - 1 - i // cols; c = i % cols
        tile = small[:sh, :sw]
        if tile.shape[2] == 4:
            a = tile[..., 3:4]
            tile = np.concatenate([tile[..., :3] * a + 0.25 * (1 - a), np.ones_like(a)], axis=2)
        else:
            tile = np.concatenate([tile, np.ones((sh, sw, 1), np.float32)], axis=2)
        sheet[r * thumb:r * thumb + sh, c * thumb:c * thumb + sw] = tile
    img = bpy.data.images.new("preview", sheet.shape[1], sheet.shape[0], alpha=True)
    img.pixels.foreach_set(sheet.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    print("Preview", path)


if __name__ == "__main__":
    outs = []
    outs.append(save("PedraPortuguesa", tex_pedra_portuguesa()))
    outs.append(save("Intertravado", tex_intertravado()))
    outs.append(save("PisoPlaca", tex_piso_placa()))
    outs.append(save("Gramado", tex_gramado()))
    outs.append(save("Casca", tex_casca()))
    outs.append(save("CascaPalmeira", tex_casca_palmeira()))
    outs.append(save("ConcretoLiso", tex_concreto()))
    outs.append(save("Terra", tex_terra()))
    outs.append(save("Sebe", tex_sebe()))
    outs.append(save("Alambrado", tex_alambrado()))
    atlas = save("VegetacaoAtlas", tex_atlas())
    outs.append(atlas[0:1024, 0:1024]); outs.append(atlas[0:1024, 1024:2048])
    outs.append(atlas[1024:1536, 0:2048]); outs.append(atlas[1536:2048, :])
    if PREVIEW:
        make_preview(outs, PREVIEW)
