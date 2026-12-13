"""
animatic.py - shot list (JSON) -> one review.mp4 that plays rigged assets in motion.

Stills hide foot sliding, popping and bad loop seams. This stage renders each shot of a shot
list with Workbench (headless, no GPU), then FFmpeg labels the shots and joins them into a
single video to watch before spending effort on polish.

    blender -b --factory-startup -P pipeline3d/blender/animatic.py -- \
        shot_list=pipeline3d/animatics/wolf_review.json out_dir=/tmp/wolf_review

Shot list (asset paths are relative to the shot list file):

    {"name": "wolf_review", "fps": 30, "resolution": [960, 540],
     "shots": [{"id": "walk_side", "asset": "wolf.glb", "action": "wolf_walk",
                "view": "side", "loops": 3, "caption": "Walk, side"}]}

Per shot: `view` is one of VIEWS, `frames` ([start, end], inclusive) defaults to the action's
own range, and `loops` repeats it. A looped pass drops its last frame, because a looping clip's
last frame repeats its first and a game engine shows that pose once.

Outputs in out_dir:
    review.mp4            every shot, labelled with its caption and clip frame number
    clean.mp4, shots/     the same cut and its shots without labels, for an editor
    review.fcpxml         the cut as an FCPXML 1.9 timeline over shots/, one marker per shot
    captions.srt          the captions, timed to the shots
    timeline.json         the timed data the three files above are written from
    filmcraft_prompt.txt  a first, read-only prompt for an agent driving the FilmCraft editor
    frames/<id>/NNNN.png  the rendered frames
    receipts/             one receipt per run, written for failures too
A run whose shot list and assets are unchanged since a passing receipt is skipped; pass
force=true to render again.

FCPXML holds absolute file paths. After moving or copying out_dir, rewrite it without
rendering (plain Python is enough, Blender is not needed):

    python3 pipeline3d/blender/animatic.py relink=/new/place/wolf_review

Nothing here calls a paid service. Needs `ffmpeg` on PATH (or ffmpeg=/path/to/ffmpeg).
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.etree import ElementTree as ET

CONFIG = {
    "shot_list": None,             # path to the shot list JSON (required)
    "out_dir": None,               # default: ~/pipeline_previews/animatic/<name>
    "ffmpeg": "ffmpeg",
    "font": None,                  # .ttf for the labels; default: first of FONT_CANDIDATES found
    "color": "MATERIAL",           # Workbench colour: MATERIAL | TEXTURE | SINGLE | OBJECT
    "force": False,                # render even when a passing receipt matches the inputs
    "keep_frames": True,           # keep the PNG frames next to the video
    "relink": None,                # an existing out_dir: rewrite review.fcpxml for where it is now
}

# View directions: the camera looks FROM this vector toward the subject. Blender front = -Y.
VIEWS = {
    "front": (0, -1, 0),
    "back": (0, 1, 0),
    "side": (1, 0, 0),
    "left": (-1, 0, 0),
    "top": (0, 0.001, 1),
    "three_quarter": (0.7, -0.7, 0.35),
}

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
]

MAX_SHOT_FRAMES = 3000  # guards against a typo such as loops=1000


class ShotListError(ValueError):
    """The shot list is not usable; the message says which field and why."""


# ---------------------------------------------------------------- shot list (no Blender needed)

def load_shot_list(path):
    """Read and validate a shot list. Asset paths come back absolute."""
    path = os.path.abspath(os.path.expanduser(path))
    with open(path, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except ValueError as exc:
            raise ShotListError(f"{path} is not valid JSON: {exc}") from exc
    return validate_shot_list(data, os.path.dirname(path))


def validate_shot_list(data, base_dir="."):
    if not isinstance(data, dict):
        raise ShotListError("shot list must be a JSON object")
    name = data.get("name")
    if not isinstance(name, str) or not name or not _safe_name(name):
        raise ShotListError("name: required; letters, digits, '-' and '_' only")
    fps = data.get("fps", 30)
    if not isinstance(fps, int) or isinstance(fps, bool) or not 1 <= fps <= 120:
        raise ShotListError("fps: whole number from 1 to 120")
    res = data.get("resolution", [960, 540])
    if (not isinstance(res, list) or len(res) != 2
            or any(not isinstance(v, int) or isinstance(v, bool) or v < 16 or v % 2 for v in res)):
        raise ShotListError("resolution: [width, height], even whole numbers of at least 16")
    shots = data.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ShotListError("shots: at least one shot is required")
    seen, out = set(), []
    for i, shot in enumerate(shots):
        where = f"shots[{i}]"
        if not isinstance(shot, dict):
            raise ShotListError(f"{where}: must be an object")
        sid = shot.get("id")
        if not isinstance(sid, str) or not sid or not _safe_name(sid):
            raise ShotListError(f"{where}.id: required; letters, digits, '-' and '_' only")
        if sid in seen:
            raise ShotListError(f"{where}.id: '{sid}' is used twice")
        seen.add(sid)
        asset = shot.get("asset")
        if not isinstance(asset, str) or not asset:
            raise ShotListError(f"{where}.asset: required")
        action = shot.get("action")
        if action is not None and (not isinstance(action, str) or not action):
            raise ShotListError(f"{where}.action: must be a clip name, or left out for a still")
        view = shot.get("view", "side")
        if view not in VIEWS:
            raise ShotListError(f"{where}.view: '{view}' is not one of {sorted(VIEWS)}")
        loops = shot.get("loops", 1)
        if not isinstance(loops, int) or isinstance(loops, bool) or loops < 1:
            raise ShotListError(f"{where}.loops: whole number of at least 1")
        frames = shot.get("frames")
        if frames is not None:
            if (not isinstance(frames, list) or len(frames) != 2
                    or any(not isinstance(v, int) or isinstance(v, bool) for v in frames)
                    or frames[1] < frames[0]):
                raise ShotListError(f"{where}.frames: [start, end] whole numbers with end >= start")
        elif action is None:
            raise ShotListError(f"{where}: a shot without an action needs frames, e.g. [1, 30]")
        caption = shot.get("caption", sid)
        if not isinstance(caption, str):
            raise ShotListError(f"{where}.caption: must be text")
        out.append({
            "id": sid, "asset": os.path.normpath(os.path.join(base_dir, os.path.expanduser(asset))),
            "action": action, "view": view, "loops": loops, "frames": frames,
            "caption": " ".join(caption.split()),
        })
    return {"name": name, "fps": fps, "resolution": list(res), "shots": out}


def _safe_name(text):
    return all(ch.isalnum() or ch in "-_" for ch in text)


def shot_timing(start, end, loops):
    """Frames rendered and frames shown for a shot whose range is start..end inclusive.

    One pass shows every frame. A looped shot drops the last frame of each pass (it repeats
    the first), so `loops` passes of a 1..31 clip show 30 * loops frames.
    """
    span = end - start + 1
    rendered = span - 1 if loops > 1 and span > 1 else span
    return {"start": start, "end": start + rendered - 1, "rendered": rendered,
            "shown": rendered * loops}


def input_hash(shot_list):
    """Stable hash of the shot list and the bytes of every asset it names."""
    h = hashlib.sha256()
    plan = json.loads(json.dumps(shot_list))
    for shot in plan["shots"]:
        path = shot["asset"]
        shot["asset"] = os.path.basename(path)   # the folder may move; the content may not
        with open(path, "rb") as fh:
            shot["asset_sha256"] = hashlib.sha256(fh.read()).hexdigest()
    h.update(json.dumps(plan, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


# ---------------------------------------------------------------- FFmpeg (no Blender needed)

def find_font(explicit=None):
    for path in ([explicit] if explicit else []) + FONT_CANDIDATES:
        if path and os.path.exists(os.path.expanduser(path)):
            return os.path.abspath(os.path.expanduser(path))
    return None


def _filter_path(path):
    """Quote a path for use inside an FFmpeg filter argument."""
    return "'" + path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'") + "'"


def shot_command(ffmpeg, frames_pattern, start, rendered, loops, fps, out_path,
                 caption_file=None, font=None):
    """FFmpeg command that turns one shot's PNG frames into a labelled MP4."""
    filters = []
    if loops > 1:
        filters.append(f"loop=loop={loops - 1}:size={rendered}:start=0")
        filters.append(f"setpts=N/({fps}*TB)")
    if caption_file and font:
        common = f"fontfile={_filter_path(font)}:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=8"
        filters.append(f"drawtext={common}:textfile={_filter_path(caption_file)}:fontsize=h/18:x=24:y=h-th-24")
        # Frame within the pass, counted from the clip's own start frame, to quote in feedback.
        counter = f"%{{eif\\:mod(n\\,{rendered})+{start}\\:d}}"
        filters.append(f"drawtext={common}:text='f {counter}':fontsize=h/24:x=w-tw-24:y=24")
    filters.append("format=yuv420p")
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-framerate", str(fps), "-start_number", str(start), "-i", frames_pattern,
            "-vf", ",".join(filters), "-r", str(fps),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-movflags", "+faststart", out_path]


