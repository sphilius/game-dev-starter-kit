"""python3 -m unittest discover -s pipeline2d/tests    (about 25 s, draws its own pictures, needs ffmpeg, no models)"""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "example")]

import paint  # noqa: E402
from shotbuilder import art, render  # noqa: E402
from shotbuilder.__main__ import main  # noqa: E402
from shotbuilder.draw import Picture, affine, warp  # noqa: E402
from shotbuilder.film import Film  # noqa: E402
from shotbuilder.motion import Clock, ShotError, Track, mouth_chart  # noqa: E402
from shotbuilder.rig import Mesh, Skeleton, between, in_between  # noqa: E402
from shotbuilder.shot import Shot  # noqa: E402


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue() + err.getvalue()


def frames(path):
    q = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout
    w, h = map(int, q.strip().strip(",").split(","))
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(r, np.uint8).reshape(-1, h, w, 3)


def clip_frame(i):
    """Which frame of the example clip this is, read from the bar along its top."""
    row = i[i.shape[0] // 50].astype(int).min(1)
    return round((row > 128).sum() / i.shape[1] * 48) - 1


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)

    @classmethod
    def setUpClass(cls):
        cls.made = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.made, True)
        paint.main(cls.made)

    def film(self, **change):
        """A copy of the example that a test may change."""
        shutil.copytree(self.made / "art", self.dir / "art", dirs_exist_ok=True)
        shutil.copytree(ROOT / "example" / "shots", self.dir / "shots", dirs_exist_ok=True)
        spec = {**json.loads((ROOT / "example" / "film.json").read_text()), **change}
        p = self.dir / "film.json"
        p.write_text(json.dumps(spec))
        return p

    def shot(self, layers, size=(200, 200), space=(200, 200), length=10, marks=None, **more):
        lib = art.Library([self.dir, self.made / "art"], self.dir / "cache")
        return Shot({"space": list(space), "layers": layers, **more}, lib, size, Clock(0, length, marks), name="t")

    def picture(self, name, i):
        cv2.imwrite(str(self.dir / name), i)


class Timing(Base):
    def test_marks_and_offsets(self):
        c = Clock(10, 20, {"hit": 18, "last palm": 25})
        self.assertEqual([c.f(x) for x in ("hit", "hit+2", "hit - 3", "end", "end-6", 4, "last palm")], [8, 10, 5, 19, 13, 4, 15])

    def test_wrong_mark_says_which_one_was_meant(self):
        with self.assertRaisesRegex(ShotError, 'Did you mean "punch"'):
            Clock(0, 9, {"punch": 3}).f("pucnh")

    def test_keys_land_exactly_and_slam_arrives_late(self):
        t = Track([[0, 0], [10, 100, "slam"], [12, 50, "line"]], Clock(0, 20))
        self.assertEqual((t(0), t(10), t(11), t(12), t(99)), (0, 100, 75, 50, 50))
        self.assertLess(t(5), 10)

    def test_bad_keys_are_refused(self):
        for bad, words in (([[5, 1], [2, 1]], "out of order"), ([[0, 1], [2, 1, "slamm"]], "no ease"), ([[0, "x"]], "not a number"), ([[0]], "expected")):
            with self.assertRaisesRegex(ShotError, words):
                Track(bad, Clock(0, 9))

    def test_mouth_opens_on_words_and_shuts_after(self):
        line = {"text": "Go on.", "words": [{"w": "Go", "start": 1.0, "end": 1.25}, {"w": "on", "start": 1.5, "end": 1.75}]}
        chart = mouth_chart(line, 24, 24, 48)
        at = lambda f: [v for k, v in chart if k <= f][-1]
        self.assertIsNotNone(at(3))
        self.assertIsNone(at(9))
        self.assertIsNotNone(at(14))
        self.assertIsNone(at(30))


