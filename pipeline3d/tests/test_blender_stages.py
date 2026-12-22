"""
test_blender_stages.py - run every Blender stage script on fixtures and assert on the reports.

    blender -b --factory-startup -P pipeline3d/tests/test_blender_stages.py -- out_dir=/tmp/p3d

Produces, in out_dir:
    fixtures/        quadruped_raw.glb, humanoid_raw.glb
    export/          character.glb, karambit.glb, wolf.glb, wolf_geared.glb, wolf_merged.glb, crate.glb
    previews/        PNG renders of the results
    animatic/        review.mp4, per-shot clips and receipts (when ffmpeg is installed)
and exits non-zero on the first failed check.
"""

import bpy
import json
import os
import runpy
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "blender")
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(dict(a.split("=", 1) for a in argv if "=" in a).get("out_dir", "/tmp/p3d"))
EXPORT = os.path.join(OUT, "export")
FX = os.path.join(OUT, "fixtures")
results = {}


def stage(name):
    return runpy.run_path(os.path.join(SCRIPTS, name + ".py"))


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)


def check(label, cond, detail=""):
    print(f"[test] {'PASS' if cond else 'FAIL'} {label} {detail}")
    if not cond:
        print(json.dumps(results, indent=1, default=str))
        sys.exit(1)


# --- fixtures (separate process: it exits when done)
subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "-P", os.path.join(HERE, "make_fixtures.py"),
                "--", f"out_dir={FX}"], check=True, stdout=subprocess.DEVNULL)

# --- 1. cleanup: fragmented, split, wrongly scaled humanoid
r = stage("cleanup_for_godot")["main"]({
    "import_path": os.path.join(FX, "humanoid_raw.glb"), "export_path": os.path.join(EXPORT, "character.glb"),
    "target_tris": 3000, "target_height_m": 1.78, "origin": "FEET", "remove_floaters_below": 0.05})
results["cleanup"] = r
check("cleanup ok", r["ok"], r.get("error", ""))
check("cleanup height 1.78", abs(r["dimensions_m"][2] - 1.78) < 0.01, r["dimensions_m"])
check("cleanup tri budget", r["tris"] <= 3000, r["tris"])
check("cleanup dropped floating crumb", r["floaters_removed"] == 1, r["floaters_removed"])

# --- 2. procedural karambit
clear()
r = stage("build_karambit")["main"]({"export_path": os.path.join(EXPORT, "karambit.glb")})
results["karambit"] = r
check("karambit watertight with one hole", r["ok"] and r["chi"] == 0, f"chi={r['chi']} tris={r['tris']}")
# An export with nothing selected still writes a valid but empty GLB (~130 bytes): catch that.
kb = os.path.getsize(os.path.join(EXPORT, "karambit.glb"))
check("karambit GLB has geometry", kb > 2000, f"{kb} bytes")

# --- 3. quadruped auto-rig + clips
clear()
r = stage("quadruped_rig")["main"]({"import_path": os.path.join(FX, "quadruped_raw.glb"), "clip_prefix": "wolf_",
                                   "export_path": os.path.join(EXPORT, "wolf.glb")})
results["quadruped"] = r
check("quadruped rigged", r["ok"] and r["bones"] == 39, f"bones={r['bones']} (31 + 8 volume helpers) skin={r['skinning']}")
check("quadruped 4 clips", [c["name"] for c in r["clips"]] == ["wolf_idle", "wolf_walk", "wolf_attack", "wolf_death"])
check("quadruped faces -Y", r["bounds_m"]["length"] > r["bounds_m"]["width"])

