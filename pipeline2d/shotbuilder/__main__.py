"""shotbuilder: paintings in, finished shots out. Run `python -m shotbuilder -h`."""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

from .film import Film
from .motion import ShotError
from .render import build, phone
from .rig import between


def frames_of(text, clock):
    out = []
    for p in str(text).split(","):
        p = p.strip()
        out.append(int(clock.f(int(p) if p.lstrip("-").isdigit() else p)))
    return out


def target(out, name):
    """--out may be a folder, or a file when it ends in a picture type."""
    p = Path(out or ".")
    p = p if p.suffix.lower() in (".jpg", ".png") else p / name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def label(i, text):
    k = i.shape[1] / 400
    cv2.rectangle(i, (0, 0), (int(12 * k + 11.5 * k * len(text)), int(30 * k)), (20, 12, 14), -1)
    cv2.putText(i, text, (int(7 * k), int(21 * k)), 0, .58 * k, (225, 237, 244), max(1, round(1.4 * k)), cv2.LINE_AA)
    return i


def cmd_check(film, a):
    """Read everything, draw nothing: finds mistakes, missing paintings and broken rules in seconds."""
    bad, warn, wait = [], [], []
    pick = film.pick(a.shots)
    for e in pick:
        try:
            s = film.shot(e, real=True)
            if e["length"] < film.rules["min_shot_frames"]:
                warn.append(f"{e['id']}: only {e['length']} frames, the rule is {film.rules['min_shot_frames']} or more")
            miss = getattr(s, "missing", [])
            if miss:
                wait.append((e, miss))
                if getattr(s, "draft", False) and not s.spec.get("camera"):
                    continue
            for L in s.layers:
                for lo, hi in L.show:
                    if lo < 0 or hi > e["length"] - 1 or lo > hi:
                        warn.append(f"{L.where}: shown {lo} to {hi}, but the shot runs 0 to {e['length'] - 1}")
                for _, d, *_ in L.drawings:
                    if d.sk is not None and not film.lib.missing(d.recipe):
                        w, h = film.lib.size(d.recipe["art"])
                        for n, (x, y) in zip(d.sk.names, d.sk.at):
                            if not (0 <= x < w and 0 <= y < h):
                                bad.append(f"{L.where}: joint {n} is outside {d.recipe['art']} ({w} x {h})")
                for (_, d0, *_), (_, d1, arrive, *_) in zip(L.drawings, L.drawings[1:]):
                    if arrive:
                        turn = np.degrees(between(d0.sk, d1.sk.at)[1])
                        turn -= [turn[p] if p >= 0 else 0 for p in d0.sk.parent]
                        n = int(np.argmax(np.abs((turn + 180) % 360 - 180)))
                        if abs((turn[n] + 180) % 360 - 180) > 80:
                            warn.append(f"{L.where}: {d0.sk.names[n]} turns {abs((turn[n] + 180) % 360 - 180):.0f} degrees between two drawings, it will tear. Add a drawing in between, or check that the limb has its own joint at its root")
                if L.drawings and not L.screen:
                    z = max(film.size[0] / s.view(f)[2] * max(abs(v) for v in L.scale.all(f)) for f in range(e["length"]) if L.seen(f)) if any(L.seen(f) for f in range(e["length"])) else 0
                    if z > film.rules["max_enlarge"]:
                        warn.append(f"{L.where}: enlarged {z:.1f} times at its closest, it will look soft")
        except (ShotError, KeyError, TypeError, ValueError, AttributeError) as x:
            bad.append(str(x) if isinstance(x, ShotError) else f"{e['id']}: {type(x).__name__}: {x}")
    broken = {b.split(",")[0].split(":")[0] for b in bad}
    done = len(pick) - len({e["id"] for e, _ in wait} | {e["id"] for e in pick if e["id"] in broken})
    n = sum(e["length"] for e in pick)
    print(f"{film.spec.get('name', film.path.name)}: {len(pick)} shots, {n} frames, {n / film.fps:.1f} s")
    for t, rows in (("MISTAKE", bad), ("LOOK AT", warn)):
        for r in rows:
            print(f"{t}  {r}")
    for e, m in wait:
        print(f"WAITING  {e['id']} ({e.get('title', '')}) needs {', '.join(m)}")
    print(f"{done} ready, {len(wait)} waiting for paintings, {len(bad)} mistakes")
    return 1 if bad else 0


