"""
Phase 1b batch: every variant on every exported seed, with one summary for the report.

    python terra-climate/prototype/night_batch.py out/geo_*.npz [--out out/night]

Per seed (physics computed once, the variants reuse it):
  A    rolled spawn climate, pockets only             -> sheet climate_<seed>_A.png + json
  B    as A plus the warm coastal fringe (harsh lands) -> json, and harsh_<seed>.png: A vs B
  cap  as A with at most one harsh continent per kind  -> json, and cap_<seed>.png: A vs cap
  off  no spawn pull (what the physics alone gives)    -> json
  each spawn climate forced                            -> spawn_<seed>.png gallery + json
Writes summary.json with everything the report needs.
"""
import json
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_model import SPAWN_CLIMATES, ClimateModel  # noqa: E402
from climate_maps import census, draw_overlay, font, legend, load, render, zone_rgb  # noqa: E402

FRINGE_TARGET = 0.9      # fringe alone takes a harsh continent to 90%; pockets then bring it lower


def crop_box(mask, pad, n):
    zs, xs = np.nonzero(mask)
    if zs.size == 0:
        return None
    r0, r1 = max(0, zs.min() - pad), min(n, zs.max() + pad + 1)
    c0, c1 = max(0, xs.min() - pad), min(n, xs.max() + pad + 1)
    return (r0, r1), (c0, c1)


def panel(c, geo, box, scale, label):
    (r0, r1), (c0, c1) = box
    rgb = zone_rgb(c, geo["h"])[r0:r1, c0:c1]
    im = Image.fromarray(rgb.astype(np.uint8)).resize(((c1 - c0) * scale, (r1 - r0) * scale), Image.NEAREST)
    draw_overlay(im, geo, c, scale, box, arrows=False)
    out = Image.new("RGB", (im.width, im.height + 24), (250, 250, 250))
    out.paste(im, (0, 0))
    ImageDraw.Draw(out).text((4, im.height + 3), label, fill=(30, 30, 30), font=font(14))
    return out


def row(images, title):
    gap = 12
    W = sum(i.width for i in images) + gap * (len(images) - 1)
    H = max(i.height for i in images)
    lg = legend(max(W, 900))
    W = max(W, lg.width)
    sheet = Image.new("RGB", (W, 34 + H + lg.height), (250, 250, 250))
    ImageDraw.Draw(sheet).text((8, 6), title, fill=(0, 0, 0), font=font(18))
    x = 0
    for i in images:
        sheet.paste(i, (x, 34))
        x += i.width + gap
    sheet.paste(lg, (0, 34 + H))
    return sheet


def scaled_for(box, target=520):
    (r0, r1), (c0, c1) = box
    return max(2, min(6, target // max(r1 - r0, c1 - c0)))


def run_seed(path, out_dir):
    geo = load(path)
    seed = geo["seed"]
    n = geo["h"].shape[0]
    t = time.time()
    base_model = ClimateModel()
    base = base_model.physics(geo)
    res = {"seed": seed, "physics_s": round(time.time() - t, 1)}

    # A: the sheet, like the phase 1 maps
    _, statsA = render(path, ClimateModel(), tag="_A", base=base, geo=geo)
    for f in (f"climate_{seed}_A.png", f"climate_{seed}_A.json"):
        os.replace(os.path.join(os.path.dirname(path), f), os.path.join(out_dir, f))
    res["A"] = statsA
    cA = ClimateModel().run(geo, base)

    # B: warm fringe
    cB = ClimateModel(harsh_target=FRINGE_TARGET).run(geo, base)
    res["B"] = census(geo, cB)
    harsh_mask = np.isin(cA["labels"], [h["continent"] for h in cA["harsh"]])
    box = crop_box(harsh_mask, 6, n)
    if box:
        s = scaled_for(box)
        row([panel(cA, geo, box, s, "A: pockets only"),
             panel(cB, geo, box, s, f"B: pockets + warm coastal fringe")],
            f"Seed {seed}: harsh continents, two variants").save(os.path.join(out_dir, f"harsh_{seed}.png"))

    # cap: at most one harsh continent per kind
    cC = ClimateModel(harsh_cap=1).run(geo, base)
    res["cap"] = census(geo, cC)
    if res["cap"]["capped"]:
        both = harsh_mask | np.isin(cC["labels"], [h["continent"] for h in res["cap"]["capped"]])
        box = crop_box(both, 6, n)
        s = scaled_for(box)
        row([panel(cA, geo, box, s, "Whatever latitude gives"),
             panel(cC, geo, box, s, "At most one per kind (others warmed or watered)")],
            f"Seed {seed}: cap experiment").save(os.path.join(out_dir, f"cap_{seed}.png"))

    # off: no pull
    res["off"] = census(geo, ClimateModel(spawn_climate=None).run(geo, base))

    # spawn gallery
    res["spawn"] = {}
    panels = []
    box = crop_box(cA["spawn"], 8, n)
    s = scaled_for(box, 300)
    for name in ["off"] + list(SPAWN_CLIMATES):
        m = ClimateModel(spawn_climate=None if name == "off" else name)
        cc = m.run(geo, base)
        st = census(geo, cc)
        res["spawn"][name] = {"coast": st.get("spawn_coast"), "mix": st["spawn_continent"]["mix_pct"]}
        cozy = st["spawn_coast"]["cozy_today_pct"]
        panels.append(panel(cc, geo, box, s, f"{'no pull' if name == 'off' else name}: coast cozy {cozy:.0f}%"))
    row(panels, f"Seed {seed}: spawn continent under each spawn climate").save(
        os.path.join(out_dir, f"spawn_{seed}.png"))
    res["total_s"] = round(time.time() - t, 1)
    return res


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "night"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    summary_path = os.path.join(a.out, "summary.json")
    summary = json.load(open(summary_path)) if os.path.exists(summary_path) else {}
    for p in a.geo:
        seed = str(load(p)["seed"])
        if seed in summary:
            print("skip", seed, flush=True)
            continue
        r = run_seed(p, a.out)
        summary[seed] = r
        json.dump(summary, open(summary_path, "w"), indent=1)
        print(seed, r["A"].get("spawn_climate"), "harsh A", [h.get("harsh_pct_after") for h in r["A"]["harsh"]],
              "B", [h.get("harsh_pct_after") for h in r["B"]["harsh"]], f"{r['total_s']}s", flush=True)
    print("BATCH-DONE", flush=True)
