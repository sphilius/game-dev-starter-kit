"""Render shots in pieces on every core, keep what hasn't changed, join it all with the sound."""
import hashlib
import json
import multiprocessing as mp
import os
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from .art import EXACT
from .film import Film
from .motion import ShotError

PIECE = 16
CODE = hashlib.blake2b(b"".join(p.read_bytes() for p in sorted(Path(__file__).parent.glob("*.py")) if p.name != "__main__.py"), digest_size=8).hexdigest()
BT709 = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
_film = {}


def ffmpeg(*a, **k):
    if not shutil.which("ffmpeg"):
        raise ShotError("ffmpeg isn't installed or isn't on the PATH")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], capture_output=True, text=True, **k)
    if r.returncode:
        raise ShotError("ffmpeg failed: " + " / ".join(r.stderr.strip().splitlines()[-3:]))


def film_of(path, cache):
    if (path, cache) not in _film:
        cv2.setNumThreads(1)
        _film[path, cache] = Film(path, cache), {}
    return _film[path, cache]


def _prepare(job):
    path, cache, recipe = job
    film_of(path, cache)[0].lib.get(recipe)
    return 1


def _piece(job):
    path, cache, name, a, b, out, size = job
    film, shots = film_of(path, cache)
    if size:
        film.size = size
    k = name, size
    if k not in shots:
        shots.clear()
        shots[k] = film.shot(name)
    s = shots[k]
    W, H = film.size
    part = f"{out}.{os.getpid()}.part.mkv"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(film.fps), "-i", "-",
                          "-vf", f"scale=out_color_matrix=bt709:out_range=tv:flags={EXACT}", "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p", *BT709, "-threads", "1", part], stdin=subprocess.PIPE)
    last, moves = None, []
    for f in range(a, b):
        i = s.draw(f, quick=bool(size))
        p.stdin.write(i.tobytes())
        t = cv2.resize(i, (W // 8, H // 8), interpolation=cv2.INTER_AREA).astype(np.int16)
        moves.append(float(np.abs(t - last).mean()) if last is not None else -1)
        last = t
    p.stdin.close()
    if p.wait():
        raise ShotError(f"{name}: ffmpeg could not write frames {a} to {b}")
    Path(f"{out}.json").write_text(json.dumps(moves))
    os.replace(part, out)
    return name, b - a


def _trim(job):
    """A stand-in: the same frames of another clip, scaled and labelled, no drawing needed."""
    path, cache, name, a, b, out, size, clip = job
    film = film_of(path, cache)[0]
    W, H = size or film.size
    tag = np.zeros((round(W * .05), round(W * .24), 4), np.uint8)
    tag[...] = (26, 14, 12, 190)
    cv2.putText(tag, "STAND-IN", (round(W * .02), round(W * .036)), 0, W / 1080 * 1.05, (225, 237, 244, 255), max(1, round(W / 360)), cv2.LINE_AA)
    t = f"{out}.tag.png"
    cv2.imwrite(t, tag)
    count, fps = film.lib.length(clip[0])
    first = min(clip[1], count - 1)                    # past the end of the clip, its last frame holds
    part = f"{out}.{os.getpid()}.part.mkv"
    seek = ["-ss", f"{(first - .5) / fps:.5f}"] if first else []
    ffmpeg(*seek, "-i", film.lib.find(clip[0]), "-i", t, "-filter_complex",
           f"[0:v]setpts=N/{film.fps}/TB,scale={W}:{H}:flags=lanczos+accurate_rnd+full_chroma_int:out_color_matrix=bt709:out_range=tv,setsar=1,tpad=stop=-1:stop_mode=clone[v];[v][1:v]overlay=0:H-h,format=yuv420p", "-frames:v", b - a, "-an", "-r", film.fps,
           "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", *BT709, part)
    os.unlink(t)
    Path(f"{out}.json").write_text(json.dumps([-1] * (b - a)))
    os.replace(part, out)
    return name, b - a


def _work(job):
    return _trim(job) if job[7] else _piece(job[:7])


def key_of(film, shot, e, size):
    """Changes when anything that could change the picture changes, and not otherwise."""
    use = json.dumps({"spec": shot.spec, "e": [e["start"], e["length"]], "marks": {k: v for k, v in film.marks.items() if f'"{k}' in json.dumps(shot.spec)},
                      "words": film.words if '"talk"' in json.dumps(shot.spec) else 0, "size": size or film.size, "quick": bool(size), "fps": film.fps, "code": CODE}, sort_keys=True)
    sums = sorted({film.lib.checksum(n) for r in film.needs(shot) for n in [r.get("art") or r["clip"], *[a for _, a in r.get("swap", [])]]})
    return hashlib.blake2b((use + "".join(sums)).encode(), digest_size=10).hexdigest()


def build(path, out, only=None, jobs=None, draft=False, cache=None, say=print):
    """Render `only` these shots (default all) and join them. Returns a report."""
    t0 = time.time()
    path = str(Path(path).resolve())
    film = Film(path, cache)
    cache = str(film.lib.cache)
    size = tuple(int(round(v / 4)) * 2 for v in film.size) if draft else None
    pick = film.pick(only)
    jobs = jobs or max(1, min(os.cpu_count() or 1, 16))
    work = film.lib.cache / "pieces"
    work.mkdir(exist_ok=True)
    todo, prep, parts, rep = [], {}, [], []
    for e in pick:
        s = film.shot(e)
        if getattr(s, "missing", None):
            say(f"  {e['id']}: {'stand-in, ' if s.draft else ''}waiting for {', '.join(s.missing[:4])}{' and more' if len(s.missing) > 4 else ''}")
        k = key_of(film, s, e, size)
        mine = []
        clip = getattr(s, "trim", None)
        for a in range(0, e["length"], e["length"] if clip else PIECE):
            f = work / f"{e['id']}-{a:04d}-{k}.mkv"
            mine.append(f)
            if not (f.exists() and Path(f"{f}.json").exists()):
                todo.append((path, cache, e["id"], a, e["length"] if clip else min(a + PIECE, e["length"]), str(f), size, clip))
        if not clip and any(t[2] == e["id"] for t in todo):
            prep.update({json.dumps(r, sort_keys=True): r for r in film.needs(s) if not film.lib.missing(r)})
        parts += mine
        rep.append({"id": e["id"], "start": e["start"], "frames": e["length"], "stand_in": bool(getattr(s, "draft", False)), "missing": getattr(s, "missing", []), "parts": [str(m) for m in mine]})
    new = [r for r in prep.values() if not film.lib.ready(r)]
    ctx = mp.get_context("spawn")
    if new or todo:
        with ctx.Pool(jobs) as pool:
            if new:
                for r in new:                          # clips unpack once, before the cores need them
                    if "clip" in r:
                        film.lib.frame(r["clip"], r["frame"])
                heavy = [r for r in new if film.lib.heavy(r)]
                say(f"Preparing {len(new)} layers...")
                seen = {}
                for r in heavy:                        # one job per painting first, so two cores never cut out the same figure
                    seen.setdefault(r.get("art"), r)
                for batch in (list(seen.values()), [r for r in new if r not in seen.values()]):
                    for _ in pool.imap_unordered(_prepare, [(path, cache, r) for r in batch]):
                        pass
            total, done = sum(b - a for _, _, _, a, b, *_ in todo), 0
            t1 = time.time()
            for name, n in pool.imap_unordered(_work, todo):
                done += n
                say(f"\r  {done}/{total} frames, {done / max(time.time() - t1, .01):.1f} a second", end="", flush=True) if say is print else None
            if todo and say is print:
                print()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    join(film, parts, out, pick, draft)
    frames = sum(e["length"] for e in pick)
    secs = time.time() - t0
    report = {"film": film.spec.get("name", ""), "out": str(out), "frames": frames, "rendered": sum(b - a for _, _, _, a, b, *_ in todo), "seconds": round(secs, 1), "shots": rep, "still": stills(film, rep)}
    out.with_suffix(".json").write_text(json.dumps(report, indent=1))
    return report


def stills(film, rep):
    """Stretches where nothing on screen moves for longer than the rule allows."""
    out, most = [], film.rules["max_still_seconds"] * film.fps
    for r in rep:
        m = []
        for p in r["parts"]:
            m += json.loads(Path(f"{p}.json").read_text())
        run = 0
        for f, v in enumerate(m + [99]):
            if 0 <= v < .02:
                run += 1
                continue
            if v < 0 and f:                            # first frame of a piece: not compared
                run += 1 if run else 0
                continue
            if run > most:
                out.append({"shot": r["id"], "from": f - run, "frames": run})
            run = 0
    return out


def join(film, parts, out, pick, draft):
    lst = film.lib.cache / f"join-{os.getpid()}.txt"
    lst.write_text("".join(f"file '{Path(p).resolve().as_posix()}'\n" for p in parts))
    a, n = pick[0]["start"], sum(e["length"] for e in pick)
    whole = n == pick[-1]["start"] + pick[-1]["length"] - a     # a run of neighbours keeps its sound
    snd = film.dir / film.spec["sound"] if film.spec.get("sound") else None
    args = ["-f", "concat", "-safe", "0", "-r", film.fps, "-i", lst]
    if snd and snd.exists() and whole:
        args += ["-ss", f"{a / film.fps:.6f}", "-t", f"{n / film.fps:.6f}", "-i", snd, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k"]
    vf = film.spec.get("grade")
    args += ["-vf", vf] if vf else []
    try:
        ffmpeg(*args, "-c:v", "libx264", "-preset", "veryfast" if draft else "medium", "-crf", 23 if draft else 16, "-pix_fmt", "yuv420p", *BT709, "-movflags", "+faststart", out)
    finally:
        lst.unlink()


def phone(src, out, megabytes=9.0):
    """A copy small enough to send: same picture size, bit rate chosen to land under the limit."""
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True, check=True).stdout)
    rate = min(12000, megabytes * 8000 / d * .96 - 128)
    log = str(Path(out).with_suffix(f".{os.getpid()}.pass"))
    for n in (1, 2):
        tail = ["-an", "-f", "null", os.devnull] if n == 1 else ["-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]
        ffmpeg("-i", src, "-c:v", "libx264", "-preset", "medium", "-b:v", f"{rate:.0f}k", "-pass", n, "-passlogfile", log, "-pix_fmt", "yuv420p", *BT709, *tail)
    for p in Path(out).parent.glob(Path(log).name + "*"):
        p.unlink()