# --- 4. weight transfer: a collar + saddle "garment" on the rigged wolf
body = bpy.data.objects[r["mesh"]]
arm = bpy.data.objects[r["armature"]]
head = arm.data.bones["neck_01"].head_local
bpy.ops.mesh.primitive_torus_add(major_radius=0.16, minor_radius=0.035, location=head, rotation=(1.2, 0, 0))
collar = bpy.context.object
collar.name = "Collar"
spine = arm.data.bones["spine_02"].head_local
bpy.ops.mesh.primitive_cube_add(size=0.3, location=(spine.x, spine.y, spine.z + 0.18))
saddle = bpy.context.object
saddle.name = "Saddle"
saddle.scale = (1.3, 1.5, 0.3)
r = stage("transfer_weights")["main"]({"body": body.name, "targets": ["Collar", "Saddle"],
                                       "export_path": os.path.join(EXPORT, "wolf_geared.glb")})
results["weights"] = r
check("weights transferred", r["ok"], r.get("targets"))
check("collar follows neck/head bones",
      any(g.name.startswith(("neck", "spine_03", "head")) for g in collar.vertex_groups if
          any(vg.group == g.index and vg.weight > 0.3 for v in collar.data.vertices for vg in v.groups)))

# --- 4b. bend test: every leg joint bent 90 deg keeps its thickness (volume helper bones)
r = stage("bend_test")["main"]({"import_path": os.path.join(EXPORT, "wolf.glb")})
results["bend_test"] = r
check("joints keep thickness at 90 deg", r["ok"],
      {k: ("hinge" if v["hinge"] else v["retention"]) for k, v in r.get("joints", {}).items()})

# --- 5. UDIM -> 0-1
clear()
bpy.ops.mesh.primitive_plane_add()
plane = bpy.context.object
for d in plane.data.uv_layers.active.data:
    d.uv.x += 1.0                      # whole mesh on tile 1002
bpy.ops.mesh.primitive_plane_add(location=(3, 0, 0))
r = stage("udim_to_01")["main"]({})
results["udim"] = r
check("udim shifted", all(0 <= d.uv.x <= 1 for d in plane.data.uv_layers.active.data), r)

# --- 6. bake: raw textured quadruped -> decimated copy
clear()
bpy.ops.import_scene.gltf(filepath=os.path.join(FX, "quadruped_raw.glb"))
high = next(o for o in bpy.context.scene.objects if o.type == 'MESH')
mat = bpy.data.materials.new("fur")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
noise = nt.nodes.new("ShaderNodeTexNoise")
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.25, 0.18, 0.12, 1)
ramp.color_ramp.elements[1].color = (0.8, 0.75, 0.7, 1)
nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
high.data.materials.clear()
high.data.materials.append(mat)
low = high.copy()
low.data = high.data.copy()
low.name = "WolfLow"
bpy.context.scene.collection.objects.link(low)
low.data.materials.clear()
while low.data.uv_layers:
    low.data.uv_layers.remove(low.data.uv_layers[0])
dec = low.modifiers.new("d", 'DECIMATE')
dec.ratio = 0.3
with bpy.context.temp_override(object=low, active_object=low, selected_objects=[low]):
    bpy.ops.object.modifier_apply(modifier="d")
r = stage("bake_diffuse")["main"]({"high": high.name, "low": low.name, "size": 256,
                                   "out_dir": os.path.join(OUT, "bakes")})
results["bake"] = r
check("bake wrote color map", r["ok"] and os.path.exists(r["color"]), r)

# --- 7. merge clips: split wolf.glb into one file per clip, then merge them back
clear()
clip_dir = os.path.join(OUT, "clips")
os.makedirs(clip_dir, exist_ok=True)
bpy.context.scene.render.fps = 30          # glTF import rescales keys to the scene fps
for clip in ["wolf_idle", "wolf_walk", "wolf_attack", "wolf_death"]:
    clear()
    bpy.ops.import_scene.gltf(filepath=os.path.join(EXPORT, "wolf.glb"))
    arm = next(o for o in bpy.context.scene.objects if o.type == 'ARMATURE')
    for t in list(arm.animation_data.nla_tracks):
        if t.name != clip:
            arm.animation_data.nla_tracks.remove(t)
    for o in bpy.context.scene.objects:
        o.select_set(o.type == 'ARMATURE')
    bpy.ops.export_scene.gltf(filepath=os.path.join(clip_dir, clip.replace("wolf_", "Wolf ") + ".glb"),
                              export_format='GLB', use_selection=True, export_animation_mode='NLA_TRACKS')
