"""
Biome distribution study (user, 2026-12-03): does the layout feel natural, are special biomes
special, and does walking across a continent pull you on? Measures one or more layouts on the
26-seed set:

  places      how many separate places in a world hold a biome (connected patches over 0.5 km2),
              and on how many continents; for the signature biomes above all (redwood thicket ...)
  borders     of all border length between two biomes: same climate family, a soft step (openness
              changes by one: forest to open woodland), or a wall (dense forest straight onto grass,
              forest onto sand); see biome_look.py
  walks       straight 6 km walks over land: biome changes per km, and how many are soft
  continents  distinct biomes per continent; how alike two continents of the same climate are
              (Jaccard of their biome sets)

    python terra-climate/prototype/distribution_study.py out/geo_*_s512.npz [--variants now ...]
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from biome_look import LOOK, family, openness  # noqa: E402
from climate_maps import load  # noqa: E402
from climate_model import ClimateModel  # noqa: E402
from region_tables import km2_cell  # noqa: E402

SIGNATURES = ["biomeswevegone:redwood_thicket", "minecraft:cherry_grove", "biomeswevegone:maple_taiga",
              "biomeswevegone:rose_fields", "biomeswevegone:jacaranda_jungle", "biomeswevegone:sakura_grove",
              "biomeswevegone:weeping_witch_forest", "minecraft:dark_forest", "biomeswevegone:baobab_savanna",
              "biomeswevegone:red_rock_valley", "biomeswevegone:fragment_jungle", "minecraft:ice_spikes"]


def places(ids, land, km2, min_km2=0.5, join_cells=4):
    """biome -> list of place areas (km2) over the whole world. Patches of one biome within about 2 km
    of each other are one place (a region cut by pockets is still one forest)."""
    out = {}
    for b in set(ids[land & (ids != "")].ravel().tolist()):
        m = land & (ids == b)
        lab, n = ndimage.label(ndimage.binary_dilation(m, iterations=join_cells))
        if n == 0:
            continue
        sizes = ndimage.sum(m, lab, index=np.arange(1, n + 1)) * km2
        out[b] = [float(s) for s in sizes if s >= min_km2]
    return out


def borders(ids, land):
    """Border length (cell edges) by kind: same family, soft step, wall."""
    k = dict(same=0, soft=0, wall=0)
    pairs = {}
    for a, b in ((ids[:, :-1], ids[:, 1:]), (ids[:-1, :], ids[1:, :])):
        ok = (a != b) & (a != "") & (b != "")
        for x, y in zip(a[ok].tolist(), b[ok].tolist()):
            key = (x, y) if x < y else (y, x)
            pairs[key] = pairs.get(key, 0) + 1
    for (x, y), n in pairs.items():
        if family(x) == family(y):
            k["same"] += n
        elif abs(openness(x) - openness(y)) <= 1:
            k["soft"] += n
        else:
            k["wall"] += n
    return k, pairs


def walks(ids, land, step, n=400, km=6.0, seed=1):
    """Straight walks over land: changes per km and the share of soft changes."""
    rng = np.random.default_rng(seed)
    zs, xs = np.nonzero(land & (ids != ""))
    L = int(km * 1000 / step)
    ch = soft = dist = 0
    for _ in range(n):
        i = rng.integers(len(zs))
        a = rng.uniform(0, 2 * np.pi)
        pz = zs[i] + np.sin(a) * np.arange(L)
        px = xs[i] + np.cos(a) * np.arange(L)
        pz, px = np.round(pz).astype(int), np.round(px).astype(int)
        ok = (pz >= 0) & (px >= 0) & (pz < ids.shape[0]) & (px < ids.shape[1])
        pz, px = pz[ok], px[ok]
        seq = []
        for z, x in zip(pz, px):
            if not land[z, x] or ids[z, x] == "":
                break
            seq.append(ids[z, x])
        dist += len(seq)
        for p, q in zip(seq, seq[1:]):
            if p != q:
                ch += 1
                if family(p) == family(q) or abs(openness(p) - openness(q)) <= 1:
                    soft += 1
    return dict(changes_per_km=ch / max(1, dist * step / 1000), soft_share=soft / max(1, ch))


def continents(ids, lab, km2, zone):
    out = []
    ks, counts = np.unique(lab[lab > 0], return_counts=True)
    for k, cnt in zip(ks, counts):
        if cnt * km2 < 20:
            continue
        mk = lab == k
        bs = set(ids[mk & (ids != "")].tolist())
        z = np.bincount(zone[mk]).argmax()
        out.append(dict(id=int(k), km2=float(cnt * km2), biomes=sorted(bs), zone=int(z)))
    sims = []
    for i in range(len(out)):
        for j in range(i + 1, len(out)):
            if out[i]["zone"] == out[j]["zone"]:
                a, b = set(out[i]["biomes"]), set(out[j]["biomes"])
                if a | b:
                    sims.append(len(a & b) / len(a | b))
    return out, sims


def measure(geo, c, ids):
    land, step, km2 = c["land"], int(geo["step"]), km2_cell(geo)
    pl = places(ids, land, km2)
    br, pairs = borders(ids, land)
    wk = walks(ids, land, step)
    conts, sims = continents(ids, c["labels"], km2, c["zone"])
    lab = c["labels"]
    on_conts = {}
    for b in pl:
        on_conts[b] = len(set(np.unique(lab[land & (ids == b)]).tolist()) - {0})
    tot = sum(br.values()) or 1
    return dict(places={b: len(v) for b, v in pl.items()}, place_km2={b: v for b, v in pl.items()},
                continents_with=on_conts, borders={k: v / tot for k, v in br.items()}, walks=wk,
                per_continent=[len(x["biomes"]) for x in conts], same_zone_jaccard=sims,
                top_walls=sorted(((n, a, b) for (a, b), n in pairs.items()
                                  if family(a) != family(b) and abs(openness(a) - openness(b)) > 1), reverse=True)[:8])


# ---- layouts --------------------------------------------------------------------------------
def layout_now(geo, c, pockets=True):
    from accents import biome_map, place
    from region_tables import assign
    region, biome_of, _ = assign(geo, c, 25, geo["seed"])
    if not pockets:
        return biome_map(region, biome_of, np.full(region.shape, -1), [])
    accent, accent_of, _ = place(geo, c, region, biome_of, geo["seed"])
    return biome_map(region, biome_of, accent, accent_of)


def _proposal():
    from ecoregions import PROPOSAL
    return PROPOSAL


def _eco(**kw):
    def f(g, c):
        from ecoregions import layout
        return layout(g, c, **kw)[0]
    return f


LAYOUTS = {"now": layout_now, "now_regions_only": lambda g, c: layout_now(g, c, False),
           "eco_now": _eco(), "tiers": _eco(tiers=True), "strict_pnw": _eco(strict_pnw=True),
           "strict_tiers": _eco(strict_pnw=True, tiers=True), "provinces": _eco(provinces=True),
           "basins": _eco(seg="basins"), "gradient": _eco(seg="gradient"), "neighbours": _eco(neighbours=True),
           "ecotones": _eco(ecotones=True),
           "combined": _eco(**_proposal()), "combined_basins": _eco(**dict(_proposal(), seg="basins")),
           "combined_no_provinces": _eco(**dict(_proposal(), provinces=False))}


def one(args):
    path, names = args
    geo = load(path)
    c = ClimateModel().run(geo)
    out = {}
    for n in names:
        ids = LAYOUTS[n](geo, c)
        out[n] = measure(geo, c, ids)
    return str(geo["seed"]), out


def summarise(res, names):
    rows = {}
    for n in names:
        per = [v[n] for v in res.values()]
        sig = {}
        for b in SIGNATURES:
            pl = [p["places"].get(b, 0) for p in per]
            co = [p["continents_with"].get(b, 0) for p in per]
            sig[b] = dict(places_median=float(np.median(pl)), places_max=int(max(pl)), worlds_with=int(sum(x > 0 for x in pl)),
                          continents_median=float(np.median(co)))
        allb = {}
        for p in per:
            for b, k in p["places"].items():
                allb.setdefault(b, []).append(k)
        multi = float(np.median([sum(1 for b, k in p["places"].items() if k >= 3) / max(1, len(p["places"])) for p in per]))
        rows[n] = dict(
            signature=sig,
            share_biomes_in_3plus_places=multi,
            borders={k: float(np.median([p["borders"][k] for p in per])) for k in ("same", "soft", "wall")},
            changes_per_km=float(np.median([p["walks"]["changes_per_km"] for p in per])),
            soft_change_share=float(np.median([p["walks"]["soft_share"] for p in per])),
            biomes_per_continent=float(np.median([x for p in per for x in p["per_continent"]])),
            same_zone_jaccard=float(np.median([x for p in per for x in p["same_zone_jaccard"]] or [0])),
            top_walls=_walls(per))
    return rows


def _walls(per):
    tot = {}
    for p in per:
        for n, a, b in p["top_walls"]:
            tot[(a, b)] = tot.get((a, b), 0) + n
    return [(a.split(":")[1], b.split(":")[1], n) for (a, b), n in sorted(tot.items(), key=lambda kv: -kv[1])[:10]]


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--variants", nargs="+", default=["now_regions_only", "now"])
    ap.add_argument("--out", default=os.path.join(HERE, "out", "distribution"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with Pool(6) as pool:
        res = dict(pool.map(one, [(p, a.variants) for p in a.geo]))
    summ = summarise(res, a.variants)
    json.dump(dict(summary=summ, per_seed=res), open(os.path.join(a.out, "study.json"), "w"), indent=1, default=float)
    print(json.dumps(summ, indent=1, default=float))
