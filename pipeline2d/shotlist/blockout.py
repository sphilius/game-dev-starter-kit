"""Shot list -> the 3D blocking as a video, stills and a .blend with one camera per shot.

    blender -b --factory-startup -P pipeline2d/shotlist/blockout.py -- \
        shots=book.shots.json out_dir=myfilm [size=1080x1920] [fps=24] [stills=true]

Writes blockout.mp4 (each shot held for its length), blockout/NN-id.png and blockout.blend, where every
shot is a collection with its own camera, bound to a timeline marker. Replace the mannequins with real
characters there and the cameras still fit. Workbench render: no GPU, no cost. Needs ffmpeg for the video.
"""

import math
import os
import subprocess
import sys

import bpy
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shotlist import kit  # noqa: E402
from shotlist import shots as sl  # noqa: E402
from shotlist import stage as st  # noqa: E402

UP = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # stage y-up to Blender z-up


def mesh_for(q, cache):
    key = (q["shape"], round(q["r"], 4), round(q["h"], 4), round(q["d"], 4))
    if key in cache:
        return cache[key]
    import bmesh
    bm = bmesh.new()
    size = (q["r"], q["h"], q["d"] or 1)
    if q["shape"] in ("box", "egg", "cyl", "cone", "wedge", "wall"):
        if q["shape"] == "box":
            bmesh.ops.create_cube(bm, size=1)
        elif q["shape"] == "egg":
            bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=14, radius=.5)
        elif q["shape"] in ("cyl", "cone"):  # Blender's stand along z, the stage's along y
            bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=.5, radius2=.5 if q["shape"] == "cyl" else 0, depth=1)
            bmesh.ops.rotate(bm, matrix=Matrix.Rotation(-math.pi / 2, 3, "X"), verts=bm.verts)
        elif q["shape"] == "wall":
            bm.faces.new([bm.verts.new(v) for v in ((-.5, -.5, 0), (.5, -.5, 0), (.5, .5, 0), (-.5, .5, 0))])
        else:
            a, b, c, d, e, f = (bm.verts.new(v) for v in ((-.5, -.5, .5), (.5, -.5, .5), (0, .5, .5), (-.5, -.5, -.5), (.5, -.5, -.5), (0, .5, -.5)))
            for face in ((a, b, c), (e, d, f), (a, c, f, d), (b, e, f, c), (a, d, e, b)):
                bm.faces.new(face)
        bmesh.ops.scale(bm, vec=size, verts=bm.verts)
        if q["shape"] == "egg":
            for f in bm.faces:
                f.smooth = True
    else:  # a ball, pulled apart along y for a capsule
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=q["r"])
        bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
        for v in bm.verts:
            if abs(v.co.y) > 1e-6:
                v.co.y += math.copysign(q["h"] / 2, v.co.y)
        for f in bm.faces:
            f.smooth = True
    me = bpy.data.meshes.new("-".join(map(str, key)))
    bm.to_mesh(me)
    bm.free()
    cache[key] = me
    return me


