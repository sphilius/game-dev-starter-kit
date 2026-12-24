"""Draws the example's pictures, so the example runs with nothing painted: python example/paint.py"""
import subprocess
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
W, H = 600, 1000
GREEN = (0, 255, 0)
SKIN, CLOTH, INK = (110, 150, 200), (150, 90, 60), (30, 20, 25)
STAND = {"hips": (300, 560), "chest": (300, 380), "head": (300, 300), "arm": (300, 400), "fist": (385, 480), "left foot": (240, 820), "right foot": (360, 820)}
STRIKE = {"hips": (320, 580), "chest": (380, 410), "head": (420, 335), "arm": (380, 430), "fist": (505, 420), "left foot": (190, 820), "right foot": (430, 820)}


def fighter(j):
    i = np.zeros((H, W, 3), np.uint8)
    i[:] = GREEN
    limbs = [("hips", "left foot", 44, CLOTH), ("hips", "right foot", 44, CLOTH), ("hips", "chest", 84, CLOTH), ("arm", "fist", 34, SKIN)]
    for grow, ink in ((12, True), (0, False)):
        for a, b, w, c in limbs:
            cv2.line(i, j[a], j[b], INK if ink else c, w + grow, cv2.LINE_AA)
        cv2.circle(i, j["head"], 52 + grow // 2, INK if ink else SKIN, -1, cv2.LINE_AA)
        cv2.circle(i, j["fist"], 26 + grow // 2, INK if ink else SKIN, -1, cv2.LINE_AA)
    return i


def yard():
    r = np.random.default_rng(4)
    y = np.linspace(0, 1, 1200)[:, None, None]
    i = np.repeat((1 - y) * np.array([150, 90, 120.]) + y * np.array([90, 150, 235.]), 900, 1)
    i[760:] = (96, 112, 132)
    i = i.astype(np.uint8)
    cv2.rectangle(i, (0, 610), (900, 770), (120, 160, 190), -1)
    cv2.rectangle(i, (0, 590), (900, 625), (60, 50, 70), -1)
    for _ in range(26):
        cv2.line(i, (int(r.uniform(0, 900)), 780), (int(r.uniform(-300, 1200)), 1200), (70, 86, 104), 2, cv2.LINE_AA)
    return i


def ball(n):
    """Frame n of the example clip. The bar along the top fills up, so a test can read which frame it is."""
    i = np.zeros((480, 270, 3), np.uint8)
    i[:] = (70, 50, 40)
    cv2.circle(i, (135, int(400 - 1.35 * n * (47 - n) * .45)), 34, (60, 150, 240), -1, cv2.LINE_AA)
    i[:24, :round(270 * (n + 1) / 48)] = 255
    return i


def main(to=HERE):
    art = Path(to) / "art"
    art.mkdir(parents=True, exist_ok=True)
    for name, i in (("yard", yard()), ("stand", fighter(STAND)), ("strike", fighter(STRIKE))):
        cv2.imwrite(str(art / f"{name}.png"), i)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "270x480", "-r", "24", "-i", "-", "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p", str(art / "ball.mp4")], stdin=subprocess.PIPE)
    for n in range(48):
        p.stdin.write(ball(n).tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg could not write the example clip")
    t = np.arange(int(44100 * 2.5)) / 44100
    s = (np.sin(2 * np.pi * 90 * t) * np.exp(-((t - 18 / 24) % 10) * 9) * 20000).astype("<i2")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", "44100", "-ac", "1", "-i", "-", str(art / "hit.wav")], input=s.tobytes(), check=True)


if __name__ == "__main__":
    main()
    print(f"Pictures drawn in {HERE / 'art'}. Now: python -m shotbuilder --film example/film.json build")
