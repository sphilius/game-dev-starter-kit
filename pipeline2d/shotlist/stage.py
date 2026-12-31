"""Where the mannequins, boxes and camera of a shot are. Plain maths, no Blender, no packages.

A port of the same functions in app/index.html, so a shot list written by hand or by an agent gets the
same blocking the app would show. tests/test_shotlist.py compares the two; change both together.

Axes are the app's: y up, a figure with turn 0 faces +z, metres and degrees. A matrix is 12 numbers,
three rows of four. Camera: vertical sensor 24 mm, so the lens sets how much height is in view.
"""

import math
import re

from . import kit

SIZES = ("wide", "full", "medium", "close", "extreme", "shoulder")
ANGLES = ("eye", "low", "high", "top", "dutch")


def _pose(**kw):
    base = dict(root=0, torso=(0, 0, 0), head=(0, 0, 0), la=(0, 8), le=8, ra=(0, 8), re=8,
                ll=(0, 3), lk=0, rl=(0, 3), rk=0)
    base.update(kw)
    return base


# torso, head: turn about x, y, z. Limbs: (swing, spread) at the joint, then the elbow or knee bend.
POSES = {
    "stand": _pose(),
    "talk": _pose(la=(-20, 10), le=70, ra=(-10, 12), re=40, head=(4, 0, 0)),
    "walk": _pose(la=(25, 6), le=15, ra=(-25, 6), re=20, ll=(-25, 2), lk=5, rl=(20, 2), rk=20),
    "run": _pose(torso=(15, 0, 0), la=(50, 8), le=90, ra=(-50, 8), re=90, ll=(-70, 2), lk=70, rl=(30, 2), rk=60),
    "guard": _pose(torso=(8, 20, 0), la=(-55, 15), le=95, ra=(-40, 15), re=110, ll=(-25, 8), lk=25,
                   rl=(15, 12), rk=25),
    "punch": _pose(torso=(10, 30, 0), la=(-45, 15), le=110, ra=(-88, -20), re=5, ll=(-35, 4), lk=30,
                   rl=(30, 6), rk=10),
    "kick": _pose(torso=(-20, 0, 0), la=(-30, 30), le=80, ra=(-30, 30), re=80, ll=(0, 3), lk=10,
                  rl=(-95, 8), rk=10),
    "point": _pose(ra=(-85, 12), re=0),
    "kneel": _pose(torso=(6, 0, 0), ll=(-90, 4), lk=90, rl=(0, 4), rk=90),
    "sit": _pose(ll=(-90, 6), lk=90, rl=(-90, 6), rk=90, la=(-25, 6), le=40, ra=(-25, 6), re=40),
    "cower": _pose(torso=(35, 0, 0), head=(20, 0, 0), la=(-120, 10), le=120, ra=(-120, 10), re=120,
                   ll=(-45, 4), lk=60, rl=(-20, 6), rk=50),
    "fallen": _pose(root=-90, la=(0, 45), le=20, ra=(0, 60), re=30, ll=(-12, 8), lk=20, rl=(0, 14), rk=0),
}
POSES.update({k: _pose(**p) for k, (_, p) in kit.POSES.items()})

# The first match in the action decides the first person's pose.
GUESS = [(k, re.compile(r, re.I)) for k, r in (
    ("fallen", r"\b(falls?|fell|collaps|lies|lying|unconscious|dead|down on)"),
    ("kneel", r"\bkneel|on one knee|knees"), ("sit", r"\bsits?\b|sitting|seated|crouch"),
    ("run", r"\bruns?\b|running|sprint|charg|races|rush"), ("kick", r"\bkick"),
    ("punch", r"\bpunch|strike|hits?\b|jab|swing|slams?"), ("guard", r"\bfight|guard|stance|squar|braces"),
    ("point", r"\bpoint"), ("cower", r"\bcower|flinch|shield|ducks"),
    ("walk", r"\bwalk|steps?\b|approach|enters|stride"))]
BACK = re.compile(r"back to us|from behind|not turn around|back turned|turns? away|walks? away", re.I)


def mul(a, b):
    return [a[r * 4] * b[c] + a[r * 4 + 1] * b[4 + c] + a[r * 4 + 2] * b[8 + c] + (a[r * 4 + 3] if c == 3 else 0)
            for r in range(3) for c in range(4)]


def tr(x, y, z):
    return [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z]