class Drawing(Base):
    def test_layer_lands_where_the_file_says(self):
        self.picture("dot.png", np.full((20, 20, 3), 255, np.uint8))
        i = self.shot([{"art": "dot", "at": [[0, [40, 60]], [9, [140, 90], "line"]]}], camera={"blur": 0, "loose": True}).draw(9)
        y, x = np.nonzero(i[..., 0] > 128)
        self.assertAlmostEqual(x.mean(), 140, delta=.6)
        self.assertAlmostEqual(y.mean(), 90, delta=.6)
        self.assertAlmostEqual(np.ptp(x) + 1, 20, delta=1)

    def test_turn_is_clockwise(self):
        m = affine((0, 0), (1, 1), 90, (0, 0))
        np.testing.assert_allclose((m @ [1, 0, 1])[:2], [0, 1], atol=1e-9)

    def test_green_goes_and_the_figure_keeps_its_colour(self):
        i, a = art.green(paint.fighter(paint.STAND).astype(np.float32) / 255)
        self.assertEqual(a[10, 10], 0)
        self.assertEqual(a[560, 300], 1)
        np.testing.assert_allclose(i[560, 300] * 255, paint.CLOTH, atol=1)
        edge = (a > .05) & (a < .95)
        self.assertLess((i[..., 1] - np.maximum(i[..., 0], i[..., 2]))[edge].max(), .04)     # no green rim

    def test_camera_never_shows_past_the_painting(self):
        self.picture("white.png", np.full((400, 300, 3), 255, np.uint8))
        s = self.shot([{"art": "white"}], (108, 192), (300, 400), 12, {"hit": 4}, camera={
            "at": [[0, [0, 0]], [6, [300, 400]], ["end", [-90, 900]]], "wide": [[0, 100], [6, 900]], "turn": [[0, 0], ["end", 9]], "shake": [{"f": "hit", "size": 60}]})
        self.assertEqual(min(int(s.draw(f).min()) for f in range(12)), 255)

    def test_a_hit_lands_clean_and_the_way_there_is_smeared(self):
        self.picture("dot.png", np.full((30, 30, 3), 255, np.uint8))
        s = self.shot([{"art": "dot", "at": [[0, [30, 100]], [5, [170, 100], "line"]]}])
        half = lambda f: int(((s.draw(f)[..., 0] > 20) & (s.draw(f)[..., 0] < 235)).sum())
        self.assertGreater(half(3), 150)
        self.assertEqual(half(5), half(9))

    def test_on_twos_holds_the_drawing(self):
        self.picture("dot.png", np.full((20, 20, 3), 255, np.uint8))
        s = self.shot([{"art": "dot", "on": 2, "at": [[0, [30, 100]], [9, [170, 100], "line"]]}], camera={"blur": 0})
        np.testing.assert_array_equal(s.draw(4), s.draw(5))
        self.assertTrue((s.draw(5) != s.draw(6)).any())

    def test_removing_a_figure_paints_over_the_hole(self):
        i = np.full((200, 200, 3), 90, np.uint8)
        cv2.circle(i, (100, 100), 30, (0, 0, 255), -1)
        self.picture("spot.png", i)
        with mock.patch.object(art, "model", return_value=None):       # the plain fill, as when onnxruntime is missing
            out = self.shot([{"art": "spot", "remove": {"ellipse": [100, 100, 34, 34], "soft": .05}}]).draw(0)
        self.assertLess(np.abs(out.astype(int) - 90).max(), 8)

    def test_every_effect_draws_something(self):
        for fx in ("burst", "streaks", "star", "wash", "leaves", "dust", "chips", "shadow"):
            s = self.shot([{"fx": fx, "colour": "#ffffff", "at": [100, 100], "seed": 1, **({"clear": None} if fx == "leaves" else {})}])
            self.assertGreater(max(int(s.draw(f).max()) for f in range(4)), 40, fx)


