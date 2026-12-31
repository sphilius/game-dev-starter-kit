"""Read and check a shot list (format "shotlist/1"), and turn it into other tools' files."""

import json
import math
import re

from . import kit
from . import stage as st

KINDS = ("say", "think", "shout", "caption", "sound")
WIDTHS = ("full", "half", "third")
SIZE_WORDS = {"wide": "wide shot", "full": "full figure", "medium": "medium shot", "close": "close-up",
              "extreme": "extreme close-up", "shoulder": "over the shoulder"}
ANGLE_WORDS = {"eye": "eye level", "low": "from below", "high": "from above", "top": "straight down",
               "dutch": "tilted camera"}


# The app's formats that become films. Any other format makes an upright film unless --size says otherwise.
FILM_SIZES = {"short": "1080x1920", "film": "1920x1080", "wide": "1920x1080"}
SHAPES = {"21:9": 21 / 9, "16:9": 16 / 9, "3:2": 1.5, "4:3": 4 / 3, "5:4": 1.25, "1:1": 1, "4:5": .8, "3:4": .75, "2:3": 2 / 3, "9:16": 9 / 16}
SAFE = "Keep faces and the main action in the upper middle: the app covers the bottom quarter and the right edge."


class ShotListError(ValueError):
    """The shot list can't be used; the message says where and why."""


