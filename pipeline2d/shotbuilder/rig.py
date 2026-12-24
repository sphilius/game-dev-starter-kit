"""Bones for a painting: a mesh over the figure, and weights that say which bone carries which part.

    "joints": {"hip": [700, 1500], "chest": [700, 1100, "hip"], "neck": [710, 900, "chest", 720, 640]}

Each joint is [x, y, parent, end x, end y] in the painting's own pixels. A joint is a hinge: it carries
everything between itself and its children. The last two numbers are for a joint with no children (a head,
a fist, a broom): where that part ends.
"""
import math

import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.csgraph import dijkstra
from scipy.sparse.linalg import splu

from .motion import ShotError, Track, known

POSE = {"turn", "move", "stretch", "wave", "follow"}


class Skeleton:
    def __init__(self, joints, where):
        self.where, self.names, self.parent, self.at, self.tip = where, [], [], [], []
        left = dict(joints)
        while left:
            ready = [n for n, j in left.items() if len(j) < 3 or j[2] is None or j[2] in self.names]
            if not ready:
                raise ShotError(f"{where}: these joints have a parent that doesn't exist or loops: {', '.join(left)}")
            for n in ready:
                j = left.pop(n)
                if len(j) not in (2, 3, 5):
                    raise ShotError(f"{where}, joint {n}: expected [x, y], [x, y, parent] or [x, y, parent, end x, end y]")
                self.names.append(n)
                self.parent.append(self.names.index(j[2]) if len(j) > 2 and j[2] is not None else -1)
                self.at.append(j[:2])
                self.tip.append(j[3:5] if len(j) == 5 else None)
        self.at = np.array(self.at, float)
        self.kids = [[k for k, p in enumerate(self.parent) if p == i] for i in range(len(self.names))]

    def segments(self, i):
        a = self.at[i]
        ends = [self.at[k] for k in self.kids[i]] + ([np.array(self.tip[i], float)] if self.tip[i] is not None else [])
        return [(a, e) for e in ends] or [(a, a)]