def sc(x, y=None, z=None):
    return [x, 0, 0, 0, 0, x if y is None else y, 0, 0, 0, 0, x if z is None else z, 0]


def _cs(a):
    return math.cos(math.radians(a)), math.sin(math.radians(a))


def rx(a):
    c, s = _cs(a)
    return [1, 0, 0, 0, 0, c, -s, 0, 0, s, c, 0]


def ry(a):
    c, s = _cs(a)
    return [c, 0, s, 0, 0, 1, 0, 0, -s, 0, c, 0]


def rz(a):
    c, s = _cs(a)
    return [c, -s, 0, 0, s, c, 0, 0, 0, 0, 1, 0]


def at(m, x, y, z):
    return [m[r * 4] * x + m[r * 4 + 1] * y + m[r * 4 + 2] * z + m[r * 4 + 3] for r in range(3)]


def chain(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = mul(out, m)
    return out


def figure_parts(fig):
    """The balls, capsules and boxes of one mannequin in world space, and the middle of its head."""
    p, out = POSES.get(fig.get("pose"), POSES["stand"]), []

    def add(shape, m, r, h=0, d=0):
        out.append({"shape": shape, "m": m, "r": r, "h": h, "d": d})

    hips = rx(p["root"])
    add("ball", hips, .13)
    torso = chain(hips, *(f(a) for f, a in zip((rx, ry, rz), p["torso"])))
    add("capsule", mul(torso, tr(0, .28, 0)), .15, .3)
    neck = chain(torso, tr(0, .52, 0), *(f(a) for f, a in zip((rx, ry, rz), p["head"])))
    head = mul(neck, tr(0, .16, 0))
    add("ball", mul(head, sc(1, 1.2, 1)), .115)
    add("ball", mul(head, tr(0, -.01, .115)), .028)
    for s, a, e, l, k in ((1, p["la"], p["le"], p["ll"], p["lk"]), (-1, p["ra"], p["re"], p["rl"], p["rk"])):
        shoulder = chain(torso, tr(.21 * s, .46, 0), rx(a[0]), rz(a[1] * s))
        add("capsule", mul(shoulder, tr(0, -.15, 0)), .05, .2)
        elbow = chain(shoulder, tr(0, -.29, 0), rx(-e))
        add("capsule", mul(elbow, tr(0, -.13, 0)), .045, .18)
        add("ball", mul(elbow, tr(0, -.28, 0)), .055)
        hip = chain(hips, tr(.09 * s, -.02, 0), rx(l[0]), rz(l[1] * s))
        add("capsule", mul(hip, tr(0, -.21, 0)), .07, .28)
        knee = chain(hip, tr(0, -.43, 0), rx(k))
        add("capsule", mul(knee, tr(0, -.21, 0)), .055, .28)
        add("box", mul(knee, tr(0, -.43, .05)), .09, .07, .24)
    low, ends = 9, (-1, 1)
    for q in out:
        if q["shape"] == "box":
            low = min([low] + [at(q["m"], x * q["r"] / 2, y * q["h"] / 2, z * q["d"] / 2)[1]
                               for x in ends for y in ends for z in ends])
        else:
            low = min([low] + [at(q["m"], 0, y * q["h"] / 2, 0)[1] - q["r"] for y in ends])
    size = fig.get("scale") or 1
    world = chain(tr(fig["x"], (fig.get("y") or 0) + p.get("up", 0) * size, fig["z"]), ry(fig.get("turn", 0)), sc(size), tr(0, -low, 0))
    return [dict(q, m=mul(world, q["m"])) for q in out], at(mul(world, head), 0, 0, 0)


def box_part(b):
    return {"shape": "box", "m": chain(tr(b["x"], b["h"] / 2, b["z"]), ry(b.get("turn", 0))),
            "r": b["w"], "h": b["h"], "d": b["d"]}


def item_parts(o):
    """The parts of one thing from the kit in world space; r, h and d are full width, height and depth."""
    w = chain(tr(o["x"], o.get("y") or 0, o["z"]), ry(o.get("turn", 0)), rx(o.get("tilt", 0)), sc(o.get("scale") or 1))
    return [{"shape": q[0], "m": chain(w, tr(q[1], q[2], q[3]), ry(q[8]), rx(q[7]), rz(q[9])), "r": q[4], "h": q[5], "d": q[6],
             "tone": q[10]} for q in kit.KIT["items"][o["kind"]][3]]


def item_colour(o, part):
    return kit.TONES[part["tone"]] or o.get("colour") or kit.ITEMS[o["kind"]][2]


def set_parts(scene):
    """(part, colour) for every wall and thing of the shot's place."""
    if not scene["set"]:
        return []
    _, _, _, walls, things = kit.KIT["sets"][scene["set"]]
    move, out = chain(tr(scene["x"], 0, scene["z"]), ry(scene["turn"])), []
    for x, z, turn, w, h, c in walls:
        out.append(({"shape": "wall", "m": chain(move, tr(x, h / 2, z), ry(turn)), "r": w, "h": h, "d": 1}, c))
    for kind, x, z, turn, scale, y in [] if scene["bare"] else things:
        o = {"kind": kind, "x": x, "y": y, "z": z, "turn": turn, "scale": scale}
        out += [(dict(q, m=mul(move, q["m"])), item_colour(o, q)) for q in item_parts(o)]
    return out


def default_stage(shot, aspect=1.5):
    """Blocking for a shot nobody has posed yet, from its size, angle, people and action."""
    who, action = (shot.get("who") or [])[:5], shot.get("action") or ""
    n, figs = len(who), []
    for i, w in enumerate(who):
        pose = next((k for k, r in GUESS if r.search(action)), "stand") if i == 0 else "stand"
        off = i - (n - 1) / 2
        fig = {"id": f"f{i}", "who": w, "x": 0, "z": 0, "turn": 0, "scale": 1, "pose": pose}
        if n == 2:
            fig.update(x=(-.6, .6)[i], turn=(70, -70)[i])
        else:
            fig.update(x=round(off * .8, 2), z=-abs(off) * .2,
                       turn=180 if n == 1 and BACK.search(action) else round(-off * 18, 1))
        figs.append(fig)
    size, angle = shot.get("size"), shot.get("angle")
    if size == "shoulder" and n < 2:
        size = "medium"
    head = figure_parts(figs[0])[1] if n else [0, 1.5, 0]
    mid = sum(f["x"] for f in figs) / n if n else 0
    lens = {"wide": 28, "shoulder": 50, "close": 50, "extreme": 50}.get(size, 35)
    height = {"wide": 3.6, "full": 2.15, "medium": 1.05, "close": .5, "extreme": .24, "shoulder": 1}.get(size, 2.15)
    aim = [mid, height / 2 - .1, 0]
    talk = bool(shot.get("lines")) and size in ("full", "medium")  # leave room for balloons
    if talk:
        height *= 1.25
    if size in ("wide", "full"):
        height = max(height, (n * .85 + .7) / aspect)
        aim[1] = max(.9, height / 2 - .15)
    else:
        aim = [head[0], head[1] - {"medium": .12 if talk else .22, "shoulder": .05}.get(size, .01), head[2]]
    az, dist = {1: 28, 2: 12}.get(n, 0), height / 2 / (12 / lens)
    if size == "shoulder":
        az, dist = 78, 2.05
    el = {"eye": 2, "low": -22, "high": 32, "top": 82, "dutch": 4}.get(angle, 2)
    return {"cam": {"x": round(aim[0], 3), "y": round(aim[1], 3), "z": round(aim[2], 3), "az": az, "el": el,
                    "dist": round(dist, 3), "lens": lens, "roll": 14 if angle == "dutch" else 0},
            "figs": figs, "boxes": [], "items": []}


def camera(c):
    """Position and the right, up and back directions of a stage camera."""
    ce, se = _cs(c["el"])
    ca, sa = _cs(c["az"])
    pos = [c["x"] + c["dist"] * sa * ce, max(.08, c["y"] + c["dist"] * se), c["z"] + c["dist"] * ca * ce]

    def norm(v):
        length = math.hypot(*v) or 1
        return [q / length for q in v]

    def cross(a, b):
        return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]

    back = norm([pos[0] - c["x"], pos[1] - c["y"], pos[2] - c["z"]])
    right = norm(cross([0, 1, 0], back))
    up = cross(back, right)
    k, s = _cs(c.get("roll", 0))
    return {"pos": pos, "right": [v * k + u * s for v, u in zip(right, up)],
            "up": [u * k - v * s for v, u in zip(right, up)], "back": back}
