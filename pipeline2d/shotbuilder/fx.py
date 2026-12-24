"""Drawn effects, made from numbers: no painting needed. Each returns [(picture, 3x3, fade)] for a moment."""
import functools
import math

import cv2
import numpy as np

from .draw import Picture, affine, premultiply
from .motion import ShotError

PALE, INK, AMBER = "#fff0d9", "#120d1a", "#ff9a3a"
# name: (fields, lives on the screen rather than in the painting)
KINDS = {
    "burst": ({"count", "inner", "width", "colour", "every", "size"}, True),
    "streaks": ({"count", "colour", "every", "size", "thick"}, True),
    "star": ({"size", "colour", "every"}, True),
    "wash": ({"colour"}, True),
    "leaves": ({"count", "drift", "size", "colour", "clear"}, True),
    "dust": ({"count", "size", "spread", "drift", "life", "colour"}, False),
    "chips": ({"count", "size", "speed", "angle", "fan", "fall", "life", "colour"}, False),
    "shadow": ({"size", "colour", "soft"}, False),
}


def bgr(c):
    c = c.lstrip("#")
    try:
        return np.array([int(c[k:k + 2], 16) for k in (4, 2, 0)], np.float32) / 255
    except ValueError:
        raise ShotError(f'"{c}" is not a colour like "#ff9a3a"')


def _flat(h, w, c, m):
    return Picture(premultiply(np.broadcast_to(bgr(c), (h, w, 3)), m))


@functools.lru_cache(24)
def _burst(W, H, seed, count, r0, r1, width, colour):
    r, m = np.random.default_rng(seed), np.zeros((H, W), np.float32)
    far = math.hypot(W, H)
    for a in r.uniform(0, 2 * math.pi, count):
        s, t = r.uniform(r0, r1), r.uniform(.3, 1) * width
        q = lambda R, d: (int(W / 2 + R * math.cos(a + d)), int(H / 2 + R * math.sin(a + d)))
        cv2.fillPoly(m, [np.array([q(s, 0), q(far, -t), q(far, t)])], 1., cv2.LINE_AA)
    return _flat(H, W, colour, m)


@functools.lru_cache(24)
def _streaks(W, H, seed, count, thick, colour):
    r, m = np.random.default_rng(seed), np.zeros((H, W), np.float32)
    for _ in range(count):
        y, x, n, t = r.uniform(0, H), r.uniform(-.2 * W, W), r.uniform(.3, 1.1) * W, r.uniform(.2, 1) * thick
        cv2.fillPoly(m, [np.array([(x, y), (x + n / 2, y - t), (x + n, y), (x + n / 2, y + t)]).astype(np.int32)], 1., cv2.LINE_AA)
    return _flat(H, W, colour, m * .8)


@functools.lru_cache(24)
def _star(seed, colour):
    r, S, k = np.random.default_rng(seed), 900, 22
    o, a, R = np.zeros((S, S, 4), np.float32), np.sort(r.uniform(0, 2 * math.pi, k)), r.uniform(170, 430, k)
    p = []
    for i in range(k):
        b = (a[i] + (a[(i + 1) % k] if i < k - 1 else a[0] + 2 * math.pi)) / 2
        p += [(R[i] * math.cos(a[i]), R[i] * math.sin(a[i])), (75 * math.cos(b), 75 * math.sin(b))]
    p, c = np.array(p), bgr(colour)
    for f, col in ((1., c), (.8, c * .45 + .55), (.55, np.ones(3))):
        m = np.zeros((S, S), np.float32)
        cv2.fillPoly(m, [(p * f + S / 2).astype(np.int32)], 1., cv2.LINE_AA)
        o[..., :3] = o[..., :3] * (1 - m[..., None]) + col * m[..., None]
        o[..., 3] = np.maximum(o[..., 3], m)
    return Picture(premultiply(o[..., :3], o[..., 3]))


