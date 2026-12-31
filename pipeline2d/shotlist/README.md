# shotlist: script to panels to film

One file, the shot list, carries a scene from script to comic page to moving shot.

| Piece | What it does | Costs |
| --- | --- | --- |
| `app/index.html`, **Panel Studio** | Phone and desktop page. Claude breaks a script into panels; every panel is blocked with 3D mannequins and a camera you can move; attach finished art, letter it, save pages as PNG. | Claude plan limits only |
| `python -m shotlist check` | Finds mistakes, and warns about crowded panels, lines too long for their shot, and people with no description. | $0 |
| `python -m shotlist film` | Makes a film folder for the [shot builder](../README.md): `film.json` with every shot timed, and `prompts.md` with a picture prompt for each. | $0 |
| `shotlist/blockout.py` | Blender: the same blocking as `blockout.mp4` (the film's stand-in), stills, and a `.blend` with one camera per shot. | $0 |

## Use

```bash
cd pipeline2d
python -m shotlist check tests/ferry.shots.json
python -m shotlist film  tests/ferry.shots.json --to /tmp/ferry
blender -b --factory-startup --python-exit-code 1 -P shotlist/blockout.py -- shots=tests/ferry.shots.json out_dir=/tmp/ferry
python -m shotbuilder --film /tmp/ferry/film.json check
```

The app runs as a Claude artifact, which gives it storage, uploads, file saving and Claude. Opened as a plain
file it still works, but it saves nothing and can't ask Claude.

## The file

Only `shots` is required. `tests/ferry.shots.json` is a full example.

```json
{"format": "shotlist/1", "title": "The Night Ferry", "style": "Ink and flat colour",
 "cast": [{"id": "mara", "name": "Mara", "look": "Short wet hair, long red raincoat", "colour": "#e8537a"}],
 "shots": [{"id": "s2", "size": "full", "angle": "eye", "width": "half", "seconds": 3, "who": ["mara"],
            "action": "Mara runs down the dock with a suitcase.",
            "lines": [{"who": "mara", "kind": "shout", "text": "Wait!"}]}]}
```

- **size** `wide full medium close extreme shoulder`; **angle** `eye low high top dutch`; **width** of a page row `full half third`.
- **kind** `say think shout caption sound`. A line can also hold `x`, `y` (balloon centre) and `tx`, `ty` (tail tip), 0 to 1 across the panel.
- **who** takes cast ids or names, the main person first.
- **stage** is the blocking: `cam` (aim point `x y z`, `az`, `el`, `dist`, `lens` in mm, `roll`), `figs` and `boxes`. Leave it out and
  it is worked out from the size, angle, people and action. Metres and degrees, y up.
- **aspect** is the panel's shape on its page. A narrower film widens the lens so the whole panel stays in view.

## Changing the stage maths

`stage.py` and the app hold the same functions. Change both, run `node tests/export_stage.js`, then the tests.
