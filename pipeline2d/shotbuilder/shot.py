"""One shot: a camera over a stack of layers, drawn a frame at a time."""
import json
import math
from pathlib import Path

import cv2
import numpy as np

from .draw import Picture, affine, apply, blurred, over, warp
from .fx import Effect
from .motion import EASE, ShotError, Track, known, mouth_chart
from .rig import Mesh, Pose, Skeleton, between, in_between

PICK = {"cut", "remove", "fill", "grow", "ink"}
PLACE = {"name", "note", "show", "at", "anchor", "scale", "turn", "flip", "fade", "depth", "screen", "on", "blur", "held_by"}
RIG = {"joints", "pose", "front", "mesh"}
SHOT = {"title", "note", "sees", "camera", "layers", "space", "stand_in", "owner"}
CAMERA = {"at", "wide", "turn", "shake", "blur", "loose"}


def card(w, h, title, note=""):
    """Stands in for a painting that hasn't been made yet."""
    i = np.full((h, w, 4), 255, np.uint8)
    i[..., :3] = (74, 58, 66)
    k = w / 1080
    cv2.rectangle(i, (int(24 * k), int(24 * k)), (int(w - 24 * k), int(h - 24 * k)), (120, 160, 235, 255), max(2, int(6 * k)))
    y = h * .42
    for text, size in [("NOT PAINTED YET", 1.9), (title, 1.7)] + [(ln, 1.15) for ln in _wrap(note, 44)]:
        z = size * k
        tw = cv2.getTextSize(text, 0, z, 2)[0][0]
        z *= min(1, w * .88 / max(tw, 1))
        tw = cv2.getTextSize(text, 0, z, max(1, round(3 * k)))[0][0]
        cv2.putText(i, text, (int((w - tw) / 2), int(y)), 0, z, (225, 237, 244, 255), max(1, round(3 * k)), cv2.LINE_AA)
        y += 78 * z / max(size, .1) * size
    return Picture(i)


def _wrap(s, n):
    out = [""]
    for w in s.split():
        out[-1:] = [out[-1] + " " + w] if len(out[-1]) + len(w) < n else [out[-1], w]
    return [x.strip() for x in out if x.strip()]


def spans(v, clock, where):
    if v is None:
        return [(0, clock.length - 1)]
    return [clock.span(p, where) for p in (v if isinstance(v[0], (list, tuple)) else [v])]


class Drawing:
    """One painting of a layer, with its joints."""

    def __init__(self, d, where, first=None):
        self.recipe = {"art": d["art"], **{k: d[k] for k in PICK if k in d}}
        self.sk = None
        if d.get("joints"):
            j = d["joints"]
            if first is not None and first.sk is not None:
                lost = set(first.sk.names) ^ set(j)
                if lost:
                    raise ShotError(f"{where}: every drawing of a layer needs the same joints. Not in both: {', '.join(sorted(lost))}")
                p = [first.sk.names[k] if k >= 0 else None for k in first.sk.parent]
                j = {n: [*j[n][:2], q, *(j[n][3:5] if len(j[n]) == 5 else [])] for n, q in zip(first.sk.names, p)}
            self.sk = Skeleton(j, where)