class Mesh:
    """Grid over the visible part of a painting, with a weight per joint at every corner."""

    def __init__(self, pic, sk, cell=None, front=()):
        a = pic.px[..., 3]
        cell = cell or max(10, round(max(pic.box[2] - pic.box[0], pic.box[3] - pic.box[1]) / 70))
        nx, ny = pic.w // cell + 2, pic.h // cell + 2
        see = np.zeros((ny, nx), bool)
        ys, xs = np.nonzero(a > 8)
        see[ys // cell, xs // cell] = True
        g = see.copy()                                 # one spare cell all round keeps the soft edge whole
        g[1:] |= see[:-1]; g[:-1] |= see[1:]; g[:, 1:] |= see[:, :-1]; g[:, :-1] |= see[:, 1:]
        cy, cx = np.nonzero(g)
        idx = -np.ones((ny + 1, nx + 1), int)
        for dy, dx in ((0, 0), (0, 1), (1, 0), (1, 1)):
            idx[cy + dy, cx + dx] = 0
        vy, vx = np.nonzero(idx == 0)
        idx[vy, vx] = np.arange(len(vy))
        self.rest = np.stack([vx, vy], 1).astype(float) * cell - .5
        q = np.stack([idx[cy, cx], idx[cy, cx + 1], idx[cy + 1, cx + 1], idx[cy + 1, cx]], 1)
        self.tris = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]).astype(np.int32)
        self.weights = self._weights(sk, q)
        if front:
            z = sum(self.weights[:, sk.names.index(n)] * (k + 1) for k, n in enumerate(front))
            self.tris = self.tris[np.argsort(z[self.tris].mean(1), kind="stable")]
        self.tris = np.ascontiguousarray(self.tris)

    def _weights(self, sk, quads):
        n, J, v = len(self.rest), len(sk.names), self.rest
        if J == 1:
            return np.ones((n, 1))
        e = np.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]])
        e = np.unique(np.sort(e, 1), axis=0)
        ln = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
        G = coo_matrix((ln, (e[:, 0], e[:, 1])), (n, n)).tocsr()
        cell = ln.min()
        d = np.full((n, J), np.inf)
        for j in range(J):                             # distance walked inside the figure, not across gaps
            m = np.full(n, np.inf)
            for a, b in sk.segments(j):
                ab = b - a
                t = np.clip(((v - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
                m = np.minimum(m, np.linalg.norm(v - (a + t[:, None] * ab), axis=1))
            seeds = np.nonzero(m <= max(cell * 1.01, m.min() + 1e-6))[0]
            d[:, j] = np.maximum(dijkstra(G, directed=False, indices=seeds, min_only=True), cell * .5)
        lost = ~np.isfinite(d).any(1)
        near = np.where(np.isfinite(d), d, 1e12)
        if lost.any():                                 # a loose piece no joint touches goes with the nearest joint
            near[lost] = np.stack([np.linalg.norm(v[lost] - sk.at[j], axis=1) for j in range(J)], 1)
        best = near.min(1)
        P = (near <= best[:, None] * 1.0001).astype(float)
        P /= P.sum(1, keepdims=True)
        W = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n))
        W = (W + W.T).tocsr()
        H = 1.6 * (cell / best) ** 2                   # heat from the nearest bone, spread over the figure
        A = diags(np.asarray(W.sum(1)).ravel() + H) - W
        w = np.clip(splu(A.tocsc()).solve(H[:, None] * P), 0, 1)
        return w / w.sum(1, keepdims=True)

    def bend(self, T):
        """T: (joints, 2, 3) one transform per joint -> where every corner goes."""
        M = np.tensordot(self.weights, T, 1)
        return np.einsum("nij,nj->ni", M[:, :, :2], self.rest) + M[:, :, 2]


def _rot(a, s=1.0):
    return np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]) * s


def between(sk, target):
    """Transforms that carry each joint of `sk` to `target` (joints, 2), and the turn of each joint."""
    T, turn = np.zeros((len(sk.names), 2, 3)), np.zeros(len(sk.names))
    for j in range(len(sk.names)):
        kids, p = sk.kids[j], sk.parent[j]
        R = None
        if kids:
            A, B = sk.at[kids] - sk.at[j], target[kids] - target[j]
            la, lb = np.linalg.norm(A), np.linalg.norm(B)
            if la > 1e-6 and lb > 1e-6:
                turn[j] = math.atan2((A[:, 0] * B[:, 1] - A[:, 1] * B[:, 0]).sum(), (A * B).sum())
                if len(kids) == 1:                     # longer along the bone only, so a limb keeps its width
                    u = A[0] / la
                    R = _rot(turn[j]) @ (np.eye(2) + (lb / la - 1) * np.outer(u, u))
                else:
                    R = _rot(turn[j], lb / la)
        if R is None:
            turn[j] = turn[p] if p >= 0 else 0
            R = _rot(turn[j])
        T[j, :, :2], T[j, :, 2] = R, target[j] - R @ sk.at[j]
    return T, turn


def in_between(a, b, t, parent):
    """Joint positions part of the way from a to b, swinging each limb on its hinge instead of cutting across."""
    out = np.zeros_like(a)
    for j, p in enumerate(parent):
        if p < 0:
            out[j] = a[j] + (b[j] - a[j]) * t
            continue
        u, v = a[j] - a[p], b[j] - b[p]
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        if lu < 1e-6 or lv < 1e-6:
            out[j] = out[p] + u + (v - u) * t
            continue
        th = math.atan2(u[0] * v[1] - u[1] * v[0], u @ v)
        out[j] = out[p] + _rot(th * t) @ u * max(.05, 1 + (lv / lu - 1) * t)
    return out


