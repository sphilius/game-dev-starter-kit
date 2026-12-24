# pipeline2d: the shot builder

Turns paintings and short video clips into finished 2D shots: it cuts figures out, bends them on joints,
times them to the sound, moves a camera over them, adds drawn effects and joins the shots with the audio.
It runs on the processor, costs nothing, and needs no Blender.

Each shot is one small JSON file, so many people or agents can work on one film at the same time.

## Start

```bash
pip install -r pipeline2d/requirements.txt        # Python 3.11 or newer, and ffmpeg
cd pipeline2d
python example/paint.py                           # draws the example's pictures
python -m shotbuilder --film example/film.json build --to out/example.mp4
```

The first time a shot uses `"figure"` or repaints a background, two free models (Apache-2.0, about 385 MB
together) are downloaded to `~/.cache/shotbuilder`. The example needs neither.

## Commands

All take `--film path/to/film.json` before the command. A shot is named by its number (`3`), its id
(`03-kick`) or a range (`1..8`).

| Command | What it does |
| --- | --- |
| `check` | Reads everything and draws nothing. Lists mistakes, shots waiting for paintings, and things to look at. Seconds. |
| `grid ART` | A painting with its pixel numbers on it, for reading off joints and outlines. `--area LEFT TOP RIGHT BOTTOM` zooms in. |
| `layer SHOT` | The cut-outs and repainted backgrounds, on pink. |
| `rig SHOT` | The joints on the painting. Colours show what each joint carries. |
| `sheet SHOT` | Many frames of a shot on one picture. The quickest way to judge movement. `--frames 0,hit,hit+2,end` |
| `still SHOT FRAMES` | Single full-size frames. |
| `build [SHOTS]` | Renders and joins, with sound. `--draft` is half size without blur. `--phone 9` also makes a copy under 9 MB. |

`build` keeps every finished piece. Change one shot and only that shot is drawn again.

## A shot, from painting to clip

1. `grid` the painting and write down the joints.
2. Write the shot file (below). `check` it.
3. `layer`, then `rig`: is the cut-out clean, does each joint carry the right part?
4. `sheet`: does it move well? Change numbers and look again. This takes seconds.
5. `build` that shot.

## The film file

```json
{
 "name": "Example", "size": [1080, 1920], "fps": 24,
 "art": ["paintings", "clips"], "sound": "mix.wav", "words": "words.json",
 "marks": {"punch": 17, "kick": 31},
 "stand_in": "old-version.mp4",
 "shots": [{"file": "shots/01-run.json", "start": 0, "title": "He runs in", "sees": "What the shot shows"}],
 "end": 141
}
```

- **marks** are named film frames, usually the hits in the sound. Shots say `"punch"`, `"punch+2"` or `"end-6"`
  instead of numbers. Move the mark and everything tied to it moves.
- **stand_in** plays, labelled, wherever a shot's file or paintings don't exist yet. The film is always whole and in time.
  Use `["clip.mp4", 40]` when the clip's frame 40 belongs to film frame 0. Without a stand-in you get a card.
- **words** (`[{"text", "words": [{"w", "start", "end"}]}]`, seconds) lets a mouth follow a line by itself.
- **rules**: `min_shot_frames` 6, `max_still_seconds` 0.8, `max_enlarge` 1.7. `check` and `build` report what breaks them.
- **grade** is an ffmpeg filter for the whole film.

## The shot file

```json
{
 "title": "Palm strike", "space": "yard",
 "camera": {"at": [[0, [800, 1370]], ["palm", [800, 1260], "slam"]], "wide": [[0, 1500], ["palm", 1180, "slam"]],
            "shake": [{"f": "palm", "size": 46}]},
 "layers": [
  {"name": "yard", "art": "clash", "remove": "figure", "depth": 1.5},
  {"name": "fighter", "art": "clash", "cut": "figure",
   "joints": {"hips": [1040, 1660], "chest": [1060, 1330, "hips"], "neck": [1080, 1130, "chest", 1080, 900]},
   "pose": {"chest": {"turn": [[0, 8], ["palm", 0, "slam"]]}}},
  {"name": "lines", "fx": "burst", "show": ["palm", "palm+4"]}
 ]
}
```

Layers are drawn first to last. Positions are pixels of the `space` painting, so numbers read off a `grid` can be used as they are.

**Values.** Anything that can move is a number, or keys: `[[frame, value, ease], ...]`. The ease says how the value
travels *into* that key: `line`, `smooth` (default), `in`, `out`, `slam` (hangs, then falls: strikes), `snap` (leaves at once),
`back` (runs past and returns), `spring`, `hold`.

