"""Paintings in, layers out: find the file, cut the figure out, take it off the background, keep the result.

`cut` keeps part of a painting, `remove` takes part away and paints over the hole. Each is one of these, or a list:
    "green"                              flat green backdrop (#00FF00)
    "figure"                             the people in a finished painting, found by a free local model
    {"poly": [[x, y], ...], "soft": 2}   inside this outline
    {"ellipse": [x, y, rx, ry], "soft": 0.18}
    {"any": [...]}                       these added together (a plain list keeps only where they overlap)
A video clip works the same way, one frame at a time. Prepared layers are stored under the cache folder by content, so each is only ever made once.
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import time
import urllib.request
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

from .draw import Picture
from .motion import ShotError, known

EXACT = "bicubic+accurate_rnd+full_chroma_int"      # ffmpeg's quick colour conversion shifts everything by 2 or 3 levels
VERSION = 5          # raise when a change here should redo every prepared layer
ENDINGS = ("", ".png", ".jpg", ".jpeg", ".webp")
MODELS = {           # both Apache-2.0, run on the processor, no key and no cost
    "figure": ("isnet-anime.onnx", "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-anime.onnx",
               "f15622d853e8260172812b657053460e20806f04b9e05147d49af7bed31a6e99"),
    "fill": ("lama_fp32.onnx", "https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx",
             "1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6"),
}
_sessions = {}


def model(kind):
    """A local ONNX model, downloaded once. None when onnxruntime isn't installed."""
    try:
        import onnxruntime as ort
    except ImportError:
        return None
    if kind not in _sessions:
        name, url, sha = MODELS[kind]
        p = Path(os.environ.get("SHOTBUILDER_MODELS", Path.home() / ".cache" / "shotbuilder")) / name
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            part = p.with_suffix(f".{os.getpid()}.part")
            print(f"Downloading {name} (once)...", flush=True)
            urllib.request.urlretrieve(url, part)
            with open(part, "rb") as h:
                got = hashlib.file_digest(h, "sha256").hexdigest()
            if got != sha:
                part.unlink()
                raise ShotError(f"{name}: what came from {url} is not the file this tool was tested with, so it was thrown away")
            os.replace(part, p)
        _sessions[kind] = ort.InferenceSession(str(p), providers=["CPUExecutionProvider"])
    return _sessions[kind]


def green(i):
    """Colour and alpha of a figure painted on flat green. Takes the green spill off the edges."""
    b, g, r = i[..., 0], i[..., 1], i[..., 2]
    a = 1 - np.clip((g - np.maximum(b, r) - .06) / .49, 0, 1)
    A = a[..., None]
    o = np.where((A < .999) & (A > .02), np.clip((i - (1 - A) * np.array([0, 1, 0], np.float32)) / np.maximum(A, .05), 0, 1), i)
    o[..., 1] = np.minimum(o[..., 1], np.maximum(o[..., 0], o[..., 2]) + .03)
    return o, a * islands(a, 60)


def islands(a, least):
    n, lab, st, _ = cv2.connectedComponentsWithStats((a > .5).astype(np.uint8), 8)
    keep = np.isin(lab, [k for k in range(1, n) if st[k, 4] > least]).astype(np.uint8)
    return cv2.dilate(keep, np.ones((5, 5), np.uint8))


def guided(guide, m, r=10, eps=2e-4):
    """Pull a soft mask onto the drawn outline."""
    box = lambda v: cv2.blur(v, (2 * r + 1, 2 * r + 1))
    mg, mm = box(guide), box(m)
    k = (box(guide * m) - mg * mm) / (box(guide * guide) - mg * mg + eps)
    return box(k) * guide + box(mm - k * mg)