def load(path):
    with open(path, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except ValueError as exc:
            raise ShotListError(f"{path} is not valid JSON: {exc}") from exc
    return clean(data)


def _number(value, where, low, high, default):
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ShotListError(f"{where}: a number from {low} to {high}")
    return value


def _choice(value, where, options, default):
    if value is None:
        return default
    if value not in options:
        raise ShotListError(f"{where}: '{value}' is not one of {', '.join(options)}")
    return value


def _text(value, where):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ShotListError(f"{where}: must be text")
    return value.strip()


def _objects(value, where):
    if not isinstance(value, list) or any(not isinstance(v, dict) for v in value):
        raise ShotListError(f"{where}: must be a list of objects")
    return value


def clean(data):
    """A complete copy with defaults filled in. Shots without a stage get the default blocking."""
    if not isinstance(data, dict) or not isinstance(data.get("shots"), list) or not data["shots"]:
        raise ShotListError('a shot list is an object with a non-empty "shots" list')
    if data.get("format", "shotlist/1") != "shotlist/1":
        raise ShotListError(f"format '{data['format']}' is not known; this reads shotlist/1")
    cast, seen = [], set()
    for i, c in enumerate(_objects(data.get("cast") or [], "cast")):
        name = _text(c.get("name"), f"cast[{i}].name")
        cid = _text(c.get("id"), f"cast[{i}].id") or re.sub(r"\W+", "-", name.lower()).strip("-")
        if not cid or cid in seen:
            raise ShotListError(f"cast[{i}]: needs an id or name nobody else has")
        colour = c.get("colour") or "#37a6c4"
        if not isinstance(colour, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
            raise ShotListError(f"cast[{i}].colour: write it as #rrggbb")
        seen.add(cid)
        cast.append({"id": cid, "name": name or cid, "look": _text(c.get("look"), f"cast[{i}].look"), "colour": colour})
    by_name = {c["name"].lower(): c["id"] for c in cast}

    def person(value, where):
        value = _text(value, where)
        found = value if value in seen else by_name.get(value.lower())
        if value and not found:
            raise ShotListError(f"{where}: '{value}' is not in the cast")
        return found or ""

    shots, ids = [], set()
    for i, s in enumerate(_objects(data["shots"], "shots")):
        w = f"shots[{i}]"
        sid = _text(s.get("id"), w + ".id") or f"s{i + 1:02}"
        if not re.fullmatch(r"[\w-]{1,40}", sid) or sid in ids:
            raise ShotListError(f"{w}.id: '{sid}' is used twice or has more than letters, digits, - and _")
        ids.add(sid)
        who = s.get("who") or []
        if not isinstance(who, list):
            raise ShotListError(f"{w}.who: must be a list of cast ids or names")
        size = _choice(s.get("size"), w + ".size", st.SIZES, "medium")
        shot = {
            "id": sid, "size": size, "angle": _choice(s.get("angle"), w + ".angle", st.ANGLES, "eye"),
            "width": _choice(s.get("width"), w + ".width", WIDTHS, "full" if size == "wide" else "half"),
            "seconds": _number(s.get("seconds"), w + ".seconds", .25, 120, 3),
            "aspect": _number(s.get("aspect"), w + ".aspect", .1, 10, 1.5),
            "who": [person(p, f"{w}.who") for p in who], "action": _text(s.get("action"), w + ".action"),
            "note": _text(s.get("note"), w + ".note"), "approved": s.get("approved") is True,
            "lines": [{**ln, "who": person(ln.get("who"), f"{w}.lines[{j}].who"), "text": _text(ln.get("text"), f"{w}.lines[{j}].text"),
                       "kind": _choice(ln.get("kind"), f"{w}.lines[{j}].kind", KINDS, "say")}
                      for j, ln in enumerate(_objects(s.get("lines") or [], w + ".lines"))]}
        shot["stage"] = _stage(s["stage"], w + ".stage") if s.get("stage") else st.default_stage(shot, shot["aspect"])
        shot["scene"] = _scene(s.get("scene") or {"set": s.get("place"), "light": s.get("light")}, w + ".scene")
        shots.append(shot)
    return {"title": _text(data.get("title"), "title") or "Untitled", "style": _text(data.get("style"), "style"),
            "page": data["page"] if isinstance(data.get("page"), dict) else {}, "cast": cast, "shots": shots}


def _colour(value, where):
    value = _text(value, where)
    if value and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ShotListError(f"{where}: write it as #rrggbb")
    return value


def _scene(s, w):
    """The place and the light. "set" is a place from kit.py, or nothing for an empty floor."""
    if not isinstance(s, dict):
        raise ShotListError(f"{w}: must be an object")
    return {"set": _choice(s.get("set") or None, w + ".set", tuple(kit.SETS), ""), "bare": s.get("bare") is True,
            "light": _choice(s.get("light") or None, w + ".light", tuple(kit.LIGHTS), "plain"),
            **{k: _number(s.get(k), f"{w}.{k}", -lim, lim, 0) for k, lim in (("x", 50), ("z", 50), ("turn", 3600))}}


def _stage(s, w):
    if not isinstance(s, dict) or not isinstance(s.get("cam"), dict):
        raise ShotListError(f'{w}: needs a "cam"')
    cam = {k: _number(s["cam"].get(k), f"{w}.cam.{k}", lo, hi, d) for k, lo, hi, d in (
        ("x", -50, 50, 0), ("y", -5, 50, 1), ("z", -50, 50, 0), ("az", -3600, 3600, 0), ("el", -85, 85, 2),
        ("dist", .2, 60, 4), ("lens", 12, 200, 35), ("roll", -90, 90, 0))}
    figs = [{"who": _text(f.get("who"), f"{w}.figs[{i}].who"),
             "colour": _colour(f.get("colour"), f"{w}.figs[{i}].colour"),
             "pose": _choice(f.get("pose"), f"{w}.figs[{i}].pose", tuple(st.POSES), "stand"),
             **{k: _number(f.get(k), f"{w}.figs[{i}].{k}", lo, hi, d) for k, lo, hi, d in (
                 ("x", -50, 50, 0), ("z", -50, 50, 0), ("turn", -3600, 3600, 0), ("scale", .3, 3, 1), ("y", 0, 30, 0))}}
            for i, f in enumerate(_objects(s.get("figs") or [], w + ".figs"))]
    boxes = [{"colour": _colour(b.get("colour"), f"{w}.boxes[{i}].colour"), **{k: _number(b.get(k), f"{w}.boxes[{i}].{k}", lo, hi, d) for k, lo, hi, d in (
        ("x", -50, 50, 0), ("z", -50, 50, 0), ("turn", -3600, 3600, 0), ("w", .05, 30, 1), ("h", .05, 30, 1), ("d", .05, 30, 1))}}
        for i, b in enumerate(_objects(s.get("boxes") or [], w + ".boxes"))]
    items = [{"kind": _choice(o.get("kind") or "", f"{w}.items[{i}].kind", tuple(kit.ITEMS), ""),
              "colour": _colour(o.get("colour"), f"{w}.items[{i}].colour"),
              **{k: _number(o.get(k), f"{w}.items[{i}].{k}", lo, hi, d) for k, lo, hi, d in (
                  ("x", -60, 60, 0), ("z", -60, 60, 0), ("y", -10, 30, 0), ("turn", -3600, 3600, 0), ("tilt", -180, 180, 0), ("scale", .05, 8, 1))}}
             for i, o in enumerate(_objects(s.get("items") or [], w + ".items"))]
    return {"cam": cam, "figs": figs, "boxes": boxes, "items": items}


def warnings(book):
    """Things a person should look at. None of them stops anything."""
    out, shots = [], book["shots"]
    used = {p for s in shots for p in in_picture(s)}
    for c in book["cast"]:
        if c["id"] in used and not c["look"]:
            out.append(f"{c['name']} has no look, so every picture will draw them differently")
    for i, s in enumerate(shots):
        words = sum(len(ln["text"].split()) for ln in s["lines"] if ln["kind"] != "sound")
        if words > 35:
            out.append(f"{s['id']} has {words} words, which crowds one panel")
        if words / 2.7 > s["seconds"] + .5:
            out.append(f"{s['id']} lasts {s['seconds']:g} s but its words take about {words / 2.7:.1f} s to say")
        if i > 1 and all((q["size"], q["angle"]) == (s["size"], s["angle"]) for q in shots[i - 2:i]):
            out.append(f"{shots[i - 2]['id']}, {shots[i - 1]['id']} and {s['id']} all use the same size and angle")
    return out


def frames(book, fps):
    """(first frame, frame after the last) for each shot."""
    out, start = [], 0
    for s in book["shots"]:
        end = start + max(1, round(s["seconds"] * fps))
        out.append((start, end))
        start = end
    return out


def film_file(book, size=None, fps=24):
    size = size or FILM_SIZES.get(book.get("page", {}).get("format"), "1080x1920")
    m = re.fullmatch(r"(\d+)x(\d+)", size)
    if not m or any(int(v) % 2 or int(v) < 16 for v in m.groups()):
        raise ShotListError("size: write it as 1080x1920, even numbers")
    if not 1 <= fps <= 120:
        raise ShotListError("fps: from 1 to 120")
    spans = frames(book, fps)
    return {"name": book["title"], "size": [int(v) for v in m.groups()], "fps": fps, "art": ["paintings"],
            "stand_in": "blockout.mp4",
            "shots": [{"file": f"shots/{i + 1:02}-{s['id']}.json", "start": a, "title": s["action"][:70] or s["id"],
                       "sees": s["action"]} for i, (s, (a, _)) in enumerate(zip(book["shots"], spans))],
            "end": spans[-1][1]}


def in_picture(shot):
    """Cast ids to describe: everyone listed, and everyone standing on the stage."""
    return list(dict.fromkeys(p for p in [*shot["who"], *(f["who"] for f in shot["stage"]["figs"])] if p))


def colour_name(hexcode):
    return next((n for h, n in kit.COLOURS if h == hexcode), hexcode)


def scene_words(shot):
    """The place, the light and what the placeholders stand for, as lines of a picture prompt."""
    scene, out, seen = shot["scene"], [], {}
    if scene["set"]:
        out.append(f"Setting: {kit.SETS[scene['set']][0].lower()}")
    if kit.LIGHTS[scene["light"]][11]:
        out.append(f"Light: {kit.LIGHTS[scene['light']][11]}")
    for o in shot["stage"]["items"]:
        name = (colour_name(o["colour"]) + " " if o["colour"] else "") + kit.ITEMS[o["kind"]][0].lower()
        seen[name] = seen.get(name, 0) + 1
    if seen:
        out.append("Also in the picture: " + ", ".join(f"{k} x{n}" if n > 1 else k for k, n in seen.items()))
    return out


def shape_words(aspect):
    """The nearest usual picture shape, for tools that ask for one."""
    name = min(SHAPES, key=lambda k: round(abs(math.log(SHAPES[k] / aspect)), 9))
    return f"Shape: {name}, {'wide' if SHAPES[name] > 1 else 'upright' if SHAPES[name] < 1 else 'square'}"


def prompts(book):
    cast = {c["id"]: c for c in book["cast"]}
    out = [f"# {book['title']}: picture prompts", ""]
    for i, s in enumerate(book["shots"]):
        people = [cast[p] for p in in_picture(s) if p in cast]
        staged = {f["who"] for f in s["stage"]["figs"]}
        placed = [c for c in people if c["id"] in staged]
        out += [f"## {i + 1}. {s['id']}", "", "```text",
                f"{SIZE_WORDS[s['size']]}, {ANGLE_WORDS[s['angle']]}. {s['action']}", shape_words(s["aspect"])]
        out += [SAFE] if book["page"].get("format") == "short" else []
        out += [f"Style: {book['style']}"] if book["style"] else []
        out += [f"{c['name']}: {c['look'] or 'no description yet'}" for c in people]
        out += scene_words(s)
        out += [s["note"]] if s["note"] else []
        if placed:
            out.append("If a blocking picture is attached, copy its camera, framing and body positions exactly; "
                       + ", ".join(f"the {colour_name(c['colour'])} mannequin is {c['name']}" for c in placed) + ".")
        out += ["No text, letters, speech balloons, borders or watermark.", "```", ""]
    return "\n".join(out)
