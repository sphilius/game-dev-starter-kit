"""Shot lists from Panel Studio: check one, or turn it into a film folder for the shot builder.

    python -m shotlist check book.shots.json
    python -m shotlist film  book.shots.json --to myfilm [--size 1080x1920] [--fps 24]

`film` writes:
    film.json     the shot builder's film file: every shot, in order, with its length
    prompts.md    one picture prompt per shot, with the cast's looks repeated in each
Then render the blocking, which the film plays wherever a shot is not painted yet:
    blender -b --factory-startup -P shotlist/blockout.py -- shots=book.shots.json out_dir=myfilm
"""

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shotlist.shots import ShotListError, film_file, load, prompts, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="shotlist", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "film"):
        p = sub.add_parser(name)
        p.add_argument("shots")
        if name == "film":
            p.add_argument("--to", required=True)
            p.add_argument("--size", default="1080x1920")
            p.add_argument("--fps", type=int, default=24)
    a = ap.parse_args(argv)
    try:
        book = load(a.shots)
        print(f"{book['title']}: {len(book['shots'])} shots, {sum(s['seconds'] for s in book['shots']):g} seconds, "
              f"{sum(s['approved'] for s in book['shots'])} approved")
        for w in warnings(book):
            print("  look at:", w)
        if a.cmd == "film":
            out, film = Path(a.to), film_file(book, a.size, a.fps)
            if (out / "film.json").exists():
                raise ShotListError(f"{out / 'film.json'} exists already. Choose another folder, or move it first.")
            (out / "shots").mkdir(parents=True, exist_ok=True)
            (out / "paintings").mkdir(exist_ok=True)
            (out / "film.json").write_text(json.dumps(film, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            (out / "prompts.md").write_text(prompts(book), encoding="utf-8")
            print(f"Wrote {out / 'film.json'} and {out / 'prompts.md'}")
    except (ShotListError, OSError) as exc:
        print(f"shotlist: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