clear()
r = stage("merge_clips")["main"]({"character_path": os.path.join(EXPORT, "wolf.glb"), "clips_dir": clip_dir,
                                 "rename": {"wolf_idle": "idle", "wolf_walk": "walk"},
                                 "export_path": os.path.join(EXPORT, "wolf_merged.glb")})
results["merge"] = r
names = sorted(c["name"] for c in r["clips"])
check("merged 4 clips with renames", r["ok"] and "idle" in names and "walk" in names and len(names) == 4, names)
lengths = {c["name"]: c["frames"][1] - c["frames"][0] for c in r["clips"]}
check("merged clip lengths preserved", abs(lengths["idle"] - 75) < 1.01 and abs(lengths["walk"] - 25) < 1.01, lengths)

# --- 8. export a static prop with convex collision
clear()
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.5))
bpy.context.object.name = "Crate"
r = stage("export_for_godot")["main"]({"export_path": os.path.join(EXPORT, "crate.glb"), "collision": "convex"})
results["export"] = r
check("prop exported with collision helper", r["collision_helpers"] == ["Crate-convcolonly"], r)

# --- 9. animatic: shot list -> review.mp4 with a receipt (needs ffmpeg; skipped without it)
import shutil  # noqa: E402
if shutil.which("ffmpeg") and shutil.which("ffprobe"):
    anim_dir = os.path.join(OUT, "animatic")
    os.makedirs(anim_dir, exist_ok=True)
    shot_list = os.path.join(anim_dir, "shots.json")
    with open(shot_list, "w") as fh:
        json.dump({"name": "wolf_test", "fps": 30, "resolution": [320, 180], "shots": [
            {"id": "walk_side", "asset": "../export/wolf.glb", "action": "wolf_walk", "view": "side", "loops": 2},
            {"id": "idle_front", "asset": "../export/wolf.glb", "action": "wolf_idle", "view": "front",
             "frames": [1, 10], "caption": "Idle: front, it's 10 frames"}]}, fh)
    animatic = stage("animatic")["main"]
    r = animatic({"shot_list": shot_list, "out_dir": anim_dir})
    results["animatic"] = r
    check("animatic ok", r["ok"], r.get("error", ""))
    shown = [s["frames_shown"] for s in r["shots"]]
    check("animatic loop drops the repeated frame", shown == [50, 10], shown)
    probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                            "stream=nb_read_frames,width,height,r_frame_rate", "-of", "json", r["video"]],
                           capture_output=True, text=True, check=True)
    stream = json.loads(probe.stdout)["streams"][0]
    check("animatic video matches the shot list",
          (int(stream["nb_read_frames"]), stream["width"], stream["height"], stream["r_frame_rate"])
          == (60, 320, 180, "30/1"), stream)
    check("animatic receipt on disk", os.path.exists(r["receipt"]) and r["paid_calls"] == 0, r["receipt"])
    from xml.etree import ElementTree as ET  # noqa: E402
    xml_clips = ET.parse(r["fcpxml"]).getroot().findall(".//spine/asset-clip")
    check("animatic FCPXML cut matches the video",
          [(c.get("offset"), c.get("duration")) for c in xml_clips] == [("0/30s", "50/30s"), ("50/30s", "10/30s")],
          [(c.get("offset"), c.get("duration")) for c in xml_clips])
    counts = []
    for name in ["clean.mp4", "shots/walk_side.mp4", "shots/idle_front.mp4"]:
        pr = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                             "stream=nb_read_frames", "-of", "csv=p=0", os.path.join(anim_dir, name)],
                            capture_output=True, text=True, check=True)
        counts.append(int(pr.stdout.strip().strip(",")))
    check("animatic clean cut and clips have the timeline's frames", counts == [60, 50, 10], counts)
    with open(r["captions"]) as fh:
        srt = fh.read()
    check("animatic captions timed to the shots",
          "00:00:00,000 --> 00:00:01,667" in srt and "00:00:01,667 --> 00:00:02,000" in srt, srt)
    r2 = animatic({"shot_list": shot_list, "out_dir": anim_dir})
    check("animatic unchanged inputs are skipped", r2.get("skipped") is True and r2["receipt"] == r["receipt"], r2)
    r3 = animatic({"shot_list": shot_list, "out_dir": anim_dir, "force": True})
    check("animatic force renders again", r3["ok"] and not r3.get("skipped") and r3["receipt"] != r["receipt"])
    with open(shot_list) as fh:
        bad = json.load(fh)
    bad["shots"][0]["action"] = "wolf_moonwalk"
    with open(shot_list, "w") as fh:
        json.dump(bad, fh)
    r4 = animatic({"shot_list": shot_list, "out_dir": anim_dir})
    # A fresh Blender starts at 24 fps; the first shot must still be timed at the shot list's 30.
    fresh_dir = os.path.join(OUT, "animatic_fresh")
    os.makedirs(fresh_dir, exist_ok=True)
    fresh_list = os.path.join(fresh_dir, "shots.json")
    with open(fresh_list, "w") as fh:
        json.dump({"name": "wolf_fresh", "fps": 30, "resolution": [160, 90], "shots": [
            {"id": "idle", "asset": "../export/wolf.glb", "action": "wolf_idle"}]}, fh)
    fresh = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "-P",
                            os.path.join(SCRIPTS, "animatic.py"), "--", f"shot_list={fresh_list}",
                            f"out_dir={fresh_dir}"], capture_output=True, text=True)
    line = next((ln for ln in fresh.stdout.splitlines() if ln.startswith("PIPELINE_RESULT ")), "{}")
    r5 = json.loads(line.replace("PIPELINE_RESULT ", "", 1))
    check("animatic times the first shot at the shot list fps (idle 2.5 s = 76 frames)",
          r5.get("ok") and r5["shots"][0]["frames_shown"] == 76, r5.get("shots") or fresh.stdout[-400:])
    check("animatic unknown clip fails with a receipt",
          not r4["ok"] and "wolf_moonwalk" in r4["error"] and r4["receipt"].endswith("-failed.json"), r4)
