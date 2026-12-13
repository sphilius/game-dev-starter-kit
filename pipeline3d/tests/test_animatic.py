"""
test_animatic.py - checks for the parts of blender/animatic.py that need no Blender:
shot list validation, loop timing, the input hash, receipts and the FFmpeg commands.

    python3 -m unittest pipeline3d/tests/test_animatic.py

The render itself is covered by test_blender_stages.py (it needs Blender and ffmpeg).
"""

import importlib.util
import json
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "animatic", os.path.join(os.path.dirname(HERE), "blender", "animatic.py"))
animatic = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(animatic)


def plan(**shot):
    base = {"id": "walk_side", "asset": "wolf.glb", "action": "walk"}
    base.update(shot)
    return {"name": "wolf_review", "shots": [base]}


class ShotListTests(unittest.TestCase):
    def test_defaults_and_absolute_asset(self):
        out = animatic.validate_shot_list(plan(), "/data/in")
        self.assertEqual(out["fps"], 30)
        self.assertEqual(out["resolution"], [960, 540])
        shot = out["shots"][0]
        self.assertEqual(shot["asset"], os.path.normpath("/data/in/wolf.glb"))
        self.assertEqual((shot["view"], shot["loops"], shot["caption"]), ("side", 1, "walk_side"))

    def test_example_shot_list_is_valid(self):
        path = os.path.join(os.path.dirname(HERE), "animatics", "wolf_review.json")
        out = animatic.load_shot_list(path)
        self.assertEqual(len(out["shots"]), 5)

    def test_rejections_name_the_field(self):
        cases = [
            ({"name": "bad name", "shots": [{}]}, "name"),
            ({"name": "a", "fps": 0, "shots": [{}]}, "fps"),
            ({"name": "a", "resolution": [961, 540], "shots": [{}]}, "resolution"),
            ({"name": "a", "shots": []}, "shots"),
            (plan(id="../escape"), "shots[0].id"),
            (plan(view="underneath"), "shots[0].view"),
            (plan(loops=0), "shots[0].loops"),
            (plan(frames=[10, 2]), "shots[0].frames"),
            (plan(action=None), "needs frames"),
            (plan(asset=""), "shots[0].asset"),
        ]
        for data, expect in cases:
            with self.subTest(expect=expect):
                with self.assertRaises(animatic.ShotListError) as ctx:
                    animatic.validate_shot_list(data)
                self.assertIn(expect, str(ctx.exception))

    def test_duplicate_ids_rejected(self):
        data = plan()
        data["shots"].append(dict(data["shots"][0]))
        with self.assertRaisesRegex(animatic.ShotListError, "used twice"):
            animatic.validate_shot_list(data)

    def test_still_shot_with_frames_is_allowed(self):
        out = animatic.validate_shot_list(plan(action=None, frames=[1, 30]))
        self.assertIsNone(out["shots"][0]["action"])


