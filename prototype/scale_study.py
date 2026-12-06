"""
Scale reference for one-of-a-kind places (user, 2026-12-05: "20 km2 feels really big already ...
I need a reference to scale"): continent sizes, the redwood climate left by the rarer climate, and
how large each unique biome's place is under the proposal, on the 26 seeds.

    python terra-climate/prototype/scale_study.py out/geo_*_s512.npz
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_maps import load  # noqa: E402
from climate_model import Z, ClimateModel  # noqa: E402
from region_tables import km2_cell  # noqa: E402

from ecoregions import UNIQUE  # noqa: E402

UNIQ = sorted(UNIQUE)


def one(path):
    import ecoregions as E
    geo = load(path)
    c = ClimateModel().run(geo)
    km2 = km2_cell(geo)
    lab, land = c["labels"], c["land"]
    ks, n = np.unique(lab[lab > 0], return_counts=True)
    conts = sorted((float(x * km2) for x in n if x * km2 >= 20), reverse=True)
    spawn_k = int(np.bincount(lab[c["spawn"]][lab[c["spawn"]] > 0]).argmax()) if (lab[c["spawn"]] > 0).any() else 0
    spawn_km2 = float((lab == spawn_k).sum() * km2)
    s = E.strict_pnw(c)
    pnw = (s["zone"] == Z["Cool rainforest"]) & land
    comp, nc = ndimage.label(pnw)
    sizes = sorted((float(x * km2) for x in ndimage.sum(pnw, comp, range(1, nc + 1))), reverse=True) if nc else []
    ids = E.layout(geo, c, **E.PROPOSAL)[0]
    sites = {}
    for b in UNIQ:
        m = land & (ids == b)
        if m.any():
            cl, k = ndimage.label(ndimage.binary_dilation(m, iterations=4))
            per = ndimage.sum(m, cl, range(1, k + 1)) * km2
            sites[b.split(":")[1]] = float(per.max())
    return dict(seed=str(geo["seed"]), continents=conts, spawn_km2=spawn_km2, land_km2=float(land.sum() * km2),
                pnw_total=float(pnw.sum() * km2), pnw_parts=sizes[:4], sites=sites,
                spawn_climate=c.get("spawn_climate"))


if __name__ == "__main__":
    with Pool(6) as pool:
        rows = pool.map(one, sys.argv[1:])
    out = os.path.join(HERE, "out", "distribution", "scale.json")
    json.dump(rows, open(out, "w"), indent=1)
    med = lambda v: float(np.median(v)) if len(v) else float("nan")
    allc = [x for r in rows for x in r["continents"]]
    print("continents >=20 km2: median %.0f, p25 %.0f, p75 %.0f, largest median %.0f, count median %.0f" % (
        med(allc), np.percentile(allc, 25), np.percentile(allc, 75), med([r["continents"][0] for r in rows]),
        med([len(r["continents"]) for r in rows])))
    print("spawn continent median %.0f (min %.0f max %.0f)" % (med([r["spawn_km2"] for r in rows]),
          min(r["spawn_km2"] for r in rows), max(r["spawn_km2"] for r in rows)))
    print("world land median %.0f" % med([r["land_km2"] for r in rows]))
    print("redwood climate after rarer climate: total median %.1f, largest stretch median %.1f" % (
        med([r["pnw_total"] for r in rows]), med([r["pnw_parts"][0] if r["pnw_parts"] else 0 for r in rows])))
    for b in [u.split(":")[1] for u in UNIQ]:
        v = [r["sites"][b] for r in rows if b in r["sites"]]
        print("%-18s worlds %2d  place km2 median %.1f  min %.1f  max %.1f" % (b, len(v), med(v), min(v), max(v)))
