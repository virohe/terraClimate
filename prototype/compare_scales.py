"""
Side-by-side comparison of two latitude scales on the same geography.

    python terra-climate/prototype/compare_scales.py out/geo_*.npz [--scales 2 1]

Per seed, writes out/compare_<seed>.png: the whole world's zones at each scale in the top row,
the 128 km round spawn in the bottom row, the same overlay as climate_maps.py.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_model import ClimateModel  # noqa: E402
from climate_maps import draw_overlay, font, legend, load, zone_rgb  # noqa: E402


def compare(path, scales, zoom_km=64, zoom_scale=2):
    geo = load(path)
    h, step, seed = geo["h"], geo["step"], geo["seed"]
    n = h.shape[0]
    half = int(zoom_km * 1000 / step)
    cz, cx = -geo["z0"] // step, -geo["x0"] // step
    crop = ((cz - half, cz + half), (cx - half, cx + half))
    sl = (slice(*crop[0]), slice(*crop[1]))

    cols = []
    for k in scales:
        c = ClimateModel(km_per_degree=k).run(geo)
        rgb = zone_rgb(c, h)
        world = Image.fromarray(rgb.astype(np.uint8))
        draw_overlay(world, geo, c, 1, ((0, n), (0, n)))
        zoom = Image.fromarray(rgb[sl].astype(np.uint8)).resize((2 * half * zoom_scale,) * 2, Image.NEAREST)
        draw_overlay(zoom, geo, c, zoom_scale, crop)
        cols.append((k, world, zoom))

    cw = max(max(w.width, z.width) for _, w, z in cols)
    gap, top, lab = 20, 44, 26
    wh = max(w.height for _, w, _ in cols)
    zh = max(z.height for _, _, z in cols)
    W = len(cols) * cw + (len(cols) - 1) * gap
    lg = legend(W)
    H = top + wh + lab + zh + lab
    sheet = Image.new("RGB", (W, H + lg.height), (250, 250, 250))
    d = ImageDraw.Draw(sheet)
    d.text((10, 8), f"Seed {seed}: latitude scale compared", fill=(0, 0, 0), font=font(20))
    f = font(15)
    for i, (k, world, zoom) in enumerate(cols):
        x = i * (cw + gap)
        sheet.paste(world, (x + (cw - world.width) // 2, top))
        d.text((x + 6, top + wh + 4), f"1° per {k:g} km: whole world, {n * step // 1000} km across",
               fill=(40, 40, 40), font=f)
        y = top + wh + lab
        sheet.paste(zoom, (x + (cw - zoom.width) // 2, y))
        d.text((x + 6, y + zh + 4), f"1° per {k:g} km: {2 * zoom_km} km round spawn",
               fill=(40, 40, 40), font=f)
    sheet.paste(lg, (0, H))
    out = os.path.join(os.path.dirname(path), f"compare_{seed}.png")
    sheet.save(out)
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--scales", type=float, nargs="+", default=[2.0, 1.0])
    a = ap.parse_args()
    for p in a.geo:
        print(compare(p, a.scales))