@functools.lru_cache(24)
def _leaf(bend, colour):
    o = np.zeros((260, 420, 4), np.float32)
    t = np.linspace(0, 1, 40)
    x, w, y = 30 + 340 * t, 70 * np.sin(math.pi * t ** .8), 130 + bend * np.sin(math.pi * t) * .5
    p = np.vstack([np.stack([x, y - w], 1), np.stack([x, y + w], 1)[::-1]]).astype(np.int32)
    m = np.zeros((260, 420), np.float32)
    cv2.fillPoly(m, [p], 1., cv2.LINE_AA)
    ink = (.03, .03, .10, 1)
    o[..., :3] = bgr(colour)
    cv2.polylines(o, [p], True, ink, 7, cv2.LINE_AA)
    cv2.polylines(o, [np.stack([x, y], 1).astype(np.int32)], False, tuple(float(v) * .35 for v in bgr(colour)) + (1,), 4, cv2.LINE_AA)
    cv2.line(o, (370, 130), (412, 130 + bend // 3), ink, 7, cv2.LINE_AA)
    return Picture(premultiply(o[..., :3], np.maximum(o[..., 3], m)))


@functools.lru_cache(24)
def _puff(seed, colour):
    r, S = np.random.default_rng(seed), 360
    y, x = np.mgrid[:S, :S].astype(np.float32)
    m, lit = np.zeros((S, S), np.float32), np.zeros((S, S), np.float32)
    for _ in range(9):
        a, d, q = r.uniform(0, 2 * math.pi), r.uniform(0, 85), r.uniform(42, 82)
        cx, cy = S / 2 + d * math.cos(a), S / 2 + d * math.sin(a) * .7
        m = np.maximum(m, np.clip((q - np.hypot(x - cx, y - cy)) / 16, 0, 1))
        lit = np.maximum(lit, np.clip((q * .8 - np.hypot(x - cx - q * .12, y - cy + q * .22)) / 10, 0, 1))
    c = bgr(colour)
    return Picture(premultiply(c * .80 + (c * .20 + .06) * lit[..., None], m * .85))


@functools.lru_cache(24)
def _chip(seed, colour):
    r, m = np.random.default_rng(seed), np.zeros((80, 80), np.float32)
    a = np.sort(r.uniform(0, 2 * math.pi, 5))
    p = (40 + r.uniform(16, 34, 5)[:, None] * np.stack([np.cos(a), np.sin(a)], 1)).astype(np.int32)
    cv2.fillPoly(m, [p], 1., cv2.LINE_AA)
    c = np.broadcast_to(bgr(colour), (80, 80, 3)).copy()
    cv2.polylines(c, [p], True, (.05, .04, .08), 5, cv2.LINE_AA)
    return Picture(premultiply(c, m))


@functools.lru_cache(8)
def _shade(colour, soft):
    S = 512
    y, x = np.mgrid[:S, :S]
    return _flat(S, S, colour, np.clip((1 - np.hypot((x - S / 2) / (S / 2), (y - S / 2) / (S / 2))) / max(soft, .01), 0, 1).astype(np.float32))


class Effect:
    def __init__(self, spec, clock, size, first, last, where):
        self.kind = spec["fx"]
        if self.kind not in KINDS:
            raise ShotError(f'{where}: no effect called "{self.kind}". Use one of: {", ".join(KINDS)}')
        fields, self.screen = KINDS[self.kind]
        self.s = {k: v for k, v in spec.items() if k in fields}
        self.size, self.first, self.last, self.seed = size, first, last, spec.get("seed", 1)
        self.where, self.clock = where, clock

    @staticmethod
    def fields(kind):
        return KINDS.get(kind, (set(), True))[0]

    def at(self, t):
        """Pictures around (0, 0); the layer puts them in place. Leaves use the whole frame."""
        W, H = self.size
        g, n = self.s.get, t - self.first
        step = self.seed * 101 + int(n // g("every", 2))
        k = W / 1080
        if self.kind == "burst":
            r0, r1 = g("inner", [330, 760])
            z = g("size", 1.1)
            p = _burst(round(W * 1.3), round(H * 1.25), step, g("count", 80), r0 * k, r1 * k, g("width", .02), g("colour", PALE))
            return [(p, affine((0, 0), (z, z), 0, (p.w / 2, p.h / 2)), 1.)]
        if self.kind == "streaks":
            p = _streaks(round(W * 1.5), round(H * 1.3), step, g("count", 46), g("thick", 8) * k, g("colour", PALE))
            return [(p, affine((0, 0), (g("size", 1.15),) * 2, 0, (p.w / 2, p.h / 2)), 1.)]
        if self.kind == "star":
            p = _star(step, g("colour", AMBER))
            z = g("size", 560) * k / 900
            return [(p, affine((0, 0), (z, z), 0, (450, 450)), 1.)]
        if self.kind == "wash":
            p = _flat(8, 8, g("colour", "#ffffff"), np.ones((8, 8)))
            return [(p, affine((0, 0), (W / 4, H / 4), 0, (3.5, 3.5)), 1.)]
        if self.kind == "shadow":
            rx, ry = g("size", [300, 50])
            return [(_shade(g("colour", "#1a1229"), g("soft", .35)), affine((0, 0), (rx / 256, ry / 256), 0, (256, 256)), .55)]
        r, out = np.random.default_rng(self.seed), []
        if self.kind == "leaves":
            cols = [g("colour")] if g("colour") else ["#bf2e14", "#d95a1a", "#991f0f"]
            dx, dy = np.array(g("drift", [-9, 7]), float) * k
            span = self.last - self.first
            lo, hi = g("size", [38, 110])
            clear = g("clear", [W / 2, H * .47, W * .37, H * .33])
            for i in range(g("count", 5)):
                for _ in range(200):                   # never across a face
                    x, y, z, a, v = r.uniform(-.1, 1.1) * W, r.uniform(-.1, 1) * H, r.uniform(lo, hi) * k / 420, r.uniform(0, 360), r.uniform(.7, 1.4)
                    q = np.linspace(0, max(span, 1), 12)
                    if not clear or (np.hypot((x + dx * q * v - clear[0]) / clear[2], (y + dy * q * v - clear[1]) / clear[3]) > 1).all():
                        break
                m = affine((x + dx * n * v + 18 * k * math.sin(n * .3 + a), y + dy * n * v), (z, z * (.55 + .45 * math.cos(n * .16 * v + a))), a + 7 * n * v, (210, 130))
                out.append((_leaf((60, -40, 90)[i % 3], cols[i % len(cols)]), m, 1.))
            return out
        life = g("life", 18 if self.kind == "dust" else 14)
        if self.kind == "dust":
            sx, sy = g("spread", [160, 30])
            dx, dy = g("drift", [0, -2])
            for i in range(g("count", 6)):
                born, x, y, z, a, v = r.uniform(0, life * .35), r.normal(0, .5) * sx, r.normal(0, .5) * sy, r.uniform(.6, 1.2), r.uniform(-25, 25), r.uniform(.6, 1.4)
                u = (n - born) / life
                if 0 <= u < 1:
                    grow = z * g("size", 180) / 360 * (.35 + .9 * u ** .5)
                    out.append((_puff(self.seed * 31 + i, g("colour", "#c9a58a")), affine((x + (dx * v + math.copysign(3, x) * (1 - u)) * n, y + dy * v * n), (grow, grow), a + n * v, (180, 180)), (1 - u) ** 1.3))
            return out
        for i in range(g("count", 14)):                # chips: thrown up and out, pulled down
            a, v = math.radians(g("angle", -90) + r.normal(0, .5) * g("fan", 80)), r.uniform(.4, 1.1) * g("speed", 34)
            z, turn, q = r.uniform(.4, 1.2) * g("size", 34) / 80, r.uniform(-24, 24), r.uniform(.6, 1) * life
            if n < q:
                x, y = math.cos(a) * v * n * .93, math.sin(a) * v * n + g("fall", 1.6) * n * n / 2
                out.append((_chip(self.seed * 17 + i, g("colour", "#8d7768")), affine((x, y), (z, z), turn * n, (40, 40)), min(1., (q - n) / 4)))
        return out