class Bending(Base):
    J = json.loads((ROOT / "example" / "shots" / "02-strike.json").read_text())["layers"][1]["drawings"]

    def test_a_joint_carries_only_its_own_side(self):
        i = np.zeros((300, 300, 4), np.uint8)
        i[140:160, 40:260] = 255
        self.picture("bar.png", i)
        s = self.shot([{"art": "bar", "joints": {"a": [50, 150], "b": [150, 150, "a", 250, 150]}, "pose": {"b": {"turn": 90}}}], (300, 300), (300, 300))
        o = s.draw(0)[..., 0]
        self.assertGreater(o[240, 150], 200)     # the far half now hangs down
        self.assertGreater(o[150, 60], 200)      # the near half stayed
        self.assertLess(o[150, 240], 20)         # and nothing is left behind

    def test_bent_drawing_matches_the_next_drawing(self):
        """The first pose bent onto the second pose's joints covers the second painting."""
        s = self.shot([{"drawings": [{"art": "stand", "cut": "green", "joints": self.J[0]["joints"]},
                                     {"art": "strike", "cut": "green", "f": 8, "arrive": 6, "swap_at": 1, "joints": self.J[1]["joints"]}]}],
                      (600, 1000), (600, 1000), camera={"blur": 0})
        L = s.layers[0]
        stand, strike = L.drawings[0][1], L.drawings[1][1]
        a, b = (s.lib.get(d.recipe) for d in (stand, strike))
        g = L.mesh(stand, a)
        o = warp(a, np.eye(3), (600, 1000), (g.bend(between(stand.sk, strike.sk.at)[0]), g.rest, g.tris))
        px, x, y = o
        full = np.zeros((1000, 600), bool)
        full[y:y + px.shape[0], x:x + px.shape[1]] = px[..., 3] > 128
        want = b.px[..., 3] > 128
        self.assertGreater((full & want).sum() / (full | want).sum(), .78)

    def test_a_wild_swing_is_flagged(self):
        p = self.film()
        f = self.dir / "shots" / "02-strike.json"
        f.write_text(f.read_text().replace("[505, 420]", "[250, 300]"))
        self.assertRegex(run("--film", p, "check", 2)[1], "LOOK AT  02-strike.*arm turns .* degrees")
        self.assertNotIn("LOOK AT", run("--film", self.film(), "check")[1])

    def test_limbs_swing_instead_of_shrinking(self):
        a, b = np.array([[0, 0], [100, 0.]]), np.array([[0, 0], [0, 100.]])
        m = in_between(a, b, .5, [-1, 0])
        self.assertAlmostEqual(np.linalg.norm(m[1]), 100, places=6)

    def test_weights_add_up(self):
        p = Picture(np.dstack([paint.fighter(paint.STAND), np.full((1000, 600), 255, np.uint8)]))
        w = Mesh(p, Skeleton(self.J[0]["joints"], "t")).weights
        np.testing.assert_allclose(w.sum(1), 1)
        self.assertGreaterEqual(w.min(), 0)

    def test_a_held_layer_rides_on_the_joint(self):
        i = np.zeros((300, 300, 4), np.uint8)
        i[140:160, 40:260] = 255
        self.picture("bar.png", i)
        red = np.zeros((300, 300, 4), np.uint8)
        red[140:160, 230:250] = (0, 0, 255, 255)
        self.picture("tip.png", red)
        L = [{"name": "bar", "art": "bar", "joints": {"a": [50, 150], "b": [150, 150, "a", 250, 150]}, "pose": {"b": {"turn": 90}}},
             {"name": "tip", "art": "tip", "held_by": ["bar", "b"]}]
        o = self.shot(L, (300, 300), (300, 300)).draw(0).astype(int)
        y, x = np.nonzero((o[..., 2] > 200) & (o[..., 0] < 60))
        self.assertAlmostEqual(x.mean(), 149.5, delta=1.5)
        self.assertAlmostEqual(y.mean(), 239.5, delta=1.5)

    def test_holding_mistakes_are_named(self):
        rig = {"art": "stand", "joints": {"a": [50, 150], "b": [150, 150, "a"]}}
        for L, words in (([{"name": "x", "art": "stand", "held_by": ["y", "a"]}], 'no other layer called "y"'),
                         ([{"name": "x", "art": "stand", "held_by": ["y", "c"]}, {"name": "y", **rig}], 'no joint "c"'),
                         ([{"name": "x", **rig, "held_by": ["y", "a"]}, {"name": "y", **rig, "held_by": ["x", "a"]}], "loop")):
            with self.assertRaisesRegex(ShotError, words):
                self.shot(L)