class Pose:
    """Extra movement on top of a drawing: turns, moves, stretches, waves, and parts that trail behind."""

    def __init__(self, spec, names, clock, where):
        self.names, self.j = names, {}
        for n, s in (spec or {}).items():
            w = f"{where}, pose of {n}"
            if n not in names:
                raise ShotError(f"{w}: no such joint. Joints here: {', '.join(names)}")
            known(s, POSE, w)
            wave = known(s.get("wave", {}), {"turn", "move", "stretch", "every", "late"}, w + " wave")
            self.j[names.index(n)] = {
                "turn": Track(s.get("turn", 0), clock, w + " turn", 1), "move": Track(s.get("move", [0, 0]), clock, w + " move", 2),
                "stretch": Track(s.get("stretch", 1), clock, w + " stretch", 1), "wave": wave, "follow": s.get("follow")}
        self.follow = any(v["follow"] is not None for v in self.j.values())

    def local(self, j, t):
        s = self.j.get(j)
        if s is None:
            return 0.0, np.zeros(2), 1.0
        turn, move, st = s["turn"](t), np.array(s["move"].all(t), float), s["stretch"](t)
        w = s["wave"]
        if w:
            k = math.sin(2 * math.pi * (t - w.get("late", 0)) / w.get("every", 48))
            turn += w.get("turn", 0) * k
            move += np.array(w.get("move", [0, 0]), float) * k
            st += w.get("stretch", 0) * k
        return turn, move, st

    def forward(self, at, parent, t, lag=None):
        """(joints, 3, 3): the extra transform of each joint, chained down from its parents."""
        F, ang = np.zeros((len(at), 3, 3)), np.zeros(len(at))
        for j, p in enumerate(parent):
            turn, move, st = self.local(j, t)
            if lag is not None:
                turn += lag[j]
            up = F[p] if p >= 0 else np.eye(3)
            ang[j] = (ang[p] if p >= 0 else 0) + turn
            R = _rot(math.radians(turn), st)
            L = np.eye(3)
            L[:2, :2], L[:2, 2] = R, at[j] + move - R @ at[j]
            F[j] = up @ L
        return F, ang

    def trail(self, frames, base):
        """Spring simulation for joints with "follow": cloth and ribbons lag, swing past and settle.
        base(f) -> (joint positions, parents, turn of each joint, layer 3x3) at frame f."""
        lags, vel, lag, last = [], np.zeros(len(self.names)), np.zeros(len(self.names)), None
        for f in frames:
            for sub in (0, .5):
                at, parent, turn, M = base(f + sub)
                F, ang = self.forward(at, parent, f + sub, lag)
                size = max(1e-6, math.sqrt(abs(np.linalg.det(M[:2, :2]))))
                lean = math.degrees(math.atan2(M[1, 0], M[0, 0]))
                now = [((M @ F[j] @ np.append(at[j], 1))[:2] / size, ang[parent[j]] + math.degrees(turn[j]) + lean if parent[j] >= 0 else lean) for j in range(len(at))]
                if last is not None:
                    for j, s in self.j.items():
                        if s["follow"] is None:
                            continue
                        loose = s["follow"]
                        kids = [k for k, p in enumerate(parent) if p == j]
                        bone = (F[j] @ np.append(at[kids[0]], 1) - F[j] @ np.append(at[j], 1))[:2] if kids else np.array([0, 40.])
                        go = now[j][0] - last[j][0]
                        push = (bone[1] * go[0] - bone[0] * go[1]) / max(bone @ bone, 400.) * 57.3   # drag from moving
                        spin = now[j][1] - last[j][1]
                        vel[j] += (-lag[j] * .16 / (.3 + loose) - spin * loose + push * loose * .5)
                        vel[j] *= .80
                        lag[j] = float(np.clip(lag[j] + vel[j], -45 * loose, 45 * loose))
                last = now
            lags.append(lag.copy())
        return lags