else:
    print("[test] SKIP animatic (ffmpeg/ffprobe not on PATH)")

# --- 10. optional combat clips (run, bite timed to a game's attack, hurt)
clear()
r = stage("quadruped_rig")["main"]({"import_path": os.path.join(FX, "quadruped_raw.glb"),
                                   "clips": ["run", "bite", "hurt"], "bite_frames": 21, "bite_contact_frame": 10})
results["quadruped_combat"] = r
clips = {c["name"]: (c["frames"], c["loop"]) for c in r["clips"]}
check("optional clips", clips == {"run": (15, True), "bite": (21, False), "hurt": (11, False)}, clips)
arm = bpy.data.objects[r["armature"]]
act = bpy.data.actions["bite"]
jaw = [fc for fc in act.fcurves if fc.data_path == 'pose.bones["jaw"].rotation_euler' and fc.array_index == 0][0]
opening = {f: abs(jaw.evaluate(f)) for f in range(22)}
widest = max(opening, key=opening.get)
check("bite jaw opens before and shuts at the contact frame", widest < 10 and opening[10] < 0.05 and opening[widest] > 0.4,
      {"widest_frame": widest, "at_contact": round(opening[10], 3)})

# --- previews for human/agent review
clear()
stage("render_preview")["main"]({"import_path": os.path.join(EXPORT, "character.glb"),
                                 "out_dir": os.path.join(OUT, "previews"), "prefix": "character",
                                 "views": ["front", "side"], "resolution": 384})

with open(os.path.join(OUT, "test_report.json"), "w") as fh:
    json.dump(results, fh, indent=1, default=str)
print("[test] ALL BLENDER STAGES PASSED ->", OUT)
sys.exit(0)
