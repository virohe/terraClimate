"""
Climate maps from exported geography (geo_export.py), for judging whether the zones look logical.

    python terra-climate/prototype/climate_maps.py out/geo_*.npz

Per seed, writes out/climate_<seed>.png: the climate zones over hill shading with latitude
lines and wind arrows, beside temperature and wetness; and out/climate_<seed>.json with zone
areas, the coverage census within 60 km of spawn and the spawn continent's mix.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_model import ZONES, Z, ClimateModel, SEA, FROZEN  # noqa: E402

GUARANTEED = {
    "cool rainforest": ["Cool rainforest"],
    "tropical rainforest": ["Tropical rainforest", "Cloud forest"],
    "arid": ["Arid"],
    "frozen": ["Tundra", "Ice cap"],
}
REACH_KM = 60.0
# Zones whose biomes Terra Towns' cozy list covers today (plains, forest, birch, flower, meadow,
# cherry, savanna, and BWG's maple taiga and redwood thicket); see cozy_study.py for the rest.
COZY_TODAY = ("Temperate", "Cool temperate", "Highland meadow", "Savanna", "Cool rainforest")
# If the zone tables (phase 3) fill the spawn coast with biomes already on the list: BWG allium
# shrubland, rose fields and orchard for Mediterranean, prairie and amaranth grassland for steppe.
# Savanna drops out: vanilla savanna's base temperature (2.0) fails Terra Towns' neighbourhood test.
COZY_TABLES = ("Temperate", "Cool temperate", "Highland meadow", "Cool rainforest", "Mediterranean",
               "Continental steppe")
RING = 8                 # hamlets round the spawn coast (Terra Towns' CANDIDATE_COUNT)
ARC_MIN = 0.3            # an arc of coast counts when this share of it is cozy


def load(path):
    d = np.load(path)
    return {k: d[k] for k in d.files} | {"seed": int(d["seed"]), "step": int(d["step"]),
                                         "x0": int(d["x0"]), "z0": int(d["z0"])}


def hillshade(h):
    rel = np.where(h > SEA, h - SEA, 0.0)
    gz, gx = np.gradient(rel)
    shade = 0.5 + np.clip((-gx - gz) / 60.0, -0.45, 0.45)
    return shade


def colorize(values, stops):
    """stops: [(value, (r, g, b)), ...] ascending."""
    vs = np.array([s[0] for s in stops])
    out = np.zeros(values.shape + (3,))
    for c in range(3):
        out[..., c] = np.interp(values, vs, [s[1][c] for s in stops])
    return out


def zone_rgb(c, h):
    pal = np.array([rgb for _, rgb in ZONES], dtype=np.float64)
    rgb = pal[c["zone"]]
    shade = hillshade(h)[..., None]
    land = c["land"][..., None]
    rgb = np.where(land, np.clip(rgb * (0.55 + shade * 0.9), 0, 255), rgb)
    # Oceans: tint by sea temperature, so warm and cold seas read at a glance.
    sea = colorize(c["temp_sea"], [(-20, (90, 110, 140)), (5, (40, 70, 120)), (27, (30, 110, 150))])
    return np.where(land, rgb, sea)


def temp_rgb(c):
    rgb = colorize(c["temp"], [(-25, (240, 245, 255)), (-8, (120, 150, 220)), (0, (90, 170, 220)),
                               (8, (120, 200, 130)), (15, (230, 220, 100)), (22, (240, 140, 60)),
                               (30, (180, 40, 40))])
    return np.where(c["land"][..., None], rgb, rgb * 0.45)


def wet_rgb(c):
    rgb = colorize(c["wet"], [(0, (200, 120, 60)), (0.2, (230, 200, 120)), (0.45, (200, 220, 140)),
                              (0.7, (110, 190, 120)), (1.0, (40, 140, 110)), (1.6, (20, 80, 140))])
    return np.where(c["land"][..., None], rgb, (25, 30, 45))


def font(size):
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def draw_overlay(img, geo, c, scale, crop, arrows=True):
    """Latitude lines, wind arrows, the spawn marker and the 60 km reach."""
    d = ImageDraw.Draw(img)
    f = font(13)
    (r0, r1), (c0, c1) = crop
    step = geo["step"]
    model_lat = c["lat"]
    # Latitude lines from the unbent formula (labels), drawn where the model's lat crosses them.
    for name, L in (("Arctic Circle 66°", 66.5), ("60°", 60), ("45° (spawn)", 45), ("30°", 30),
                    ("Tropic 23°", 23.4), ("Equator", 0), ("Tropic 23° S", -23.4)):
        mask = (model_lat[r0:r1, c0:c1] >= L)
        edge = mask[:-1, :] != mask[1:, :]
        ys, xs = np.nonzero(edge)
        for y, x in zip(ys[::2], xs[::2]):
            d.point((x * scale + scale // 2, y * scale + scale // 2), fill=(255, 255, 255))
        if len(ys):
            y = int(np.median(ys)) * scale
            d.text((4, y - 15), name, fill=(255, 255, 255), font=f, stroke_width=2, stroke_fill=(0, 0, 0))
    # Wind arrows
    every = max(1, (r1 - r0) // 14)
    for y in (range(r0 + every // 2, r1, every) if arrows else ()):
        for x in range(c0 + every // 2, c1, every):
            u, v = c["u"][y, x], c["v"][y, x]
            px, py = (x - c0) * scale, (y - r0) * scale
            L = every * scale * 0.35
            ex, ey = px + u * L, py + v * L
            d.line((px, py, ex, ey), fill=(255, 255, 255), width=1)
            ang = np.arctan2(v, u)
            for da in (2.6, -2.6):
                d.line((ex, ey, ex + 5 * np.cos(ang + da), ey + 5 * np.sin(ang + da)),
                       fill=(255, 255, 255), width=1)
    # Pocket outlines (magenta)
    if "pockets" in c and c["pockets"].any():
        pk = c["pockets"][r0:r1, c0:c1]
        edge = pk & ~ndimage.binary_erosion(pk)
        ys, xs = np.nonzero(edge)
        for y, x in zip(ys, xs):
            d.rectangle((x * scale, y * scale, x * scale + scale - 1, y * scale + scale - 1),
                        outline=(255, 0, 200))
    # Spawn and reach
    sx, sy = (-geo["x0"]) / step - c0, (-geo["z0"]) / step - r0
    sx, sy = sx * scale, sy * scale
    rr = REACH_KM * 1000 / step * scale
    d.ellipse((sx - rr, sy - rr, sx + rr, sy + rr), outline=(255, 255, 255), width=1)
    d.ellipse((sx - 4, sy - 4, sx + 4, sy + 4), fill=(255, 40, 40), outline=(0, 0, 0))


def legend(width):
    f = font(14)
    rows = (len(ZONES) + 3) // 4
    img = Image.new("RGB", (width, 26 * rows + 10), (250, 250, 250))
    d = ImageDraw.Draw(img)
    colw = width // 4
    for i, (name, rgb) in enumerate(ZONES):
        x, y = 10 + (i % 4) * colw, 6 + (i // 4) * 26
        d.rectangle((x, y, x + 18, y + 18), fill=rgb, outline=(0, 0, 0))
        d.text((x + 26, y), name, fill=(20, 20, 20), font=f)
    return img


def census(geo, c):
    step = geo["step"]
    cell_km2 = (step / 1000.0) ** 2
    n_z, n_x = c["zone"].shape
    zz, xx = np.meshgrid(geo["z0"] + np.arange(n_z) * step, geo["x0"] + np.arange(n_x) * step,
                         indexing="ij")
    near = np.hypot(xx, zz) <= REACH_KM * 1000
    land = c["land"]
    out = {"land_km2": round(float(land.sum() * cell_km2)), "zones_km2": {}, "reach_km2": {},
           "guarantee": {}}
    for name, _ in ZONES[1:]:
        m = c["zone"] == Z[name]
        out["zones_km2"][name] = round(float(m.sum() * cell_km2), 1)
        out["reach_km2"][name] = round(float((m & near).sum() * cell_km2), 1)
    for g, names in GUARANTEED.items():
        out["guarantee"][g] = round(sum(out["reach_km2"][n] for n in names), 1)
    # Spawn continent: the land component nearest the origin.
    lab, _ = ndimage.label(land)
    cz, cx = -geo["z0"] // step, -geo["x0"] // step
    if lab[cz, cx] == 0:
        dist, (iz, ix) = ndimage.distance_transform_edt(lab == 0, return_indices=True)
        k = lab[iz[cz, cx], ix[cz, cx]]
    else:
        k = lab[cz, cx]
    spawn = lab == k
    tot = spawn.sum()
    mix = {name: round(float(((c["zone"] == Z[name]) & spawn).sum() / tot * 100), 1)
           for name, _ in ZONES[1:]}
    out["spawn_continent"] = {"km2": round(float(tot * cell_km2)),
                              "mix_pct": {k2: v for k2, v in sorted(mix.items(), key=lambda kv: -kv[1]) if v > 0}}
    if "spawn" in c:
        out["spawn_climate"] = c["spawn_climate"]
        out["spawn_coast"] = coast_mix(c)
    out["harsh"] = c.get("harsh", [])
    out["pockets"] = c.get("pocket_list", [])
    out["capped"] = c.get("capped", [])
    out["fringe"] = c.get("fringe", [])
    return out


def coast_mix(c):
    """The spawn continent's coast (land cells next to the sea): zone shares and the cozy share."""
    spawn = c["spawn"]
    coast = spawn & ndimage.binary_dilation(~c["land"])
    zc = c["zone"][coast]
    n = max(1, zc.size)
    mix = {name: round(float((zc == Z[name]).sum()) / n * 100, 1) for name, _ in ZONES[1:]}
    cozy = sum(mix[z] for z in COZY_TODAY)
    tables = sum(mix[z] for z in COZY_TABLES)
    # The ring: split the coast into RING equal arcs by angle round the continent's centre and
    # count the arcs that hold enough cozy coast for a hamlet.
    zs, xs = np.nonzero(coast)
    sz, sx = np.nonzero(spawn)
    ang = np.arctan2(zs - sz.mean(), xs - sx.mean())
    arc = ((ang + np.pi) / (2 * np.pi) * RING).astype(int) % RING
    arcs = {}
    for name, zones in (("today", COZY_TODAY), ("tables", COZY_TABLES)):
        ok = np.isin(zc, [Z[z] for z in zones])
        arcs[name] = int(sum(1 for i in range(RING) if (arc == i).any() and ok[arc == i].mean() >= ARC_MIN))
    return {"cells": int(zc.size), "cozy_today_pct": round(cozy, 1), "cozy_tables_pct": round(tables, 1),
            "ring_arcs_today": arcs["today"], "ring_arcs_tables": arcs["tables"],
            "mix_pct": {k: v for k, v in sorted(mix.items(), key=lambda kv: -kv[1]) if v > 0}}


