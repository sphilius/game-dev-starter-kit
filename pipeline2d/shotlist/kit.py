"""The stage's placeholder kit: poses, animals, props, vehicles, scenery, whole sets, lights and colours.

This file is the only place to edit them. The app carries a copy as data; after a change run
    python -m shotlist kit        (writes it into app/index.html; a test fails if you forget)

A part is [shape, x, y, z, width, height, depth, turn x, turn y, turn z, tone]: the middle of the part in metres,
its full size, then degrees. Things stand on y 0 and face +z. Shapes: box, egg (ball), cyl, cone, wedge (a roof,
ridge along z) and wall (one-sided, seen from +z only, so a camera outside a room looks straight in).
"""

DARK, LIGHT, GLOW, WOOD, LEAF = 1, 2, 3, 4, 5  # tones; 0 is the thing's own colour
TONES = ["", "#3a4246", "#eef2f3", "#ffe9a3", "#7a5a3c", "#5d7f55"]


def _p(shape, x, y, z, w, h=None, d=None, rx=0, ry=0, rz=0, tone=0):
    h = w if h is None else h
    return [shape, x, y, z, w, h, w if d is None else d, rx, ry, rz, tone]


def box(*a, **k): return _p("box", *a, **k)
def egg(*a, **k): return _p("egg", *a, **k)
def cyl(*a, **k): return _p("cyl", *a, **k)
def cone(*a, **k): return _p("cone", *a, **k)
def wedge(*a, **k): return _p("wedge", *a, **k)


def legs4(x, z, h, t, tone=0, top=0):
    """Four legs, or table legs, at +-x and +-z."""
    return [box(sx * x, top + h / 2, sz * z, t, h, t, tone=tone) for sx in (-1, 1) for sz in (-1, 1)]


def beast(length, leg, w, h, t, neck, head, snout, tail, ears=.06, drop=0):
    """A four-legged animal. neck: (length, lean); tail: (length, lift)."""
    import math
    y, z = leg + h / 2, length / 2
    a = math.radians(neck[1])
    nx, ny = z - .05 + math.sin(a) * neck[0], y + h * .2 + math.cos(a) * neck[0]
    out = [egg(0, y, 0, w, h, length + h * .3)]
    out += [cyl(sx * w * .3, (leg + h * .3) / 2, sz * (z - t), t, leg + h * .3, t) for sx in (-1, 1) for sz in (-1, 1)]
    out += [cyl(0, (y + h * .2 + ny) / 2, (z - .05 + nx) / 2, w * .5, neck[0] + h * .35, h * .5, rx=neck[1]),
            egg(0, ny, nx + head * .1, head * .8, head * .85, head * 1.1),
            egg(0, ny - head * .15 - drop, nx + head * .55 + snout / 2, head * .45, head * .45, snout + head * .4)]
    out += [cone(s * head * .27, ny + head * .5, nx - head * .05, ears, ears * 1.8, ears * .7) for s in (-1, 1)]
    out += [egg(s * head * .34, ny + head * .1, nx + head * .45, head * .13, tone=DARK) for s in (-1, 1)]
    out += [cyl(0, y + h * .25 + tail[1] * tail[0] / 2, -z - h * .1 - tail[0] * .3, t * .6, tail[0], t * .6, rx=-40 if tail[1] > 0 else 30)]
    return out


def wheels(x, z, r, t=.2):
    return [cyl(sx * x, r, sz, r * 2, t, r * 2, rz=90, tone=DARK) for sx in (-1, 1) for sz in z]


def windows(w, y0, y1, z, cols, rows, tone=GLOW, size=.55):
    """Lit windows on the front face of a building."""
    return [box((c - (cols - 1) / 2) * w / cols, y0 + (r + .5) * (y1 - y0) / rows, z, w / cols * size, (y1 - y0) / rows * size, .06, tone=tone)
            for c in range(cols) for r in range(rows)]


# ---------------------------------------------------------------- poses
# Same fields as stage.py's own; "up" lifts the figure off the floor.
POSES = {
    "arms": ("Arms crossed", dict(la=(-42, -28), le=105, ra=(-48, -28), re=105)),
    "hips": ("Hands on hips", dict(la=(22, 48), le=95, ra=(22, 48), re=95, ll=(0, 9), rl=(0, 9))),
    "wave": ("Waving", dict(ra=(0, 150), re=25, la=(0, 10))),
    "cheer": ("Cheering", dict(la=(-10, 155), le=10, ra=(-10, 155), re=10, head=(-14, 0, 0), ll=(0, 9), rl=(0, 9))),
    "think": ("Thinking", dict(la=(-40, -25), le=95, ra=(-52, -6), re=135, head=(12, 0, 0))),
    "phone": ("On the phone", dict(ra=(-40, 22), re=150, la=(-6, 10), le=20, head=(6, 0, -8))),
    "sad": ("Head down", dict(torso=(12, 0, 0), head=(32, 0, 0), la=(-12, 3), ra=(-12, 3))),
    "look": ("Looking up", dict(torso=(-6, 0, 0), head=(-32, 0, 0))),
    "bow": ("Bowing", dict(torso=(62, 0, 0), head=(14, 0, 0), la=(-35, 3), ra=(-35, 3))),
    "pray": ("Praying", dict(torso=(6, 0, 0), head=(24, 0, 0), la=(-42, -17), le=100, ra=(-42, -17), re=100, ll=(0, 4), lk=90, rl=(0, 4), rk=90)),
    "crouch": ("Crouching", dict(torso=(38, 0, 0), head=(-26, 0, 0), la=(-50, 12), le=50, ra=(-50, 12), re=50, ll=(-100, 14), lk=125, rl=(-70, 14), rk=125)),
    "sneak": ("Sneaking", dict(torso=(28, 0, 0), head=(-18, 0, 0), la=(-50, 14), le=80, ra=(-25, 14), re=80, ll=(-60, 3), lk=60, rl=(8, 3), rk=45)),
    "crawl": ("Crawling", dict(root=80, head=(-50, 0, 0), la=(-95, 6), le=5, ra=(-65, 6), re=5, ll=(-95, 5), lk=90, rl=(-65, 5), rk=80)),
    "floor": ("Sitting on the floor", dict(torso=(-8, 0, 0), la=(30, 18), le=5, ra=(-45, 6), re=40, ll=(-90, 6), lk=6, rl=(-112, 6), rk=80)),
    "sleep": ("Asleep on the back", dict(root=-90, la=(0, 10), le=5, ra=(-15, -5), re=80, ll=(0, 4), rl=(0, 4))),
    "prone": ("Face down", dict(root=90, la=(-150, 25), le=30, ra=(0, 25), re=15, ll=(0, 8), rl=(0, 14), rk=15, head=(0, 50, 0))),
    "jump": ("Jumping", dict(up=.55, torso=(8, 0, 0), la=(-120, 25), le=20, ra=(-60, 35), re=40, ll=(-65, 6), lk=80, rl=(22, 6), rk=55)),
    "leap": ("Leaping forward", dict(up=.7, torso=(18, 0, 0), la=(-95, 12), le=15, ra=(50, 18), re=30, ll=(-80, 4), lk=15, rl=(55, 4), rk=20)),
    "fly": ("Flying", dict(up=1.4, root=68, head=(-45, 0, 0), la=(-172, 6), le=0, ra=(8, 8), re=5, ll=(4, 2), rl=(-14, 2), rk=30)),
    "knocked": ("Knocked back", dict(up=.45, root=-38, torso=(18, 0, 0), head=(18, 0, 0), la=(-70, 40), le=15, ra=(-80, 35), re=15, ll=(-45, 8), lk=30, rl=(-30, 8), rk=40)),
    "stagger": ("Staggering", dict(torso=(-14, 18, 10), head=(8, 0, 10), la=(-20, 45), le=35, ra=(12, 40), re=35, ll=(-28, 6), lk=30, rl=(18, 14), rk=10)),
    "block": ("Blocking a hit", dict(torso=(-6, 0, 0), la=(-75, -8), le=95, ra=(-88, -12), re=80, ll=(-28, 8), lk=30, rl=(18, 10), rk=20)),
    "upper": ("Uppercut", dict(torso=(-8, 32, 0), head=(-10, 0, 0), ra=(-140, -8), re=35, la=(-20, 14), le=110, ll=(-20, 6), lk=20, rl=(22, 8), rk=25)),
    "highkick": ("High kick", dict(torso=(-38, 0, 0), head=(22, 0, 0), la=(-20, 40), le=70, ra=(20, 45), re=40, ll=(0, 3), lk=8, rl=(-135, 10), rk=5)),
    "sweep": ("Leg sweep", dict(torso=(30, 25, 0), la=(-60, 20), le=10, ra=(20, 50), re=20, ll=(-95, 16), lk=125, rl=(-68, 40), rk=0)),
    "slash": ("Swinging a weapon", dict(torso=(12, 32, 0), la=(-105, -22), le=20, ra=(-120, -12), re=20, ll=(-40, 6), lk=40, rl=(30, 8), rk=12)),
    "raise": ("Weapon overhead", dict(torso=(-10, 0, 0), la=(-165, -8), le=55, ra=(-165, -8), re=55, ll=(-22, 7), lk=20, rl=(18, 8), rk=10)),
    "aim": ("Aiming a pistol", dict(torso=(4, 0, 0), la=(-86, -15), le=8, ra=(-86, -13), re=4, ll=(-14, 7), lk=12, rl=(12, 8), rk=6)),
    "rifle": ("Aiming a rifle", dict(torso=(8, -28, 0), head=(4, 24, 0), la=(-82, 12), le=25, ra=(-62, 18), re=105, ll=(-18, 7), lk=16, rl=(16, 9), rk=8)),
    "bowshot": ("Drawing a bow", dict(torso=(0, -62, 0), head=(0, 60, 0), la=(-62, 78), le=0, ra=(-78, 20), re=140, ll=(0, 12), rl=(0, 12))),
    "throw": ("Throwing", dict(torso=(-14, -28, 0), ra=(-150, 42), re=80, la=(-80, 10), le=10, ll=(-45, 5), lk=25, rl=(22, 6), rk=18)),
    "push": ("Pushing", dict(torso=(34, 0, 0), head=(-20, 0, 0), la=(-115, 4), le=15, ra=(-115, 4), re=15, ll=(-52, 4), lk=55, rl=(28, 4), rk=5)),
    "pull": ("Pulling", dict(torso=(-26, 0, 0), la=(-62, 2), le=8, ra=(-62, 2), re=8, ll=(-40, 6), lk=12, rl=(-6, 8), rk=45)),
    "carry": ("Carrying", dict(torso=(-8, 0, 0), la=(-32, 6), le=62, ra=(-32, 6), re=62)),
    "reach": ("Reaching out", dict(torso=(20, 14, 0), ra=(-108, 4), re=4, la=(14, 14), le=15, ll=(-24, 4), lk=20, rl=(24, 4), rk=8)),
    "hug": ("Arms open or hugging", dict(torso=(6, 0, 0), la=(-74, 18), le=42, ra=(-74, 18), re=42)),
    "lean": ("Leaning back", dict(torso=(-3, 0, 0), root=-11, la=(-42, -28), le=105, ra=(-48, -28), re=105, ll=(0, 3), lk=0, rl=(-32, 4), rk=58)),
    "climb": ("Climbing", dict(up=.6, torso=(4, 0, 0), head=(-24, 0, 0), la=(-165, 14), le=20, ra=(-125, 16), re=70, ll=(-85, 14), lk=100, rl=(-18, 12), rk=30)),
    "swim": ("Swimming", dict(up=.3, root=84, head=(-40, 0, 0), la=(-168, 8), le=5, ra=(20, 20), re=20, ll=(-12, 4), lk=8, rl=(12, 4), rk=12)),
    "ride": ("Riding", dict(torso=(6, 0, 0), la=(-48, 4), le=35, ra=(-48, 4), re=35, ll=(-62, 30), lk=68, rl=(-62, 30), rk=68)),
    "drive": ("Driving", dict(torso=(-8, 0, 0), la=(-62, 2), le=22, ra=(-62, 2), re=22, ll=(-88, 6), lk=55, rl=(-88, 6), rk=55)),
    "drink": ("Drinking", dict(head=(-10, 0, 0), ra=(-62, 4), re=118, la=(-6, 8))),
    "read": ("Reading or typing", dict(head=(26, 0, 0), la=(-34, -4), le=78, ra=(-34, -4), re=78)),
    "dance": ("Dancing", dict(torso=(0, 14, 9), head=(0, 0, -8), la=(-20, 130), le=40, ra=(10, 58), re=70, ll=(0, 5), lk=5, rl=(-48, 26), rk=80)),
}

