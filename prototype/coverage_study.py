"""
Coverage study (DESIGN.md §5.1): seeds short of arid land within 60 km, two fixes side by side.

    python terra-climate/prototype/coverage_study.py out/geo_*.npz [--target 60]

V1 "shift": move the whole world's latitude a degree at a time (0, -1, +1, -2, ... up to 4) until
           arid is covered; everything else moves with it.
V2 "cold current": dry one subtropical continent within reach (ClimateModel.arid_target_km2).
Writes out/night/coverage.json and coverage_<seed>.png (zones round spawn: as is, V1, V2).
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_maps import census, load  # noqa: E402
from climate_model import ClimateModel  # noqa: E402
from night_batch import crop_box, panel, row  # noqa: E402


def main(paths, target, out_dir):
    res = {}
    for p in paths:
        geo = load(p)
        seed = geo["seed"]
        base = ClimateModel().physics(geo)
        c0 = ClimateModel().run(geo, base)
        st0 = census(geo, c0)
        if st0["guarantee"]["arid"] >= target:
            continue
        r = {"as_is": st0["guarantee"]}
        # V1: latitude shift
        v1 = None
        for d in (-1, 1, -2, 2, -3, 3, -4, 4):
            m = ClimateModel(spawn_lat=45 + d)
            c1 = m.run(geo, m.physics(geo))
            st1 = census(geo, c1)
            if st1["guarantee"]["arid"] >= target:
                v1 = (d, c1, st1)
                break
        if v1:
            r["shift"] = {"degrees": v1[0], "guarantee": v1[2]["guarantee"],
                          "spawn_coast_cozy": v1[2]["spawn_coast"]["cozy_today_pct"]}
        else:
            r["shift"] = None
        # V2: cold current
        c2 = ClimateModel(arid_target_km2=target).run(geo, base)
        st2 = census(geo, c2)
        r["cold_current"] = {"trait": c2.get("cold_current"), "guarantee": st2["guarantee"]}
        res[str(seed)] = r
        near = np.hypot(*np.meshgrid(geo["x0"] + np.arange(c0["land"].shape[1]) * geo["step"],
                                     geo["z0"] + np.arange(c0["land"].shape[0]) * geo["step"])) <= 64000
        box = crop_box(near, 0, c0["land"].shape[0])
        imgs = [panel(c0, geo, box, 2, f"As is: arid {st0['guarantee']['arid']:.0f} km2")]
        if v1:
            imgs.append(panel(v1[1], geo, box, 2, f"V1 shift {v1[0]:+d} deg: arid {v1[2]['guarantee']['arid']:.0f} km2"))
        imgs.append(panel(c2, geo, box, 2, f"V2 cold current: arid {st2['guarantee']['arid']:.0f} km2"))
        row(imgs, f"Seed {seed}: arid within 60 km, two fixes").save(os.path.join(out_dir, f"coverage_{seed}.png"))
        print(seed, json.dumps(r), flush=True)
    json.dump(res, open(os.path.join(out_dir, "coverage.json"), "w"), indent=1)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--target", type=float, default=60.0)
    ap.add_argument("--out", default=os.path.join(HERE, "out", "night"))
    a = ap.parse_args()
    main(a.geo, a.target, a.out)