class Layer:
    def __init__(self, spec, shot, where):
        self.shot, self.where, c = shot, where, shot.clock
        kind = [k for k in ("art", "drawings", "clip", "fx") if k in spec]
        if len(kind) != 1:
            raise ShotError(f'{where}: a layer needs exactly one of "art", "drawings", "clip" or "fx"')
        self.kind = kind[0]
        extra = {"art": PICK | RIG | {"art", "swap"}, "drawings": RIG - {"joints"} | {"drawings", "swap"},
                 "clip": PICK | {"clip", "take", "fit", "sharpen"}, "fx": {"fx", "seed"} | Effect.fields(spec.get("fx"))}[self.kind]
        known(spec, PLACE | extra, where)
        self.name = spec.get("name") or str(spec.get("art") or spec.get("clip") or spec.get("fx") or spec["drawings"][0].get("art"))
        self.spec = spec
        self.show = spans(spec.get("show"), c, where + " show")
        self.on, self.blur = spec.get("on", 1), spec.get("blur", shot.c_blur)     # 0 keeps a layer crisp while the rest smears
        self.fx = Effect(spec, c, shot.size, self.show[0][0], self.show[-1][1], where) if self.kind == "fx" else None
        self.screen = spec.get("screen", self.fx.screen if self.fx else False)
        self.depth = spec.get("depth", 1)
        W, H = shot.size if self.screen else shot.space
        middle = [0, 0] if self.fx and self.fx.kind == "leaves" else [(W - 1) / 2, (H - 1) / 2]
        T = lambda k, d, n: Track(spec.get(k, d), c, f"{where} {k}", n)
        self.at, self.turn, self.fade, self.scale = T("at", middle, 2), T("turn", 0, 1), T("fade", 1, 1), T("scale", 1, None)
        self.anchor = spec.get("anchor")
        self.flip = spec.get("flip", False)
        self.holder, self.joint = None, None
        self.swaps, self.meshes, self.lag, self.drawings = [], {}, None, []
        if self.kind == "art":
            self.drawings = [(0, Drawing(spec, where), 0, "line", .5, 0)]
        elif self.kind == "drawings":
            for k, d in enumerate(spec["drawings"]):
                w = f"{where}, drawing {k + 1}"
                known(d, PICK | {"f", "art", "joints", "arrive", "ease", "swap_at", "over"}, w)
                if "art" not in d:
                    raise ShotError(f'{w}: needs "art"')
                n = Drawing(d, w, self.drawings[0][1] if self.drawings else None)
                if d.get("arrive") and (not self.drawings or n.sk is None or self.drawings[-1][1].sk is None):
                    raise ShotError(f'{w}: "arrive" moves between two drawings, so both need "joints"')
                if d.get("ease", "smooth") not in EASE:
                    raise ShotError(f'{w}: no ease called "{d["ease"]}". Use one of: {", ".join(EASE)}')
                self.drawings.append((c.f(d.get("f", 0), w), n, d.get("arrive", 0), d.get("ease", "smooth"), d.get("swap_at", .5), d.get("over", 0)))
        if spec.get("pose") and (not self.drawings or self.drawings[0][1].sk is None):
            raise ShotError(f'{where}: "pose" needs "joints"')
        self.pose = Pose(spec["pose"], self.drawings[0][1].sk.names, c, where) if spec.get("pose") else None
        for k, s in enumerate(spec.get("swap", [])):
            w = f"{where}, swap {k + 1}"
            known(s, {"name", "area", "art", "show", "talk"}, w)
            chart = [[c.f(f, w), v] for f, v in s.get("show", [])]
            if "talk" in s:
                chart += shot.mouths(s["talk"], w)
            bad = {v for _, v in chart if v is not None} - set(s["art"])
            if bad:
                raise ShotError(f"{w}: no picture for {', '.join(map(str, bad))}. Has: {', '.join(s['art'])}")
            self.swaps.append((s["area"], s["art"], sorted(chart, key=lambda q: q[0])))
        if self.kind == "clip":
            self.take = self._take(spec.get("take", {"from": 0}))

    def _take(self, v):
        """Which frame of the clip each film frame shows."""
        first = self.show[0][0]
        if isinstance(v, list) and v and not isinstance(v[0], list):
            return lambda t: v[int(np.clip(t - first, 0, len(v) - 1))]
        if isinstance(v, list):
            k = Track([q if len(q) == 3 else [*q, "line"] for q in v], self.shot.clock, self.where + " take", 1)
            return lambda t: int(round(k(t)))
        known(v, {"from", "step"}, self.where + " take")
        return lambda t: int(round(v.get("from", 0) + (t - first) * v.get("step", 1)))

    def hold(self, layers):
        """"held_by": ["Master", "hand"]: this layer rides on a joint of another one, in that painting's own pixels."""
        v = self.spec.get("held_by")
        if v is None:
            return
        w = f"{self.where} held_by"
        if not (isinstance(v, list) and len(v) == 2):
            raise ShotError(f'{w}: expected ["layer name", "joint name"]')
        who = [L for L in layers if L.name == v[0] and L is not self]
        if len(who) != 1:
            raise ShotError(f'{w}: {"no" if not who else "more than one"} other layer called "{v[0]}"')
        sk = who[0].drawings[0][1].sk if who[0].drawings else None
        if sk is None or v[1] not in sk.names:
            raise ShotError(f'{w}: "{v[0]}" has no joint "{v[1]}"' + (f". Joints there: {', '.join(sk.names)}" if sk else ""))
        self.holder, self.joint = who[0], sk.names.index(v[1])
        seen, L = {id(self)}, self.holder
        while L is not None:
            if id(L) in seen:
                raise ShotError(f"{w}: these layers hold each other in a loop")
            seen.add(id(L))
            L = next((q for q in layers if q.name == L.spec["held_by"][0]), None) if L.spec.get("held_by") else None

    # ---- what is shown at a moment
    def seen(self, f):
        return any(a <= f <= b for a, b in self.show)

    def held(self, t):
        """Animation on twos or threes: the drawing holds while the camera keeps moving."""
        if self.on <= 1:
            return t
        a = self.show[0][0]
        return a + math.floor((round(t) - a) / self.on) * self.on

    def swapped(self, recipe, t):
        now = []
        for area, art, chart in self.swaps:
            v = None
            for f, name in chart:
                if f <= t + 1e-6:
                    v = name
            if v is not None:
                now.append([area, art[v]])
        return {**recipe, "swap": now} if now else recipe

    def which(self, t):
        """(drawing shown, joint positions wanted) at t."""
        k = 0
        for i, d in enumerate(self.drawings):
            if d[0] - d[2] <= t + 1e-6:
                k = i
        f, d, arrive, ease, swap_at, past = self.drawings[k]
        if d.sk is None or k == 0:
            return d, d.sk.at if d.sk else None
        prev = self.drawings[k - 1][1]
        if arrive and t < f - 1e-6:
            e = EASE[ease]((t - f + arrive) / arrive)
            return (d if e >= swap_at else prev), in_between(prev.sk.at, d.sk.at, e, d.sk.parent)
        if past and prev.sk is not None:               # follow through, then settle
            n = t - f
            return d, in_between(prev.sk.at, d.sk.at, 1 + past * math.exp(-n / 3.2) * math.sin(n * 1.15), d.sk.parent)
        return d, d.sk.at

    def recipe(self, f):
        t = self.held(f)
        if self.kind == "clip":
            r = {"clip": self.spec["clip"], "frame": self.take(t), **{k: self.spec[k] for k in PICK | {"sharpen"} if k in self.spec}}
            return r
        return self.swapped(self.which(t)[0].recipe, t) if self.drawings else None

    def recipes(self):
        out = {}
        for f in range(self.shot.clock.length):
            if self.seen(f) and not self.fx:
                r = self.recipe(f)
                out[json.dumps(r, sort_keys=True)] = r
        return list(out.values())

    def place(self, t, w, h):
        sx, sy = (self.scale.all(t) * 2)[:2]
        k = 1.0
        if self.kind == "clip":
            fw, fh = self.spec.get("fit", self.shot.space)
            k = fw / w
        a = self.anchor or [(w * k - 1) / 2, (h * k - 1) / 2]
        m = affine(self.at.all(t), (-sx if self.flip else sx, sy), self.turn(t), a)
        if k != 1:
            m = m @ np.array([[k, 0, (k - 1) / 2], [0, k, (k - 1) / 2], [0, 0, 1]])
        return m if self.holder is None else self.holder.carry(self.joint, t) @ m

    def carry(self, joint, t):
        """Where a joint has taken whatever it holds, at t."""
        t = self.held(t)
        d, want = self.which(t)
        return self.place(t, *self.shot.lib.size(d.recipe["art"])) @ np.vstack([self.moved(d, want, t)[joint], [0, 0, 1]])

    def moved(self, d, want, t):
        """One transform per joint: the drawing's own joints -> where they should be -> the pose on top."""
        T, _ = between(d.sk, want)
        if not self.pose:
            return T
        F, _ = self.pose.forward(want, d.sk.parent, t, self._lag(t) if self.pose.follow else None)
        return np.stack([(F[j] @ np.vstack([T[j], [0, 0, 1]]))[:2] for j in range(len(T))])

    def mesh(self, d, pic):
        key = json.dumps(d.recipe, sort_keys=True)
        if key not in self.meshes:
            self.meshes[key] = Mesh(pic, d.sk, self.spec.get("mesh"), self.spec.get("front", ()))
        return self.meshes[key]

    def _lag(self, t):
        if self.lag is None:
            def base(f):
                d, want = self.which(f)
                return want, d.sk.parent, between(d.sk, want)[1], self.place(f, *self.shot.lib.size(d.recipe["art"]))
            first = min(a for a, _ in self.show)
            self.lag = self.pose.trail(range(int(first), int(self.show[-1][1]) + 2), base), int(first)
        rows, first = self.lag
        i = float(np.clip(t - first, 0, len(rows) - 1))
        j = min(int(i), len(rows) - 2) if len(rows) > 1 else 0
        return rows[j] + (rows[min(j + 1, len(rows) - 1)] - rows[j]) * (i - j)

    def pieces(self, f, t):
        """[(picture, layer 3x3, bent mesh or None, fade)] at t. f picks the drawing, t may sit between frames."""
        t = self.held(t) if self.on > 1 else t
        fade = self.fade(t)
        if self.fx:
            m = affine(self.at.all(t), (self.scale.all(t) * 2)[:2], self.turn(t))
            return [(p, m @ q, None, fade * a) for p, q, a in self.fx.at(t)]
        r = self.recipe(f)
        lib = self.shot.lib
        if lib.missing(r):
            w, h = self.shot.space
            p = card(w, h, str(r.get("art") or r["clip"]), self.spec.get("note") or self.shot.spec.get("sees", ""))
            return [(p, affine(((w - 1) / 2, (h - 1) / 2), (.8, .8) if r.get("cut") else (1, 1), 0, ((w - 1) / 2, (h - 1) / 2)), None, fade)]
        p = lib.get(r)
        m = self.place(t, p.w, p.h)
        if not self.drawings or self.drawings[0][1].sk is None:
            return [(p, m, None, fade)]
        d = self.which(self.held(f))[0]
        want = self.which(t)[1]
        T = self.moved(d, want, t)
        if np.abs(T - np.eye(3)[:2]).max() < 1e-4:
            return [(p, m, None, fade)]
        g = self.mesh(d, p)
        return [(p, m, (g.bend(T), g.rest, g.tris), fade)]