class Films(Base):
    def test_clip_frames_are_the_ones_asked_for(self):
        s = Film(self.film()).shot("3", real=True)
        self.assertEqual([clip_frame(s.draw(f)) for f in range(10)], [0, 4, 8, 12, 16, 18, 20, 21, 22, 23])

    def test_build_join_sound_and_stand_in(self):
        p = self.film()
        out = self.dir / "out" / "f.mp4"
        code, text = run("--film", p, "build", "--to", out, "--jobs", 2, "--phone", 1)
        self.assertEqual(code, 0, text)
        self.assertIn("1 of 4 shots are stand-ins", text)
        v = frames(out)
        self.assertEqual(len(v), 54)
        self.assertEqual([clip_frame(i) for i in v[34:]], [0, 4, 8, 12, 16, 18, 20, 21, 22, 23, 44, 45, 46, 47, 47, 47, 47, 47, 47, 47])     # a stand-in that runs out holds
        film = Film(p)
        for f, shot, own in ((0, "1", 0), (18, "2", 6), (33, "2", 21), (40, "3", 6)):       # the file shows what was drawn, on the right frame
            self.assertLess(np.abs(v[f].astype(int) - film.shot(shot).draw(own)).mean(), 2.5, f)
        a = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-f", "s16le", "-ac", "1", "-ar", "24000", "-"], capture_output=True, check=True).stdout
        a = np.abs(np.frombuffer(a, "<i2").astype(int))
        self.assertAlmostEqual(int(np.argmax(a > 3000)) / 1000, 18, delta=1)                # the sound's hit is on the picture's hit
        self.assertLess((self.dir / "out" / "f-phone.mp4").stat().st_size, 1e6)

        quiet = lambda *a, **k: None
        r = render.build(p, out, say=quiet, jobs=2)
        self.assertEqual(r["rendered"], 0)                                                   # nothing changed, nothing drawn
        f = self.dir / "shots" / "03-ball.json"
        f.write_text(f.read_text().replace("[0, 4, 8", "[1, 4, 8"))
        r = render.build(p, out, say=quiet, jobs=2)
        self.assertEqual(r["rendered"], 10)                                                  # only the shot that changed
        self.assertEqual(clip_frame(frames(out)[34]), 1)

    def test_stand_in_shows_the_same_moment(self):
        spec = json.loads((ROOT / "example" / "film.json").read_text())
        spec["shots"] = [{"id": "a", "start": 0}, {"id": "b", "start": 20}]
        p = self.film(shots=spec["shots"], end=30)
        r = render.build(p, self.dir / "f.mp4", ["b"], say=lambda *a, **k: None, jobs=1)
        self.assertTrue(r["shots"][0]["stand_in"])
        self.assertEqual([clip_frame(i) for i in frames(self.dir / "f.mp4")], list(range(20, 30)))

    def test_missing_painting_is_reported_and_carded(self):
        p = self.film(stand_in=None)
        (self.dir / "art" / "strike.png").unlink()
        code, text = run("--film", p, "check")
        self.assertEqual(code, 0)
        self.assertIn("WAITING  02-strike (The strike) needs strike", text)
        self.assertIn("2 ready, 2 waiting", text)
        self.assertGreater(Film(p).shot("2").draw(21).max(), 200)      # still draws, with a card in its place

    def test_mistakes_are_plain_sentences(self):
        for old, new, words in (('"wide"', '"wied"', 'Did you mean "wide"'), ('"hit", "arrive"', '"hti", "arrive"', 'Did you mean "hit"'),
                                ('"slam", "over"', '"slma", "over"', "no ease called"), ('"at": [270, 480]', '"at": [270]', "expected 2 numbers")):
            p = self.film()
            f = self.dir / "shots" / "02-strike.json"
            self.assertIn(old, f.read_text())
            f.write_text(f.read_text().replace(old, new))
            code, text = run("--film", p, "check", 2)
            self.assertEqual(code, 1)
            self.assertIn("MISTAKE  02-strike", text)
            self.assertIn(words, text)

    def test_picking_shots(self):
        f = Film(self.film())
        ids = lambda *n: [e["id"][:2] for e in f.pick(n)]
        self.assertEqual((ids(), ids("2..3"), ids("4", "1"), ids("03-ball")), (["01", "02", "03", "04"], ["02", "03"], ["01", "04"], ["03"]))
        with self.assertRaisesRegex(ShotError, "No shot"):
            f.pick(["9"])
        with self.assertRaisesRegex(ShotError, "comes after"):
            f.pick(["3..1"])

    def test_dead_holds_are_found(self):
        self.picture("flat.png", np.random.default_rng(1).integers(0, 255, (96, 54, 3), dtype=np.uint8))
        p = self.film(size=[108, 192], art=["art", "."], shots=[{"file": "s.json", "start": 0}], end=40, sound=None, stand_in=None)
        (self.dir / "s.json").write_text(json.dumps({"layers": [{"art": "flat"}]}))
        r = render.build(p, self.dir / "f.mp4", say=lambda *a, **k: None, jobs=1)
        self.assertEqual([(x["from"], x["frames"] >= 35) for x in r["still"]], [(1, True)])

    def test_pictures_for_checking(self):
        p = self.film()
        for cmd, name in ((["sheet", "2", "--frames", "0,hit,end"], "02-strike-sheet.jpg"), (["rig", "2"], "02-strike-rig-2-1.jpg"), (["layer", "2"], "02-strike-layer-2-1.jpg"),
                          (["grid", "stand"], "stand-grid.jpg"), (["still", "2", "hit"], "02-strike-006.png")):
            code, text = run("--film", p, *cmd, "--out", self.dir / "see")
            self.assertEqual(code, 0, text)
            self.assertIsNotNone(cv2.imread(str(self.dir / "see" / name)), name)


class Models(unittest.TestCase):
    def test_a_download_that_does_not_match_is_refused(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"SHOTBUILDER_MODELS": d}), mock.patch.dict(art._sessions, clear=True), \
                mock.patch.dict(sys.modules, {"onnxruntime": mock.Mock()}), mock.patch("urllib.request.urlretrieve", lambda u, p: Path(p).write_bytes(b"not it")):
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ShotError, "not the file"):
                art.model("figure")
            self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
