"""
Zone tables by region (phase 3, DESIGN.md §7.1; user, 2026-11-30): on each continent every zone is
cut into a few large regions and each region gets its own biome from the zone's table, so a
continent holds each biome at most once. Regions are matched to biomes by geography (the wettest
region gets the wettest biome, the highest the upland one, the coastal one the coastal one); biomes
a continent did not use are preferred on the next one; the spawn continent uses only Terra Towns'
cozy biomes where the zone has any. Rare villages get no help: their host biomes are ordinary
entries (user, 2026-12-01: a rare village is a find, not a guarantee).

    python terra-climate/prototype/region_tables.py out/geo_*.npz [--sizes 8 15 25 40] [--out out/regions]

Writes per seed regions_<seed>.png (the spawn continent and the largest other continent at each
region size) and summary.json (distinct biomes per continent, region sizes, host coverage).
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
from climate_model import ZONES, Z, ClimateModel  # noqa: E402
from climate_maps import font, hillshade, load  # noqa: E402

B, M = "biomeswevegone:", "minecraft:"
# zone -> [(id, weight, cozy, (wet, high, coast))]: traits -1..1, what kind of region suits it.
TABLES = {
    "Ice cap": [(M + "ice_spikes", 3, False, (0, -0.5, -1)), (B + "shattered_glacier", 2, False, (0, 0.5, 1)),
                (M + "snowy_plains", 1, False, (-1, -1, 0))],
    "Tundra": [(M + "snowy_plains", 3, False, (-1, -1, 0)), (M + "snowy_taiga", 2, False, (1, 0, 0)),
               (B + "frosted_taiga", 1, False, (0.5, 0.5, 0)), (B + "frosted_coniferous_forest", 1, False, (1, 1, -0.5)),
               (B + "crimson_tundra", 1, False, (-1, 0, 1))],
    "Boreal": [(M + "taiga", 3, False, (0, 0, 0)), (M + "old_growth_spruce_taiga", 1, False, (1, 0, 1)),
               (M + "old_growth_pine_taiga", 1, False, (0.5, 0.5, -1)), (B + "aspen_boreal", 2, False, (-0.5, -0.5, -1)),
               (B + "coniferous_forest", 2, False, (0.5, 1, 0)), (B + "maple_taiga", 1, True, (0, -1, 0.5))],
    "Cool temperate": [(M + "birch_forest", 3, True, (0, -0.5, 0)), (B + "maple_taiga", 2, True, (0, 0.5, 0)),
                       (B + "pumpkin_valley", 1, True, (-0.5, -1, -0.5)),
                       (B + "cika_woods", 1, True, (-1, 0, 1)), (B + "skyris_vale", 1, False, (0.5, 0.5, -1))],
    "Cool rainforest": [(B + "redwood_thicket", 4, True, (1, 0, 1)), (B + "black_forest", 2, True, (0.5, 1, -0.5)),
                        (B + "forgotten_forest", 1, True, (1, -1, -1)), (B + "dacite_ridges", 1, False, (0, 1, 0)),
                        (B + "dacite_shore", 1, False, (-0.5, -1, 1)), (M + "old_growth_spruce_taiga", 1, False, (0.5, 0, 0))],
    "Temperate": [(M + "forest", 3, True, (0, 0, 0)), (M + "birch_forest", 2, True, (-0.3, 0.5, -0.5)),
                  (M + "flower_forest", 1, True, (-0.5, -1, 0)), (B + "temperate_grove", 2, True, (0.5, 0.5, 0)),
                  (B + "zelkova_forest", 1, True, (0, 1, -0.5)),
                  (B + "orchard", 1, True, (-1, -0.5, 0.5)), (M + "plains", 1, True, (-1, -1, 0)),
                  (M + "dark_forest", 1, True, (1, -0.5, -0.5))],
    "Continental steppe": [(M + "plains", 2, True, (0, -1, 0)), (B + "prairie", 3, True, (-0.5, 0, -1)),
                           (B + "amaranth_grassland", 1, True, (0.5, 0, 0)), (B + "allium_shrubland", 1, True, (-1, 0.5, 1))],
    "Mediterranean": [(B + "allium_shrubland", 2, True, (-0.5, 0, 0)), (B + "rose_fields", 2, True, (0, -1, 1)),
                      (B + "orchard", 1, True, (0.5, -0.5, 0)), (B + "coconino_meadow", 1, True, (0, 1, -1)),
                      (B + "cika_woods", 1, True, (1, 0.5, 0.5)), (B + "firecracker_chaparral", 1, False, (-1, 0, -1))],
    "Arid": [(M + "desert", 3, False, (0, -1, 0)), (M + "badlands", 1, False, (-0.5, 1, -1)),
             (M + "eroded_badlands", 1, False, (-1, 1, 0)), (B + "mojave_desert", 2, False, (0.5, 0, 0)),
             (B + "red_rock_valley", 1, False, (0, 0.5, -0.5)), (B + "atacama_outback", 1, False, (-1, -0.5, 1)),
             (B + "windswept_desert", 1, False, (0.5, 1, 1))],
    "Savanna": [(M + "savanna", 2, False, (0, -1, 0)), (B + "baobab_savanna", 2, False, (-1, 0, -1)),
                (B + "araucaria_savanna", 2, False, (1, 1, 0)), (B + "ironwood_gour", 1, False, (0.5, 0, 1))],
    "Tropical rainforest": [(M + "jungle", 2, False, (0, 0, 0)), (M + "bamboo_jungle", 1, False, (1, -1, -1)),
                            (B + "tropical_rainforest", 2, False, (1, 0, 1)), (B + "fragment_jungle", 2, False, (0, 1, 0)),
                            (B + "jacaranda_jungle", 1, False, (-1, -0.5, 0)), (B + "crag_gardens", 1, False, (0.5, 1, -1))],
    "Cloud forest": [(M + "sparse_jungle", 1, False, (-1, -1, 0)), (B + "crag_gardens", 2, False, (1, 1, 0)),
                     (B + "weeping_witch_forest", 1, False, (0.5, 0, -1)), (B + "enchanted_tangle", 1, False, (0, 0.5, 1))],
    "Highland meadow": [(M + "cherry_grove", 3, True, (0, 0, 0)), (M + "meadow", 2, True, (-1, -1, 0)),
                        (B + "sakura_grove", 1, True, (1, 1, 0))],
    "Geothermal valley": [(M + "cherry_grove", 1, False, (0, 0, 0)), (M + "flower_forest", 2, False, (-1, -1, 0)),
                          (B + "sakura_grove", 1, False, (0, 1, 0)), (B + "enchanted_tangle", 1, False, (1, 0, -1)),
                          (B + "overgrowth_woodlands", 1, False, (1, -1, 1))],
    "Oasis": [(B + "prairie", 1, False, (-1, 0, 0)), (M + "savanna", 1, False, (0, -1, 0)),
              (M + "sparse_jungle", 1, False, (1, 0, 0))],
}
# Rare villages' hosts (Terra Towns), counted in the summary only.
HOSTS = {B + "forgotten_forest", B + "pumpkin_valley"}
USED_PENALTY = 0.8     # per continent that already has the biome: spread biomes across continents


def km2_cell(geo):
    return (geo["step"] / 1000.0) ** 2


def rank_feature(values):
    """Each region's place among the zone's regions on this continent, -1 (lowest) .. 1."""
    if len(values) == 1:
        return np.zeros(1)
    order = np.argsort(np.argsort(values, kind="stable"), kind="stable")
    return order / (len(values) - 1) * 2 - 1


def cluster(pts, n, iters=10):
    """Deterministic k-means on cell coordinates (the mod does the same): farthest-point start,
    then Lloyd's steps. Returns a label 0..m-1 per point (m <= n, empty clusters dropped)."""
    if n <= 1 or len(pts) <= n:
        return np.zeros(len(pts), int)
    centre = pts.mean(0)
    seeds = [int(np.argmax(((pts - centre) ** 2).sum(1)))]
    d = ((pts - pts[seeds[0]]) ** 2).sum(1)
    for _ in range(n - 1):
        seeds.append(int(np.argmax(d)))
        d = np.minimum(d, ((pts - pts[seeds[-1]]) ** 2).sum(1))
    cent = pts[seeds].copy()
    for _ in range(iters):
        lbl = np.argmin(((pts[:, None, :] - cent[None]) ** 2).sum(2), 1)
        for j in range(n):
            if (lbl == j).any():
                cent[j] = pts[lbl == j].mean(0)
    lbl = np.argmin(((pts[:, None, :] - cent[None]) ** 2).sum(2), 1)
    used = np.unique(lbl)
    return np.searchsorted(used, lbl)


