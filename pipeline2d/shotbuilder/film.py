"""The film file: which shots, in what order, on which frames, with what sound."""
import difflib
from pathlib import Path

from .art import Library, is_file
from .motion import Clock, ShotError, known
from .shot import Shot, load

FILM = {"name", "note", "size", "fps", "art", "sound", "words", "marks", "shots", "end", "stand_in", "grade", "rules", "cache"}
ENTRY = {"file", "start", "title", "sees", "stand_in", "id", "owner", "note"}
RULES = {"min_shot_frames": 6, "max_still_seconds": .8, "max_enlarge": 1.7}


class Film:
    def __init__(self, path, cache=None):
        self.path = Path(path).resolve()
        self.dir = self.path.parent
        s = self.spec = known(load(self.path), FILM, self.path.name)
        self.size, self.fps = tuple(s.get("size", [1080, 1920])), s.get("fps", 24)
        if self.size[0] % 2 or self.size[1] % 2:
            raise ShotError(f"{self.path.name}: the picture size must be even numbers")
        art = s.get("art", "art")
        self.lib = Library([self.dir / a for a in (art if isinstance(art, list) else [art])], cache or self.dir / s.get("cache", ".cache"))
        self.marks = s.get("marks", {})
        self.rules = {**RULES, **known(s.get("rules", {}), set(RULES), f"{self.path.name} rules")}
        w = s.get("words")
        self.words = load(self.dir / w) if w and is_file(self.dir / w) else []
        E = s.get("shots") or []
        if not E:
            raise ShotError(f'{self.path.name}: "shots" is empty')
        self.shots = []
        for k, e in enumerate(E):
            known(e, ENTRY, f"{self.path.name}, shot {k + 1}")
            if "start" not in e:
                raise ShotError(f'{self.path.name}, shot {k + 1}: needs "start"')
        starts = [e["start"] for e in E] + [s.get("end")]
        if starts[-1] is None:
            raise ShotError(f'{self.path.name}: needs "end", the frame after the last one')
        for a, b, e in zip(starts, starts[1:], E):
            if b <= a:
                raise ShotError(f'{self.path.name}: shot {e.get("id") or e.get("file")} starts at {a} but the next one starts at {b}')
        self.entries = [{**e, "id": e.get("id") or Path(e.get("file", f"shot-{k + 1}")).stem, "length": starts[k + 1] - starts[k]} for k, e in enumerate(E)]
        self.end = starts[-1]
        ids = [e["id"] for e in self.entries]
        if len(set(ids)) < len(ids):
            raise ShotError(f"{self.path.name}: two shots share a name")

    def entry(self, name):
        for e in self.entries:
            if name == e["id"] or str(name) == e["id"].split("-")[0].lstrip("0"):
                return e
        ids = [e["id"] for e in self.entries]
        near = difflib.get_close_matches(str(name), ids, 1)
        raise ShotError(f'No shot "{name}".' + (f' Did you mean "{near[0]}"?' if near else f" Shots: {', '.join(ids)}"))

    def stand_in(self, e):
        """The clip that plays while a shot isn't finished: [file, its frame for film frame 0], or None."""
        v = e.get("stand_in", self.spec.get("stand_in"))
        if not v:
            return None
        return v if isinstance(v, list) else [v, 0]

    def shot(self, name, real=False):
        """A shot ready to draw. Falls back to the stand-in while any painting or the file is missing."""
        e = name if isinstance(name, dict) else self.entry(name)
        clock = Clock(e["start"], e["length"], self.marks)
        make = lambda spec: Shot(spec, self.lib, self.size, clock, self.fps, self.words, e["id"])
        f = self.dir / e["file"] if e.get("file") else None
        if f and is_file(f):
            s = make(load(f))
            s.spec.setdefault("sees", e.get("sees", ""))
            s.missing = sorted({m for r in self.needs(s) for m in self.lib.missing(r)})
            s.draft = bool(s.missing)
            if real or not s.missing or s.spec.get("stand_in") is False:
                return s
        else:
            s = None
        v = self.stand_in(e)
        if v and self.lib.find(v[0]):
            t = make({"title": e.get("title", ""), "space": list(self.size), "camera": {"blur": 0},
                      "layers": [{"clip": v[0], "take": {"from": v[1] + e["start"]}, "fit": list(self.size), "sharpen": 0}]})
        elif s is not None:
            return s
        else:
            t = make({"title": e.get("title", ""), "sees": e.get("sees", ""), "space": list(self.size), "layers": [{"art": e.get("title") or e["id"]}]})
        t.trim = [v[0], v[1] + e["start"]] if v and self.lib.find(v[0]) else None
        t.missing, t.draft = s.missing if s else [e.get("file") or f"{e['id']}.json"], True
        return t

    def pick(self, names):
        """["1..4", "F09"] -> entries, in film order. No names means the whole film."""
        out = set()
        ids = [e["id"] for e in self.entries]
        for n in names or []:
            ends = [ids.index(self.entry(x)["id"]) for x in str(n).split("..", 1)]
            if ends[0] > ends[-1]:
                raise ShotError(f'"{n}": the first shot comes after the last one')
            out.update(range(ends[0], ends[-1] + 1))
        return [e for k, e in enumerate(self.entries) if not names or k in out]

    @staticmethod
    def needs(shot):
        return [r for L in shot.layers for r in L.recipes()]