def figure(i):
    s = model("figure")
    if s is None:
        raise ShotError('"figure" needs onnxruntime: pip install onnxruntime')
    h, w = i.shape[:2]
    S = 1024
    k = S / max(h, w)
    a = cv2.resize(i, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    y, x = (S - a.shape[0]) // 2, (S - a.shape[1]) // 2
    c = np.zeros((S, S, 3), np.float32)
    c[y:y + a.shape[0], x:x + a.shape[1]] = a[..., ::-1]
    m = s.run(None, {s.get_inputs()[0].name: c.transpose(2, 0, 1)[None]})[0].squeeze().astype(np.float32)
    m = cv2.resize(m[y:y + a.shape[0], x:x + a.shape[1]], (w, h), interpolation=cv2.INTER_CUBIC)
    m = guided(cv2.cvtColor(i.astype(np.float32), cv2.COLOR_BGR2GRAY), np.clip(m, 0, 1))
    m = np.clip((m - .35) / .45, 0, 1)
    return m * islands(m, h * w * .0004)


def outline(shape, spec, where):
    h, w = shape[:2]
    known(spec, {"poly", "ellipse", "soft"}, where)
    if "poly" in spec:
        m = np.zeros((h, w), np.uint8)
        cv2.fillPoly(m, [np.round(np.array(spec["poly"], float)).astype(np.int32)], 255, cv2.LINE_AA)
        soft = spec.get("soft", 2)
        return (cv2.GaussianBlur(m, (0, 0), soft) if soft else m).astype(np.float32) / 255
    if "ellipse" in spec:
        cx, cy, rx, ry = spec["ellipse"]
        y, x = np.mgrid[:h, :w].astype(np.float32)
        return np.clip((1 - np.hypot((x - cx) / rx, (y - cy) / ry)) / max(spec.get("soft", .18), 1e-3), 0, 1)
    raise ShotError(f'{where}: needs "poly" or "ellipse"')


def fill(i, hole):
    """Paint over a hole from what surrounds it, in square pieces around each part of the hole."""
    s = model("fill")
    h8 = (hole > .02).astype(np.uint8)
    if s is None:
        return cv2.inpaint((i * 255).astype(np.uint8), h8, 9, cv2.INPAINT_TELEA).astype(np.float32) / 255
    H, W = h8.shape
    out = i.copy()
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(h8, np.ones((41, 41), np.uint8)), 8)
    for x, y, w, h, _ in st[1:n]:
        side = min(max(int(max(w, h) * 1.35), 512), max(H, W))
        x0 = int(np.clip(x + w / 2 - side / 2, 0, max(0, W - side)))
        y0 = int(np.clip(y + h / 2 - side / 2, 0, max(0, H - side)))
        sl = np.s_[y0:min(H, y0 + side), x0:min(W, x0 + side)]
        c, m = out[sl], h8[sl]
        size = c.shape[1], c.shape[0]
        ci = cv2.resize(c, (512, 512), interpolation=cv2.INTER_AREA)[..., ::-1]
        mi = (cv2.resize(m * 255, (512, 512), interpolation=cv2.INTER_AREA) > 0).astype(np.float32)
        r = s.run(None, {"image": ci.transpose(2, 0, 1)[None].astype(np.float32), "mask": mi[None, None]})[0][0]
        r = np.clip(r.transpose(1, 2, 0)[..., ::-1] / 255, 0, 1).astype(np.float32)
        r = cv2.resize(r, size, interpolation=cv2.INTER_CUBIC)
        k = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.5)[..., None]
        k = np.maximum(k, m[..., None])
        out[sl] = r * k + c * (1 - k)
    return out


def is_file(p, tries=4):
    """A shared folder can fail for a moment. That must not read as "this painting is missing"."""
    for k in range(tries):
        try:
            return stat.S_ISREG(os.stat(p).st_mode)
        except (FileNotFoundError, NotADirectoryError):
            return False
        except OSError:
            if k == tries - 1:
                raise
            time.sleep(.3 * 2 ** k)


