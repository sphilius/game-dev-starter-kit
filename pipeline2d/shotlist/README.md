# shotlist: script to panels to film

One file, the shot list, carries a scene from script to comic page to moving shot.

| Piece | What it does | Costs |
| --- | --- | --- |
| `app/index.html`, **Panel Studio** | Phone and desktop page. Claude breaks a script into panels; every panel is blocked with 3D mannequins and a camera you can move; attach finished art, letter it, and save it for paper, ebook, webcomic or video. | Claude plan limits only |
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
- **scene** is the place and light: `set` (35 places, such as `harbour`), `light` (19, such as `moon`), and `x`, `z`, `turn` to move the
  whole place. On a shot you type yourself, `"place": "harbour", "light": "moon"` does the same.
- **stage.items** are added things: `kind` (130 animals, vehicles, props, scenery and buildings), `x y z`, `turn`, `tilt`, `scale`, `colour`.
- **aspect** is the panel's shape on its page. A narrower film widens the lens so the whole panel stays in view.

## Formats

Pick one under "Made for" on the Script or Pages tab. The medium comes first in every name.

| `page.format` | Name | Saves as |
| --- | --- | --- |
| `paper` | Physical/paperback: comic book, 6.63 × 10.25 in | 1988 × 3075 PNG pages, 300 dpi, no bleed |
| `novel` | Physical/paperback: graphic novel, 6 × 9 in | 1800 × 2700 PNG pages, 300 dpi, no bleed |
| `page` | Ebook: tablet pages, 2:3 (the default) | 1600 × 2400 PNG pages |
| `tall` | Ebook: phone pages, 9:16 | 1080 × 1920 PNG pages |
| `scroll` | Webcomic: vertical scroll | one strip, cut into 800 × 1280 JPGs |
| `short` | Video: short-form, 9:16 | one 1080 × 1920 PNG frame a panel |
| `film` | Video: widescreen, 16:9 | one 1920 × 1080 PNG frame a panel |
| `wide` | Storyboard: planning sheets, 16:9 | 1920 × 1080 PNG sheets |

- The app saves pictures, not video files. Its Play button shows the frames with each panel's `seconds`; `film` and
  `blockout.py` make the moving version, upright or wide to match the format, unless `--size` or `size=` says otherwise.
- **Webcomic.** `page.gap` is the space after a 3 second panel, in pixels; longer panels get more. 800 × 1280, 100 pictures and
  20 MB an episode are WEBTOON CANVAS limits as of December 2026.
- **9:16 video.** Words start inside a safe box that leaves out the top 6%, bottom 25%, left 6% and right 11%. TikTok and YouTube
  move their buttons, and published figures disagree, so this is a cautious guess: look at a preview in the app itself.
- `stage.cam.fit` is the panel shape a camera was set for. In a narrower panel the app steps the camera back to keep everyone in view.

## The kit: poses, things, places, lights, colours

`kit.py` holds all of it as plain numbers. Edit it, then copy it into the app and run the tests:

```bash
python -m shotlist kit
python -m unittest tests.test_shotlist
```

There are twelve colours on purpose. The tests measure every pair under every light (CIEDE2000) and need a gap of 16 or more, or 20
among the first six, which are handed out first. The best sets found for 16, 24 and 48 colours had a gap of about 13, 10 and 7.
That is for normal colour vision; colour blindness was not measured. The app's "True colours" button turns the light off.

## Changing the stage maths

`stage.py` and the app hold the same functions. Change both, run `node tests/export_stage.js`, then the tests.