def cmd_still(film, a):
    s = film.shot(a.shot, real=True)
    for f in frames_of(a.frames, s.clock):
        p = Path(a.out or ".") / f"{s.name}-{f:03d}.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(p), s.draw(f))
        print(p)


def cmd_sheet(film, a):
    """Many frames of a shot on one picture. The quickest way to see how it moves."""
    s = film.shot(a.shot, real=True)
    n = s.clock.length
    fr = frames_of(a.frames, s.clock) if a.frames else sorted({round(v) for v in np.linspace(0, n - 1, min(n, a.count))})
    w = a.width
    tiles = [label(cv2.resize(s.draw(f), (w, round(w * film.size[1] / film.size[0])), interpolation=cv2.INTER_AREA), f"{f}  ({s.clock.start + f})") for f in fr]
    c = min(len(tiles), a.columns)
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % c)
    out = target(a.out, f"{s.name}-sheet.jpg")
    cv2.imwrite(str(out), np.vstack([np.hstack(tiles[k:k + c]) for k in range(0, len(tiles), c)]), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(out)


def cmd_rig(film, a):
    """The joints and mesh drawn on the painting, to check them before animating. Colours show what each joint carries."""
    s = film.shot(a.shot, real=True)
    made = 0
    for k, L in enumerate(s.layers):
        for q, (f, d, *_) in enumerate(L.drawings):
            if d.sk is None or (a.layer and a.layer not in (L.name, str(k + 1))):
                continue
            pic = film.lib.get(d.recipe)
            g = L.mesh(d, pic)
            col = np.array([cv2.cvtColor(np.uint8([[[int(179 * j / len(d.sk.names)), 210, 255]]]), cv2.COLOR_HSV2BGR)[0, 0] for j in range(len(d.sk.names))], float)
            i = pic.px[..., :3].astype(np.float32) + (1 - pic.px[..., 3:].astype(np.float32) / 255) * 235
            tint = i.copy()
            for t in g.tris:
                cv2.fillConvexPoly(tint, np.round(g.rest[t]).astype(np.int32), tuple(map(float, (g.weights[t].mean(0) @ col))))
            i = np.clip(i * .62 + tint * .38, 0, 255).astype(np.uint8)
            z = max(1, pic.w // 700)
            for j, n in enumerate(d.sk.names):
                for p0, p1 in d.sk.segments(j):
                    cv2.line(i, tuple(np.int32(p0)), tuple(np.int32(p1)), (20, 20, 20), 3 * z, cv2.LINE_AA)
            for j, n in enumerate(d.sk.names):
                x, y = map(int, d.sk.at[j])
                cv2.circle(i, (x, y), 7 * z, (20, 20, 20), -1, cv2.LINE_AA)
                cv2.circle(i, (x, y), 5 * z, tuple(map(float, col[j])), -1, cv2.LINE_AA)
                cv2.putText(i, n, (x + 9 * z, y - 5 * z), 0, .55 * z, (255, 255, 255), 5 * z, cv2.LINE_AA)
                cv2.putText(i, n, (x + 9 * z, y - 5 * z), 0, .55 * z, (20, 20, 20), 2 * z, cv2.LINE_AA)
            x0, y0, x1, y1 = pic.box
            out = Path(a.out or ".") / f"{s.name}-rig-{k + 1}-{q + 1}.jpg"
            out.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(out), i[max(0, y0 - 40):y1 + 40, max(0, x0 - 40):x1 + 40], [cv2.IMWRITE_JPEG_QUALITY, 90])
            print(out)
            made += 1
    if not made:
        raise ShotError(f"{s.name}: no layer with joints" + (f' called "{a.layer}"' if a.layer else ""))


def cmd_grid(film, a):
    """A painting with its pixel numbers on it, for reading off joints and outlines."""
    if film.lib.find(a.art) is None:
        raise ShotError(f"{a.art}: not found in the art folders")
    i = film.lib.get({"art": a.art}).px[..., :3].copy()
    h, w = i.shape[:2]
    x0, y0, x1, y1 = a.area or (0, 0, w, h)
    k = a.width / (x1 - x0)
    i = cv2.resize(i[y0:y1, x0:x1], None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    step = a.step or next(v for v in (20, 50, 100, 200, 500) if v * k >= 55)
    for v in range(-(-x0 // step) * step, x1, step):
        x = int((v - x0) * k)
        cv2.line(i, (x, 0), (x, i.shape[0]), (255, 255, 255), 1)
        cv2.putText(i, str(v), (x + 2, 12), 0, .42, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(i, str(v), (x + 2, 12), 0, .42, (255, 255, 255), 1, cv2.LINE_AA)
    for v in range(-(-y0 // step) * step, y1, step):
        y = int((v - y0) * k)
        cv2.line(i, (0, y), (i.shape[1], y), (255, 255, 255), 1)
        cv2.putText(i, str(v), (2, y + 12), 0, .42, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(i, str(v), (2, y + 12), 0, .42, (255, 255, 255), 1, cv2.LINE_AA)
    out = target(a.out, f"{Path(a.art).stem}-grid.jpg")
    cv2.imwrite(str(out), i, [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(out)


def cmd_layer(film, a):
    """One prepared layer on pink, to check a cut-out or a repainted background."""
    s = film.shot(a.shot, real=True)
    for k, L in enumerate(s.layers):
        if a.layer and a.layer not in (L.name, str(k + 1)) or L.fx:
            continue
        for q, r in enumerate(L.recipes()[:a.most]):
            if film.lib.missing(r):
                continue
            p = film.lib.get(r).px.astype(np.float32)
            out = Path(a.out or ".") / f"{s.name}-layer-{k + 1}-{q + 1}.jpg"
            out.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(out), np.uint8(p[..., :3] + (1 - p[..., 3:] / 255) * np.array([200, 60, 255])), [cv2.IMWRITE_JPEG_QUALITY, 90])
            print(out)


def cmd_build(film, a):
    r = build(film.path, a.to, a.shots, a.jobs, a.draft, a.cache)
    print(f"{r['frames']} frames in {r['seconds']} s ({r['rendered']} drawn, the rest unchanged): {r['out']}")
    for x in r["still"]:
        print(f"LOOK AT  {x['shot']}: nothing moves for {x['frames']} frames from frame {x['from']}")
    n = sum(1 for x in r["shots"] if x["stand_in"])
    if n:
        print(f"{n} of {len(r['shots'])} shots are stand-ins")
    if a.phone:
        out = str(Path(a.to).with_name(Path(a.to).stem + "-phone.mp4"))
        phone(a.to, out, a.phone)
        print(f"{out}: {Path(out).stat().st_size / 1e6:.1f} MB")


def main(argv=None):
    p = argparse.ArgumentParser(prog="shotbuilder", description="Turn paintings and video clips into finished 2D shots.")
    p.add_argument("--film", default="film.json", help="the film file (default: film.json here)")
    p.add_argument("--cache", help="folder for prepared layers and finished pieces")
    q = p.add_subparsers(dest="cmd", required=True)
    c = q.add_parser("check", help="find mistakes and missing paintings, draws nothing")
    c.add_argument("shots", nargs="*")
    c = q.add_parser("still", help="draw single frames")
    c.add_argument("shot"); c.add_argument("frames", help="0,12,punch,end"); c.add_argument("--out")
    c = q.add_parser("sheet", help="many frames of a shot on one picture")
    c.add_argument("shot"); c.add_argument("--frames"); c.add_argument("--count", type=int, default=16); c.add_argument("--columns", type=int, default=8)
    c.add_argument("--width", type=int, default=240); c.add_argument("--out")
    c = q.add_parser("rig", help="show joints and mesh on the paintings")
    c.add_argument("shot"); c.add_argument("--layer"); c.add_argument("--out")
    c = q.add_parser("grid", help="a painting with its pixel numbers, for placing joints")
    c.add_argument("art"); c.add_argument("--area", type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM")); c.add_argument("--step", type=int); c.add_argument("--width", type=int, default=1000); c.add_argument("--out")
    c = q.add_parser("layer", help="show prepared layers on pink")
    c.add_argument("shot"); c.add_argument("--layer"); c.add_argument("--most", type=int, default=3); c.add_argument("--out")
    c = q.add_parser("build", help="render and join, with sound")
    c.add_argument("shots", nargs="*", help="only these: 3 F09 1..8 (default: the whole film)")
    c.add_argument("--to", default="out/film.mp4"); c.add_argument("--draft", action="store_true", help="half size, no motion blur")
    c.add_argument("--jobs", type=int); c.add_argument("--phone", type=float, nargs="?", const=9.0, help="also make a copy under this many MB (default 9)")
    a = p.parse_args(argv)
    try:
        return {"check": cmd_check, "still": cmd_still, "sheet": cmd_sheet, "rig": cmd_rig, "grid": cmd_grid, "layer": cmd_layer, "build": cmd_build}[a.cmd](Film(a.film, a.cache), a) or 0
    except ShotError as e:
        print(f"MISTAKE  {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
