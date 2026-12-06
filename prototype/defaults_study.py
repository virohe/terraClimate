"""
The new defaults on every exported seed (2026-12-01): fringe on, arid guarantee 25 km2 within
60 km, at most one harsh continent per kind (cap_stays decides which).

    python terra-climate/prototype/defaults_study.py out/geo_*.npz [--out out/defaults]

Per seed: the old defaults (pockets only, no guarantee, no cap) against the new, the cap's
decisions and why, and a map of the harsh continents (old | new) where anything changed.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_model import ClimateModel  # noqa: E402
from climate_maps import census, load  # noqa: E402
from night_batch import crop_box, panel, row, scaled_for  # noqa: E402

OLD = dict(harsh_cap=None, harsh_target=None, arid_target_km2=None)


def run_seed(path, out_dir):
    geo = load(path)
    seed = geo["seed"]
    base = ClimateModel().physics(geo)
    c_old = ClimateModel(**OLD).run(geo, base)
    c_new = ClimateModel().run(geo, base)
    s_old, s_new = census(geo, c_old), census(geo, c_new)
    r = dict(seed=seed, spawn=s_new.get("spawn_climate"),
             arid_old=s_old["reach_km2"]["Arid"], arid_new=s_new["reach_km2"]["Arid"],
             cold_current=c_new.get("cold_current"),
             harsh_old=[(h["kind"], h["km2"], h.get("harsh_pct_after")) for h in s_old["harsh"]],
             harsh_new=[(h["kind"], h["km2"], h.get("harsh_pct_after")) for h in s_new["harsh"]],
             kept=c_new.get("cap_kept", []), capped=c_new.get("capped", []),
             coast_cozy=s_new["spawn_coast"]["cozy_today_pct"], arcs=s_new["spawn_coast"]["ring_arcs_today"],
             tropical_old=s_old["zones_km2"]["Tropical rainforest"], tropical_new=s_new["zones_km2"]["Tropical rainforest"])
    ks = [h["continent"] for h in c_old["harsh"]] + [h["continent"] for h in r["capped"]]
    if ks:
        box = crop_box(np.isin(c_old["labels"], ks), 6, geo["h"].shape[0])
        s = scaled_for(box)
        kept = ", ".join(f"{g['kind']} {g['km2']} km2 kept ({'/'.join(g['why']) or 'only one'})" for g in r["kept"])
        row([panel(c_old, geo, box, s, "Before: pockets only, no cap"),
             panel(c_new, geo, box, s, "After: cap 1 per kind, fringe, pockets")],
            f"Seed {seed}: {kept}").save(os.path.join(out_dir, f"defaults_{seed}.png"))
    return r


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "defaults"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    allr = {}
    for p in a.geo:
        r = run_seed(p, a.out)
        allr[str(r["seed"])] = r
        cc = r["cold_current"]
        print(r["seed"], r["spawn"], f"arid {r['arid_old']:.0f}->{r['arid_new']:.0f}",
              "cc" if cc and cc["continents"] else "", "kept", [(g["kind"], g["km2"], g["why"]) for g in r["kept"]],
              "capped", [(g["kind"], g["km2"], g["why"]) for g in r["capped"]], f"cozy {r['coast_cozy']}", flush=True)
        json.dump(allr, open(os.path.join(a.out, "summary.json"), "w"), indent=1, default=str)
    print("DONE", flush=True)