def greedy(cost):
    """Region-biome pairs, cheapest first (the mod does the same; close to the optimal matching)."""
    cost = cost.copy()
    out = []
    for _ in range(min(cost.shape)):
        i, j = np.unravel_index(np.argmin(cost), cost.shape)
        out.append((int(i), int(j)))
        cost[i, :] = np.inf
        cost[:, j] = np.inf
    return out


# The spawn climate's signature biome (decision 3, proposed): may take several regions on the
# spawn continent when assign(..., sig_repeat=True).
SIGNATURE = {"redwood": B + "redwood_thicket", "maple": B + "maple_taiga",
             "mediterranean": B + "rose_fields", "cherry": M + "cherry_grove"}


def assign(geo, c, size_km2, seed, sig_repeat=False):
    """region[z, x] (-1 = none) and the biome per region, for every continent and zone."""
    land, lab, zone = c["land"], c["labels"], c["zone"]
    km2 = km2_cell(geo)
    coast = ndimage.distance_transform_edt(land) * geo["step"] / 1000.0 <= 1.5
    region = np.full(zone.shape, -1, np.int32)
    biome_of = []                     # per region: biome id
    per_cont = {}
    used = {}                         # biome -> continents using it
    spawn_k = set(np.unique(lab[c["spawn"]]).tolist()) - {0}
    ks, counts = np.unique(lab[lab > 0], return_counts=True)
    for k in ks[np.argsort(-counts, kind="stable")]:
        k = int(k)
        mk = lab == k
        cont = per_cont.setdefault(k, dict(km2=round(float(mk.sum() * km2), 1), biomes=[], regions=[], spawn=k in spawn_k))
        for zname, table in TABLES.items():
            mz = mk & (zone == Z[zname])
            n_cells = int(mz.sum())
            if n_cells == 0:
                continue
            entries = table
            if k in spawn_k and any(e[2] for e in table):
                entries = [e for e in table if e[2]]
            # Never more regions than biomes this continent has not had yet: no repeats.
            sig = SIGNATURE.get(c.get("spawn_climate")) if (sig_repeat and k in spawn_k) else None
            sig_e = next((e for e in entries if e[0] == sig), None)
            fresh = [e for e in entries if e[0] not in cont["biomes"] or e[0] == sig] or entries
            entries = fresh
            want = int(max(1, round(n_cells * km2 / size_km2)))
            if sig_e is not None:
                # the signature biome may take up to half the zone's regions
                entries = entries + [sig_e] * max(0, want // 2 - 1)
            n = int(np.clip(want, 1, len(entries)))
            zs, xs = np.nonzero(mz)
            pts = np.stack([zs, xs], 1).astype(float)
            lbl = cluster(pts, n)
            n = int(lbl.max()) + 1
            feats = np.zeros((n, 3))
            wet = np.array([c["wet"][zs[lbl == i], xs[lbl == i]].mean() for i in range(n)])
            high = np.array([c["rel"][zs[lbl == i], xs[lbl == i]].mean() for i in range(n)])
            cst = np.array([coast[zs[lbl == i], xs[lbl == i]].mean() for i in range(n)])
            feats[:, 0], feats[:, 1], feats[:, 2] = rank_feature(wet), rank_feature(high), rank_feature(cst)
            wmax = max(e[1] for e in entries)
            cost = np.zeros((n, len(entries)))
            for j, (bid, w, _, tr) in enumerate(entries):
                fit = feats @ np.array(tr, float)
                cost[:, j] = -(fit + 0.4 * w / wmax) + USED_PENALTY * used.get(bid, 0)
            # Repeats on a continent: a biome another zone already gave this continent costs more.
            for j, (bid, *_r) in enumerate(entries):
                if bid in cont["biomes"] and bid != sig:
                    cost[:, j] += 3.0
            for i, j in greedy(cost):
                rid = len(biome_of)
                bid = entries[j][0]
                biome_of.append(bid)
                cells = lbl == i
                region[zs[cells], xs[cells]] = rid
                cont["regions"].append(dict(zone=zname, biome=bid, km2=round(float(cells.sum() * km2), 1)))
                if bid not in cont["biomes"]:
                    cont["biomes"].append(bid)
        for bid in cont["biomes"]:
            used[bid] = used.get(bid, 0) + 1
    return region, biome_of, per_cont


PALETTE = [(31, 119, 180), (255, 127, 14), (44, 160, 44), (214, 39, 40), (148, 103, 189), (140, 86, 75),
           (227, 119, 194), (127, 127, 127), (188, 189, 34), (23, 190, 207), (174, 199, 232), (255, 187, 120),
           (152, 223, 138), (255, 152, 150), (197, 176, 213), (196, 156, 148), (247, 182, 210), (199, 199, 199),
           (219, 219, 141), (158, 218, 229), (90, 60, 30), (0, 90, 70), (120, 0, 80), (60, 60, 140)]


def draw(geo, c, region, biome_of, box, scale, label, only=None):
    """The continent with one colour per biome (legend below) and thin region borders."""
    (r0, r1), (c0, c1) = box
    reg = region[r0:r1, c0:c1].copy()
    if only is not None:
        reg[~only[r0:r1, c0:c1]] = -1
    land = c["land"][r0:r1, c0:c1]
    present = []
    for rid in np.unique(reg[reg >= 0]):
        if biome_of[rid] not in present:
            present.append(biome_of[rid])
    col = {b: PALETTE[i % len(PALETTE)] for i, b in enumerate(present)}
    rgb = np.zeros(reg.shape + (3,))
    rgb[:] = (40, 70, 120)
    pal = np.array([ZONES[i][1] for i in range(len(ZONES))], float)
    rgb[land] = pal[c["zone"][r0:r1, c0:c1][land]] * 0.5 + 60      # land outside the tables (alpine): grey-ish
    for b in present:
        ids = [i for i, x in enumerate(biome_of) if x == b]
        rgb[np.isin(reg, ids)] = col[b]
    shade = hillshade(geo["h"])[r0:r1, c0:c1, None]
    rgb = np.where(land[..., None], np.clip(rgb * (0.75 + shade * 0.5), 0, 255), rgb)
    big = np.kron(rgb, np.ones((scale, scale, 1)))
    rbig = np.kron(reg, np.ones((scale, scale), int))
    edge = np.zeros(rbig.shape, bool)
    edge[:-1] |= rbig[:-1] != rbig[1:]
    edge[:, :-1] |= rbig[:, :-1] != rbig[:, 1:]
    edge &= np.kron(land, np.ones((scale, scale), bool))
    big[edge] = (20, 20, 20)
    im = Image.fromarray(big.astype(np.uint8))
    f = font(12)
    rows = (len(present) + 1) // 2
    out = Image.new("RGB", (im.width, im.height + 24 + 16 * rows), (250, 250, 250))
    out.paste(im, (0, 0))
    d = ImageDraw.Draw(out)
    d.text((4, im.height + 3), label, fill=(30, 30, 30), font=font(13))
    for i, b in enumerate(present):
        x, y = 4 + (i % 2) * (im.width // 2), im.height + 22 + (i // 2) * 16
        d.rectangle((x, y + 2, x + 11, y + 13), fill=col[b], outline=(0, 0, 0))
        d.text((x + 15, y), b.split(":")[1].replace("_", " "), fill=(30, 30, 30), font=f)
    return out


def box_of(mask, pad, n):
    zs, xs = np.nonzero(mask)
    return (max(0, zs.min() - pad), min(n, zs.max() + pad + 1)), (max(0, xs.min() - pad), min(n, xs.max() + pad + 1))


def run_seed(path, sizes, out_dir):
    geo = load(path)
    seed = geo["seed"]
    c = ClimateModel().run(geo)
    n = geo["h"].shape[0]
    lab = c["labels"]
    spawn_k = int(np.unique(lab[c["spawn"]])[-1])
    ks, counts = np.unique(lab[lab > 0], return_counts=True)
    other = [int(k) for k in ks[np.argsort(-counts)] if int(k) != spawn_k][:1]
    res = {"seed": seed, "sizes": {}}
    rows = []
    for size in sizes:
        region, biome_of, per = assign(geo, c, size, seed)
        conts = [v for v in per.values() if v["km2"] >= 20]
        res["sizes"][str(size)] = dict(
            continents=len(conts),
            distinct_median=float(np.median([len(v["biomes"]) for v in conts])),
            distinct=[len(v["biomes"]) for v in conts],
            region_km2_median=float(np.median([r["km2"] for v in conts for r in v["regions"]])),
            regions_over_5km2=int(sum(1 for v in conts for r in v["regions"] if r["km2"] >= 5)),
            regions=int(sum(len(v["regions"]) for v in conts)),
            repeats=int(sum(len(v["regions"]) - len({r["biome"] for r in v["regions"]}) for v in conts)),
            hosts_ok=dict(forgotten=sum(1 for v in conts if B + "forgotten_forest" in v["biomes"]),
                          temperate_conts=sum(1 for v in conts if any(r["zone"] == "Temperate" for r in v["regions"])),
                          pumpkin=sum(1 for v in conts if B + "pumpkin_valley" in v["biomes"]),
                          cool_conts=sum(1 for v in conts if any(r["zone"] == "Cool temperate" for r in v["regions"]))),
            spawn=next((v for v in per.values() if v["spawn"]), None))
        panels = []
        for k in [spawn_k] + other:
            bx = box_of(lab == k, 4, n)
            sc = max(3, min(10, 480 // max(bx[0][1] - bx[0][0], bx[1][1] - bx[1][0])))
            v = per[k]
            panels.append(draw(geo, c, region, biome_of, bx, sc,
                               f"{'spawn' if k == spawn_k else 'largest other'}: {len(v['biomes'])} biomes, {len(v['regions'])} regions",
                               only=lab == k))
        rows.append((size, panels))
    W = sum(p.width for p in rows[0][1]) + 16 * len(rows[0][1])
    H = sum(max(p.height for p in ps) + 30 for _, ps in rows)
    sheet = Image.new("RGB", (W + 10, H + 40), (250, 250, 250))
    d = ImageDraw.Draw(sheet)
    d.text((8, 6), f"Seed {seed}: one biome per region, region sizes {', '.join(str(s) for s in sizes)} km2",
           fill=(0, 0, 0), font=font(18))
    y = 40
    for size, ps in rows:
        d.text((8, y), f"~{size} km2 regions", fill=(0, 0, 0), font=font(15))
        x = 8
        for p in ps:
            sheet.paste(p, (x, y + 22))
            x += p.width + 16
        y += max(p.height for p in ps) + 30
    sheet.save(os.path.join(out_dir, f"regions_{seed}.png"))
    return res


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--sizes", nargs="+", type=float, default=[8, 15, 25, 40])
    ap.add_argument("--out", default=os.path.join(HERE, "out", "regions"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    allr = {}
    for p in a.geo:
        r = run_seed(p, a.sizes, a.out)
        allr[str(r["seed"])] = r
        print(r["seed"], {s: (v["distinct_median"], v["region_km2_median"], v["repeats"], v["hosts_ok"]) for s, v in r["sizes"].items()}, flush=True)
        json.dump(allr, open(os.path.join(a.out, "summary.json"), "w"), indent=1, default=str)
    print("DONE", flush=True)