def render(path, model, tag="", zoom_km=64, base=None, geo=None):
    geo = geo or load(path)
    c = model.run(geo, base)
    h = geo["h"]
    seed = geo["seed"]
    step = geo["step"]
    n = h.shape[0]

    # Whole world, zones only, plus a zoom on the spawn region with all three layers.
    full = Image.fromarray(zone_rgb(c, h).astype(np.uint8))
    draw_overlay(full, geo, c, 1, ((0, n), (0, n)))
    half = int(zoom_km * 1000 / step)
    cz, cx = -geo["z0"] // step, -geo["x0"] // step
    crop = ((cz - half, cz + half), (cx - half, cx + half))
    sl = (slice(*crop[0]), slice(*crop[1]))
    scale = 3
    panels = []
    for rgb in (zone_rgb(c, h), temp_rgb(c), wet_rgb(c)):
        im = Image.fromarray(rgb[sl].astype(np.uint8)).resize((2 * half * scale,) * 2, Image.NEAREST)
        panels.append(im)
    draw_overlay(panels[0], geo, c, scale, crop)

    f, fb = font(15), font(20)
    pw = panels[0].width
    top = 40
    W = full.width + 20 + pw
    sheet_h = top + max(full.height, pw) + 40 + pw
    lg = legend(W)
    sheet = Image.new("RGB", (W, sheet_h + lg.height), (250, 250, 250))
    d = ImageDraw.Draw(sheet)
    d.text((10, 8), f"Terra Climate prototype — seed {seed}, 1° latitude per {model.km_per_degree:g} km, spawn: {c.get('spawn_climate')}", fill=(0, 0, 0), font=fb)
    sheet.paste(full, (0, top))
    d.text((6, top + full.height + 4), f"Whole world, {n * step // 1000} km across; red dot spawn, circle "
           f"{REACH_KM:.0f} km reach; north up", fill=(40, 40, 40), font=f)
    sheet.paste(panels[0], (full.width + 20, top))
    d.text((full.width + 26, top + pw + 4), f"Zones, {2 * zoom_km} km round spawn", fill=(40, 40, 40), font=f)
    y2 = top + max(full.height, pw) + 40
    sheet.paste(panels[1], (0, y2))
    d.text((6, y2 - 22), "Temperature (blue cold, red hot), land", fill=(40, 40, 40), font=f)
    sheet.paste(panels[2], (pw + 20, y2))
    d.text((pw + 26, y2 - 22), "Wetness (brown dry, green wet, blue very wet)", fill=(40, 40, 40), font=f)
    sheet.paste(lg, (0, sheet_h))
    out = os.path.join(os.path.dirname(path), f"climate_{seed}{tag}.png")
    sheet.save(out)
    stats = census(geo, c)
    with open(os.path.join(os.path.dirname(path), f"climate_{seed}{tag}.json"), "w") as fh:
        json.dump(stats, fh, indent=1)
    return out, stats


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--km-per-degree", type=float, default=1.0)
    ap.add_argument("--spawn", default="roll", help="roll, off, or a SPAWN_CLIMATES name")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    model = ClimateModel(km_per_degree=a.km_per_degree, spawn_climate=a.spawn)
    for p in a.geo:
        out, stats = render(p, model, a.tag)
        print(out, "guarantee km2 within 60 km:", stats["guarantee"])
        print("   spawn:", stats.get("spawn_climate"), "coast cozy today", stats.get("spawn_coast", {}).get("cozy_today_pct"), "%")
        for hh in stats["harsh"]:
            print("   harsh:", hh)
