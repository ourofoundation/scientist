"""A grid of top candidates as a 16:9 MP4: two rows of five crystals, each turning slowly.

    python lab/showoff_grid.py grid.json
    python lab/showoff_grid.py grid.json -o top.mp4 --light
    python lab/showoff_grid.py grid.json --frame 6     # one PNG, to check the layout

grid.json (CIF paths relative to the file):

    {"tiles": [{"cif": "In4BPt6_dft.cif", "name": "In4BPt6",
                "stat": "-12.8 meV/atom below the PBE hull", "tag": "stable ternary, new",
                "repeat": "1", "bonds": "B-Pt,Pt-Pt", "polyhedra": true, "bond_scale": 1.15,
                "zoom": 0.7}, ...]}

Up to ten tiles fill the grid row by row. "stat" is the one number that makes the case;
"tag" is a short line under it. "repeat", "bonds", "polyhedra" and "bond_scale" are as in
showoff.py, per tile (defaults: unit cell, every bond, polyhedra on). "zoom" scales the
framing (default 0.85); a cell much taller than it is wide wants about 0.6.

Just the grid: no title or watermark. The tiles come in one after another; each crystal grows from its centre as in showoff.py,
its caption follows, and then every crystal turns slowly for the rest of the clip. The
crystals are drawn with showoff.py's frontend viewer code (showoff_web/), so this needs the
same frontend checkout, node and ffmpeg.
"""

import argparse
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import showoff as so  # sets the Agg backend
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter

COLS, ROWS = 5, 2
STAGGER = 0.18   # seconds between one tile's entrance and the next
CAPTION = 1.1    # a tile's caption starts this long after its crystal
DRIFT = 9.0      # degrees per second of slow turn
PITCH = 14.0     # degrees above the ab plane


def ease(x):
    return float(so.ease_out(x))


def layout():
    """Axes boxes (figure fractions) for each tile's crystal, row by row."""
    left, right, top, bottom = 0.02, 0.98, 0.97, 0.03
    w = (right - left) / COLS
    h = (top - bottom) / ROWS
    boxes = []
    for r in range(ROWS):
        for c in range(COLS):
            x0, y1 = left + c * w, top - r * h
            # Crystal on top of the cell, caption under it.
            boxes.append(dict(crystal=[x0 + 0.008, y1 - h * 0.76, w - 0.016, h * 0.76],
                              text_x=x0 + w / 2, text_y=y1 - h * 0.81))
    return boxes


def tile_states(k, times, zoom=0.85):
    """(u, yaw, pitch, zoom) per time for tile k: the build plays from its own start, then a turn."""
    delay = 0.3 + STAGGER * k
    yaw0 = 25 + 37 * k
    out = []
    for t in times:
        u = t - delay
        # A breath of pitch so the turn doesn't look mechanical.
        pitch = PITCH + 4 * np.sin(0.5 * t + k)
        out.append((u, np.radians(yaw0 + DRIFT * t), np.radians(pitch), zoom))
    return out


def render_tile(k, tile, base, times, w, h, scratch):
    cif = str((base / tile["cif"]).resolve())
    view = so.crystal_view(cif, tile.get("bonds"), float(tile.get("bond_scale", 1.15)))
    rep = [int(x) for x in str(tile.get("repeat", "1")).split(",")]
    rep = rep * 3 if len(rep) == 1 else rep
    return so.web_frames(view, rep, tile_states(k, times, float(tile.get("zoom", 0.85))), w, h, Path(scratch) / f"tile{k}",
                         polyhedra=tile.get("polyhedra", True))


