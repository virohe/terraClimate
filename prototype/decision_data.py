"""
Data for the open decisions (2026-12-01), 26 seeds:

  spawn   every spawn climate forced on every seed: the signature biome's share of the spawn
          continent (one region each, as now; up to half the zone's regions, decision 3; each with
          and without pockets), and the spawn continent's distinct biomes.
  climate the warm-belt calibration: as now; the savanna line at 21 C instead of 19 (it then
          sits near 30 degrees, as on Earth); the dry belt softened (18-26 degrees: 0.75/0.25 ->
          1.0/0.45). Land shares by zone, arid within reach of spawn before the cold current, and
          how often the cold current fires.

    python terra-climate/prototype/decision_data.py out/geo_*_s512.npz [--out out/decisions]
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from accents import biome_map, place  # noqa: E402
from climate_model import ZONES, Z, ClimateModel  # noqa: E402
from climate_maps import load  # noqa: E402
from region_tables import SIGNATURE, assign, km2_cell  # noqa: E402

SIZE = 25


def spawn_one(path):
    geo = load(path)
    out = {}
    for climate, sig in SIGNATURE.items():
        m = ClimateModel()
        m.spawn_climate = climate
        c = m.run(geo)
        spawn = c["spawn"]
        row = {}
        for rep in (False, True):
            region, biome_of, _ = assign(geo, c, SIZE, geo["seed"], sig_repeat=rep)
            accent, accent_of, _ = place(geo, c, region, biome_of, geo["seed"])
            for pk in (False, True):
                ids = biome_map(region, biome_of, accent if pk else np.full(region.shape, -1), accent_of if pk else [])
                on = spawn & (ids != "")
                key = ("repeat" if rep else "once") + ("+pockets" if pk else "")
                row[key] = dict(share=round(float((ids[spawn] == sig).sum() / max(1, on.sum())) * 100, 1),
                                distinct=len(set(ids[on].tolist())))
        out[climate] = row
    return str(geo["seed"]), out


VARIANTS = {
    "now": {},
    "savanna line 21 C": {"warm": 21.0},
    "dry belt softened": {"belt": (0, 8, 18, 26, 33, 42, 52, 62, 72, 90),
                          "rain": (1.8, 1.5, 1.0, 0.45, 0.35, 0.95, 1.1, 1.0, 0.6, 0.3)},
}


def climate_one(path):
    geo = load(path)
    km2 = km2_cell(geo)
    out = {}
    for name, v in VARIANTS.items():
        m = ClimateModel()
        if "warm" in v:
            m.zone_t = dict(m.zone_t, warm=v["warm"])
        if "belt" in v:
            m.belt_lat, m.belt_rain = v["belt"], v["rain"]
        c = m.run(geo)
        land = c["land"]
        shares = {zn: round(float((c["zone"][land] == Z[zn]).mean()) * 100, 2)
                  for zn in ("Savanna", "Arid", "Mediterranean", "Tropical rainforest", "Cloud forest",
                             "Temperate", "Continental steppe")}
        near = m.reach_mask(geo, land.shape)
        cc = c.get("cold_current")
        out[name] = dict(shares=shares, cold_current=bool(cc),
                         arid_near=round(float(((c["zone"] == Z["Arid"]) & near).sum() * km2)),
                         arid_before=(cc or {}).get("arid_before"))
    return str(geo["seed"]), out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "decisions"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with Pool(6) as pool:
        spawn = dict(pool.map(spawn_one, a.geo))
        clim = dict(pool.map(climate_one, a.geo))
    json.dump(dict(spawn=spawn, climate=clim), open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    for climate in SIGNATURE:
        rows = [v[climate] for v in spawn.values()]
        print(climate, {k: (float(np.median([r[k]["share"] for r in rows])), float(np.median([r[k]["distinct"] for r in rows])))
                        for k in rows[0]})
    for name in VARIANTS:
        rows = [v[name] for v in clim.values()]
        print(name, {z: float(np.median([r["shares"][z] for r in rows])) for z in rows[0]["shares"]},
              "cold current fired", sum(r["cold_current"] for r in rows),
              "arid near median", float(np.median([r["arid_near"] for r in rows])))
    print("DONE")