class Shot:
    def __init__(self, spec, lib, size, clock, fps=24, words=None, name="shot"):
        self.name, self.lib, self.size, self.clock, self.fps, self.words = name, lib, tuple(size), clock, fps, words or []
        self.spec = known(spec, SHOT, name)
        L = spec.get("layers", [])
        sp = spec.get("space")
        if sp is None:
            sp = next((x.get("art") or x.get("fit") or (x["drawings"][0]["art"] if x.get("drawings") else None) for x in L if not x.get("fx")), None)
        if isinstance(sp, str):
            sp = lib.size(sp) if lib.find(sp) else (1530, 2720)
        self.space = tuple(sp or (1530, 2720))
        c = known(spec.get("camera", {}), CAMERA, f"{name}, camera")
        W, H = self.space
        T = lambda k, d, n: Track(c.get(k, d), clock, f"{name}, camera {k}", n)
        self.c_at, self.c_wide, self.c_turn = T("at", [(W - 1) / 2, (H - 1) / 2], 2), T("wide", min(W, H * size[0] / size[1]), 1), T("turn", 0, 1)
        self.c_blur, self.loose = c.get("blur", .5), c.get("loose", False)
        self.shakes = []
        for k, s in enumerate(c.get("shake", [])):
            known(s, {"f", "size", "last"}, f"{name}, shake {k + 1}")
            self.shakes.append((clock.f(s["f"], f"{name}, shake {k + 1}"), s.get("size", 24), s.get("last", 9)))
        self.layers = [Layer(x, self, f"{name}, layer {k + 1}" + (f" ({x['name']})" if isinstance(x, dict) and x.get("name") else "")) for k, x in enumerate(L)]
        for x in self.layers:
            x.hold(self.layers)

    def mouths(self, line, where):
        hit = [w for w in self.words if w["text"].strip().lower() == str(line).strip().lower()]
        if not hit:
            raise ShotError(f'{where}: no line "{line}" in the words file. Lines: ' + " / ".join(w["text"] for w in self.words))
        return mouth_chart(hit[0], self.fps, self.clock.start, self.clock.length)

    def view(self, t):
        """What the camera sees: centre, width and turn, held inside the painting so no edge ever shows."""
        (cx, cy), w, r = self.c_at.all(t), self.c_wide(t), self.c_turn(t)
        if not self.loose:
            W, H = self.space
            a, q, m = math.radians(abs(r)), self.size[1] / self.size[0], 2
            j = max((s[1] for s in self.shakes), default=0) / 1080      # room for the shake
            ex = lambda w: (w * ((math.cos(a) + q * math.sin(a)) / 2 + j), w * ((math.sin(a) + q * math.cos(a)) / 2 + j))
            x, y = ex(w)
            w *= min(1, (W / 2 - m) / x, (H / 2 - m) / y)
            x, y = ex(w)
            cx, cy = min(max(cx, x + m), W - x - m), min(max(cy, y + m), H - y - m)
        return cx, cy, w, r

    def jolt(self, f):
        x = y = 0.
        for hit, size, last in self.shakes:
            d = int(f - hit)
            if 0 <= d <= last:
                r = np.random.default_rng(int(hit * 100 + f) % 2 ** 31)
                k = size * .68 ** d * self.size[0] / 1080
                x += (1 if d % 2 else -1) * k * r.uniform(.6, 1)
                y += r.choice((-1, 1)) * k * r.uniform(.6, 1)
        return x, y

    def camera(self, t, f, depth=1):
        cx, cy, w, r = self.view(t)
        W, H = self.size
        if depth != 1:                                 # far layers slide and grow less
            x0, y0, w0, _ = self.view(0)
            cx, cy, w = x0 + (cx - x0) / depth, y0 + (cy - y0) / depth, w0 * (w / w0) ** (1 / depth)
        x, y = self.jolt(f)
        z = W / w
        return affine(((W - 1) / 2 + x, (H - 1) / 2 + y), (z, z), r, (cx, cy))

    def draw(self, f, quick=False):
        W, H = self.size
        out = np.zeros((H, W, 3), np.uint8)
        for L in self.layers:
            if not L.seen(f):
                continue

            def moment(u):
                C = np.eye(3) if L.screen else self.camera(f + u * L.blur, f, L.depth)
                return [(p, C @ m, g, a) for p, m, g, a in L.pieces(f, f + u * L.blur)]
            now = moment(0)
            n = 1
            if not quick and len(now) == 1 and L.blur:
                a, b = now[0], moment(1)[0]        # the shutter opens on the frame, so a contact lands clean
                pts = lambda q: apply(q[1], q[2][0] if q[2] else np.array([[q[0].box[i], q[0].box[j]] for i in (0, 2) for j in (1, 3)], float))
                if a[2] is not None or b[2] is not None or now[0][2] is not None:
                    rest = L.meshes and next(iter(L.meshes.values())).rest
                    P, Q = (pts(q) if q[2] else apply(q[1], rest) for q in (a, b))
                else:
                    P, Q = pts(a), pts(b)
                far = np.linalg.norm(P - Q, axis=1).max() if P.shape == Q.shape else 0
                n = int(min(56, math.ceil(far / 8))) if far > 5 else 1     # close enough together that no copies show
            if n > 1:
                img = blurred([warp(q[0], q[1], self.size, q[2]) for q in (moment(k / n)[0] for k in range(n))], self.size, n)
                over(out, *img, now[0][3])
                continue
            for p, m, g, a in now:
                img = warp(p, m, self.size, g, quick)
                if img is not None and a > 0:
                    over(out, *img, min(1., a))
        return out


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ShotError(f"{Path(path).name}: line {e.lineno}: {e.msg}")