def colour(hexcode):
    lin = [(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
           for v in (int(hexcode[i:i + 2], 16) / 255 for i in (1, 3, 5))]
    return (*lin, 1)


def lit(hexcode, light):
    """A colour under one of the kit's lights. Workbench has no lamps, so the light is mixed into the paint."""
    land = kit.light_on(light)[1]
    return (*(min(1, a * b) for a, b in zip(kit.linear(hexcode), land)), 1)


def build(book, size, fps):
    scene = bpy.context.scene
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    r = scene.render
    r.engine, r.fps = "BLENDER_WORKBENCH", fps
    r.resolution_x, r.resolution_y, r.resolution_percentage = size[0], size[1], 100
    r.image_settings.file_format = "PNG"
    sh = scene.display.shading
    sh.light, sh.color_type, sh.show_object_outline, sh.show_cavity = "STUDIO", "OBJECT", True, True
    sh.show_backface_culling = True  # a camera outside a room looks in through its walls
    scene.world = scene.world or bpy.data.worlds.new("sky")
    scene.view_settings.view_transform = "Standard"
    floor = bpy.data.meshes.new("floor")
    floor.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
    cast, cache, out = {c["id"]: c for c in book["cast"]}, {}, []
    for i, (shot, (a, b)) in enumerate(zip(book["shots"], sl.frames(book, fps))):
        name = f"{i + 1:02}-{shot['id']}"
        col = bpy.data.collections.new(name)
        scene.collection.children.link(col)
        place, light = shot["scene"], shot["scene"]["light"]
        ob = bpy.data.objects.new(f"{name} floor", floor)
        ob.color = lit(kit.SETS[place["set"]][2], light) if place["set"] else (.62, .76, .8, 1) if light == "plain" else lit("#c4d5da", light)
        col.objects.link(ob)
        scene.world.color = colour(kit.LIGHTS[light][2])[:3]
        scene.world.keyframe_insert("color", frame=a)
        parts = [(q, lit(cast[f["who"]]["colour"] if f["who"] in cast else f.get("colour") or "#c9d3d6", light), cast.get(f["who"], {}).get("name", "extra"))
                 for f in shot["stage"]["figs"] for q in st.figure_parts(f)[0]]
        parts += [(st.box_part(q), lit(q.get("colour") or "#dfe7ea", light), "box") for q in shot["stage"]["boxes"]]
        parts += [(q, colour(c) if q.get("tone") == kit.GLOW else lit(c, light), "place") for q, c in st.set_parts(place)]
        for o in shot["stage"]["items"]:
            for q in st.item_parts(o):
                c = st.item_colour(o, q)
                parts.append((q, colour(c) if q["tone"] == kit.GLOW else lit(c, light), kit.ITEMS[o["kind"]][0]))
        for q, rgba, label in parts:
            ob = bpy.data.objects.new(f"{name} {label}", mesh_for(q, cache))
            ob.matrix_world = UP @ Matrix((q["m"][:4], q["m"][4:8], q["m"][8:], (0, 0, 0, 1)))
            ob.color = rgba
            col.objects.link(ob)
        c = shot["stage"]["cam"]
        k = st.camera(c)
        cam = bpy.data.cameras.new(name)
        cam.sensor_fit, cam.sensor_height, cam.clip_start = "VERTICAL", 24, .02
        cam.lens = c["lens"] * min(1, size[0] / size[1] / shot["aspect"])  # a narrower film still shows the whole panel
        ob = bpy.data.objects.new(name + " camera", cam)
        ob.matrix_world = UP @ Matrix([[k["right"][j], k["up"][j], k["back"][j], k["pos"][j]] for j in range(3)] + [[0, 0, 0, 1]])
        col.objects.link(ob)
        scene.timeline_markers.new(name, frame=a).camera = ob
        # shots share one space, so each collection's objects only show during their own frames
        for o in col.objects:
            for f, hidden in ((a - 1, True), (a, False), (b, True)):
                o.hide_render = o.hide_viewport = hidden
                o.keyframe_insert("hide_render", frame=f)
                o.keyframe_insert("hide_viewport", frame=f)
        out.append((name, ob, a, b))
    for action in bpy.data.actions:  # the sky changes on the cut, not across the shot
        for curve in getattr(action, "fcurves", []):
            if curve.data_path == "color":
                for key in curve.keyframe_points:
                    key.interpolation = "CONSTANT"
    scene.frame_start, scene.frame_end = 0, out[-1][3] - 1
    return out


def main(argv):
    opts = dict(a.split("=", 1) for a in argv)
    book = sl.load(opts["shots"])
    out, fps = os.path.abspath(opts.get("out_dir", ".")), int(opts.get("fps", 24))
    film = sl.film_file(book, opts.get("size", "1080x1920"), fps)
    os.makedirs(os.path.join(out, "blockout"), exist_ok=True)
    scene, listing = bpy.context.scene, []
    for name, cam, a, b in build(book, film["size"], fps):
        scene.frame_set(a)
        scene.camera = cam
        scene.render.filepath = os.path.join(out, "blockout", name + ".png")
        bpy.ops.render.render(write_still=True)
        listing.append((scene.render.filepath, b - a))
    scene.frame_set(0)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "blockout.blend"))
    if opts.get("stills") != "true":
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for path, n in listing:
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{n / fps:.6f}", "-i", path]
        cmd += ["-filter_complex", "".join(f"[{i}:v]trim=end_frame={n},setsar=1[v{i}];" for i, (_, n) in enumerate(listing))
                + "".join(f"[v{i}]" for i in range(len(listing))) + f"concat=n={len(listing)}:v=1,format=yuv420p[v]",
                "-map", "[v]", "-r", str(fps), "-c:v", "libx264", "-crf", "20", "-movflags", "+faststart", os.path.join(out, "blockout.mp4")]
        subprocess.run(cmd, check=True)
    print(f"BLOCKOUT_OK {len(listing)} shots, {film['end']} frames, {out}")


if __name__ == "__main__":
    try:
        main(sys.argv[sys.argv.index("--") + 1:])
    except Exception as exc:  # Blender exits 0 on a script error unless told otherwise
        print(f"BLOCKOUT_FAILED {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