**Camera.** `at` (centre), `wide` (how many pixels fit across), `turn`, `shake`, `blur` (how long the shutter stays open, 0 to 1).
It never shows past the painting's edge unless `"loose": true`.

**Every layer.** `name`, `note`, `show` (`[first, last]`, or several), `at`, `anchor` (the point of the picture that sits on `at`),
`scale`, `turn`, `flip`, `fade`, `depth` (more than 1 is further away and slides less), `screen` (stuck to the frame),
`on` (2 = drawn on twos), `blur` (0 keeps it crisp), `held_by` (`["Master", "hand"]`: rides on a joint of another layer, such as a
weapon in a hand).

**One layer is one of these.**

| Kind | Fields |
| --- | --- |
| Painting, `"art"` | `cut`, `remove`, `fill`, `grow`, `ink` (black-and-white flash), `joints`, `pose`, `front`, `swap` |
| Several drawings of one figure, `"drawings"` | a list of `{"art", "joints", "f", "arrive", "ease", "swap_at", "over"}`: the figure swings from one drawing into the next, arriving on frame `f` |
| Video clip, `"clip"` | `cut`, `take`, `fit`, `sharpen`. `take` is a list of clip frames, keys, or `{"from": 0, "step": 2}` |
| Effect, `"fx"` | `burst`, `streaks`, `star`, `wash`, `leaves`, `dust`, `chips`, `shadow` |

**Effects.** All take `seed` (another number, another pattern) and `colour`.

| Effect | What it is | Fields |
| --- | --- | --- |
| `burst` | Lines racing in from the edges: a hit | `count`, `inner`, `width`, `size`, `every` (frames each pattern lasts) |
| `streaks` | Speed lines. Use `turn` to slant them | `count`, `thick`, `size`, `every` |
| `star` | A flash at the point of contact | `size`, `every` |
| `wash` | One flat colour. Use `fade` | |
| `leaves` | Leaves crossing the frame, kept off the middle unless `"clear": null` | `count`, `drift`, `size`, `clear` |
| `dust` | Puffs from a foot or a fall | `count`, `size`, `spread`, `drift`, `life` |
| `chips` | Splinters or sparks thrown out and pulled down | `count`, `size`, `speed`, `angle`, `fan`, `fall`, `life` |
| `shadow` | A soft oval under a figure | `size`, `soft` |

**cut and remove.** `"green"` (flat green backdrop), `"figure"` (the people in a finished painting), `{"poly": [[x, y], ...]}`,
`{"ellipse": [x, y, rx, ry]}`, or `{"any": [...]}` to add several together. A plain list in `cut` keeps the overlap;
in `remove` it takes all of them away. `remove` repaints the hole, unless `"fill": false` leaves it see-through.

**joints.** `[x, y, parent, end x, end y]`. A joint is a hinge that carries everything between itself and its children.
The end is only for a joint without children (a head, a fist). **pose** moves the joints:
`turn`, `move` and `stretch` take keys, `wave` breathes or sways by itself (`{"turn": 1, "every": 48}`), and `follow` (0.3 to 0.6)
makes ribbons and cloth trail behind.

**swap.** Replaces a part with the same part of an edited copy of the painting, for mouths and blinks:
`{"area": {"ellipse": [...]}, "art": {"half": "talk-half", "open": "talk-open"}, "talk": "Good morning."}`

## What to watch for

- Give every limb its own joint at its root. If the chest's only child is a fist, the whole chest swings with the fist.
- Up to about 40 degrees of bend looks painted. `check` warns past 80: paint a drawing in between.
- When one part crosses another (a fist behind a thigh, a pole across a head), give it its own layer and `held_by`. In one mesh the two tear.
- A bright hand against a bright sky can come out half see-through from `"figure"`. Trace it: `"cut": {"any": ["figure", {"poly": [...]}]}`.
- The frame of a hit is always sharp, because the shutter opens on the frame. Talking faces want `"blur": 0.15` or less.
- Clips from video models are 720p. Keep the camera wide on them.

## Several agents at once

One agent owns one shot file, so nobody edits the same thing.

1. One agent writes `film.json` first: shots, frames, marks, and a `sees` line per shot. With a stand-in the film already plays from start to end.
2. Each agent takes the shots `check` lists as WAITING, puts `"owner"` on its line, and adds only `shots/<its shot>.json` and its own paintings.
   Paintings are named after the shot (`F09-windup.png`).
3. Each checks its own work with `check`, `sheet` and `build <its shot>`.
4. One agent runs `build` for the whole film. Machines that share the cache folder also share finished pieces.

Marks, sizes and shot starts belong to the agent that owns `film.json`.

## Tests

`python3 -m unittest discover -s pipeline2d/tests` draws its own pictures, uses no models, and takes under half a minute.
