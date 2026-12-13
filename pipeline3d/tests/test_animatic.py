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


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = os.path.join(self.tmp.name, "wolf review")     # a space: URIs must escape it
        os.makedirs(os.path.join(self.out, "shots"))
        shot_plan = animatic.validate_shot_list({"name": "wolf_review", "fps": 30, "resolution": [960, 540], "shots": [
            {"id": "idle_side", "asset": "wolf.glb", "action": "idle", "loops": 2, "caption": "Idle & side <2 loops>"},
            {"id": "walk_front", "asset": "wolf.glb", "action": "walk", "view": "front", "caption": ""}]})
        rows = [{"asset": "wolf.glb", "frames": [0, 74], "frames_shown": 150},
                {"asset": "wolf.glb", "frames": [0, 25], "frames_shown": 26}]
        self.timeline = animatic.build_timeline(shot_plan, rows)
        for shot in self.timeline["shots"]:
            with open(os.path.join(self.out, shot["clip"]), "wb") as fh:
                fh.write(b"mp4")

    def test_timeline_is_contiguous_and_relative(self):
        t = self.timeline
        self.assertEqual((t["frames"], t["duration_s"]), (176, 5.867))
        self.assertEqual([(s["start"], s["frames"]) for s in t["shots"]], [(0, 150), (150, 26)])
        self.assertEqual(t["shots"][0]["clip"], "shots/idle_side.mp4")

    def test_srt_cues_follow_the_cut(self):
        self.assertEqual(animatic.srt_stamp(150, 30), "00:00:05,000")
        self.assertEqual(animatic.srt_stamp(1, 24), "00:00:00,042")
        self.assertEqual(animatic.srt_stamp(30 * 3661, 30), "01:01:01,000")
        text = animatic.srt_text(self.timeline)
        self.assertEqual(text, "1\n00:00:00,000 --> 00:00:05,000\nIdle & side <2 loops>\n")

    def test_fcpxml_matches_the_timeline(self):
        import xml.etree.ElementTree as ET
        from urllib.parse import unquote, urlparse
        paths = animatic.write_timeline_files(self.out, self.timeline)
        root = ET.parse(paths["fcpxml"]).getroot()
        self.assertEqual(root.get("version"), "1.9")
        fmt = root.find("resources/format")
        self.assertEqual((fmt.get("width"), fmt.get("height"), fmt.get("frameDuration")), ("960", "540", "1/30s"))
        self.assertEqual(root.find(".//sequence").get("duration"), "176/30s")
        clips = root.findall(".//spine/asset-clip")
        self.assertEqual([(c.get("offset"), c.get("duration")) for c in clips], [("0/30s", "150/30s"), ("150/30s", "26/30s")])
        self.assertEqual([c.find("marker").get("value") for c in clips],
                         ["idle_side | Idle & side <2 loops>", "walk_front"])
        assets = {a.get("id"): a for a in root.findall("resources/asset")}
        for clip in clips:
            src = assets[clip.get("ref")].find("media-rep").get("src")
            self.assertTrue(src.startswith("file:///"))
            self.assertTrue(os.path.exists(unquote(urlparse(src).path)), src)
        with open(paths["timeline"], encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), self.timeline)
        with open(paths["filmcraft_prompt"], encoding="utf-8") as fh:
            prompt = fh.read()
        self.assertIn("960 x 540 at 30 fps, duration 176 frames, 2 picture clips", prompt)

    def test_relink_points_at_the_new_folder(self):
        import shutil
        import xml.etree.ElementTree as ET
        animatic.write_timeline_files(self.out, self.timeline)
        moved = os.path.join(self.tmp.name, "moved")
        shutil.move(self.out, moved)
        result = animatic.main({"relink": moved})
        self.assertTrue(result["ok"], result)
        srcs = [m.get("src") for m in ET.parse(result["fcpxml"]).getroot().iter("media-rep")]
        self.assertTrue(all("/moved/shots/" in s for s in srcs), srcs)

    def test_relink_reports_missing_clips_and_missing_timeline(self):
        animatic.write_timeline_files(self.out, self.timeline)
        os.remove(os.path.join(self.out, "shots", "walk_front.mp4"))
        result = animatic.relink(self.out)
        self.assertFalse(result["ok"])
        self.assertIn("walk_front.mp4", result["error"])
        self.assertIn("timeline.json", animatic.relink(self.tmp.name)["error"])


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