class Library:
    def __init__(self, folders, cache):
        self.folders = [Path(f) for f in folders]
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self._pic, self._sum, self._size, self._len = {}, {}, {}, {}

    def find(self, name):
        for d in [Path("/")] if Path(name).is_absolute() else self.folders:
            for e in ENDINGS:
                p = d / (str(name) + e)
                if is_file(p):
                    return p
        return None

    def checksum(self, name):
        p = self.find(name)
        if p is None:
            return "missing"
        s = p.stat()
        k = (str(p), s.st_mtime_ns, s.st_size)
        if k not in self._sum:
            self._sum[k] = hashlib.blake2b(p.read_bytes(), digest_size=12).hexdigest()
        return self._sum[k]

    def missing(self, r):
        names = [r.get("art") or r["clip"]] + [a for _, a in r.get("swap", [])]
        return [n for n in names if self.find(n) is None]

    def size(self, name):
        p = str(self.find(name))
        if p not in self._size:
            i = cv2.imread(p, cv2.IMREAD_UNCHANGED)
            if i is None:
                raise ShotError(f"{name}: can't read this picture")
            self._size[p] = i.shape[1], i.shape[0]
        return self._size[p]

    def length(self, name):
        """Frames in a clip, and its frame rate."""
        p = str(self.find(name))
        if p not in self._len:
            q = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets,r_frame_rate", "-of", "json", p], capture_output=True, text=True)
            if q.returncode or not json.loads(q.stdout).get("streams"):
                raise ShotError(f"{name}: can't read this clip. {q.stderr.strip()}")
            v = json.loads(q.stdout)["streams"][0]
            self._len[p] = int(v["nb_read_packets"]), float(Fraction(v["r_frame_rate"]))
        return self._len[p]

    def frame(self, name, n):
        """One frame of a clip. Clips are unpacked 48 frames at a time, once."""
        count, fps = self.length(name)
        n = int(np.clip(n, 0, count - 1))
        a = n - n % 48
        d = self.cache / f"clip-{self.checksum(name)}-{VERSION}" / f"{a:05d}"
        if not d.exists():
            t = d.with_name(f"{d.name}.{os.getpid()}.part")
            t.mkdir(parents=True, exist_ok=True)
            seek = ["-ss", f"{(a - .5) / fps:.5f}"] if a else []
            subprocess.run(["ffmpeg", "-v", "error", "-y", *seek, "-i", str(self.find(name)), "-vf", f"scale=flags={EXACT},format=rgb24", "-fps_mode", "passthrough", "-frames:v", "48", str(t / "%02d.png")], check=True)
            try:
                os.replace(t, d)
            except OSError:                            # another core got there first
                shutil.rmtree(t, ignore_errors=True)
        return cv2.imread(str(d / f"{n - a + 1:02d}.png"))

    def clip(self, name, n, sharpen):
        i = self.frame(name, n).astype(np.float32) / 255
        if sharpen:                                    # enlarge now, so the edge of a cut-out is worked at full size
            i = cv2.resize(i, None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
            i = np.clip(i + sharpen * (i - cv2.GaussianBlur(i, (0, 0), 2.2)), 0, 1)
        return i, np.ones(i.shape[:2], np.float32)

    def _read(self, name):
        p = self.find(name)
        if p is None:
            raise FileNotFoundError(name)
        i = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        if i is None:
            raise ShotError(f"{p.name}: can't read this picture")
        if i.dtype == np.uint16:
            i = (i / 257).astype(np.uint8)
        if i.ndim == 2:
            i = cv2.cvtColor(i, cv2.COLOR_GRAY2BGR)
        i = i.astype(np.float32) / 255
        return (i[..., :3], i[..., 3]) if i.shape[2] == 4 else (i, np.ones(i.shape[:2], np.float32))

    def _part(self, name, i, spec, where, tag=""):
        if spec == "figure":
            f = self.cache / f"figure-{self.checksum(name)}{tag}-{VERSION}.npy"
            if not f.exists():
                self._save(f, figure(i))
            return np.load(f)
        if spec == "green":
            return green(i)[1]
        if isinstance(spec, dict) and "any" in spec:   # several parts added together
            return np.maximum.reduce([self._part(name, i, q, where, tag) for q in spec["any"]])
        if isinstance(spec, dict):
            return outline(i.shape, spec, where)
        raise ShotError(f'{where}: use "green", "figure", {{"poly": ...}} or {{"ellipse": ...}}, not {spec!r}')

    @staticmethod
    def _save(f, a):
        part = f.with_name(f"{f.name}.{os.getpid()}.part")
        with open(part, "wb") as h:
            np.save(h, a)
        os.replace(part, f)

    def _file(self, recipe):
        key = json.dumps(recipe, sort_keys=True)
        arts = [recipe.get("art") or recipe["clip"]] + [a for _, a in recipe.get("swap", [])]
        h = hashlib.blake2b((key + "".join(map(self.checksum, arts)) + str(VERSION)).encode(), digest_size=12).hexdigest()
        return self.cache / f"layer-{h}.npy"

    def ready(self, recipe):
        return self._file(recipe).exists()

    @staticmethod
    def heavy(r):
        """Needs a local model, so it is worth not doing twice."""
        return "figure" in json.dumps([r.get("cut"), r.get("remove")])

    def get(self, recipe):
        """recipe: {"art", "cut", "remove", "fill", "grow", "ink", "swap": [[area, art], ...]} -> Picture"""
        key = json.dumps(recipe, sort_keys=True)
        if key in self._pic:
            return self._pic[key]
        f = self._file(recipe)
        if not f.exists():
            self._save(f, self._make(recipe))
        self._pic[key] = Picture(np.load(f))
        if len(self._pic) > 40:
            self._pic.pop(next(iter(self._pic)))
        return self._pic[key]

    def _make(self, r):
        name = r.get("art") or r["clip"]
        i, a = self._read(name) if "art" in r else self.clip(name, r["frame"], r.get("sharpen", .5))
        tag = f"-{r['frame']}-{r.get('sharpen', .5)}" if "clip" in r else ""
        aslist = lambda v: v if isinstance(v, list) else [v]
        for area, other in r.get("swap", []):          # a mouth or eyes from an edit of the same painting
            j, _ = self._read(other)
            if j.shape != i.shape:
                raise ShotError(f"{other}: must be the same size as {name} to swap a part of it")
            m = outline(i.shape, area, f"{name} swap")[..., None]
            i = j * m + i * (1 - m)
        if r.get("cut"):
            for c in aslist(r["cut"]):
                if c == "green":
                    i, m = green(i)
                else:
                    m = self._part(name, i, c, f"{name} cut", tag)
                a = a * m
        if r.get("remove"):
            m = np.zeros_like(a)
            for c in aslist(r["remove"]):
                p = self._part(name, i, c, f"{name} remove", tag)
                m = np.maximum(m, p)
            g = int(r.get("grow", 14))
            if r.get("fill", True):
                m = (m > .1).astype(np.uint8)
                i = fill(i, cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1))) if g else m)
            else:
                a = a * (1 - m)
        if r.get("ink"):                               # two tones, for a hit flash
            v = cv2.GaussianBlur(cv2.cvtColor(i.astype(np.float32), cv2.COLOR_BGR2GRAY), (0, 0), i.shape[1] / 700)
            i = np.dstack([np.clip((v - (.40 if r["ink"] is True else r["ink"])) / .03, 0, 1) * .93 + .03] * 3)
        a = np.clip(a, 0, 1)[..., None]
        return (np.dstack([np.clip(i, 0, 1) * a, a]) * 255 + .5).astype(np.uint8)
