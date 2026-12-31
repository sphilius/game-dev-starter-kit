"""Shot lists: reading, the stage maths against the app's own, and the hand-over to the shot builder."""

import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from shotlist import shots as sl  # noqa: E402
from shotlist import stage as st  # noqa: E402
from shotlist.__main__ import main  # noqa: E402

BOOK = {"format": "shotlist/1", "title": "Test", "style": "ink",
        "cast": [{"id": "a", "name": "Ann", "look": "red coat", "colour": "#e8537a"}, {"name": "Bo"}],
        "shots": [{"id": "one", "size": "wide", "action": "An empty dock", "seconds": 2},
                  {"id": "two", "size": "full", "who": ["Ann", "bo"], "action": "Ann runs in", "seconds": 1.5,
                   "lines": [{"who": "Ann", "text": "Wait!"}]}]}


def flat(o):
    if isinstance(o, dict):
        return [x for k in sorted(o) for x in flat(o[k])]
    return [x for q in o for x in flat(q)] if isinstance(o, (list, tuple)) else [o]


class Reading(unittest.TestCase):
    def test_fills_in_defaults(self):
        b = sl.clean(copy.deepcopy(BOOK))
        self.assertEqual(b["shots"][1]["who"], ["a", "bo"])
        self.assertEqual(b["shots"][1]["stage"]["figs"][0]["pose"], "run")
        self.assertEqual(b["shots"][0]["width"], "full")

    def test_says_what_is_wrong(self):
        for change, words in ((lambda b: b["shots"][1].update(who=["Cy"]), "'Cy' is not in the cast"),
                              (lambda b: b["shots"][0].update(size="huge"), "shots[0].size"),
                              (lambda b: b["shots"][0].update(seconds=float("nan")), "shots[0].seconds"),
                              (lambda b: b["shots"][1].update(id="one"), "used twice"),
                              (lambda b: b["shots"][0].update(id="../x"), "shots[0].id"),
                              (lambda b: b["shots"][0].update(stage={"cam": {"lens": 0}}), "stage.cam.lens"),
                              (lambda b: b.update(format="shotlist/9"), "shotlist/9"),
                              (lambda b: b.update(shots=[]), "non-empty")):
            b = copy.deepcopy(BOOK)
            change(b)
            with self.assertRaises(sl.ShotListError) as e:
                sl.clean(b)
            self.assertIn(words, str(e.exception))

    def test_warnings(self):
        b = copy.deepcopy(BOOK)
        b["shots"][1]["lines"][0]["text"] = "word " * 40
        text = " ".join(sl.warnings(sl.clean(b)))
        for words in ("Bo has no look", "40 words", "to say"):
            self.assertIn(words, text)

    def test_prompts_follow_the_stage(self):
        b = copy.deepcopy(BOOK)
        fig = {"x": 0, "z": 0, "pose": "stand"}
        b["shots"][0]["stage"] = {"cam": {}, "figs": [{**fig, "who": "a"}, {**fig, "who": ""}]}  # staged, not listed
        b["shots"][1]["stage"] = {"cam": {}, "figs": [{**fig, "who": "a"}]}                      # Bo listed, not staged
        one, two = sl.prompts(sl.clean(b)).split("## 2.")
        self.assertIn("Ann: red coat", one)
        self.assertIn("the #e8537a mannequin is Ann.", one)
        self.assertIn("Bo: no description yet", two)
        self.assertNotIn("mannequin is Bo", two)

    def test_app_example(self):
        self.assertEqual(sl.warnings(sl.load(HERE / "ferry.shots.json")), [])


class Stage(unittest.TestCase):
    def test_same_as_the_app(self):
        """stage_from_app.json holds what app/index.html's own functions returned (tests/export_stage.js)."""
        app = json.loads((HERE / "stage_from_app.json").read_text())
        pairs = [(st.figure_parts({"x": .5, "z": -.3, "turn": 35, "scale": 1.1, "pose": k}), (v["parts"], v["head"]))
                 for k, v in app["parts"].items()]
        self.assertEqual(set(app["parts"]), set(st.POSES))
        for panel, stage, cam in app["stages"]:
            mine = st.default_stage(panel, 1.3)
            pairs += [(mine, stage), (st.camera(mine["cam"]), cam)]
        for mine, theirs in pairs:
            a, b = flat(mine), flat(theirs)
            self.assertEqual(len(a), len(b))
            for x, y in zip(a, b):
                self.assertEqual(x, y) if isinstance(x, str) else self.assertAlmostEqual(x, y, places=4)

    def test_every_pose_stands_on_the_floor(self):
        for pose in st.POSES:
            parts, _ = st.figure_parts({"x": 0, "z": 0, "pose": pose})
            ends = (-1, 1)
            low = min(st.at(q["m"], x * q["r"] / 2, y * q["h"] / 2, z * q["d"] / 2)[1] if q["shape"] == "box"
                      else st.at(q["m"], 0, y * q["h"] / 2, 0)[1] - q["r"]
                      for q in parts for x in ends for y in ends for z in ends)
            self.assertAlmostEqual(low, 0, places=9, msg=pose)


class HandOver(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        (self.dir / "b.json").write_text(json.dumps(BOOK))

    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main(list(map(str, args)))

    def test_the_shot_builder_reads_the_film(self):
        from shotbuilder.film import Film
        out = self.dir / "film"
        self.assertEqual(self.run_cli("film", self.dir / "b.json", "--to", out), 0)
        film = json.loads((out / "film.json").read_text())
        self.assertEqual(([s["start"] for s in film["shots"]], film["end"]), ([0, 48], 84))
        Film(out / "film.json", cache=self.dir / "cache")
        self.assertIn("Ann: red coat", (out / "prompts.md").read_text())
        self.assertEqual(self.run_cli("film", self.dir / "b.json", "--to", out), 1)  # never writes over a film

    @unittest.skipUnless(os.environ.get("BLENDER"), "set BLENDER=/path/to/blender")
    def test_blender_blocking(self):
        r = subprocess.run([os.environ["BLENDER"], "-b", "--factory-startup", "--python-exit-code", "1", "-P",
                            HERE.parent / "shotlist/blockout.py", "--", f"shots={self.dir / 'b.json'}",
                            f"out_dir={self.dir}", "size=270x480"], capture_output=True, text=True, timeout=300)
        self.assertIn("BLOCKOUT_OK 2 shots, 84 frames", r.stdout, r.stderr[-2000:])
        import cv2
        video = cv2.VideoCapture(str(self.dir / "blockout.mp4"))
        n = 0
        while video.read()[0]:
            n += 1
        self.assertEqual(n, 84)
        two = cv2.imread(str(self.dir / "blockout/02-two.png")).astype(int)
        pink = (two[..., 2] - two[..., 1] > 50).mean()  # Ann's colour is in the second shot and not the first
        one = cv2.imread(str(self.dir / "blockout/01-one.png")).astype(int)
        self.assertGreater(pink, .01)
        self.assertEqual((one[..., 2] - one[..., 1] > 50).mean(), 0)


if __name__ == "__main__":
    unittest.main()
