"""Drawing: warp a painting onto the frame (straight or bent) and blend it in.

Pictures are premultiplied BGRA bytes. Coordinates name pixel centres.
"""
import math

import cv2
import numpy as np
from numba import njit

FAR = -1e6


@njit(cache=True, nogil=True)
def over(dst, src, x0, y0, fade):
    """src over dst (dst has no alpha), at x0, y0."""
    f = int(round(fade * 256))
    for y in range(src.shape[0]):
        for x in range(src.shape[1]):
            a = src[y, x, 3]
            if a == 0 or f == 0:
                continue
            q = 255 * 256 - a * f
            for c in range(3):
                v = (dst[y0 + y, x0 + x, c] * q + src[y, x, c] * f * 255 + 32640) // 65280
                dst[y0 + y, x0 + x, c] = v if v < 255 else 255


@njit(cache=True, nogil=True)
def add_to(acc, src, x0, y0):
    for y in range(src.shape[0]):
        for x in range(src.shape[1]):
            for c in range(4):
                acc[y0 + y, x0 + x, c] += src[y, x, c]


@njit(cache=True, nogil=True)
def raster(mx, my, P, T, tris, x0, y0):
    """Fill the look-up maps for a bent mesh. P: where each corner lands, T: where it comes from.
    Later triangles cover earlier ones, so an arm can pass in front of a body."""
    H, W = mx.shape
    for t in range(tris.shape[0]):
        a, b, c = tris[t]
        ax, ay = P[a, 0] - x0, P[a, 1] - y0
        bx, by = P[b, 0] - x0, P[b, 1] - y0
        cx, cy = P[c, 0] - x0, P[c, 1] - y0
        d = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(d) < 1e-9:
            continue
        lo_y, hi_y = max(0, math.ceil(min(ay, by, cy) - 1e-3)), min(H - 1, math.floor(max(ay, by, cy) + 1e-3))
        lo_x, hi_x = max(0, math.ceil(min(ax, bx, cx) - 1e-3)), min(W - 1, math.floor(max(ax, bx, cx) + 1e-3))
        for y in range(lo_y, hi_y + 1):
            for x in range(lo_x, hi_x + 1):
                v = ((x - ax) * (cy - ay) - (y - ay) * (cx - ax)) / d
                w = ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / d
                u = 1 - v - w
                if u >= -1e-4 and v >= -1e-4 and w >= -1e-4:
                    mx[y, x] = u * T[a, 0] + v * T[b, 0] + w * T[c, 0]
                    my[y, x] = u * T[a, 1] + v * T[b, 1] + w * T[c, 1]


def affine(at=(0, 0), scale=(1, 1), turn=0.0, anchor=(0, 0)):
    """Moves `anchor` to `at`, scaled and turned clockwise by `turn` degrees. 3x3."""
    a = math.radians(turn)
    c, s = math.cos(a), math.sin(a)
    m = np.array([[c * scale[0], -s * scale[1], 0], [s * scale[0], c * scale[1], 0], [0, 0, 1]], float)
    m[:2, 2] = np.array(at, float) - m[:2, :2] @ np.array(anchor, float)
    return m


def apply(m, p):
    return p @ m[:2, :2].T + m[:2, 2]


class Picture:
    """A painting with smaller copies, so a figure drawn at a third of its size doesn't shimmer."""

    def __init__(self, px):
        self.px = px
        self.h, self.w = px.shape[:2]
        self.small = {0: px}
        self.solid = bool(px[..., 3].min() == 255)
        ys, xs = np.where(px[..., 3] > 0)
        self.box = (xs.min(), ys.min(), xs.max(), ys.max()) if len(xs) else (0, 0, 0, 0)

    def level(self, scale):
        n = 0 if scale >= 1 else min(12, int(math.floor(-2 * math.log2(max(scale, 1e-4)))))
        if n not in self.small:
            k = 2 ** (-n / 2)
            self.small[n] = cv2.resize(self.px, (max(1, round(self.w * k)), max(1, round(self.h * k))), interpolation=cv2.INTER_AREA)
        im = self.small[n]
        return im, im.shape[1] / self.w, im.shape[0] / self.h


def _roi(pts, W, H, pad=2):
    x0, y0 = np.floor(pts.min(0)).astype(int) - pad
    x1, y1 = np.ceil(pts.max(0)).astype(int) + pad
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1 + 1), min(H, y1 + 1)
    return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None


def warp(pic, m, size, mesh=None, quick=False):
    """The painting as it lands on the frame: (pixels, x, y) or None when it is out of view.
    m: 3x3 painting -> frame. mesh: (bent corners, rest corners, triangles) in painting pixels."""
    W, H = size
    sc = math.sqrt(abs(np.linalg.det(m[:2, :2])))
    im, kx, ky = pic.level(sc)
    how = cv2.INTER_LINEAR if quick else cv2.INTER_CUBIC
    if mesh is None:
        x0, y0, x1, y1 = pic.box
        whole = pic.solid and x0 == y0 == 0 and x1 == pic.w - 1 and y1 == pic.h - 1     # a full painting ends sharply, a cut-out fades
        r = _roi(apply(m, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)), W, H, 0 if whole else 2)
        if r is None:
            return None
        lv = np.array([[1 / kx, 0, .5 / kx - .5], [0, 1 / ky, .5 / ky - .5], [0, 0, 1]])
        q = m @ lv
        q[0, 2] -= r[0]
        q[1, 2] -= r[1]
        edge = cv2.BORDER_REPLICATE if whole else cv2.BORDER_CONSTANT
        out = cv2.warpAffine(im, q[:2], (r[2] - r[0], r[3] - r[1]), flags=how, borderMode=edge)
    else:
        P = apply(m, mesh[0]).astype(np.float32)
        r = _roi(P, W, H, 0)
        if r is None:
            return None
        mx = np.full((r[3] - r[1], r[2] - r[0]), FAR, np.float32)
        my = mx.copy()
        T = mesh[1].astype(np.float32).copy()
        T[:, 0] = (T[:, 0] + .5) * kx - .5
        T[:, 1] = (T[:, 1] + .5) * ky - .5
        raster(mx, my, P, T, mesh[2], r[0], r[1])
        out = cv2.remap(im, mx, my, how, borderMode=cv2.BORDER_CONSTANT)
    if not pic.solid or mesh is not None:
        np.minimum(out[..., :3], out[..., 3:], out=out[..., :3])   # cubic sampling can overshoot the edge
    return out, r[0], r[1]


def blurred(shots, size, n):
    """Average several moments of one layer: real motion blur."""
    acc = np.zeros((size[1], size[0], 4), np.float32)
    for s in shots:
        if s is not None:
            add_to(acc, s[0], s[1], s[2])
    return np.clip(acc / n + .5, 0, 255).astype(np.uint8), 0, 0


def premultiply(bgr, a):
    """float colour (0..1) and alpha (0..1) to premultiplied bytes."""
    a = np.clip(a, 0, 1)[..., None]
    return (np.dstack([np.clip(bgr, 0, 1) * a, a]) * 255 + .5).astype(np.uint8)