def concat_command(ffmpeg, list_file, out_path):
    """FFmpeg command that joins the shot clips (same codec and size) without re-encoding."""
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
            "-i", list_file, "-c", "copy", "-movflags", "+faststart", out_path]


def _run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{os.path.basename(cmd[0])} failed ({proc.returncode}): {proc.stderr.strip()[-800:]}")


def tool_version(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
        return out.splitlines()[0].strip() if out else None
    except (OSError, subprocess.SubprocessError):
        return None


# ---------------------------------------------------------------- timeline files (no Blender needed)

TIMELINE_FILE = "timeline.json"
FCPXML_FILE = "review.fcpxml"
CAPTIONS_FILE = "captions.srt"
PROMPT_FILE = "filmcraft_prompt.txt"


def build_timeline(plan, shots):
    """Timed data for the cut. `shots` are the receipt rows; clip paths are kept relative so
    the folder can move and be relinked."""
    rows, start = [], 0
    for shot, row in zip(plan["shots"], shots):
        rows.append({"id": shot["id"], "caption": shot["caption"], "asset": row["asset"],
                     "action": shot["action"], "view": shot["view"], "loops": shot["loops"],
                     "clip": f"shots/{shot['id']}.mp4", "clip_frames": row["frames"],
                     "start": start, "frames": row["frames_shown"]})
        start += row["frames_shown"]
    return {"name": plan["name"], "fps": plan["fps"], "resolution": plan["resolution"],
            "frames": start, "duration_s": round(start / plan["fps"], 3), "shots": rows}


def srt_stamp(frame, fps):
    ms = round(frame * 1000 / fps)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def srt_text(timeline):
    """One cue per shot, cut on the shot's first and last frame."""
    fps, cues = timeline["fps"], []
    for shot in timeline["shots"]:
        if not shot["caption"]:
            continue
        cues.append(f"{len(cues) + 1}\n{srt_stamp(shot['start'], fps)} --> "
                    f"{srt_stamp(shot['start'] + shot['frames'], fps)}\n{shot['caption']}\n")
    return "\n".join(cues)


def fcpxml_tree(timeline, out_dir):
    """The cut as FCPXML 1.9: one clip per shot on the spine, a marker on each naming the shot.

    Media is referenced by absolute file URI, as the format requires; see relink().
    """
    fps = timeline["fps"]
    width, height = timeline["resolution"]

    def t(frames):
        return f"{frames}/{fps}s"

    root = ET.Element("fcpxml", version="1.9")
    resources = ET.SubElement(root, "resources")
    ET.SubElement(resources, "format", id="r1", name="FFVideoFormatRateUndefined",
                  width=str(width), height=str(height), frameDuration=f"1/{fps}s")
    event = ET.SubElement(ET.SubElement(root, "library"), "event", name="Animation review")
    project = ET.SubElement(event, "project", name=timeline["name"])
    sequence = ET.SubElement(project, "sequence", format="r1", duration=t(timeline["frames"]),
                             tcStart="0s", tcFormat="NDF")
    spine = ET.SubElement(sequence, "spine")
    for i, shot in enumerate(timeline["shots"]):
        rid = f"r{i + 2}"
        name = os.path.basename(shot["clip"])
        asset = ET.SubElement(resources, "asset", id=rid, name=name, start="0s",
                              duration=t(shot["frames"]), hasVideo="1", format="r1")
        ET.SubElement(asset, "media-rep", kind="original-media",
                      src=Path(os.path.join(out_dir, shot["clip"])).resolve().as_uri())
        clip = ET.SubElement(spine, "asset-clip", ref=rid, name=shot["id"], offset=t(shot["start"]),
                             start="0s", duration=t(shot["frames"]))
        ET.SubElement(clip, "marker", start="0s", duration=t(1),
                      value=" | ".join(v for v in (shot["id"], shot["caption"]) if v))
    return ET.ElementTree(root)


def filmcraft_prompt(timeline):
    """A first prompt for an agent on the FilmCraft MCP: look, compare, change nothing."""
    width, height = timeline["resolution"]
    return (
        "Use the FilmCraft MCP connection. Import review.fcpxml from this folder into a new project "
        "(command file.import with its absolute path), "
        "or inspect the active sequence if it is already open, without changing anything else. "
        f"Check {width} x {height} at {timeline['fps']} fps, duration {timeline['frames']} frames, "
        f"{len(timeline['shots'])} picture clips and no audio. Compare the cut points against "
        "timeline.json (each shot's start and frames). Report offline media, any differences and "
        "whether the shot markers survived. If a tool is missing, stop and name the exact missing "
        "capability. Do not change preferences, publish, or overwrite media.\n")


def write_timeline_files(out_dir, timeline):
    """Write timeline.json and everything derived from it. Returns their paths."""
    paths = {k: os.path.join(out_dir, v) for k, v in
             (("timeline", TIMELINE_FILE), ("fcpxml", FCPXML_FILE),
              ("captions", CAPTIONS_FILE), ("filmcraft_prompt", PROMPT_FILE))}
    with open(paths["timeline"], "w", encoding="utf-8") as fh:
        json.dump(timeline, fh, indent=1)
    fcpxml_tree(timeline, out_dir).write(paths["fcpxml"], encoding="utf-8", xml_declaration=True)
    with open(paths["captions"], "w", encoding="utf-8") as fh:
        fh.write(srt_text(timeline))
    with open(paths["filmcraft_prompt"], "w", encoding="utf-8") as fh:
        fh.write(filmcraft_prompt(timeline))
    return paths


def relink(out_dir):
    """Rewrite review.fcpxml for where out_dir is now. Renders nothing."""
    out_dir = os.path.abspath(os.path.expanduser(out_dir))
    path = os.path.join(out_dir, TIMELINE_FILE)
    if not os.path.exists(path):
        return {"ok": False, "error": f"no {TIMELINE_FILE} in {out_dir}; run the animatic there first"}
    with open(path, encoding="utf-8") as fh:
        timeline = json.load(fh)
    missing = [s["clip"] for s in timeline["shots"] if not os.path.exists(os.path.join(out_dir, s["clip"]))]
    if missing:
        return {"ok": False, "error": f"clips missing from {out_dir}: {missing}"}
    fcpxml = os.path.join(out_dir, FCPXML_FILE)
    fcpxml_tree(timeline, out_dir).write(fcpxml, encoding="utf-8", xml_declaration=True)
    print(f"[animatic] relinked {fcpxml} ({len(timeline['shots'])} clips)")
    return {"ok": True, "relinked": True, "fcpxml": fcpxml, "clips": len(timeline["shots"])}


# ---------------------------------------------------------------- receipts (no Blender needed)

def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def find_passing_receipt(out_dir, digest):
    """The newest passing receipt for these exact inputs whose video is still the one on disk.

    review.mp4 is overwritten by every run, so the file existing is not enough: its bytes must
    match what the receipt recorded, or it belongs to a later run with other inputs.
    """
    folder = os.path.join(out_dir, "receipts")
    if not os.path.isdir(folder):
        return None
    for name in sorted(os.listdir(folder), reverse=True):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                receipt = json.load(fh)
        except (OSError, ValueError):
            continue
        video = receipt.get("video") or ""
        if receipt.get("ok") and receipt.get("input_sha256") == digest and receipt.get("video_sha256") \
                and os.path.exists(video) and file_sha256(video) == receipt["video_sha256"]:
            return receipt
    return None


def write_receipt(out_dir, receipt):
    folder = os.path.join(out_dir, "receipts")
    os.makedirs(folder, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    digest = (receipt.get("input_sha256") or "noinput")[:12]
    path = os.path.join(folder, f"{stamp}-{digest}-{'ok' if receipt.get('ok') else 'failed'}.json")
    n = 1
    while os.path.exists(path):          # two runs in the same second keep both receipts
        n += 1
        path = path[:-5].split("~")[0] + f"~{n}.json"
    receipt["receipt"] = path
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(receipt, fh, indent=1)
    return path


# ---------------------------------------------------------------- Blender

def _import(bpy, path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise ShotListError(f"asset {path}: only .glb, .gltf and .fbx are supported")


def _clear(bpy):
    for coll in (bpy.data.objects, bpy.data.actions, bpy.data.meshes, bpy.data.armatures, bpy.data.cameras):
        for item in list(coll):
            coll.remove(item)


def _bind_action(bpy, shot):
    """Make the shot's action the only animation playing and return its frame range."""
    scene = bpy.context.scene
    act = bpy.data.actions.get(shot["action"]) or next(
        # glTF import renames actions to "<clip>_<armature>", so accept a prefix match
        (a for a in sorted(bpy.data.actions, key=lambda a: a.name) if a.name.startswith(shot["action"])), None)
    if act is None:
        have = sorted(a.name for a in bpy.data.actions)
        raise ShotListError(f"shot '{shot['id']}': no action '{shot['action']}' in "
                            f"{os.path.basename(shot['asset'])}; it has {have}")
    arm = next((o for o in scene.objects if o.type == 'ARMATURE'), None)
    targets = [arm] if arm else [o for o in scene.objects if o.animation_data]
    if not targets:
        raise ShotListError(f"shot '{shot['id']}': {os.path.basename(shot['asset'])} has nothing to animate")
    for obj in scene.objects:
        if obj.animation_data:           # the importer parks every clip on an NLA track
            for track in obj.animation_data.nla_tracks:
                track.mute = True
    for obj in targets:
        ad = obj.animation_data_create()
        ad.action = act
        if getattr(ad, "action_slot", None) is None and getattr(act, "slots", None):
            ad.action_slot = act.slots[0]    # Blender 4.4+ needs a slot picked
    return int(round(act.frame_range[0])), int(round(act.frame_range[1]))


def _bounds(bpy, frames):
    """World-space corners of every rendered mesh across the sampled frames."""
    from mathutils import Vector
    scene = bpy.context.scene
    corners = []
    for frame in frames:
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for obj in scene.objects:
            # The glTF importer parks bone shapes in a hidden collection; they never render.
            if (obj.type != 'MESH' or obj.hide_render or not obj.visible_get()
                    or any(col.hide_render for col in obj.users_collection)):
                continue
            ev = obj.evaluated_get(depsgraph)
            if obj.find_armature() is None:
                corners += [ev.matrix_world @ Vector(c) for c in ev.bound_box]
            else:
                # A skinned mesh's bound_box ignores the pose, so measure the deformed vertices.
                mesh = ev.to_mesh()
                step = max(1, len(mesh.vertices) // 2000)
                corners += [ev.matrix_world @ mesh.vertices[i].co for i in range(0, len(mesh.vertices), step)]
                ev.to_mesh_clear()
    return corners


def _render_shot(bpy, shot, plan, frames_dir, color):
    from mathutils import Vector
    _clear(bpy)
    if not os.path.exists(shot["asset"]):
        raise ShotListError(f"shot '{shot['id']}': asset not found: {shot['asset']}")
    scene = bpy.context.scene
    # Before the import: the glTF importer converts clip times to frames at the scene's rate,
    # and a factory-startup scene is 24 fps.
    scene.render.fps, scene.render.fps_base = plan["fps"], 1.0
    _import(bpy, shot["asset"])
    for obj in scene.objects:
        # Godot collision helpers (-colonly / -convcolonly) are invisible in game; hide them too
        if obj.name.split(".")[0].endswith(("-colonly", "-convcolonly")):
            obj.hide_render = True

    if shot["action"]:
        start, end = _bind_action(bpy, shot)
        if shot["frames"]:
            start, end = shot["frames"]
    else:
        start, end = shot["frames"]
    timing = shot_timing(start, end, shot["loops"])
    if timing["shown"] > MAX_SHOT_FRAMES:
        raise ShotListError(f"shot '{shot['id']}': {timing['shown']} frames is over the "
                            f"{MAX_SHOT_FRAMES} frame limit; lower loops or frames")

    width, height = plan["resolution"]
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = 'PNG'
    shading = scene.display.shading
    shading.light = 'STUDIO'
    shading.color_type = color
    shading.show_cavity = True
    shading.show_object_outline = True
    shading.show_xray = False
    if scene.world is None:
        scene.world = bpy.data.worlds.new("_animatic_world")
    scene.world.color = (0.18, 0.18, 0.2)

    # One fixed orthographic camera per shot, framed on everything the clip reaches.
    step = max(1, timing["rendered"] // 12)
    corners = _bounds(bpy, sorted(set(list(range(timing["start"], timing["end"] + 1, step)) + [timing["end"]])))
    if not corners:
        raise ShotListError(f"shot '{shot['id']}': {os.path.basename(shot['asset'])} has no mesh to render")
    direction = Vector(VIEWS[shot["view"]]).normalized()
    rot = (-direction).to_track_quat('-Z', 'Y')
    right, up = rot @ Vector((1, 0, 0)), rot @ Vector((0, 1, 0))
    xs, ys = [c.dot(right) for c in corners], [c.dot(up) for c in corners]
    lo = Vector(map(min, *corners))
    hi = Vector(map(max, *corners))
    center, size = (lo + hi) / 2, max((hi - lo).length, 1e-3)
    span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
    center += right * ((max(xs) + min(xs)) / 2 - center.dot(right)) + up * ((max(ys) + min(ys)) / 2 - center.dot(up))
    margin = 1.4                                        # room for the labels
    if width >= height:                                 # ortho_scale spans the longer side
        scale = max(span_x, span_y * width / height) * margin
    else:
        scale = max(span_y, span_x * height / width) * margin
    cam_data = bpy.data.cameras.new("_animatic_cam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = max(scale, 1e-3)
    cam_data.clip_end = size * 20
    cam = bpy.data.objects.new("_animatic_cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.location = center + direction * size * 3
    cam.rotation_euler = rot.to_euler()

    os.makedirs(frames_dir, exist_ok=True)
    for frame in range(timing["start"], timing["end"] + 1):
        scene.frame_set(frame)
        scene.render.filepath = os.path.join(frames_dir, f"{frame:04d}.png")
        bpy.ops.render.render(write_still=True)
    return timing


def main(config=None):
    c = dict(CONFIG)
    c.update(config or {})
    if c.get("relink"):
        result = relink(c["relink"])
        if not result["ok"]:
            print("[animatic] FAILED:", result["error"])
        return result
    began = time.time()
    receipt = {"ok": False, "stage": "animatic", "paid_calls": 0, "shot_list": None,
               "input_sha256": None, "video": None, "shots": [],
               "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(began))}
    out_dir = None
    try:
        if not c.get("shot_list"):
            raise ShotListError("shot_list is required (path to the shot list JSON)")
        plan = load_shot_list(c["shot_list"])
        receipt["shot_list"] = os.path.abspath(os.path.expanduser(c["shot_list"]))
        receipt["name"] = plan["name"]
        out_dir = os.path.abspath(os.path.expanduser(
            c.get("out_dir") or os.path.join("~/pipeline_previews/animatic", plan["name"])))
        for shot in plan["shots"]:
            if not os.path.exists(shot["asset"]):
                raise ShotListError(f"shot '{shot['id']}': asset not found: {shot['asset']}")
        receipt["input_sha256"] = digest = input_hash(plan)

        previous = None if c.get("force") else find_passing_receipt(out_dir, digest)
        if previous and all(os.path.exists(previous.get(k) or "") for k in ("clean", "timeline", "fcpxml")):
            print(f"[animatic] inputs unchanged since {previous['receipt']}; skipped (force=true renders again)")
            return dict(previous, skipped=True)

        ffmpeg = shutil.which(os.path.expanduser(c["ffmpeg"]))
        if not ffmpeg:
            raise RuntimeError(f"ffmpeg not found ('{c['ffmpeg']}'); install it or pass ffmpeg=/path/to/ffmpeg")
        font = find_font(c.get("font"))
        import bpy
        receipt["tools"] = {"blender": bpy.app.version_string, "ffmpeg": tool_version([ffmpeg, "-version"])}
        receipt["labels"] = bool(font)
        if not font:
            print("[animatic] no label font found; the video will have no captions (pass font=/path/to.ttf)")

        shots_dir = os.path.join(out_dir, "shots")
        labelled_dir = os.path.join(out_dir, "labelled")
        os.makedirs(shots_dir, exist_ok=True)
        os.makedirs(labelled_dir, exist_ok=True)
        clips, labelled = [], []
        for shot in plan["shots"]:
            frames_dir = os.path.join(out_dir, "frames", shot["id"])
            shutil.rmtree(frames_dir, ignore_errors=True)
            timing = _render_shot(bpy, shot, plan, frames_dir, c["color"])
            caption_file = os.path.join(frames_dir, "caption.txt")
            with open(caption_file, "w", encoding="utf-8") as fh:
                fh.write(shot["caption"])
            pattern = os.path.join(frames_dir, "%04d.png")
            clip = os.path.join(shots_dir, shot["id"] + ".mp4")          # clean, for the editor
            _run(shot_command(ffmpeg, pattern, timing["start"], timing["rendered"],
                              shot["loops"], plan["fps"], clip))
            clips.append(clip)
            labelled.append(os.path.join(labelled_dir, shot["id"] + ".mp4"))
            _run(shot_command(ffmpeg, pattern, timing["start"], timing["rendered"],
                              shot["loops"], plan["fps"], labelled[-1], caption_file, font))
            receipt["shots"].append({"id": shot["id"], "asset": os.path.basename(shot["asset"]),
                                     "action": shot["action"], "view": shot["view"], "loops": shot["loops"],
                                     "frames": [timing["start"], timing["end"]],
                                     "frames_rendered": timing["rendered"], "frames_shown": timing["shown"],
                                     "clip": clip})
            print(f"[animatic] {shot['id']}: frames {timing['start']}-{timing['end']} x{shot['loops']}"
                  f" -> {timing['shown']} frames")

        video = os.path.join(out_dir, "review.mp4")
        clean = os.path.join(out_dir, "clean.mp4")
        for parts, target in ((labelled, video), (clips, clean)):
            list_file = os.path.join(os.path.dirname(parts[0]), "concat.txt")
            with open(list_file, "w", encoding="utf-8") as fh:
                for part in parts:
                    fh.write("file '" + part.replace("\\", "/").replace("'", "'\\''") + "'\n")
            _run(concat_command(ffmpeg, list_file, target))
        receipt.update(write_timeline_files(out_dir, build_timeline(plan, receipt["shots"])), clean=clean)
        if not c.get("keep_frames"):
            shutil.rmtree(os.path.join(out_dir, "frames"), ignore_errors=True)

        total = sum(s["frames_shown"] for s in receipt["shots"])
        receipt.update(ok=True, video=video, video_sha256=file_sha256(video), fps=plan["fps"], resolution=plan["resolution"],
                       frames_shown=total, duration_s=round(total / plan["fps"], 3))
        print(f"[animatic] {video}  ({receipt['duration_s']} s, {len(clips)} shots)")
    except Exception as exc:  # noqa: BLE001 - every failure gets a receipt, then is reported
        receipt["error"] = f"{type(exc).__name__}: {exc}"
        print("[animatic] FAILED:", receipt["error"])
    receipt["seconds"] = round(time.time() - began, 2)
    if out_dir is None:      # failed before the shot list named an output folder
        out_dir = os.path.abspath(os.path.expanduser(c.get("out_dir") or "~/pipeline_previews/animatic/_failed"))
    try:
        print("[animatic] receipt:", write_receipt(out_dir, receipt))
    except OSError as exc:
        print("[animatic] could not write a receipt:", exc)
    return receipt


def _under_blender():
    try:
        import bpy  # noqa: F401
        return True
    except ImportError:
        return False


def _parse_cli(cfg):
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1:]
    else:   # plain `python3 animatic.py relink=...`; under Blender every option follows "--"
        argv = [] if "bpy" in sys.modules or _under_blender() else sys.argv[1:]
    i = 0
    while i < len(argv):
        if argv[i] == "--config":
            with open(os.path.expanduser(argv[i + 1])) as fh:
                cfg.update(json.load(fh))
            i += 2
            continue
        if "=" in argv[i]:
            k, v = argv[i].split("=", 1)
            try:
                cfg[k] = json.loads(v)
            except ValueError:
                cfg[k] = v
        i += 1
    return cfg


if __name__ == "__main__":
    _result = main(_parse_cli(dict(CONFIG)))
    print("PIPELINE_RESULT " + json.dumps(_result))
    try:
        import bpy as _bpy
        _background = _bpy.app.background
    except ImportError:
        _background = True
    if _background:
        sys.exit(0 if _result.get("ok") else 1)