# ---------------------------------------------------------------- single things: key: (name, group, own colour, parts)
_flame = [cone(0, .38, 0, .42, .7, tone=GLOW), cone(.13, .26, .08, .24, .42, tone=GLOW)]
_leaf = dict(tone=LEAF)
ITEMS = {
    # animals
    "dog": ("Dog", "Animals", "#a58460", beast(.6, .3, .24, .28, .08, (.2, 35), .24, .1, (.3, 1))),
    "cat": ("Cat", "Animals", "#8d8a86", beast(.34, .15, .15, .16, .05, (.09, 35), .16, .03, (.28, 1), .055)),
    "wolf": ("Wolf", "Animals", "#7d8790", beast(.9, .45, .3, .38, .1, (.24, 50), .3, .17, (.42, -1), .09)),
    "fox": ("Fox", "Animals", "#b9713f", beast(.5, .22, .17, .2, .06, (.14, 45), .19, .12, (.4, -1), .08)),
    "horse": ("Horse", "Animals", "#8a6248", beast(1.5, .9, .5, .62, .14, (.75, 38), .38, .32, (.7, -1), .09, .1)),
    "cow": ("Cow or bull", "Animals", "#8c7f76", beast(1.6, .65, .62, .75, .16, (.25, 62), .44, .2, (.75, -1), .1)
            + [cone(s * .26, 1.52, 1.02, .08, .34, rz=-s * 50, tone=LIGHT) for s in (-1, 1)]),
    "deer": ("Deer", "Animals", "#a47c56", beast(1, .7, .32, .4, .08, (.5, 28), .24, .16, (.12, 1), .08)
             + [cyl(s * .13, 1.72, .66, .03, .5, .03, rz=-s * 25, tone=LIGHT) for s in (-1, 1)] + [cyl(s * .24, 1.86, .7, .025, .26, .025, rz=s * 30, tone=LIGHT) for s in (-1, 1)]),
    "bear": ("Bear", "Animals", "#6b5344", beast(1.4, .5, .8, .85, .24, (.2, 58), .5, .16, (.08, 1), .13)),
    "lion": ("Big cat", "Animals", "#b8955c", beast(1.3, .55, .42, .5, .15, (.22, 48), .38, .14, (.8, -1), .1)),
    "pig": ("Pig", "Animals", "#c69a94", beast(.8, .25, .4, .45, .1, (.05, 70), .34, .1, (.08, 1), .09)),
    "elephant": ("Elephant", "Animals", "#8b9196", beast(2.4, 1.2, 1.4, 1.6, .42, (.3, 60), 1, .1, (.8, -1), .1)
                 + [cyl(0, 1.35, 2.25, .24, 1.7, .24, rx=-8), egg(.7, 2.3, 1.45, .75, 1, .12, ry=30), egg(-.7, 2.3, 1.45, .75, 1, .12, ry=-30),
                    cone(.28, 1.75, 2.2, .1, .7, rx=115, tone=LIGHT), cone(-.28, 1.75, 2.2, .1, .7, rx=115, tone=LIGHT)]),
    "bird": ("Bird, standing", "Animals", "#6f7f8c", [egg(0, .2, 0, .14, .16, .26, rx=-20), egg(0, .32, .11, .11), cone(0, .32, .2, .04, .1, rx=90, tone=DARK),
             box(0, .16, -.18, .08, .02, .16, rx=-15), cyl(.03, .06, .02, .015, .13, tone=DARK), cyl(-.03, .06, .02, .015, .13, tone=DARK)]),
    "eagle": ("Bird, flying", "Animals", "#6b5f57", [egg(0, 2.2, 0, .24, .22, .6), egg(0, 2.26, .36, .18), cone(0, 2.24, .5, .07, .16, rx=100, tone=GLOW),
              box(.6, 2.28, 0, 1.05, .035, .36, rz=12), box(-.6, 2.28, 0, 1.05, .035, .36, rz=-12), box(0, 2.18, -.42, .26, .03, .34)]),
    "snake": ("Snake", "Animals", "#68794f", [cyl(0, .06, .5 - i * .22, .12, .46, .12, rx=90, ry=58 * (-1) ** i) for i in range(6)] + [egg(.18 * (-1) ** i, .06, .61 - i * .22, .13) for i in range(7)]
              + [cyl(.18, .24, .66, .1, .4, .1, rx=15), egg(.18, .45, .76, .15, .11, .24)]),
    "fish": ("Fish", "Animals", "#7fa0ab", [egg(0, 1, 0, .14, .28, .6), cone(0, 1, -.38, .3, .24, .04, rx=90), cone(0, 1.17, 0, .2, .16, .03), egg(.05, 1.04, .2, .05, tone=DARK), egg(-.05, 1.04, .2, .05, tone=DARK)]),
    "shark": ("Shark", "Animals", "#75868f", [egg(0, 1, 0, .75, .75, 2.9), cone(0, 1.55, .1, .75, .7, .09, rx=-15), cone(0, 1.25, -1.6, 1.0, .75, .08, rx=-60), cone(.62, .8, .4, .5, .9, .08, rz=-105), cone(-.62, .8, .4, .5, .9, .08, rz=105), box(0, .8, 1.12, .42, .05, .3, tone=LIGHT)]),
    "spider": ("Giant spider", "Animals", "#4e4a55", [egg(0, .65, -.45, .9, .75, 1.1), egg(0, .6, .3, .55, .45, .6)] + [egg(s * .11, .72, .56, .09, tone=GLOW) for s in (-1, 1)]
               + [q for s in (-1, 1) for z in (-.3, 0, .25, .5) for q in (cyl(s * .6, .85, z * 1.4, .07, .9, .07, rz=-s * 60), cyl(s * 1.12, .55, z * 1.9, .05, 1.15, .05, rz=s * 18))]),
    "dragon": ("Dragon", "Animals", "#7c5a5a", beast(2.6, 1, 1, 1.1, .32, (1.5, 32), .7, .55, (2.4, -1), .2, .05)
               + [box(s * 2, 2.6, -.2, 3, .07, 1.6, rz=s * 24) for s in (-1, 1)] + [cone(0, 2.2 - i * .06, .7 - i * .5, .14, .34, .3) for i in range(5)]),
    "rex": ("Dinosaur or monster", "Animals", "#6f7f5c", [egg(0, 2.1, 0, 1.1, 1.3, 2.2, rx=-25), cyl(0, 2.95, .95, .6, 1.2, .6, rx=35), egg(0, 3.5, 1.5, .75, .7, 1.1), box(0, 3.3, 2, .55, .28, .9),
             box(0, 3.02, 1.85, .45, .14, .75, rx=12), egg(.3, 3.7, 1.65, .13, tone=GLOW), egg(-.3, 3.7, 1.65, .13, tone=GLOW), cone(0, 1.75, -1.9, .75, 2.4, rx=-98)]
            + [q for s in (-1, 1) for q in (cyl(s * .42, 1.25, -.1, .5, 1.3, .6, rx=-15), cyl(s * .42, .5, 0, .28, 1, .3, rx=12), box(s * .42, .08, .25, .42, .16, .8), cyl(s * .45, 2.1, 1.1, .12, .55, .12, rx=-60))]),

    # vehicles
    "car": ("Car", "Vehicles", "#8996a0", [box(0, .62, 0, 1.75, .55, 4.2), box(0, 1.12, -.25, 1.5, .5, 2.1), box(0, 1.13, -.25, 1.54, .34, 1.8, tone=DARK), box(0, 1.13, -.25, 1.3, .34, 2.14, tone=DARK),
            box(.6, .68, 2.1, .3, .16, .06, tone=GLOW), box(-.6, .68, 2.1, .3, .16, .06, tone=GLOW)] + wheels(.8, (1.3, -1.3), .33)),
    "sports": ("Sports car", "Vehicles", "#8c7f86", [box(0, .48, 0, 1.85, .38, 4.3), wedge(0, .72, 1.1, 1.6, .16, 1.9), box(0, .85, -.45, 1.4, .38, 1.7), box(0, .86, -.45, 1.43, .24, 1.5, tone=DARK), box(0, .86, -.45, 1.2, .24, 1.74, tone=DARK), box(0, .95, -2, 1.7, .05, .3),
               box(.65, .52, 2.15, .35, .1, .06, tone=GLOW), box(-.65, .52, 2.15, .35, .1, .06, tone=GLOW)] + wheels(.85, (1.35, -1.35), .33)),
    "police": ("Police car", "Vehicles", "#55606b", [box(0, .62, 0, 1.75, .55, 4.2), box(0, .64, 0, 1.79, .36, 1.7, tone=LIGHT), box(0, 1.12, -.25, 1.5, .5, 2.1, tone=LIGHT), box(0, 1.13, -.25, 1.54, .34, 1.8, tone=DARK), box(0, 1.13, -.25, 1.3, .34, 2.14, tone=DARK), box(0, 1.44, -.2, 1, .14, .24, tone=GLOW)] + wheels(.8, (1.3, -1.3), .33)),
    "van": ("Van", "Vehicles", "#97a19b", [box(0, 1.25, -.25, 1.9, 1.75, 4), box(0, .8, 2, 1.9, .85, .7), box(0, 1.6, 1.78, 1.7, .65, .08, tone=DARK), box(0, 1.6, 1.1, 1.94, .55, .8, tone=DARK)] + wheels(.85, (1.5, -1.5), .37)),
    "pickup": ("Pickup truck", "Vehicles", "#8f7b6c", [box(0, .75, 0, 1.9, .5, 4.8), box(0, 1.3, .5, 1.75, .65, 1.5), box(0, 1.32, .5, 1.79, .42, 1.25, tone=DARK), box(.9, 1.15, -1.45, .08, .32, 1.9), box(-.9, 1.15, -1.45, .08, .32, 1.9), box(0, 1.15, -2.36, 1.8, .32, .08)] + wheels(.85, (1.5, -1.5), .4)),
    "truck": ("Big truck", "Vehicles", "#7d8a94", [box(0, 2.3, -1.7, 2.5, 2.8, 6.6, tone=LIGHT), box(0, 1.75, 2.85, 2.4, 2.2, 1.9), box(0, 2.25, 3.82, 2.1, .8, .06, tone=DARK), box(0, .75, -.5, 1.6, .3, 8.6, tone=DARK)] + wheels(1.1, (3, -2.6, -3.7), .5, .3)),
    "bus": ("Bus", "Vehicles", "#a8905a", [box(0, 1.65, 0, 2.5, 2.6, 10), box(0, 2.05, 0, 2.54, .9, 9.2, tone=DARK), box(0, 2, 5, 2.2, 1.2, .06, tone=DARK)] + wheels(1.12, (3.2, -3.2), .5, .3)),
    "bike": ("Motorbike", "Vehicles", "#5f6b75", [cyl(0, .33, .75, .66, .14, .66, rz=90, tone=DARK), cyl(0, .33, -.72, .66, .18, .66, rz=90, tone=DARK), box(0, .52, 0, .3, .4, .65, tone=DARK), egg(0, .85, .2, .32, .28, .6), box(0, .8, -.42, .28, .12, .7, tone=DARK), cyl(0, .7, .62, .07, .85, .07, rx=-25), cyl(0, 1.08, .48, .04, .7, .04, rz=90, tone=DARK), egg(0, .92, .68, .2, tone=GLOW)]),
    "bicycle": ("Bicycle", "Vehicles", "#6d8791", [cyl(0, .34, .52, .68, .04, .68, rz=90, tone=DARK), cyl(0, .34, -.52, .68, .04, .68, rz=90, tone=DARK), cyl(0, .62, .05, .04, .75, .04, rx=60), cyl(0, .52, -.18, .04, .6, .04, rx=-20), cyl(0, .66, .45, .04, .75, .04, rx=-18), cyl(0, 1.02, .34, .03, .5, .03, rz=90, tone=DARK), box(0, .86, -.28, .14, .06, .26, tone=DARK)]),
    "tank": ("Tank", "Vehicles", "#6f7759", [box(0, .95, 0, 2.2, .7, 5), box(1.25, .55, 0, .6, 1, 5.4, tone=DARK), box(-1.25, .55, 0, .6, 1, 5.4, tone=DARK), box(0, 1.6, -.3, 1.8, .65, 2.4), cyl(0, 1.65, 2.6, .2, 3.6, .2, rx=90)]),
    "wagon": ("Horse wagon", "Vehicles", "#85664a", [box(0, .95, 0, 1.4, .15, 3), box(.68, 1.2, 0, .06, .5, 3), box(-.68, 1.2, 0, .06, .5, 3), cyl(0, 1.75, 0, 1.6, 2.8, 1.5, rx=90, tone=LIGHT), cyl(.25, .75, 2.4, .07, 2, .07, rx=85), cyl(-.25, .75, 2.4, .07, 2, .07, rx=85)] + wheels(.82, (1, -1), .5, .1)),
    "train": ("Train carriage", "Vehicles", "#6d7f7a", [box(0, 2.1, 0, 2.9, 2.7, 14), cyl(0, 3.4, 0, 2.9, 14, .9, rx=90, tone=DARK), box(0, .55, 0, 2, .5, 13, tone=DARK)] + [box(s * 1.46, 2.45, -5.4 + i * 1.8, .05, .9, 1.1, tone=GLOW) for s in (-1, 1) for i in range(7)] + wheels(1, (-5, -4, 4, 5), .42, .15)),
    "boat": ("Rowing boat", "Vehicles", "#8a6c4d", [egg(0, .28, 0, 1.3, .7, 3.4), box(0, .56, 0, 1, .16, 2.6, tone=DARK), box(0, .62, .4, 1.15, .06, .3), box(0, .62, -.6, 1.15, .06, .3), cyl(.95, .6, 0, .05, 2, .05, rz=70), cyl(-.95, .6, 0, .05, 2, .05, rz=-70)]),
    "ship": ("Sailing ship", "Vehicles", "#7a5f49", [egg(0, 1.2, 0, 4, 3.6, 14), box(0, 2.5, 0, 3.4, .5, 11.5), box(0, 3.4, -4.8, 3.2, 1.6, 2.6), cyl(0, 6.8, 1.6, .3, 9, .3), cyl(0, 6, -2.4, .26, 7.5, .26), box(0, 7.6, 1.85, 5, 4.6, .1, tone=LIGHT), box(0, 6.8, -2.15, 4, 3.8, .1, tone=LIGHT), cyl(0, 3.7, 7.4, .18, 3.6, .18, rx=68)]),
    "heli": ("Helicopter", "Vehicles", "#77858c", [egg(0, 1.5, .4, 1.7, 1.7, 3.2), egg(0, 1.65, 1.3, 1.45, 1.2, 1.6, tone=DARK), cyl(0, 1.75, -2.6, .3, 3.8, .3, rx=90), box(0, 2.2, -4.4, .1, 1.1, .6), cyl(0, 2.5, .3, .14, .5, .14, tone=DARK), box(0, 2.75, .3, 9, .05, .26, ry=25, tone=DARK), box(0, 2.75, .3, .26, .05, 9, ry=25, tone=DARK), cyl(.75, .1, .3, .1, 2.8, .1, rx=90, tone=DARK), cyl(-.75, .1, .3, .1, 2.8, .1, rx=90, tone=DARK), cyl(.7, .45, .3, .06, .8, .06, tone=DARK), cyl(-.7, .45, .3, .06, .8, .06, tone=DARK)]),
    "plane": ("Plane", "Vehicles", "#93a0a8", [egg(0, 1.7, 0, 1.4, 1.5, 9), box(0, 1.6, .5, 11, .14, 1.6), box(0, 1.9, -3.9, 3.6, .1, .8), box(0, 2.6, -4, .12, 1.5, 1), egg(0, 2.2, 2, .9, .7, 1.7, tone=DARK), cyl(0, .6, 2.4, .1, 1, .1, tone=DARK), cyl(.9, .6, -.3, .1, 1.2, .1, tone=DARK), cyl(-.9, .6, -.3, .1, 1.2, .1, tone=DARK)]),
    "ufo": ("Flying saucer", "Vehicles", "#8d99a8", [egg(0, 3.4, 0, 6, 1, 6), egg(0, 3.85, 0, 2.4, 1.5, 2.4, tone=DARK)] + [egg(2.3 * c, 3.05, 2.3 * s, .4, tone=GLOW) for c, s in ((1, 0), (.5, .87), (-.5, .87), (-1, 0), (-.5, -.87), (.5, -.87))]),
    "fighter": ("Starfighter", "Vehicles", "#8b939c", [cone(0, 1.4, 1.7, .9, 4.4, .7, rx=90), box(0, 1.4, -1, 1.3, .8, 2.4), egg(0, 1.85, .2, .7, .6, 1.6, tone=DARK), box(1.9, 1.35, -1, 2.8, .1, 1.7), box(-1.9, 1.35, -1, 2.8, .1, 1.7), cyl(3.2, 1.35, -.4, .2, 3, .2, rx=90), cyl(-3.2, 1.35, -.4, .2, 3, .2, rx=90), cyl(.4, 1.4, -2.3, .5, .3, .5, rx=90, tone=GLOW), cyl(-.4, 1.4, -2.3, .5, .3, .5, rx=90, tone=GLOW)]),
    "hover": ("Hover bike", "Vehicles", "#7a8494", [egg(0, .75, 0, .5, .4, 2.4), box(0, .98, -.3, .3, .12, .9, tone=DARK), cyl(0, 1.1, .5, .05, .8, .05, rz=90, tone=DARK), cyl(0, .5, .9, .6, .14, .6, tone=GLOW), cyl(0, .5, -.9, .6, .14, .6, tone=GLOW)]),

    # props
    "table": ("Table", "Props", "#8b6e52", [box(0, .73, 0, 1.6, .06, .9)] + legs4(.7, .36, .7, .07)),
    "round": ("Round table", "Props", "#8b6e52", [cyl(0, .73, 0, 1.1, .06), cyl(0, .36, 0, .1, .7), cyl(0, .03, 0, .6, .05)]),
    "chair": ("Chair", "Props", "#8b6e52", [box(0, .45, 0, .45, .05, .45), box(0, .8, -.21, .45, .65, .05)] + legs4(.19, .19, .43, .05)),
    "stool": ("Stool", "Props", "#7d6a58", [cyl(0, .72, 0, .36, .06), cyl(0, .36, 0, .06, .7), cyl(0, .02, 0, .36, .04)]),
    "sofa": ("Sofa", "Props", "#76858c", [box(0, .25, 0, 2, .4, .85), box(0, .65, -.36, 2, .6, .2), box(.95, .5, 0, .2, .5, .85), box(-.95, .5, 0, .2, .5, .85)]),
    "bed": ("Bed", "Props", "#84909c", [box(0, .28, 0, 1.5, .3, 2.05, tone=WOOD), box(0, .5, .1, 1.45, .2, 1.8), box(0, .58, -.8, 1.2, .14, .35, tone=LIGHT), box(0, .7, -1.05, 1.55, 1, .08, tone=WOOD)]),
    "desk": ("Desk", "Props", "#7f7467", [box(0, .74, 0, 1.4, .05, .7), box(.5, .36, 0, .35, .7, .65), box(-.67, .36, 0, .05, .7, .65)]),
    "computer": ("Computer", "Props", "#5d676c", [box(0, .3, 0, .6, .38, .04), box(0, .3, .025, .54, .32, .01, tone=GLOW), cyl(0, .08, 0, .06, .16), box(0, .01, 0, .26, .02, .2), box(0, .01, .3, .45, .02, .15)]),
    "tv": ("Television", "Props", "#4e565a", [box(0, .8, 0, 1.3, .75, .07), box(0, .8, .04, 1.2, .66, .01, tone=GLOW), box(0, .2, 0, 1.5, .4, .4, tone=WOOD)]),
    "shelf": ("Bookshelf", "Props", "#7a5f49", [box(0, 1, -.14, 1.2, 2, .04)] + [box(0, .04 + i * .48, 0, 1.2, .05, .32) for i in range(5)] + [box(s * .59, 1, 0, .05, 2, .32) for s in (-1, 1)] + [box(-.2 + .12 * (i % 3), .24 + i * .48, .02, .7, .33, .2, tone=(LIGHT, DARK)[i % 2]) for i in range(4)]),
    "wardrobe": ("Wardrobe or locker", "Props", "#7f7467", [box(0, 1, 0, 1, 2, .55), box(0, 1, .28, .02, 1.9, .02, tone=DARK), egg(.08, 1, .3, .05, tone=DARK), egg(-.08, 1, .3, .05, tone=DARK)]),
    "floorlamp": ("Floor lamp", "Props", "#6d6a66", [cyl(0, .75, 0, .04, 1.5, tone=DARK), cyl(0, .02, 0, .3, .04, tone=DARK), cone(0, 1.6, 0, .45, .36, tone=GLOW)]),
    "bar": ("Bar counter", "Props", "#75583f", [box(0, .52, 0, 3, 1.04, .5), box(0, 1.08, .05, 3.2, .08, .7, tone=DARK), cyl(0, .16, .36, .05, 3, .05, rz=90, tone=GLOW)]),
    "piano": ("Piano", "Props", "#4a4646", [box(0, .65, -.1, 1.5, 1.25, .45), box(0, .72, .25, 1.5, .14, .35), box(0, .8, .27, 1.35, .03, .22, tone=LIGHT)] ),
    "door": ("Door", "Props", "#7c634d", [box(0, 1.02, 0, .9, 2.04, .06), box(.5, 1.05, 0, .1, 2.1, .14, tone=LIGHT), box(-.5, 1.05, 0, .1, 2.1, .14, tone=LIGHT), box(0, 2.14, 0, 1.1, .1, .14, tone=LIGHT), egg(.34, 1, .06, .07, tone=GLOW)]),
    "window": ("Window", "Props", "#d8dee0", [box(0, 1.5, 0, 1.2, 1.2, .06, tone=GLOW), box(0, 1.5, .03, .06, 1.2, .06), box(0, 1.5, .03, 1.2, .06, .06), box(.62, 1.5, 0, .08, 1.32, .12), box(-.62, 1.5, 0, .08, 1.32, .12), box(0, .88, .03, 1.4, .08, .2), box(0, 2.12, 0, 1.32, .08, .12)]),
    "crate": ("Crate", "Props", "#93724f", [box(0, .4, 0, .8)] + [box(0, y, .4, .84, .1, .05, tone=WOOD) for y in (.06, .74)] + [box(x, .4, .4, .1, .8, .05, tone=WOOD) for x in (-.37, .37)]),
    "barrel": ("Barrel", "Props", "#85664a", [cyl(0, .45, 0, .6, .9), cyl(0, .2, 0, .63, .06, tone=DARK), cyl(0, .7, 0, .63, .06, tone=DARK)]),
    "chest": ("Treasure chest", "Props", "#7a5737", [box(0, .22, 0, .85, .44, .5), cyl(0, .44, 0, .5, .85, .4, rz=90), box(0, .4, .26, .14, .18, .05, tone=GLOW)]),
    "suitcase": ("Suitcase", "Props", "#7d5a44", [box(0, .24, 0, .62, .44, .2), box(0, .5, 0, .2, .04, .05, tone=DARK), box(.2, .24, 0, .05, .46, .22, tone=DARK), box(-.2, .24, 0, .05, .46, .22, tone=DARK)]),
    "backpack": ("Backpack", "Props", "#66785f", [egg(0, .25, 0, .36, .5, .26), box(0, .17, .14, .24, .2, .08, tone=DARK)]),
    "bottle": ("Bottle and cup", "Props", "#64806f", [cyl(-.07, .1, 0, .08, .2), cyl(-.07, .25, 0, .03, .12), cyl(.09, .05, 0, .08, .1, tone=LIGHT)]),
    "book": ("Open book or map", "Props", "#d9d4c5", [box(.11, .03, 0, .22, .025, .3, rz=8), box(-.11, .03, 0, .22, .025, .3, rz=-8)]),
    "sword": ("Sword", "Props", "#c3ccd1", [box(0, .72, 0, .055, .85, .015), cone(0, 1.19, 0, .055, .1, .015), box(0, .29, 0, .22, .04, .05, tone=DARK), cyl(0, .17, 0, .035, .22, tone=WOOD), egg(0, .05, 0, .05, tone=DARK)]),
    "axe": ("Axe or hammer", "Props", "#a8b2b8", [cyl(0, .5, 0, .04, 1, tone=WOOD), box(.09, .88, 0, .26, .24, .05)]),
    "staff": ("Staff or spear", "Props", "#7d6043", [cyl(0, .95, 0, .04, 1.9), cone(0, 2, 0, .09, .24, .04, tone=LIGHT)]),
    "bow": ("Bow", "Props", "#7d6043", [cyl(0, 1, .04, .035, .55, .035), cyl(0, 1.42, -.08, .03, .5, .03, rx=-30), cyl(0, .58, -.08, .03, .5, .03, rx=30), box(0, 1, -.2, .008, 1.25, .008, tone=LIGHT)]),
    "shield": ("Shield", "Props", "#8794a0", [egg(0, .5, 0, .75, .95, .12), egg(0, .5, .06, .2, tone=DARK)]),
    "pistol": ("Pistol", "Props", "#50585c", [box(0, .16, .06, .035, .05, .22), box(0, .07, -.02, .032, .14, .05, rx=12)]),
    "rifle": ("Rifle", "Props", "#50585c", [box(0, .16, .1, .04, .07, .55), cyl(0, .17, .55, .025, .45, .025, rx=90), box(0, .12, -.28, .04, .12, .3, tone=WOOD), box(0, .06, .02, .035, .14, .05, tone=WOOD), cyl(0, .23, .08, .04, .22, .04, rx=90)]),
    "umbrella": ("Umbrella", "Props", "#5a6675", [cone(0, 2.1, 0, 1.2, .35), cyl(0, 1.5, 0, .025, 1.1, tone=DARK)]),
    "ball": ("Ball", "Props", "#a47a5a", [egg(0, .12, 0, .24)]),
    "bomb": ("Bomb", "Props", "#454d52", [egg(0, .2, 0, .4), cyl(0, .42, 0, .1, .08), cyl(.04, .52, 0, .02, .16, rz=-25, tone=LIGHT), egg(.08, .6, 0, .08, tone=GLOW)]),
    "torch": ("Torch", "Props", "#6d5540", [cyl(0, .3, 0, .05, .6), cone(0, .75, 0, .16, .34, tone=GLOW)]),
    "campfire": ("Campfire", "Props", "#6d5540", [cyl(0, .08, 0, .13, .9, .13, rx=90, ry=a) for a in (20, 80, 140)] + _flame),
    "cauldron": ("Cauldron", "Props", "#454d52", [egg(0, .42, 0, .85, .75, .85), cyl(0, .72, 0, .8, .08), cyl(0, .77, 0, .68, .02, tone=GLOW)] + legs4(.24, .24, .16, .07)),
    "throne": ("Throne", "Props", "#8f7a4d", [box(0, .5, 0, .9, .12, .8), box(0, .22, 0, .85, .44, .75), box(0, 1.3, -.38, .9, 1.7, .12), wedge(0, 2.3, -.38, .9, .35, .12), box(.44, .75, 0, .12, .4, .75), box(-.44, .75, 0, .12, .4, .75)]),
    "coffin": ("Coffin", "Props", "#64503f", [box(0, .22, 0, .7, .44, 2), box(0, .47, 0, .74, .06, 2.05), box(0, .51, -.2, .07, .03, 1, tone=LIGHT), box(0, .51, -.4, .4, .03, .07, tone=LIGHT)]),
    "ladder": ("Ladder", "Props", "#93724f", [box(s * .22, 1.4, 0, .06, 2.9, .06, rx=-12) for s in (-1, 1)] + [cyl(0, .3 + i * .36, .23 - i * .077, .04, .44, .04, rz=90) for i in range(7)]),
    "rope": ("Rope or chain", "Props", "#a08c6a", [cyl(0, 1.75, 0, .045, 3.5)]),
    "hospitalbed": ("Hospital bed", "Props", "#b9c4c7", [box(0, .6, 0, .95, .16, 2, tone=LIGHT), box(0, .72, .25, .97, .1, 1.4), box(0, .85, -1, .95, .6, .05), box(0, .7, 1, .95, .4, .05), cyl(.7, .95, -.9, .03, 1.9, tone=DARK), box(.7, 1.75, -.9, .16, .28, .05, tone=LIGHT)] + legs4(.42, .9, .5, .05, DARK)),
    "console": ("Control console", "Props", "#69767e", [box(0, .45, 0, 1.6, .9, .6), box(0, .97, .05, 1.6, .06, .7, rx=20), box(0, 1.03, .07, 1.3, .03, .45, rx=20, tone=GLOW)]),
    "pod": ("Pod or capsule", "Props", "#8a979e", [cyl(0, .15, 0, 1.1, .3), cyl(0, 1.25, 0, .85, 1.9, tone=GLOW), cyl(0, 2.3, 0, 1.1, .3)] + [box(s * .48, 1.25, 0, .08, 2, .2) for s in (-1, 1)]),
    "robot": ("Robot", "Props", "#8794a0", [box(0, 1.15, 0, .6, .7, .4), box(0, 1.68, 0, .36, .3, .32), box(0, 1.7, .17, .26, .07, .02, tone=GLOW)] + [q for s in (-1, 1) for q in (cyl(s * .4, 1.1, 0, .14, .75, tone=DARK), box(s * .4, .68, .04, .16, .18, .18), cyl(s * .16, .45, 0, .17, .8, tone=DARK), box(s * .16, .06, .05, .22, .12, .36))]),

    # street and outdoors
    "tree": ("Tree", "Scenery", "#6d8f5f", [cyl(0, 1.1, 0, .32, 2.2, tone=WOOD), egg(0, 3.3, 0, 2.8, 2.6), egg(.8, 2.8, .4, 1.7, 1.5), egg(-.8, 2.9, -.2, 1.8, 1.6)]),
    "pine": ("Pine tree", "Scenery", "#4f7360", [cyl(0, .6, 0, .3, 1.2, tone=WOOD), cone(0, 2, 0, 2.6, 2.4), cone(0, 3.4, 0, 2, 2.1), cone(0, 4.7, 0, 1.3, 1.8)]),
    "palm": ("Palm tree", "Scenery", "#6b8f58", [cyl(.1, 1.3, 0, .22, 2.7, rz=-5, tone=WOOD), cyl(.35, 3.6, 0, .18, 2.2, rz=-8, tone=WOOD)] + [egg(.5 + .85 * c, 4.55, .85 * s, 1.9, .1, .42, ry=-a, rz=-14) for a, c, s in ((0, 1, 0), (60, .5, .87), (120, -.5, .87), (180, -1, 0), (240, -.5, -.87), (300, .5, -.87))]),
    "deadtree": ("Dead tree", "Scenery", "#6a5d55", [cyl(0, 1.3, 0, .32, 2.6), cyl(.55, 2.9, 0, .15, 1.8, rz=-38), cyl(-.45, 3, .1, .15, 1.7, rz=32), cyl(1.2, 3.5, .1, .08, 1, rz=-75), cyl(-.75, 3.9, .3, .08, 1, rx=30, rz=10), cyl(.1, 3.3, -.2, .1, 1.5, rx=-15)]),
    "bush": ("Bush", "Scenery", "#668a5c", [egg(0, .4, 0, 1.1, .9), egg(.5, .3, .1, .8, .65), egg(-.5, .33, 0, .8, .7)]),
    "grass": ("Tall grass", "Scenery", "#83985c", [cone(.13 * (i % 5) - .26, .3, .13 * (i // 5) - .2, .07, .62 + .1 * (i % 3), .03, rz=(i % 3 - 1) * 10) for i in range(15)]),
    "cactus": ("Cactus", "Scenery", "#64845f", [cyl(0, 1.2, 0, .4, 2.4), egg(0, 2.4, 0, .4), cyl(.4, 1.2, 0, .22, .6, rz=90), cyl(.65, 1.6, 0, .22, .85), cyl(-.35, 1.5, 0, .2, .5, rz=90), cyl(-.55, 1.85, 0, .2, .75)]),
    "rock": ("Rock", "Scenery", "#878d8f", [egg(0, .3, 0, 1.1, .8, .9), egg(.42, .2, .2, .7, .5, .6)]),
    "boulder": ("Cliff or boulder", "Scenery", "#7f8384", [egg(0, 1.4, 0, 3.4, 3.6, 2.8), egg(1.3, .8, .6, 2, 2.2, 1.8), egg(-1.4, .7, .3, 1.8, 1.9, 1.9)]),
    "mountain": ("Mountain, far away", "Scenery", "#7f8f9c", [cone(0, 6, 0, 18, 12, 12), cone(0, 10.55, 0, 4.4, 2.95, 2.95, tone=LIGHT), cone(8, 4, 1, 13, 8, 9)]),
    "log": ("Fallen log", "Scenery", "#75583f", [cyl(0, .25, 0, .5, 2.8, .5, rz=90), cyl(1.41, .25, 0, .4, .03, .4, rz=90, tone=LIGHT), cyl(.4, .5, .1, .12, .5, rz=-30)]),
    "cloud": ("Cloud", "Scenery", "#eef2f3", [egg(0, 7, 0, 4, 1.6, 2), egg(1.6, 6.8, .2, 2.8, 1.2, 1.6), egg(-1.7, 6.8, -.1, 3, 1.2, 1.7), egg(.4, 7.6, 0, 2.2, 1.4, 1.6)]),
    "moonball": ("Moon or planet", "Scenery", "#d9dccf", [egg(0, 14, 0, 6)]),
    "crystal": ("Crystals", "Scenery", "#8fa7c4", [cone(0, .8, 0, .5, 1.6), cone(.4, .5, .1, .35, 1.1, rz=-22), cone(-.38, .45, 0, .35, 1, rz=24), cone(.1, .35, .35, .3, .8, rx=24)]),
    "lampost": ("Street lamp", "Scenery", "#4c565b", [cyl(0, 1.9, 0, .12, 3.8), cyl(0, .15, 0, .3, .3), cyl(.35, 3.75, 0, .08, .8, rz=90), egg(.72, 3.65, 0, .34, .26, .3, tone=GLOW)]),
    "traffic": ("Traffic light or sign", "Scenery", "#4c565b", [cyl(0, 1.5, 0, .1, 3), box(0, 3.1, .05, .3, .9, .22)] + [egg(0, 2.82 + i * .28, .17, .19, tone=(LEAF, GLOW, WOOD)[i]) for i in range(3)]),
    "signpost": ("Signpost", "Scenery", "#85664a", [cyl(0, 1.1, 0, .1, 2.2), box(.25, 1.9, .06, .95, .26, .05), box(-.2, 1.55, .06, .85, .24, .05)]),
    "hydrant": ("Hydrant and bin", "Scenery", "#8a6058", [cyl(0, .35, 0, .24, .6), egg(0, .68, 0, .26), cyl(0, .45, 0, .1, .42, rz=90), cyl(.75, .45, 0, .5, .9, tone=DARK), cyl(.75, .93, 0, .55, .07, tone=DARK)]),
    "dumpster": ("Dumpster", "Scenery", "#58706a", [box(0, .65, 0, 1.9, 1.1, 1), box(0, 1.25, -.05, 2, .1, 1.1, rx=6, tone=DARK)] + legs4(.8, .4, .12, .12, DARK)),
    "bench": ("Bench", "Scenery", "#85664a", [box(0, .45, 0, 1.6, .06, .42), box(0, .8, -.22, 1.6, .35, .05, rx=-8), box(.65, .22, 0, .06, .44, .4, tone=DARK), box(-.65, .22, 0, .06, .44, .4, tone=DARK)]),
    "fence": ("Fence", "Scenery", "#93806a", [box(0, .75, 0, 3, .1, .05), box(0, .35, 0, 3, .1, .05)] + [box(-1.4 + i * .4, .55, .04, .12, 1.1, .04) for i in range(8)]),
    "wallpiece": ("Wall", "Scenery", "#9a938b", [box(0, 1.25, 0, 3, 2.5, .25), box(0, 2.55, 0, 3.1, .12, .35, tone=DARK)]),
    "stairs": ("Stairs", "Scenery", "#99a0a1", [box(0, .09 + i * .09, -.3 * i, 1.8, .18 + i * .18, .3) for i in range(8)]),
    "column": ("Column", "Scenery", "#b3b0a5", [cyl(0, 1.75, 0, .5, 3.2), box(0, .08, 0, .8, .16), box(0, 3.42, 0, .8, .16)]),
    "arch": ("Arch or gateway", "Scenery", "#9a938b", [box(1.35, 1.5, 0, .7, 3, .8), box(-1.35, 1.5, 0, .7, 3, .8), box(0, 3.3, 0, 3.4, .6, .8), box(.82, 2.75, 0, .7, .3, .7, rz=-45), box(-.82, 2.75, 0, .7, .3, .7, rz=45)]),
    "torii": ("Shrine gate", "Scenery", "#9b5a4a", [cyl(1.3, 1.6, 0, .24, 3.2), cyl(-1.3, 1.6, 0, .24, 3.2), box(0, 2.6, 0, 3, .2, .2), box(0, 3.3, 0, 3.9, .24, .34), box(0, 3.47, 0, 4.2, .1, .44, tone=DARK)]),
    "lantern": ("Stone lantern", "Scenery", "#8e9492", [box(0, .1, 0, .6, .2), cyl(0, .55, 0, .22, .75), box(0, 1, 0, .5, .12), box(0, 1.22, 0, .32, .32, tone=GLOW), cone(0, 1.55, 0, .85, .36)]),
    "grave": ("Gravestone", "Scenery", "#8b9294", [box(0, .45, 0, .6, .9, .14), cyl(0, .9, 0, .6, .14, .5, rx=90), box(0, .05, .5, .7, .1, 1.1, tone=WOOD)]),
    "gravecross": ("Cross", "Scenery", "#8b9294", [box(0, .7, 0, .16, 1.4, .14), box(0, 1, 0, .75, .16, .14)]),
    "well": ("Well or fountain", "Scenery", "#8e9492", [cyl(0, .4, 0, 1.4, .8), cyl(0, .81, 0, 1.05, .03, tone=DARK), box(.6, 1.35, 0, .1, 1.3, .1, tone=WOOD), box(-.6, 1.35, 0, .1, 1.3, .1, tone=WOOD), wedge(0, 2.2, 0, 1.3, .5, 1.7, ry=90, tone=WOOD)]),
    "tent": ("Tent", "Scenery", "#94835f", [wedge(0, .9, 0, 2.4, 1.8, 2.8), wedge(0, .65, 1.38, .8, 1.3, .1, tone=DARK)]),
    "statue": ("Statue", "Scenery", "#a5aaa6", [box(0, .5, 0, 1, 1, 1), cyl(0, 1.75, 0, .55, 1.5, .4), egg(0, 2.72, 0, .34, .42, .34), cyl(.38, 2.1, .1, .16, .9, rz=-25), cyl(-.42, 2.55, .1, .16, .9, rz=35)]),
    "container": ("Shipping container", "Scenery", "#7f6a5f", [box(0, 1.3, 0, 2.4, 2.6, 6)] + [box(s * 1.21, 1.3, -2.6 + i * .65, .04, 2.4, .12, tone=DARK) for s in (-1, 1) for i in range(9)]),
    "rubble": ("Rubble", "Scenery", "#8c8780", [box(.35 * i - .9, .15 + .1 * (i % 3), .3 * (i % 2) - .15, .5, .35, .45, rx=17 * i, ry=31 * i, rz=13 * i) for i in range(6)] + [cyl(.2, .6, 0, .05, 1.5, rz=40, tone=DARK)]),

    # buildings
    "house": ("House", "Buildings", "#a59a8a", [box(0, 1.6, 0, 6, 3.2, 5), wedge(0, 4.2, 0, 6.8, 2, 5.6, tone=DARK), box(0, 1.05, 2.52, .95, 2.1, .06, tone=WOOD), box(1.9, 1.7, 2.52, 1.1, 1.1, .06, tone=GLOW), box(-1.9, 1.7, 2.52, 1.1, 1.1, .06, tone=GLOW), box(1.8, 4.6, -1, .6, 1.8, .6)]),
    "hut": ("Hut or cabin", "Buildings", "#7f664d", [box(0, 1.1, 0, 3.4, 2.2, 3), wedge(0, 2.9, 0, 4.2, 1.5, 3.6, tone=DARK), box(0, .95, 1.52, .9, 1.9, .06, tone=WOOD)]),
    "shop": ("Shop front", "Buildings", "#938d86", [box(0, 2.8, 0, 6, 5.6, 5), box(.8, 1.3, 2.52, 3.6, 1.9, .06, tone=GLOW), box(-2.1, 1.1, 2.52, 1, 2.2, .06, tone=DARK), box(0, 2.6, 3, 5.8, .1, 1.1, rx=16, tone=LIGHT), box(0, 3.05, 2.55, 5, .55, .1, tone=DARK)] + windows(6, 3.6, 5.4, 2.52, 3, 1)),
    "flats": ("Apartment block", "Buildings", "#948a84", [box(0, 6, 0, 8, 12, 7), box(0, 12.1, 0, 8.3, .3, 7.3, tone=DARK), box(0, 1.2, 3.52, 1.4, 2.4, .06, tone=DARK)] + windows(7.4, 2.8, 11.6, 3.52, 4, 4)),
    "tower": ("Skyscraper", "Buildings", "#7f8c96", [box(0, 13, 0, 8, 26, 8), box(0, 27, 0, 5, 2.4, 5), cyl(0, 30, 0, .2, 4, tone=DARK)] + windows(7.6, 1, 25.5, 4.02, 4, 8)),
    "neontower": ("Neon tower", "Buildings", "#565d73", [box(0, 9, 0, 6, 18, 6), box(2.4, 8, 3.2, .7, 7, .4, tone=GLOW), box(-1, 4.2, 3.05, 3, 1, .12, tone=GLOW), cyl(0, 12, 0, 7, .3, 7, tone=DARK)] + windows(4, 9, 17, 3.02, 3, 4)),
    "saloon": ("Saloon", "Buildings", "#94775a", [box(0, 2.2, -.5, 7, 4.4, 5), box(0, 4.9, 2.05, 7.2, 1.6, .15), box(0, 4.9, 2.15, 4.6, .8, .06, tone=LIGHT), box(0, 2.75, 3, 7.4, .12, 2), box(0, .1, 3, 7.4, .2, 2, tone=WOOD), box(0, 1.2, 2.03, 1.3, 1.8, .06, tone=DARK), box(2.2, 1.6, 2.03, 1.2, 1.2, .06, tone=GLOW), box(-2.2, 1.6, 2.03, 1.2, 1.2, .06, tone=GLOW)] + [cyl(x, 1.45, 3.85, .14, 2.6, tone=WOOD) for x in (-3.4, -1.1, 1.1, 3.4)]),
    "castle": ("Castle", "Buildings", "#8d8f90", [box(0, 3, 0, 12, 6, 2), box(0, 1.8, 1.02, 2.6, 3.6, .1, tone=DARK)] + [q for s in (-1, 1) for q in (cyl(s * 6.4, 4.5, 0, 3.4, 9), cone(s * 6.4, 10.4, 0, 4.2, 3, tone=DARK), box(s * 6.4, 6, 1.7, .4, 1, .1, tone=GLOW))] + [box(-4.4 + i * 1.75, 6.4, .8, .9, .8, .4) for i in range(6)]),
    "temple": ("Temple hall", "Buildings", "#8a5f50", [box(0, .3, 0, 10, .6, 7, tone=LIGHT), box(0, 2.2, -.4, 8, 3.2, 5, tone=LIGHT), wedge(0, 4.8, 0, 7.4, 1.9, 11, ry=90, tone=DARK), box(0, 3.9, 0, 10.4, .2, 7.2, tone=DARK), box(0, 1.9, 2.13, 2.4, 2.6, .08, tone=WOOD)] + [cyl(x, 2.2, 2.9, .3, 3.3) for x in (-3.8, -1.4, 1.4, 3.8)]),
    "ruin": ("Ruined building", "Buildings", "#8c8780", [box(-2, 2.6, 0, 2.6, 5.2, .5), box(.6, 1.4, 0, 2.8, 2.8, .5), box(2.7, 2, 0, 1.6, 4, .5), box(-3.1, 1.5, -1.8, .5, 3, 3.4), box(-2, 3.6, .26, .9, 1.2, .06, tone=DARK), box(.4, 1.5, .26, .9, 1.2, .06, tone=DARK), box(.8, .2, 1, 1.3, .5, .8, rx=12, ry=30), box(2, .15, 1.4, .8, .4, .7, rz=15, ry=70)]),
    "windmill": ("Windmill or watchtower", "Buildings", "#a59a8a", [cone(0, 4, 0, 5, 12), cyl(0, 7, 0, 2.3, 1.8, tone=DARK), box(0, 7, 1.5, .5, 9, .1, rz=35, tone=LIGHT), box(0, 7, 1.5, 9, .5, .1, rz=35, tone=LIGHT)]),
}

# ---------------------------------------------------------------- whole places: key: (name, theme, ground colour, walls, things)
# wall: (x, z, turn, width, height, colour). thing: (item, x, z, turn, scale, y). The middle, about 2 m round, stays clear.


def room(w, d, h, colour, side=None):
    """A back wall and two side walls, round a floor that runs from -d/2 to d/2."""
    return [(0, -d / 2, 0, w, h, colour), (-w / 2, 0, 90, d, h, side or colour), (w / 2, 0, -90, d, h, side or colour)]


def _row(item, xs, z, turn=0, scale=1, y=0):
    return [(item, x, z, turn, scale, y) for x in xs]


SETS = {
    "living": ("Living room", "Everyday", "#b59d82", room(8, 7, 2.8, "#c9cfc6", "#bcc4bb"), [("sofa", 0, -2.4, 0), ("tv", -3.4, .3, 90), ("floorlamp", 1.6, -2.7), ("shelf", 3, -3.2), ("round", 2.6, .4, 0, .8), ("window", -2.3, -3.42), ("door", 3.92, 1.5, -90)]),
    "bedroom": ("Bedroom", "Everyday", "#a99682", room(6.5, 6, 2.7, "#c3c8d1", "#b6bcc7"), [("bed", 1.6, -1.8), ("wardrobe", -2.6, -2.6), ("window", -.6, -2.93), ("desk", -2.8, .2, 90), ("chair", -2.1, .2, -90), ("floorlamp", 2.85, -2.6), ("door", 3.2, 1.6, -90)]),
    "diner": ("Diner or bar", "Everyday", "#9c938c", room(10, 7, 3, "#b9b0a4", "#aca398"), [("bar", -1.6, -2.2), ("bar", 1.6, -2.2), *_row("stool", (-2.4, -1.2, 1.2, 2.4), -1.5), ("shelf", -1.5, -3.3), ("shelf", 1.5, -3.3), ("round", 3.7, .7), ("chair", 3.7, 1.6, 180), ("round", -3.7, .7), ("chair", -3.7, 1.6, 180), ("window", 4.93, 0, -90, 1.2)]),
    "office": ("Office", "Everyday", "#97a0a3", room(10, 8, 3, "#ccd3d4", "#bfc7c9"), [*[(k, x, z, 0, 1, y) for x in (-3, 0, 3) for k, z, y in (("desk", -2.6, 0), ("computer", -2.7, .76))], *_row("chair", (-3, 0, 3), -1.8, 180), *_row("window", (-3, 0, 3), -3.93, 0, 1.2), ("wardrobe", 4.5, 1, -90)]),
    "classroom": ("Classroom", "Everyday", "#b3a082", room(9, 9, 3.2, "#d0d3c4", "#c3c7b8"), [("tv", 0, -4.2, 0, 1.7), ("desk", 2.6, -3), *[(k, x, z + o, 180, 1) for x in (-3, 3) for z in (-1, 1) for k, o in (("desk", 0), ("chair", .7))], ("window", -4.42, 0, 90, 1.3), ("window", -4.42, -2.5, 90, 1.3)]),
    "hospital": ("Hospital room", "Everyday", "#b9c6c5", room(7, 6.5, 2.9, "#d8e0df", "#ccd6d5"), [("hospitalbed", 1.8, -1.9), ("hospitalbed", -1.9, -1.9), ("window", 0, -3.18, 0, 1.2), ("door", -3.42, 1.4, 90), ("chair", 3, -.4, -90), ("console", 0, -2.8, 0, .7)]),
    "street": ("City street", "Everyday", "#8b9092", [], [("shop", -7, -8), ("flats", 1, -9), ("shop", 9, -8), ("flats", -15, -9), ("tower", 5, -22), ("tower", -9, -24, 0, 1.2), ("lampost", -3, -4), ("lampost", 5, -4), ("car", 4, -2.9, 90), ("hydrant", -2, -4.4), ("traffic", 8, -3.8)]),
    "park": ("Park", "Everyday", "#8ca475", [], [("tree", -4, -4), ("tree", 4.6, -5, 40, 1.2), ("tree", -8, -8, 80, 1.3), ("tree", 9, -9, 20, 1.4), ("tree", 0, -11, 0, 1.3), ("bench", 1.8, -2.6), ("lampost", -1.8, -3), ("bush", 3.6, -2.8), ("bush", -5, -2.2), ("well", 5.5, -1)]),

    "alley": ("Dark alley", "Crime", "#70777a", [(-2.6, -3, 90, 14, 7, "#7d7370"), (2.6, -3, -90, 14, 7, "#746c6c"), (0, -10, 0, 5.2, 7, "#6b6566")], [("dumpster", -1.9, -3, 90), ("hydrant", 1.8, -2), ("crate", 2, -4.4, 20), ("crate", 1.9, -5.4, 0, .8), ("lampost", -2.3, -6.5, 0, .9), ("door", 2.55, -.6, -90), ("window", -2.55, -.4, 90, 1, 1.6), ("window", 2.55, -3, -90, 1, 2)]),
    "interview": ("Interrogation room", "Crime", "#7c8486", room(5, 5, 2.8, "#8e999b", "#838e90"), [("table", 0, -1.4), ("chair", 0, -2.1), ("window", 1.2, -2.43, 0, 1.2, -.2), ("door", -2.43, .6, 90)]),
    "warehouse": ("Warehouse", "Crime", "#8a8d8c", room(16, 14, 6, "#8f979a", "#848c8f"), [("container", -5.4, -3.4), ("container", 5.6, -4, 12), ("crate", -2.2, -4.6), ("crate", -1.3, -4.7, 15), ("crate", -1.8, -4.6, 5, 1, .8), ("barrel", 2.4, -4), ("barrel", 3.1, -4.2), ("ladder", 1, -6.4), ("van", 0, -5.4, 80)]),
    "harbour": ("Harbour dock", "Crime", "#6f8790", [], [("pier", 0, -1), ("lampost", -1.7, -3.2, 180), ("ship", 8.5, -10, 65), ("boat", 4, -2.6, 25), ("crate", -1.4, .9), ("barrel", 1.7, -4), ("container", -6.6, -7, 80), ("container", -6.6, -7.2, 84, 1, 2.6)]),
    "rooftop": ("City rooftop", "Crime", "#868d90", [(0, -5, 0, 14, .9, "#7c8588"), (-7, 0, 90, 10, .9, "#747d80"), (7, 0, -90, 10, .9, "#747d80")], [("tower", -9, -20, 0, .8, -9), ("tower", 1, -26, 0, 1, -8), ("neontower", 10, -18, 0, 1, -7), ("flats", -17, -14, 20, 1, -6), ("hut", -4.4, -3, 0, .75), ("well", 4.4, -3, 0, .9), ("moonball", 12, -45)]),

    "forest": ("Forest", "Fantasy", "#6f845e", [], [("pine", -3.6, -3), ("pine", 3.8, -3.6, 0, 1.2), ("pine", -6.6, -5.5, 0, 1.4), ("pine", 7, -6.5, 0, 1.5), ("pine", -1.4, -7, 0, 1.5), ("pine", 2.4, -9, 0, 1.7), ("pine", -9, -10, 0, 1.8), ("pine", 11, -10, 0, 1.7), ("tree", -5.6, -.4, 0, .9), ("rock", 2.6, -2), ("bush", -2.6, -1.8), ("bush", 4.8, -1), ("log", 1, -4.4, 15)]),
    "village": ("Village", "Fantasy", "#99906f", [], [("hut", -5.5, -5, 20, 1.2), ("house", 1, -9), ("hut", 7, -5.5, -25, 1.2), ("windmill", -12, -14, 15), ("well", 2.6, -2.6), ("fence", -3.6, -1.6, 15), ("wagon", 4.6, -1.6, 70, .8), ("tree", -9, -4), ("tree", 11, -8), ("barrel", -2.4, -3.8)]),
    "castlegate": ("Castle gate", "Fantasy", "#8e8b76", [], [("castle", 0, -10), ("torch", -2, -8.6, 0, 1.6, 1.6), ("torch", 2, -8.6, 0, 1.6, 1.6), ("tree", -10, -5), ("rock", 5, -3), ("signpost", -3.6, -2.6), ("mountain", 16, -40)]),
    "throneroom": ("Throne room", "Fantasy", "#84807b", room(12, 14, 6, "#94928d", "#898782"), [("stairs", 0, -4.6, 0, 1), ("throne", 0, -6.2, 0, 1.2, .9), *[("column", x, z, 0, 1.4) for x in (-3.8, 3.8) for z in (-5, -2, 1)], ("torch", -2, -6.6, 0, 1.4, 1.6), ("torch", 2, -6.6, 0, 1.4, 1.6)]),
    "dungeon": ("Dungeon or cave", "Fantasy", "#5f6262", room(8, 8, 3.4, "#6c7070", "#626666"), [("boulder", -3.6, -3.4, 0, .7), ("boulder", 3.6, -3, 60, .7), ("chest", 1.3, -2.8, -15), ("torch", -1.4, -3.7, 0, 1, 1.5), ("rope", 2.4, -1.6), ("coffin", -2.6, -1.2, 80), ("crystal", 2.9, -1.4)]),

    "frontier": ("Western town", "Western", "#b89b73", [], [("saloon", -6, -7, 20), ("saloon", 6, -8, -15), ("hut", 0, -13, 0, 1.6), ("wagon", 3.2, -3, 70), ("barrel", -2.6, -3), ("fence", -2, -2.2, 80, .7), ("horse", -3.6, -1.6, 60), ("cactus", 11, -4), ("mountain", -20, -45)]),
    "desert": ("Desert", "Western", "#cbb080", [], [("cactus", -3, -3), ("cactus", 4.6, -5, 60, 1.3), ("rock", 2.4, -2), ("boulder", -8, -9), ("boulder", 9, -12, 50, 1.4), ("mountain", 0, -45), ("mountain", -26, -42, 0, .8), ("deadtree", -5.4, -5, 0, .7)]),

    "bridge": ("Spaceship bridge", "Science fiction", "#69737b", room(9, 8, 3.2, "#7d8a94", "#727f89"), [("console", -2.4, -2.4, 20), ("console", 0, -2.8), ("console", 2.4, -2.4, -20), ("tv", 0, -3.9, 0, 2.6, .1), ("throne", 0, 2.2, 180, .8), ("pod", -3.9, .4, 90), ("pod", 3.9, .4, -90)]),
    "lab": ("Laboratory", "Science fiction", "#a9b5b9", room(9, 8, 3.2, "#c5d0d3", "#b8c4c8"), [("pod", -3, -3.2), ("pod", 0, -3.2), ("pod", 3, -3.2), ("console", -3.8, 0, 90), ("table", 2.8, -.6, 90), ("computer", 2.8, -.6, -90, 1, .76), ("bottle", 2.8, 0, 0, 1.4, .76)]),
    "planet": ("Alien planet", "Science fiction", "#a08a9a", [], [("crystal", -2.8, -2.6, 0, 1.3), ("crystal", 4, -4, 40, 2), ("crystal", -6, -7, 90, 3), ("boulder", 7, -8), ("rock", 2.2, -1.9), ("moonball", -12, -48, 0, 1.5), ("moonball", 14, -50, 0, .6, 6), ("mountain", 4, -46)]),
    "neoncity": ("Neon city", "Science fiction", "#5b6070", [], [("neontower", -7, -8), ("neontower", 1, -12, 0, 1.3), ("neontower", 8, -8), ("tower", -14, -20), ("tower", 14, -22), ("hover", 3.2, -2.6, 70), ("lampost", -3, -3.4), ("dumpster", -4.6, -3.6), ("neontower", -1, -28, 0, 2)]),

    "graveyard": ("Graveyard", "Horror", "#66705c", [], [("grave", -2.4, -2.4, 8), ("gravecross", -.9, -3.2), ("grave", .9, -2.8, -6), ("gravecross", 2.6, -2.4, 10), ("grave", -3.8, -4.6), ("grave", 2, -5), ("gravecross", 4.4, -4.6), ("deadtree", -5, -3), ("deadtree", 6, -7, 60, 1.3), ("fence", -4.5, -7.4), ("fence", -1.5, -7.4), ("fence", 1.5, -7.4), ("fence", 4.5, -7.4), ("temple", 0, -14, 0, .8), ("moonball", 9, -48)]),
    "haunted": ("Haunted house", "Horror", "#5f6458", [], [("house", 0, -9, 0, 1.5), ("deadtree", -5, -4), ("deadtree", 5.6, -5, 80, 1.2), ("fence", -3.4, -3.6), ("fence", 3.4, -3.6), ("gravecross", -2.4, -2.4), ("lampost", 2, -3.4), ("moonball", -11, -46)]),

    "dojo": ("Training hall", "Martial arts", "#b8996c", room(10, 9, 3.4, "#cfc4a8", "#c3b89c"), [*_row("column", (-4.7, -1.6, 1.6, 4.7), -4.3), ("staff", -3.4, -4.2), ("staff", -3, -4.2), ("sword", -2.4, -4.2, 0, 1, .8), ("lantern", 4, -3.4, 0, .8), ("window", 3.2, -4.43, 0, 1.3), ("window", -4.93, 0, 90, 1.5)]),
    "templeyard": ("Temple courtyard", "Martial arts", "#a39f8f", [], [("temple", 0, -9.5), ("lantern", -2.8, -3.2), ("lantern", 2.8, -3.2), ("tree", -6, -5), ("tree", 6.6, -5.6, 50, 1.2), ("stairs", 0, -5.6, 0, .4), ("mountain", -18, -45), ("mountain", 14, -48)]),
    "shrine": ("Shrine path", "Martial arts", "#8a927a", [], [("torii", 0, -3.2), ("torii", 0, -6.4), ("torii", 0, -9.6), ("lantern", -2.2, -2.2), ("lantern", 2.2, -2.2), ("pine", -5, -4), ("pine", 5, -5), ("pine", -6, -9, 0, 1.4), ("pine", 6.4, -10, 0, 1.4), ("temple", 0, -18)]),

    "beach": ("Beach", "Adventure", "#d2bf92", [], [("sea", 0, -24), ("palm", -4, -3), ("palm", 5.4, -4.6, 100, 1.1), ("boat", 2.6, -3, 60), ("rock", -2.2, -4), ("cloud", -6, -40), ("cloud", 12, -44, 0, 1.4)]),
    "jungle": ("Jungle ruins", "Adventure", "#687d54", [], [("arch", 0, -4.6), ("column", -3.2, -3.4), ("column", 3.4, -3, 0, .7), ("statue", 4.6, -5), ("palm", -5.4, -4), ("palm", 7, -7), ("tree", -7, -8, 0, 1.4), ("tree", 3, -10, 0, 1.5), ("bush", -2.3, -2.4), ("bush", 2.4, -2.2), ("rubble", -4, -1.6), ("grass", 1.9, -1.2)]),
    "snow": ("Snowfield", "Adventure", "#dfe7ea", [], [("pine", -4.4, -4), ("pine", 5, -5.6, 0, 1.3), ("pine", 8, -9, 0, 1.5), ("rock", 2.5, -2.4), ("tent", -2.8, -4.6, 25), ("campfire", 1.7, -2.6), ("mountain", -12, -40), ("mountain", 12, -44, 0, 1.2)]),
    "ship": ("Ship at sea", "Adventure", "#5f8294", [], [("deck", 0, 0), ("barrel", -2, -2), ("crate", 2, -2.2), ("cloud", -10, -44), ("cloud", 9, -46, 0, 1.5), ("rope", -2.2, -3.4), ("ship", 15, -30, 60)]),
    "wasteland": ("Ruined city", "After the end", "#98897a", [], [("ruin", -5, -6), ("ruin", 5.6, -8, -20, 1.2), ("ruin", 0, -14, 0, 1.6), ("rubble", -2.2, -2.8), ("rubble", 3, -3), ("car", 2.8, -4.6, 60), ("tower", -12, -26, 0, .9), ("deadtree", 7, -4), ("barrel", -3.4, -2), ("traffic", -1, -4.8)]),
    "camp": ("Night camp", "Adventure", "#75805f", [], [("campfire", 1.5, -1.6), ("tent", -2.8, -3.4, 30), ("tent", 3.4, -4, -30), ("log", 0, -2.8, 5), ("pine", -6, -6), ("pine", 6.6, -7, 0, 1.3), ("pine", 0, -9, 0, 1.5), ("backpack", -1.5, -2), ("moonball", -8, -46, 0, .8)]),
}
ITEMS["pier"] = ("Pier", "Scenery", "#8b7358", [box(0, -.035, 0, 4.4, .08, 9)] + [box(0, 0, -4 + i * .9, 4.4, .02, .05, tone=DARK) for i in range(10)] + [cyl(s * 2.1, .3, z, .3, .9, tone=WOOD) for s in (-1, 1) for z in (-4.2, -1.4, 1.4, 4.2)])
ITEMS["deck"] = ("Ship's deck", "Scenery", "#93775a", [box(0, -.025, -1, 6, .06, 13)] + [box(s * 3, .55, -1, .14, 1, 13) for s in (-1, 1)] + [cyl(0, 4, -4.4, .4, 8), box(0, 5.4, -4.1, 5.6, 4, .08, tone=LIGHT), box(0, .5, -7.4, 6, 1, .14)])
ITEMS["sea"] = ("Water", "Scenery", "#5f93a5", [box(0, .02, 0, 80, .04, 34)] + [box(((i * 7) % 11 - 5) * 3, .05, 15 - i * 2, 6, .03, .18, tone=LIGHT) for i in range(9)])

# ---------------------------------------------------------------- lights
# name, group, sky, light from above, light from below, their power, key colour, power, direction it comes from,
# fog starts, fog ends, words for the picture prompt, and maybe a second key [colour, power, direction]
LIGHTS = {
    "plain": ["Plain studio", "Plain", "#eef6f8", "#ffffff", "#9fb8c0", 2.1, "#ffffff", 2.4, [3, 6, 4], 20, 60, ""],
    "dawn": ["Dawn", "Time of day", "#f3c9c4", "#e6dcf5", "#b99fa0", 1.7, "#ffc7a6", 1.9, [6, 1.6, 2], 16, 55, "cool, pale dawn light, low sun, long shadows"],
    "morning": ["Morning", "Time of day", "#cfe9f7", "#f2f8ff", "#b9b39c", 1.9, "#fff0d2", 2.5, [5, 4, 3], 25, 80, "clear morning light from the side"],
    "noon": ["Noon", "Time of day", "#a9dcf5", "#f4faff", "#c9bfa4", 1.7, "#fffdf4", 3, [.8, 9, 1.2], 30, 90, "hard midday sun from straight above, short shadows"],
    "golden": ["Golden hour", "Time of day", "#f8d9a0", "#f3e6d6", "#b5946e", 1.7, "#ffd08a", 2.6, [-6, 2, 2.5], 20, 70, "warm golden hour light, long shadows"],
    "sunset": ["Sunset", "Time of day", "#ef9a6b", "#ead0dd", "#a57f80", 1.7, "#ffb27a", 2.4, [-6, 1.1, -1.5], 16, 60, "deep orange sunset, low light, long shadows"],
    "dusk": ["Dusk", "Time of day", "#7f86b8", "#cdd2f5", "#8d86a6", 1.8, "#e3c6e6", 1, [-4, 3, 3], 14, 50, "blue dusk after sunset, soft light"],
    "moon": ["Moonlight", "Time of day", "#26365a", "#b9c9ee", "#5f6c90", 1.65, "#d3e2ff", 1.8, [-3, 6, 2], 12, 45, "night, cool blue moonlight"],
    "night": ["Dark night", "Time of day", "#11182b", "#a3b0d6", "#525a7c", 1.4, "#c6d4fb", 1.1, [3, 5, -3], 9, 30, "dark night, very low light"],
    "overcast": ["Overcast", "Weather", "#cdd5d9", "#f4f7f9", "#c3c9cb", 2.6, "#ffffff", .6, [1, 8, 2], 16, 55, "flat grey overcast light, no hard shadows"],
    "storm": ["Storm", "Weather", "#6f7f88", "#d3dfe4", "#828f92", 1.7, "#eaf6ff", 1.2, [-4, 7, -2], 10, 35, "dark storm light, heavy clouds"],
    "fog": ["Fog", "Weather", "#d6dddd", "#f3f6f6", "#cdd3d2", 2.6, "#ffffff", .4, [1, 8, 2], 4, 17, "thick fog, the distance fades out"],
    "lamp": ["Warm lamp", "Indoors", "#6b4f3a", "#f4dfca", "#a98d74", 1.4, "#ffd9a3", 2.3, [1.5, 3.2, 2.2], 12, 40, "warm lamp light in a dim room"],
    "office": ["Bright room", "Indoors", "#e3e9e6", "#f8fbf8", "#cfd4cf", 2.5, "#fbfff8", 1.5, [.5, 8, 1], 25, 80, "even white ceiling light"],
    "fire": ["Firelight", "Indoors", "#2b1a16", "#e2bfae", "#96705c", 1.15, "#ffbd80", 2.3, [.6, .7, 3], 9, 30, "flickering firelight from low down"],
    "neon": ["Neon", "Mood", "#251c44", "#d6c3f2", "#7f86b8", 1.3, "#ffc0ec", 1.7, [-5, 2.5, 2], 10, 36, "night neon, pink from one side and cyan from the other", ["#a8ecff", 1.3, [5, 2, -1]]],
    "spot": ["Spotlight", "Mood", "#15181b", "#c9cfd4", "#6e7478", .95, "#ffffff", 3.4, [.4, 9, 2.4], 9, 30, "one hard spotlight from above, dark around it"],
    "under": ["Lit from below", "Mood", "#1d2b26", "#bccfc4", "#93a99b", 1.15, "#dcffe8", 2.1, [.8, -3, 3.2], 9, 30, "eerie light from below, dark background"],
    "back": ["Backlight", "Mood", "#f6e6c8", "#e9e4de", "#aaa49c", 1.5, "#fff3d8", 3, [1.5, 3.2, -6], 16, 50, "strong light from behind, faces in shade"],
}

# ---------------------------------------------------------------- colours
# Twelve is the measured limit: with these, every pair stays at least 16 apart (CIEDE2000, where about 2 is just
# visible) in every light above, lit side against lit side and shade against shade. The best set of 16 found drops
# to 13, 24 to 10 and 48 to 7. The first six are the furthest apart. palette_gap() does the sum; a test holds it.
COLOURS = [["#ff6700", "orange"], ["#00c5ff", "sky blue"], ["#ff00a7", "hot pink"], ["#00784d", "green"], ["#7dff0e", "lime"], ["#001c59", "navy"],
           ["#ffd000", "yellow"], ["#710000", "dark red"], ["#ffd4e7", "pale pink"], ["#0000ff", "blue"], ["#00ffdf", "aqua"], ["#785d09", "olive brown"]]

KIT = {"tones": TONES,
       "poses": {k: [n, {f: list(v) if isinstance(v, tuple) else v for f, v in p.items()}] for k, (n, p) in POSES.items()},
       "items": {k: [n, g, c, [[round(v, 4) if isinstance(v, float) else v for v in q] for q in ps]] for k, (n, g, c, ps) in ITEMS.items()},
       "sets": {k: [n, g, c, [list(w) for w in ws], [list(t) + [0, 1, 0][len(t) - 3:] for t in ts]] for k, (n, g, c, ws, ts) in SETS.items()},
       "lights": LIGHTS, "colours": COLOURS}


def _lin(v):
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def linear(hexcode):
    return [_lin(int(hexcode[i:i + 2], 16) / 255) for i in (1, 3, 5)]


def light_on(light):
    """How much red, green and blue lands on a surface in shade, and on one facing the key light."""
    v = LIGHTS[light]
    shade = [(a + b) / 2 * v[5] / 3.14159 for a, b in zip(linear(v[3]), linear(v[4]))]
    out = [shade, [s + k * v[7] * .75 / 3.14159 for s, k in zip(shade, linear(v[6]))]]
    if len(v) > 12:
        out.append([s + k * v[12][1] * .6 / 3.14159 for s, k in zip(shade, linear(v[12][0]))])
    return out


def _lab(rgb):
    m = ((.4124564, .3575761, .1804375, .95047), (.2126729, .7151522, .072175, 1), (.0193339, .119192, .9503041, 1.08883))
    f = [(lambda t: t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116)(sum(a * b for a, b in zip(r, rgb)) / r[3]) for r in m]
    return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


def difference(p, q):
    """CIEDE2000 between two linear RGB colours."""
    from math import atan2, cos, degrees, exp, hypot, radians, sin, sqrt
    (l1, a1, b1), (l2, a2, b2) = _lab(p), _lab(q)
    c = (hypot(a1, b1) + hypot(a2, b2)) / 2
    g = 1.5 - .5 * sqrt(c ** 7 / (c ** 7 + 25 ** 7))
    a1, a2 = a1 * g, a2 * g
    c1, c2, h1, h2 = hypot(a1, b1), hypot(a2, b2), degrees(atan2(b1, a1)) % 360, degrees(atan2(b2, a2)) % 360
    dh = 0 if c1 * c2 == 0 else (h2 - h1 + 180) % 360 - 180
    h = (h1 + h2) / 2 if abs(h1 - h2) <= 180 else (h1 + h2 + 360) / 2 % 360
    lm, cm, big = (l1 + l2) / 2, (c1 + c2) / 2, 2 * sqrt(c1 * c2) * sin(radians(dh / 2))
    t = 1 - .17 * cos(radians(h - 30)) + .24 * cos(radians(2 * h)) + .32 * cos(radians(3 * h + 6)) - .2 * cos(radians(4 * h - 63))
    sl, sc, sh = 1 + .015 * (lm - 50) ** 2 / sqrt(20 + (lm - 50) ** 2), 1 + .045 * cm, 1 + .015 * cm * t
    rt = -2 * sqrt(cm ** 7 / (cm ** 7 + 25 ** 7)) * sin(radians(60 * exp(-((h - 275) / 25) ** 2)))
    return sqrt(((l2 - l1) / sl) ** 2 + ((c2 - c1) / sc) ** 2 + (big / sh) ** 2 + rt * (c2 - c1) / sc * big / sh)


def palette_gap(hexes):
    """The closest any two of these colours come to each other, and where: (gap, light, colour, colour)."""
    best = (999, "", "", "")
    for name in LIGHTS:
        for land in light_on(name):
            seen = [[min(1, a * b) for a, b in zip(linear(h), land)] for h in hexes]
            for i in range(len(hexes)):
                for j in range(i):
                    best = min(best, (difference(seen[i], seen[j]), name, hexes[j], hexes[i]))
    return best
