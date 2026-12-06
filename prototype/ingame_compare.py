"""
Side-by-side in-game biome maps (TC's `continental biome_map` output: <name>.json + .bin, uint16
little-endian palette index per cell) with one colour per land biome, and numbers that say how large
and how distinct the biomes are.

    python terra-climate/prototype/ingame_compare.py OUT.png "label=path/to/map.json" ...

Per map: land biomes (not ocean, river, beach, peaks), patches (8-connected cells of one biome),
the median patch area, the share of land in patches of 5 km2 or more, and per landmass (land
connected through land cells, 20 km2 or more) the number of distinct biomes and how many of them
come in more than one patch (repeats).
"""
import colorsys
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_maps import font  # noqa: E402

KEEP = ("ocean", "river", "beach", "shore", "peaks", "slopes", "stony", "windswept", "caves", "deep_dark",
        "dacite", "basalt_barrera", "rainbow_beach", "dead_sea", "mushroom", "minecraft:grove", "minecraft:meadow")


def is_backdrop(bid):
    return any(k in bid for k in KEEP)


def backdrop_rgb(bid):
    if "ocean" in bid or "dead_sea" in bid:
        return (52, 84, 140) if "deep" in bid else (70, 108, 166)
    if "river" in bid:
        return (110, 150, 210)
    if "beach" in bid or "shore" in bid:
        return (222, 210, 160)
    return (150, 150, 150)


def colour(bid):
    """A stable colour per biome id (same in every map)."""
    h = (hash_str(bid) % 1000) / 1000.0
    l = 0.38 + ((hash_str(bid) >> 10) % 5) * 0.07
    s = 0.55 + ((hash_str(bid) >> 13) % 4) * 0.1
    return tuple(int(v * 255) for v in colorsys.hls_to_rgb(h, l, s))


def hash_str(s):
    h = 1469598103934665603
    for ch in s.encode():
        h = ((h ^ ch) * 1099511628211) & 0xFFFFFFFFFFFF
    return h


def load_map(path):
    meta = json.load(open(path))
    n = meta["n"]
    idx = np.fromfile(path[:-5] + ".bin", "<u2")[: n * n].reshape(n, n)
    pal = np.array(meta["palette"])
    return meta, pal[idx]


def stats(ids, step):
    km2 = (step / 1000.0) ** 2
    land = ~np.vectorize(lambda b: "ocean" in b or "river" in b or "dead_sea" in b)(ids)
    tableish = land & ~np.vectorize(is_backdrop)(ids)
    eight = np.ones((3, 3), bool)
    patches = []
    patch_of = np.zeros(ids.shape, np.int32)
    nid = 0
    for b in np.unique(ids[tableish]):
        lab, k = ndimage.label(tableish & (ids == b), structure=eight)
        sizes = np.bincount(lab.ravel())[1:]
        for i, s in enumerate(sizes):
            patches.append((b, s * km2))
        patch_of[lab > 0] = lab[lab > 0] + nid
        nid += k
    areas = np.array([a for _, a in patches]) if patches else np.zeros(1)
    big = areas[areas >= 5].sum() / max(areas.sum(), 1e-9)
    masses, k = ndimage.label(land, structure=eight)
    per = []
    for m in range(1, k + 1):
        mm = masses == m
        if mm.sum() * km2 < 20:
            continue
        bs = ids[mm & tableish]
        u, c = np.unique(bs, return_counts=True)
        u = [b for b, cc in zip(u, c) if cc * km2 >= 0.5]       # ignore specks
        repeats = 0
        for b in u:
            labs = np.unique(patch_of[mm & (ids == b)])
            big_patches = [p for p in labs if p > 0 and (patch_of == p).sum() * km2 >= 1.0]
            repeats += len(big_patches) > 1
        per.append(dict(km2=round(float(mm.sum() * km2)), biomes=len(u), repeats=repeats))
    return dict(land_biomes=int(len(np.unique(ids[tableish]))), patches=len(patches),
                median_patch_km2=round(float(np.median(areas)), 2), big_share=round(float(big) * 100, 1),
                landmasses=per)


def render(ids, meta, size=520):
    n = ids.shape[0]
    rgb = np.zeros((n, n, 3), np.uint8)
    for b in np.unique(ids):
        rgb[ids == b] = backdrop_rgb(b) if is_backdrop(b) else colour(b)
    im = Image.fromarray(rgb).resize((size, size), Image.NEAREST)
    d = ImageDraw.Draw(im)
    c = size // 2
    d.ellipse((c - 4, c - 4, c + 4, c + 4), fill=(255, 40, 40), outline=(0, 0, 0))
    return im


if __name__ == "__main__":
    out = sys.argv[1]
    items = [a.split("=", 1) for a in sys.argv[2:]]
    panels, allstats, present = [], {}, {}
    for label, path in items:
        meta, ids = load_map(path)
        st = stats(ids, meta["step"])
        allstats[label] = st
        im = render(ids, meta)
        for b, cnt in zip(*np.unique(ids, return_counts=True)):
            if not is_backdrop(b):
                present[b] = present.get(b, 0) + cnt
        cap1 = f"{label}: {st['land_biomes']} land biomes"
        cap2 = f"{st['big_share']}% of land in one-biome patches of 5 km2 or more"
        p = Image.new("RGB", (im.width, im.height + 40), (250, 250, 250))
        p.paste(im, (0, 0))
        d = ImageDraw.Draw(p)
        d.text((4, im.height + 2), cap1, fill=(20, 20, 20), font=font(13))
        d.text((4, im.height + 19), cap2, fill=(20, 20, 20), font=font(13))
        panels.append(p)
    top = sorted(present, key=lambda b: -present[b])[:40]
    cols = 4
    leg_h = 18 * ((len(top) + cols - 1) // cols) + 10
    W = sum(p.width for p in panels) + 10 * (len(panels) + 1)
    H = max(p.height for p in panels) + leg_h + 20
    sheet = Image.new("RGB", (W, H), (250, 250, 250))
    x = 10
    for p in panels:
        sheet.paste(p, (x, 10))
        x += p.width + 10
    d = ImageDraw.Draw(sheet)
    y0 = 20 + max(p.height for p in panels)
    cw = W // cols
    for i, b in enumerate(top):
        x, y = 10 + (i % cols) * cw, y0 + (i // cols) * 18
        d.rectangle((x, y + 2, x + 12, y + 14), fill=colour(b), outline=(0, 0, 0))
        d.text((x + 17, y), b.split(":")[1].replace("_", " "), fill=(30, 30, 30), font=font(12))
    sheet.save(out)
    json.dump(allstats, open(out[:-4] + ".json", "w"), indent=1)
    for k, v in allstats.items():
        print(k, {kk: vv for kk, vv in v.items() if kk != "landmasses"},
              [(m["km2"], m["biomes"], m["repeats"]) for m in v["landmasses"]])