class TimingTests(unittest.TestCase):
    def test_single_pass_shows_every_frame(self):
        self.assertEqual(animatic.shot_timing(0, 24, 1),
                         {"start": 0, "end": 24, "rendered": 25, "shown": 25})

    def test_looped_pass_drops_the_repeated_last_frame(self):
        t = animatic.shot_timing(1, 31, 3)
        self.assertEqual((t["start"], t["end"], t["rendered"], t["shown"]), (1, 30, 30, 90))

    def test_one_frame_shot_can_loop(self):
        self.assertEqual(animatic.shot_timing(5, 5, 4)["shown"], 4)


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.asset = os.path.join(self.tmp.name, "wolf.glb")
        with open(self.asset, "wb") as fh:
            fh.write(b"glTF-one")

    def _plan(self):
        return animatic.validate_shot_list(plan(), self.tmp.name)

    def test_hash_follows_content_not_folder(self):
        first = animatic.input_hash(self._plan())
        self.assertEqual(first, animatic.input_hash(self._plan()))
        moved = os.path.join(self.tmp.name, "moved")
        os.mkdir(moved)
        with open(os.path.join(moved, "wolf.glb"), "wb") as fh:
            fh.write(b"glTF-one")
        self.assertEqual(first, animatic.input_hash(animatic.validate_shot_list(plan(), moved)))
        with open(self.asset, "wb") as fh:
            fh.write(b"glTF-two")
        self.assertNotEqual(first, animatic.input_hash(self._plan()))
        self.assertNotEqual(animatic.input_hash(self._plan()),
                            animatic.input_hash(animatic.validate_shot_list(plan(loops=2), self.tmp.name)))

    def test_only_a_passing_receipt_with_its_video_allows_a_skip(self):
        out = os.path.join(self.tmp.name, "out")
        video = os.path.join(out, "review.mp4")
        failed = animatic.write_receipt(out, {"ok": False, "input_sha256": "abc", "video": None})
        self.assertTrue(failed.endswith("-failed.json"))
        self.assertIsNone(animatic.find_passing_receipt(out, "abc"))
        with open(video, "wb") as fh:
            fh.write(b"video for abc")
        digest = animatic.file_sha256(video)
        os.remove(video)
        passed = animatic.write_receipt(out, {"ok": True, "input_sha256": "abc", "video": video,
                                              "video_sha256": digest})
        self.assertNotEqual(failed, passed)
        self.assertIsNone(animatic.find_passing_receipt(out, "abc"), "video is missing")
        with open(video, "wb") as fh:
            fh.write(b"video for abc")
        self.assertEqual(animatic.find_passing_receipt(out, "abc")["receipt"], passed)
        self.assertIsNone(animatic.find_passing_receipt(out, "other"))
        with open(video, "wb") as fh:      # a later run with other inputs overwrote review.mp4
            fh.write(b"video for other inputs")
        self.assertIsNone(animatic.find_passing_receipt(out, "abc"), "video belongs to another run")
        with open(passed, encoding="utf-8") as fh:
            self.assertTrue(json.load(fh)["ok"])

    def test_two_receipts_in_one_second_are_both_kept(self):
        out = os.path.join(self.tmp.name, "out")
        paths = {animatic.write_receipt(out, {"ok": False, "input_sha256": "abc"}) for _ in range(3)}
        self.assertEqual(len(paths), 3)

    def test_failed_run_without_blender_still_writes_a_receipt(self):
        out = os.path.join(self.tmp.name, "out")
        missing = os.path.join(self.tmp.name, "nope.json")
        result = animatic.main({"shot_list": missing, "out_dir": out})
        self.assertFalse(result["ok"])
        self.assertIn("nope.json", result["error"])
        self.assertTrue(os.path.exists(result["receipt"]))
        self.assertEqual(result["paid_calls"], 0)


class CommandTests(unittest.TestCase):
    def test_plain_shot_has_no_loop_filter(self):
        cmd = animatic.shot_command("ffmpeg", "/f/%04d.png", 0, 25, 1, 30, "/o/a.mp4")
        vf = cmd[cmd.index("-vf") + 1]
        self.assertNotIn("loop=", vf)
        self.assertEqual(cmd[cmd.index("-start_number") + 1], "0")
        self.assertEqual(cmd[cmd.index("-framerate") + 1], "30")
        self.assertTrue(vf.endswith("format=yuv420p"))

    def test_looped_labelled_shot(self):
        cmd = animatic.shot_command("ffmpeg", "/f/%04d.png", 1, 30, 3, 24, "/o/a.mp4",
                                    caption_file="/f/caption.txt", font="C:/Windows/Fonts/arial.ttf")
        vf = cmd[cmd.index("-vf") + 1]
        self.assertIn("loop=loop=2:size=30:start=0", vf)
        self.assertIn("fontfile='C\\:/Windows/Fonts/arial.ttf'", vf)
        self.assertIn("textfile='/f/caption.txt'", vf)
        self.assertIn("mod(n\\,30)+1", vf)

    def test_concat_copies_streams(self):
        cmd = animatic.concat_command("ffmpeg", "/o/concat.txt", "/o/review.mp4")
        self.assertEqual(cmd[cmd.index("-c") + 1], "copy")
        self.assertEqual(cmd[-1], "/o/review.mp4")


if __name__ == "__main__":
    unittest.main()
