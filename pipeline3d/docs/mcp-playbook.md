# MCP playbook: driving Blender and Godot from Claude

Use this when you want Claude Desktop or Claude Code to run the pipeline in the live
apps, where you can watch it work, instead of the headless `forge.py`. The prompts are
copy-paste ready. Swap `<...>` for your paths.

## Setup (≈ 15 min)

1. **Blender add-on**: download `addon.py` from
   [sphilius/blender-mcp](https://github.com/sphilius/blender-mcp) (this fork adds the
   screenshot, script and API tools) → Blender → Edit → Preferences → Add-ons → ▾ →
   *Install from Disk* → enable → N-panel → **BlenderMCP** → *Connect to MCP server*.
2. **Godot MCP** (optional): clone and build
   [Coding-Solo/godot-mcp](https://github.com/Coding-Solo/godot-mcp)
   (`npm install && npm run build`). Set `GODOT_PATH` to your Godot executable.
3. **Claude config**: copy [`../mcp/claude_desktop_config.json`](../mcp/claude_desktop_config.json)
   (Claude Desktop → Settings → Developer → Edit Config) or
   [`../mcp/mcp.json`](../mcp/mcp.json) (Claude Code, saved as `.mcp.json` in your project).
   Fill in the paths and any API keys, then restart Claude.

**Check prompt:**
> Check my MCP connections without changing anything: (1) Blender: get_scene_info, report the
> Blender version, whether Hyper3D Rodin is enabled, and list_pipeline_scripts. (2) Godot, if
> connected: list your tools and my Godot version.

Tool names differ between Godot MCP servers. Always tell Claude to list the tools first.

## Prompts by stage

### 1. Generate a body
> Using Blender MCP: generate a 3D model from `<refs/body_front.png>` with
> generate_3d_via_api (provider tripo, options {"face_limit": 15000, "quad": true, "texture": false}).
> Poll every 10 s until done, import it as "character_raw", then take a viewport screenshot
> from the front and side. Report the object names, triangle count and size in metres.
> Don't clean, decimate or rig yet.

Rodin alternative: use generate_hyper3d_model_via_images with tier "Gen-2" and mesh_mode "Quad".

### 2. Clean it
> Using Blender MCP run_script_file("cleanup_for_godot.py", {"import_path": null,
> "export_path": "<~/game/export/character.glb>", "target_tris": 12000, "target_height_m": 1.78,
> "origin": "FEET", "remove_floaters_below": 0.02}). Show me the report and a front + side
> screenshot. Flag anything with non_manifold_edges > 300 or pieces > 3.

### 3a. Quadruped rig + clips
> run_script_file("quadruped_rig.py", {"clip_prefix": "wolf_", "export_path": "<~/game/export/wolf.glb>"}).
> Then run render_preview.py for the side view on clips wolf_walk frame 6 and wolf_attack frame 39
> and show me both. If the legs bend the wrong way or the bones miss the legs, change the
> landmarks override (fractions of the bounding box) and rerun.

### 3b. Humanoid via Mixamo
> Export the cleaned character as FBX for Mixamo (Selected Objects, Path Mode Copy, embed
> textures, Apply Scalings FBX All) to `<handoff/character_for_mixamo.fbx>`, then tell me the
> Mixamo steps. I'll put the rigged file at `<incoming/character_rigged.fbx>` and the clips in
> `<incoming/clips/>`.

After you download the clips:
> run_script_file("merge_clips.py", {"character_path": "<incoming/character_rigged.fbx>",
> "clips_dir": "<incoming/clips>", "rename": {"standing_idle": "idle", "walking": "walk"},
> "export_path": "<export/character.glb>"}). Report the clips and any bone-name warnings.

### 3c. Clothing and armour
> With the rigged body in the scene, import `<incoming/jacket_raw.glb>`, run
> cleanup_for_godot.py on it with target_height_m null and origin "KEEP", fit it to the body
> in rest pose, then run transfer_weights.py with body "<Body mesh name>" and targets
> ["<Jacket>"]. Pose the armature at 45° shoulder and knee bends and show me a screenshot.

### 4. Animate from a reference video (Stefan's Seedance workflow)
> I've saved reference clips of the wolf in `<refs/motion/>` (walk, attack, death). The wolf
> is rigged with quadruped_rig.py. For each clip: describe the key poses and their timing at
> 30 fps, then key the pose bones over Blender MCP (rotation_euler, XYZ) on an action named
> wolf_<clip>, in place, starting at frame 0, with the contact frames where the video shows
> them. Push each action to its own NLA track. After each clip, render_preview the side view
> at 3 key frames and compare with the video.

### 5. Export and drop into Godot
> run_script_file("export_for_godot.py", {"export_path": "<export/wolf.glb>",
> "copy_to": "<~/pipeline3d_game/assets>"}). Then with Godot MCP: run the project's asset
> viewer scene and return the debug output. List every `[pipeline_import]` line.

### 6. Godot audit (Godot MCP or terminal)
> Run `godot --headless --path <game> -s res://tools/asset_audit.gd -- res://assets`
> and summarise errors and warnings per asset. Suggest fixes in pipeline terms (which script
> and which CONFIG value).

### 7. Review the cut in FilmCraft (optional)

`animatic.py` writes an editor handoff next to `review.mp4`: `review.fcpxml` (FCPXML 1.9, one clip
and one marker per shot), unlabelled `shots/*.mp4` and `clean.mp4`, `captions.srt` and
`timeline.json`. [FilmCraft](https://github.com/storytold/filmcraft) imports FCPXML 1.9 to 1.11 and
has its own MCP server, so an agent can open the cut and try edits.

Checked on 2026-12-13 against FilmCraft 0.21.1 built from source on Linux, no window: the wolf
review imported with all 5 clips linked and none offline, the sequence came in at the shot list's
size, frame rate and length, every cut point and marker matched `timeline.json`, `captions.srt`
imported as 5 captions, and FilmCraft's own export had the same frame count. FilmCraft is alpha, so
check again after an upgrade. The same check from a shell:

```bash
FC=/path/to/filmcraft-cli        # cargo build --release -p filmcraft-cli, or a release build
$FC --save-as cut.fcproj exec file.import 'paths=["/abs/out_dir/review.fcpxml"]'   # linkedMedia, offlineMedia
$FC --project cut.fcproj inspect sequence          # durationFrames, items[].endFrame, markers[]
$FC --project cut.fcproj --save exec captions.import path=/abs/out_dir/captions.srt
$FC --project cut.fcproj export /abs/out_dir/from_filmcraft.mp4
```

Setup, from FilmCraft's own agent docs (`docs/agents.md` upstream; check them, FilmCraft is alpha):

```bash
# No window needed. Register the headless server with Claude Code for this project only:
claude mcp add --scope local filmcraft -- /usr/bin/filmcraft-cli mcp --headless
# Windows: %LOCALAPPDATA%\Programs\ArtCraft\FilmCraft\filmcraft-cli.exe
# To drive an open window instead, drop --headless and turn on
# Settings > AI Integrations > "Let AI agents use this window". Turn it off again afterwards.
```

FilmCraft's server is **not confined to a folder**: it can read and write anything your user can.
Prefer a throwaway machine or container, and keep window access off outside editing sessions.

If the output folder moved since it was rendered, fix the media paths first:
`python3 pipeline3d/blender/animatic.py relink=/path/to/out_dir`.

First prompt (read-only). `animatic.py` writes it with this run's numbers to `filmcraft_prompt.txt`:

> Use the FilmCraft MCP connection. Import review.fcpxml from this folder into a new project,
> without changing anything else. Check the size, frame rate, duration in frames and clip count
> against timeline.json, and compare every cut point. Report offline media, any differences and
> whether the shot markers survived. If a tool is missing, stop and name the exact missing
> capability. Do not change preferences, publish, or overwrite media.

First edit prompt (works on a copy):

> Work on a new copy of the project only. If you cannot save a separate copy, stop. Make an
> alternate cut that holds on the attack shot for 12 more frames by repeating its last frame, and
> leave every other shot as it is. Export a separate preview. Leave the original project and all
> media unchanged, and list exactly what you changed.

Run on the wolf cut over the MCP server, 2026-12-13 (FilmCraft 0.21.1, headless, Linux): one
`command_run` did the edit, `clip.insertFrameHoldSegment` with the attack clip's id, `time` set to
its last frame in ticks (254016000000 per second) and `seconds` 0.4. The cut went from 443 to 455
frames, frames 401 to 413 were the last attack frame, and every other frame matched the first
export. Three things to know:

- The server does not save by itself. Copy the `.fcproj` first, open the copy with
  `mcp --project copy.fcproj`, and end with `file.save`. Hash the original before and after.
- Sequence markers do not ripple. The marker of every shot after the hold stays where it was
  (death stayed on frame 402, the shot now starts on 414), so move them or ignore them.
- Captions ripple, but the held frames get no caption (12 frames with none here).

## Karambit benchmark (from `2026-09-23-karambit-benchmark-runbook`)

| Runbook step | Now |
| --- | --- |
| 0.3 Blender MCP | Install this fork's `addon.py` so `run_script_file` and the screenshot tool exist |
| 3 Rodin body | Prompt 1 above (Tripo or Rodin `mesh_mode: "Quad"`), or `forge.py manifests/fighter.json` |
| 4 Clean the body | Prompt 2, or it happens inside forge |
| 5 Build the karambit | `run_script_file("build_karambit.py")`: 576 tris, χ = 0, origin at the ring centre (tested) |
| 6 Mixamo | Prompt 3b; forge's rig stage stops here with the same steps |
| 7 Into Godot | `export_for_godot.py` with `copy_to` + Godot MCP, or forge's `godot` stage |
| 8-10 Tune, score, decide | Unchanged. That part is your judgement |

The shaders and `benchmark_room.gd` from the benchmark kit go into `shaders/` and `scripts/`
of a project made from `godot_template/`. The folder layout matches.
