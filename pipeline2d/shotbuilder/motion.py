"""Frames, keys and easing.

Any value in a shot file is either a constant (`0.4`, `[1530, 900]`) or a list of keys
`[[frame, value, ease], ...]`. `ease` says how the value travels INTO that key.
A frame is a number counted from the start of the shot, or the name of a mark in film.json
("punch", "punch+2", "end-6"), so moving a mark re-times everything tied to it.
"""
import difflib
import math
import re


class ShotError(Exception):
    """A mistake in a shot or film file, worded so the person or agent can fix it."""


def known(d, allowed, where):
    """Refuse misspelt fields: a silently ignored field is the hardest mistake to find."""
    if not isinstance(d, dict):
        raise ShotError(f"{where}: expected {{...}}, got {d!r}")
    for k in d:
        if k not in allowed and not k.startswith("_"):
            near = difflib.get_close_matches(k, allowed, 1)
            hint = f' Did you mean "{near[0]}"?' if near else f" Known: {', '.join(sorted(allowed))}."
            raise ShotError(f'{where}: unknown field "{k}".{hint}')
    return d


def _back(t, s=1.9):
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2


def _spring(t):
    return 1 - math.exp(-5.5 * t) * math.cos(11 * t) * (1 - t)


EASE = {
    "line": lambda t: t,
    "smooth": lambda t: t * t * (3 - 2 * t),
    "in": lambda t: t ** 2.2,
    "out": lambda t: 1 - (1 - t) ** 2.2,
    "slam": lambda t: t ** 4.5,              # hangs, then falls into the key: a strike
    "snap": lambda t: 1 - (1 - t) ** 4.5,    # leaves at once, settles into the key
    "back": _back,                           # runs past the key and comes back
    "spring": _spring,                       # wobbles before it rests
    "hold": lambda t: 0.0 if t < 1 else 1.0,
}


class Clock:
    """Turns frame names into frames counted from the start of the shot."""

    def __init__(self, start=0, length=1, marks=None):
        self.start, self.length, self.marks = start, length, marks or {}

    def f(self, token, where="frame"):
        if isinstance(token, bool) or token is None:
            raise ShotError(f"{where}: {token!r} is not a frame")
        if isinstance(token, (int, float)):
            return token
        m = re.fullmatch(r"\s*([A-Za-z][\w ]*?)\s*(?:([+-])\s*(\d+(?:\.\d+)?))?\s*", str(token))
        if not m:
            raise ShotError(f"{where}: can't read the frame {token!r}")
        name, sign, n = m.groups()
        if name == "end":
            base = self.length - 1
        elif name in self.marks:
            base = self.marks[name] - self.start
        else:
            near = difflib.get_close_matches(name, list(self.marks) + ["end"], 1)
            raise ShotError(f'{where}: no mark called "{name}" in film.json.' + (f' Did you mean "{near[0]}"?' if near else ""))
        return base + (float(n) * (1 if sign == "+" else -1) if n else 0)

    def span(self, pair, where="frames"):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ShotError(f"{where}: expected [first frame, last frame], got {pair!r}")
        return self.f(pair[0], where), self.f(pair[1], where)


def is_keys(v):
    return isinstance(v, (list, tuple)) and len(v) > 0 and isinstance(v[0], (list, tuple))


class Track:
    """A value over time."""

    def __init__(self, spec, clock, where="value", size=None):
        keys = []
        for i, k in enumerate(spec if is_keys(spec) else [[0, spec]]):
            w = f"{where} key {i + 1}"
            if not isinstance(k, (list, tuple)) or not 2 <= len(k) <= 3:
                raise ShotError(f"{w}: expected [frame, value] or [frame, value, ease], got {k!r}")
            v = tuple(k[1]) if isinstance(k[1], (list, tuple)) else (k[1],)
            if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in v):
                raise ShotError(f"{w}: {k[1]!r} is not a number")
            if size and len(v) != size:
                raise ShotError(f"{w}: expected {size} number{'s' if size > 1 else ''}, got {k[1]!r}")
            e = k[2] if len(k) == 3 else "smooth"
            if e not in EASE:
                raise ShotError(f'{w}: no ease called "{e}". Use one of: {", ".join(EASE)}')
            keys.append((clock.f(k[0], w), v, e))
        for a, b in zip(keys, keys[1:]):
            if b[0] < a[0]:
                raise ShotError(f"{where}: keys are out of order ({a[0]} comes before {b[0]})")
            if len(a[1]) != len(b[1]):
                raise ShotError(f"{where}: every key needs the same number of values")
        self.keys = keys
        self.still = len(keys) == 1

    def all(self, t):
        k = self.keys
        if t <= k[0][0]:
            return k[0][1]
        for a, b in zip(k, k[1:]):
            if t < b[0]:
                u = EASE[b[2]]((t - a[0]) / (b[0] - a[0]))
                return tuple(p + (q - p) * u for p, q in zip(a[1], b[1]))
        return k[-1][1]

    def __call__(self, t):
        return self.all(t)[0]


def mouth_chart(line, fps, start, length, step=2):
    """[[frame, "half" | "open" | None], ...] for one spoken line, from its word times (words.json)."""
    vowels = re.compile(r"[aeiouy]+", re.I)
    chart = {}
    for w in line["words"]:
        a, b = w["start"] * fps - start, w["end"] * fps - start
        n = max(1, len(vowels.findall(w["w"])))
        for k in range(n):
            s, e = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
            f = int(round(s / step)) * step
            last = max(f + step, int(round(e / step)) * step)
            chart[f] = "half"
            if last - f > step:
                chart[f + step] = "open"
                chart[last - step] = "half" if last - f > 2 * step else "open"
            else:
                chart[f] = "open"
            chart.setdefault(last, None)
    out, prev = [], object()
    for f in sorted(chart):
        if f < length and chart[f] != prev:
            out.append([f, chart[f]])
            prev = chart[f]
    return out