def render(spec_path, out, fps, seconds, size, frame=None, jobs=4):
    spec = json.loads(Path(spec_path).read_text())
    base = Path(spec_path).parent
    tiles = spec["tiles"][: COLS * ROWS]
    times = [frame] if frame is not None else [f / fps for f in range(int(seconds * fps))]

    dpi = 100
    fig = plt.figure(figsize=(size * 16 / 9 / dpi, size / dpi), dpi=dpi, facecolor=so.BG)
    boxes = layout()
    axes = [fig.add_axes(b["crystal"]) for b in boxes[: len(tiles)]]
    # Render each crystal at twice its on-screen size, then let imshow downsample.
    bb = axes[0].get_position()
    w, h = 2 * bb.width * fig.get_figwidth() * dpi, 2 * bb.height * fig.get_figheight() * dpi

    scratch = tempfile.mkdtemp(prefix="showoff_grid_")
    with ThreadPoolExecutor(jobs) as pool:
        frames = list(pool.map(lambda kt: render_tile(kt[0], kt[1], base, times, w, h, scratch),
                               enumerate(tiles)))

    # Soft edges, so a crystal that reaches the panel border doesn't end on a hard line.
    def ramp(n):
        x = np.clip(np.minimum(np.arange(n), np.arange(n)[::-1]) / (0.06 * n), 0, 1)
        return x * x * (3 - 2 * x)

    first = plt.imread(frames[0][0])
    feather = ramp(first.shape[0])[:, None] * ramp(first.shape[1])[None, :]

    captions = []
    for k, (tile, b) in enumerate(zip(tiles, boxes)):
        x, y = b["text_x"], b["text_y"]
        name = fig.text(x, y, so.tex(tile.get("name", Path(tile["cif"]).stem)), color=so.FG,
                        fontsize=size / 40, fontweight="bold", ha="center", va="center")
        stat = fig.text(x, y - 0.045, tile.get("stat", ""), color=so.ACCENT, fontsize=size / 72,
                        ha="center", va="center")
        tag = fig.text(x, y - 0.077, tile.get("tag", ""), color=so.DIM, fontsize=size / 76,
                       ha="center", va="center")
        captions.append((name, stat, tag))

    def draw(i, t):
        for k, ax in enumerate(axes):
            ax.clear()
            ax.set_facecolor(so.BG)
            img = plt.imread(frames[k][i]).copy()
            img[..., 3] *= feather
            ax.imshow(img, extent=(0, 1, 0, 1), interpolation="antialiased", aspect="auto")
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.axis("off")
            start = 0.3 + STAGGER * k + CAPTION
            name, stat, tag = captions[k]
            name.set_alpha(ease((t - start) / 0.5))
            stat.set_alpha(ease((t - start - 0.15) / 0.5))
            tag.set_alpha(ease((t - start - 0.3) / 0.5))
            # The caption rises a touch as it fades in.
            lift = 0.012 * (1 - ease((t - start) / 0.6))
            y = boxes[k]["text_y"] - lift
            name.set_y(y)
            stat.set_y(y - 0.045)
            tag.set_y(y - 0.077)

    try:
        if frame is not None:
            draw(0, frame)
            fig.savefig(out, dpi=dpi, facecolor=so.BG)
        else:
            writer = FFMpegWriter(fps=fps, codec="libx264",
                                  extra_args=["-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart"])
            with writer.saving(fig, out, dpi):
                for i, t in enumerate(times):
                    draw(i, t)
                    writer.grab_frame(facecolor=so.BG)
    finally:
        plt.close(fig)
        import shutil

        shutil.rmtree(scratch, ignore_errors=True)
    print(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", help="grid.json (see top of file)")
    ap.add_argument("-o", "--out")
    ap.add_argument("--seconds", type=float, default=12)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--size", type=int, default=1080, help="video height in pixels; width is 16:9")
    ap.add_argument("--light", action="store_true", help="white background")
    ap.add_argument("--frame", type=float, help="write a PNG of the frame at this many seconds instead")
    ap.add_argument("--jobs", type=int, default=4, help="crystals rendered at once (one headless browser each)")
    a = ap.parse_args()
    # showoff's helpers read its theme globals.
    vars(so).update(so.THEMES["light" if a.light else "dark"])
    out = a.out or str(Path(a.spec).with_suffix(".png" if a.frame is not None else ".mp4"))
    render(a.spec, out, a.fps, a.seconds, a.size, a.frame, a.jobs)


if __name__ == "__main__":
    main()
