"""
Biome distribution options (user, 2026-12-03): special biomes should feel one-of-a-kind ("if I'm
lucky enough to spawn into a redwood coast biome, I want to know and feel that it's a one-of-a-kind
place"), and walking a continent should pull you on through related, changing foliage. Each option
below can be switched on alone, so its effect can be measured (distribution_study.py):

  tiers      world-level rarity instead of "once per continent". fabric biomes are everywhere their
             climate is; regional ones on about a third of the continents that have their climate;
             rare ones on at most two continents; unique ones (redwood thicket, cherry grove ...) on
             one continent per world, at the best-suited site, as one large place. Sites go to the
             best-fitting continents world-wide, not to whichever continent is cut first.
  provinces  each continent carries its own flora: a seeded share of every zone's table, so two
             continents of one climate grow different forests.
  basins     region borders follow the land: each region is a drainage basin (cross a ridge and
             the valley beyond is different), instead of k-means blobs.
  gradient   no regions at all: every cell takes the table biome that best fits its own wetness,
             height and coast distance, smoothed, so biomes follow the land in bands.
  neighbours a region's biome is chosen knowing its neighbours: a dense forest is kept off open
             grass and sand where another choice fits.
  ecotones   where a dense forest still meets open ground, the forest edge thins: a band of a
             biome in between (birch or flower forest between oak forest and plains, sparse jungle
             between jungle and savanna).
  pockets    the accent pockets of accents.py, inside every region.

    python terra-climate/prototype/ecoregions.py out/geo_*_s512.npz [--out out/ecoregions]
"""
import heapq
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from biome_look import FAMILIES, LOOK, colour, family, openness  # noqa: E402
from climate_maps import font, load  # noqa: E402
from climate_model import Z, ClimateModel, mix64  # noqa: E402
from accents import MASK64, u01  # noqa: E402
from region_tables import B, M, SIGNATURE, TABLES, box_of, cluster, km2_cell, rank_feature  # noqa: E402

# Every biome a table or a pocket can place has exactly one tier (tier_check() asserts it). User,
# 2026-12-05: the cool rainforest family is redwood thicket, forgotten forest, black forest and the
# dacite pair; a handful more fabric biomes for everyday variety. User's tier sheet (2026-12-06):
# red rock valley unique, cherry grove rare, bamboo jungle and bayou regional, rose fields fabric;
# six biomes placed for the first time where their tags put them.
UNIQUE = {B + "redwood_thicket", B + "red_rock_valley", B + "sakura_grove", B + "jacaranda_jungle"}
RARE = {
    # cool rainforest: bound to the world's one redwood coast
    B + "forgotten_forest", B + "black_forest", B + "dacite_ridges", B + "dacite_shore",
    # frozen
    M + "ice_spikes", B + "shattered_glacier", B + "crimson_tundra",
    # cool temperate
    B + "pumpkin_valley", B + "cika_woods", B + "skyris_vale",
    # temperate
    B + "weeping_witch_forest", B + "ebony_woods", B + "overgrowth_woodlands",
    # Mediterranean
    B + "coconino_meadow", B + "firecracker_chaparral",
    # arid
    B + "atacama_outback", B + "windswept_desert", M + "eroded_badlands",
    # savanna
    B + "ironwood_gour", M + "windswept_savanna",
    # highland
    M + "cherry_grove",
    # tropical, cloud forest
    B + "fragment_jungle", B + "white_mangrove_marshes", M + "mangrove_swamp",
    B + "crag_gardens", B + "enchanted_tangle"}
REGIONAL = {
    B + "frosted_taiga", B + "frosted_coniferous_forest",
    M + "old_growth_pine_taiga", B + "canadian_shield", B + "eroded_borealis", B + "pale_bog",
    B + "maple_taiga",
    B + "zelkova_forest", B + "orchard", M + "dark_forest", M + "old_growth_birch_forest",
    B + "amaranth_grassland",
    M + "badlands", M + "wooded_badlands", B + "sierra_badlands",
    B + "baobab_savanna", B + "araucaria_savanna", M + "savanna_plateau",
    B + "cypress_swamplands", B + "cypress_wetlands", B + "rugged_badlands",
    M + "bamboo_jungle", B + "bayou"}
FABRIC = {M + "snowy_plains", M + "snowy_taiga",
          M + "taiga", M + "old_growth_spruce_taiga", B + "coniferous_forest", B + "aspen_boreal",
          M + "birch_forest",
          M + "forest", M + "flower_forest", B + "temperate_grove", M + "swamp",
          M + "plains", B + "prairie", M + "sunflower_plains",
          B + "allium_shrubland", B + "rose_fields",
          M + "desert", B + "mojave_desert",
          M + "savanna",
          M + "jungle", B + "tropical_rainforest",
          M + "sparse_jungle",
          M + "meadow"}


def tier_check():
    """Every placeable biome (zone tables and pockets) is in exactly one tier."""
    from accents import ACCENTS
    every = {b for t in TABLES.values() for b, *_ in t} | set(ACCENTS) | {b for v in ACCENTS.values() for b, _ in v}
    sets = (UNIQUE, RARE, REGIONAL, FABRIC)
    missing = sorted(b for b in every if sum(b in s for s in sets) != 1)
    assert not missing, f"tier missing or doubled: {missing}"
    return every


def tier(b):
    if b in UNIQUE:
        return "unique"
    if b in RARE:
        return "rare"
    if b in FABRIC:
        return "fabric"
    return "regional"


PROPOSAL = dict(strict_pnw=True, tiers=True, neighbours=True, ecotones=True, regional_share=0.5,
                grand_min_km2=8.0, grand_km2=30.0)
DEFAULT = dict(strict_pnw=False, tiers=False, provinces=False, seg="kmeans", neighbours=False, ecotones=False, pockets=True,
               size=25.0, grand_km2=50.0, grand_min_km2=3.0, province_keep=0.65, regional_share=0.35)


def strict_pnw(c, keep=0.25, km2=0.262144):
    """The cool rainforest climate only where it is most extreme: whole stretches of it, the wettest
    and most sea-fed first, between 38 and 60 degrees, until a quarter of today's area is kept (at
    least one stretch of 15 km2 where there is one). The rest falls back to the climate beside it,
    boreal where it is cool, temperate where it is mild. A redwood spawn keeps its own. On Earth this
    climate covers well under 1% of the land."""
    c = dict(c)
    zone = c["zone"].copy()
    cr = (zone == Z["Cool rainforest"]) & c["land"]
    if cr.any():
        score = c["wet"] * (0.5 + c["maritime"])
        comp, n = ndimage.label(cr)
        spawn_comps = set(np.unique(comp[c["spawn"]]).tolist()) - {0} if c.get("spawn_climate") == "redwood" else set()
        rows = []
        for i in range(1, n + 1):
            m = comp == i
            lat = float(c["lat"][m].mean())
            rows.append((float(score[m].mean()) * (1.0 if 38 <= lat <= 60 else 0.3), int(m.sum()), i))
        rows.sort(reverse=True)
        total, kept, keep_ids = cr.sum(), 0, set(spawn_comps)
        kept = sum(r[1] for r in rows if r[2] in keep_ids)
        big = [r for r in rows if r[1] * km2 >= 15]
        if big and not keep_ids:
            keep_ids.add(big[0][2])
            kept += big[0][1]
        for sc, sz, i in rows:
            if kept >= keep * total:
                break
            if i not in keep_ids:
                keep_ids.add(i)
                kept += sz
        drop = cr & ~np.isin(comp, list(keep_ids))
        cold = c["temp"] < 5.0
        zone[drop & cold] = Z["Boreal"]
        zone[drop & ~cold] = Z["Temperate"]
    c["zone"] = zone
    return c


def features(geo, c):
    """Per cell: wet, height and coast nearness, standardised over the world's land (-1..1-ish)."""
    land = c["land"]
    coast = np.clip(1 - ndimage.distance_transform_edt(land) * geo["step"] / 1000.0 / 3.0, 0, 1) * 2 - 1
    out = {}
    for name, f in (("wet", c["wet"]), ("high", c["rel"])):
        v = f[land]
        lo, hi = np.percentile(v, 5), np.percentile(v, 95)
        out[name] = np.clip((f - lo) / max(1e-9, hi - lo), 0, 1) * 2 - 1
    out["coast"] = coast
    return out


def jhash(s):
    """Java's String.hashCode, as a signed int."""
    h = 0
    for ch in s:
        h = (31 * h + ord(ch)) & 0xFFFFFFFF
    return h - (1 << 32) if h >= 1 << 31 else h


def allocate(geo, c, F, opts):
    """Which continents may use each non-fabric biome: {biome: set(continent)} (tiers option)."""
    land, lab, zone, km2 = c["land"], c["labels"], c["zone"], km2_cell(geo)
    seed = int(geo["seed"])
    spawn_k = set(np.unique(lab[c["spawn"]]).tolist()) - {0}
    sig = SIGNATURE.get(c.get("spawn_climate"))
    homes = {}
    for zname, table in TABLES.items():
        for bid, w, cozy, tr in table:
            homes.setdefault(bid, []).append((zname, np.array(tr, float)))
    ks, counts = np.unique(lab[lab > 0], return_counts=True)
    conts = [int(k) for k, n in zip(ks, counts) if n * km2 >= 10]
    allowed = {}
    for bid, hz in homes.items():
        t = tier(bid)
        if t == "fabric":
            continue
        fits = []
        for k in conts:
            best = -np.inf
            for zname, tr in hz:
                m = (lab == k) & (zone == Z[zname])
                n = int(m.sum())
                # a unique biome only where its climate can hold a place of grand_min_km2
                if n * km2 < (opts["grand_min_km2"] if t == "unique" else 6):
                    continue
                s = F["wet"][m] * tr[0] + F["high"][m] * tr[1] + F["coast"][m] * tr[2]
                top = np.sort(s)[::-1][:max(1, int(25 / km2))]
                best = max(best, float(top.mean()) + 0.15 * min(1.0, n * km2 / 40))
            if np.isfinite(best):
                # a small seeded nudge between near-equal sites (hashed, as the mod's Regions.allocate)
                fits.append((best + 0.05 * u01(mix64((seed ^ (k * 0x9E3779B97F4A7C15) ^ jhash(bid)) & MASK64)), k))
        if not fits:
            continue
        fits.sort(reverse=True)
        if t == "unique":
            n = 1
        elif t == "rare":
            n = min(2, len(fits))
        else:
            n = max(1, int(round(opts["regional_share"] * len(fits))))
        chosen = [k for _, k in fits[:n]]
        if bid == sig and spawn_k:
            chosen = list(spawn_k)[:1] + ([] if t == "unique" else [k for k in chosen if k not in spawn_k][:n - 1])
        allowed[bid] = set(chosen)
    return allowed


def basins(mask, rel, km2, min_km2=6.0, max_km2=60.0):
    """Drainage basins of the masked land (priority flood from local lows), small ones merged into the
    neighbour they share most border with, big ones split. Labels 0..n-1 on mask, -1 off it."""
    h = ndimage.gaussian_filter(rel.astype(float), 1.5)
    low = (h == ndimage.minimum_filter(h, size=7)) & mask
    seeds, ns = ndimage.label(low)
    lbl = np.full(mask.shape, -1, np.int64)
    heap = []
    for z, x in zip(*np.nonzero(seeds)):
        lbl[z, x] = seeds[z, x] - 1
        heapq.heappush(heap, (h[z, x], z, x))
    if not heap:
        zs, xs = np.nonzero(mask)
        lbl[zs[0], xs[0]] = 0
        heap = [(h[zs[0], xs[0]], zs[0], xs[0])]
        ns = 1
    while heap:
        v, z, x = heapq.heappop(heap)
        for dz, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            zz, xx = z + dz, x + dx
            if 0 <= zz < mask.shape[0] and 0 <= xx < mask.shape[1] and mask[zz, xx] and lbl[zz, xx] < 0:
                lbl[zz, xx] = lbl[z, x]
                heapq.heappush(heap, (max(v, h[zz, xx]), zz, xx))
    # unreached masked cells (islands of the mask without a low): own labels
    rest, nr = ndimage.label(mask & (lbl < 0))
    lbl[rest > 0] = ns + rest[rest > 0] - 1
    lbl = _merge_small(lbl, mask, int(np.ceil(min_km2 / km2)))
    # split oversized basins
    out = np.full(mask.shape, -1, np.int64)
    nid = 0
    for r in np.unique(lbl[lbl >= 0]):
        cells = lbl == r
        n = int(np.ceil(cells.sum() * km2 / max_km2))
        zs, xs = np.nonzero(cells)
        sub = cluster(np.stack([zs, xs], 1).astype(float), n) if n > 1 else np.zeros(len(zs), int)
        out[zs, xs] = nid + sub
        nid += int(sub.max()) + 1
    return out


def _merge_small(lbl, mask, min_cells):
    for _ in range(50):
        ids, cnt = np.unique(lbl[lbl >= 0], return_counts=True)
        small = ids[cnt < min_cells]
        if len(small) == 0 or len(ids) == 1:
            break
        changed = False
        for r in small:
            cells = lbl == r
            ring = ndimage.binary_dilation(cells) & ~cells & mask & (lbl >= 0)
            if not ring.any():
                continue
            nb, nc = np.unique(lbl[ring], return_counts=True)
            lbl[cells] = nb[np.argmax(nc)]
            changed = True
        if not changed:
            break
    _, inv = np.unique(lbl[lbl >= 0], return_inverse=True)
    lbl[lbl >= 0] = inv
    return lbl


def layout(geo, c, **kw):
    """ids[z, x] biome per cell ('' off the tables), plus the region map and its biomes."""
    o = dict(DEFAULT, **kw)
    if o["strict_pnw"]:
        c = strict_pnw(c)
    land, lab, zone, km2 = c["land"], c["labels"], c["zone"], km2_cell(geo)
    seed = int(geo["seed"])
    F = features(geo, c)
    allowed = allocate(geo, c, F, o) if o["tiers"] else None
    spawn_k = set(np.unique(lab[c["spawn"]]).tolist()) - {0}
    sig = SIGNATURE.get(c.get("spawn_climate"))
    region = np.full(zone.shape, -1, np.int32)
    biome_of = []
    used = {}
    ks, counts = np.unique(lab[lab > 0], return_counts=True)
    for k in ks[np.argsort(-counts, kind="stable")]:
        k = int(k)
        mk = lab == k
        cont_biomes = set()
        prov_rng = np.random.default_rng(mix64(((seed ^ (k * 0x9E3779B1)) & ((1 << 64) - 1))) & 0xFFFFFFFF)
        for zname, table in TABLES.items():
            mz = mk & (zone == Z[zname])
            if not mz.any():
                continue
            entries = list(table)
            if allowed is not None:
                entries = [e for e in entries if tier(e[0]) == "fabric" or k in allowed.get(e[0], ())] or                           [e for e in table if tier(e[0]) == "fabric"] or [e for e in table if tier(e[0]) == "regional"]
            if k in spawn_k and any(e[2] for e in entries):
                entries = [e for e in entries if e[2]]
            must = {e[0] for e in entries if allowed is not None and tier(e[0]) in ("unique", "rare")
                    and k in allowed.get(e[0], ())}
            if k in spawn_k and sig:
                must.add(sig)
            if o["provinces"] and len(entries) > 2:
                keep = [e for e in entries if e[0] in must]
                rest = [e for e in entries if e not in keep]
                prov_rng.shuffle(rest)
                n_keep = max(2, int(round(o["province_keep"] * len(rest))))
                entries = keep + rest[:n_keep]
            if not entries:
                entries = [e for e in table if allowed is None or tier(e[0]) not in ("unique", "rare")] or list(table)
            zs, xs = np.nonzero(mz)
            if o["seg"] == "gradient":
                _gradient(region, biome_of, mz, entries, F, o, used, cont_biomes, km2)
                continue
            if o["seg"] == "basins":
                bl = basins(mz, c["rel"], km2, max_km2=max(o["size"] * 2.4, 30))
                lbl = bl[zs, xs]
            else:
                want = int(max(1, round(len(zs) * km2 / o["size"])))
                lbl = cluster(np.stack([zs, xs], 1).astype(float), int(np.clip(want, 1, len(entries))))
            n = int(lbl.max()) + 1
            fe = np.array([[F["wet"][zs[lbl == i], xs[lbl == i]].mean(), F["high"][zs[lbl == i], xs[lbl == i]].mean(),
                            F["coast"][zs[lbl == i], xs[lbl == i]].mean()] for i in range(n)])
            # within the continent's zone the ranks matter (the wettest region gets the wettest biome)
            feats = np.stack([rank_feature(fe[:, 0]), rank_feature(fe[:, 1]), rank_feature(fe[:, 2])], 1) if n > 1 else np.zeros((1, 3))
            sizes = np.array([(lbl == i).sum() * km2 for i in range(n)])
            adj = _adjacency(lbl, zs, xs, n, mz.shape)
            choice = _assign(entries, feats, sizes, adj, o, used, cont_biomes, must)
            for i in range(n):
                rid = len(biome_of)
                biome_of.append(choice[i])
                region[zs[lbl == i], xs[lbl == i]] = rid
                cont_biomes.add(choice[i])
        for b in cont_biomes:
            used[b] = used.get(b, 0) + 1
    ids = np.array(list(biome_of) + [""], dtype=object)[region]
    if o["pockets"] and o["seg"] != "gradient":
        from accents import place, biome_map
        accent, accent_of, _ = place(geo, c, region, biome_of, seed)
        if allowed is not None:
            # pockets keep the rarity: a unique or rare biome only on its allotted continents. One that
            # lives only in pockets (no zone table, so allocate() never allots it) takes the first
            # continents its pockets land on, one for unique, two for rare; before 2026-12-06 such
            # biomes (ebony woods, white mangrove marshes) were removed everywhere.
            granted = {}
            for aid, b in enumerate(accent_of):
                t = tier(b)
                if t in ("unique", "rare"):
                    cells = accent == aid
                    kk = np.bincount(lab[cells]).argmax() if cells.any() else 0
                    if b not in allowed:
                        g = granted.setdefault(b, set())
                        if kk not in g and len(g) < (1 if t == "unique" else 2):
                            g.add(kk)
                        ok = kk in g
                    else:
                        ok = kk in allowed[b]
                    if not ok:
                        accent[cells] = -1
        ids = biome_map(region, biome_of, accent, accent_of)
    if o["ecotones"]:
        ids = ecotones(ids, land, zone)
    return ids, region, biome_of


def _adjacency(lbl, zs, xs, n, shape):
    grid = np.full(shape, -1, np.int64)
    grid[zs, xs] = lbl
    adj = [set() for _ in range(n)]
    for a, b in ((grid[:, :-1], grid[:, 1:]), (grid[:-1, :], grid[1:, :])):
        ok = (a >= 0) & (b >= 0) & (a != b)
        for x, y in zip(a[ok].tolist(), b[ok].tolist()):
            adj[x].add(y)
            adj[y].add(x)
    return adj


def _assign(entries, feats, sizes, adj, o, used, cont_biomes, must):
    """Greedy region-biome matching. Non-fabric biomes take one region each (a unique one may take
    neighbouring regions up to grand_km2: one large place); fabric biomes may repeat when regions
    outnumber biomes, preferably not side by side."""
    n = len(feats)
    wmax = max(e[1] for e in entries)
    base = np.zeros((n, len(entries)))
    for j, (bid, w, _, tr) in enumerate(entries):
        base[:, j] = -(feats @ np.array(tr, float) + 0.4 * w / wmax) + 0.8 * used.get(bid, 0)
        if bid in cont_biomes:
            base[:, j] += 3.0
        if bid in must:
            # a unique biome outranks the rare ones: in a small zone (the one redwood coast holds two
            # or three regions) the rare companions become its pockets instead
            base[:, j] -= 8.0 if tier(bid) == "unique" else 4.0
    choice = [None] * n
    taken = {}
    grand = {}
    while any(ch is None for ch in choice):
        best = (np.inf, None, None)
        for i in range(n):
            if choice[i] is not None:
                continue
            for j, (bid, *_r) in enumerate(entries):
                cst = base[i, j]
                t = tier(bid)
                if bid in taken:
                    if t == "unique" and o["tiers"]:
                        if grand.get(bid, 0) + sizes[i] > o["grand_km2"] or not any(choice[q] == bid for q in adj[i]):
                            continue
                        # growing never takes the last regions a waiting rare biome needs (sakura grove
                        # swallowed whole highland zones, leaving cherry grove in 2 worlds of 26)
                        waiting = [m for m in must if m not in taken and tier(m) == "rare"
                                   and any(e[0] == m for e in entries)]
                        if waiting and sum(ch is None for ch in choice) <= len(waiting):
                            continue
                        cst -= 1.0
                    elif t != "fabric" and len(taken) < len(entries):
                        continue
                    else:
                        cst += 1.5 * taken[bid]
                        if any(choice[q] == bid for q in adj[i]):
                            cst += 2.0
                if o["neighbours"]:
                    for q in adj[i]:
                        if choice[q] is not None:
                            other = choice[q]
                            if family(other) != family(bid) and abs(openness(other) - openness(bid)) > 1:
                                cst += 1.2
                            elif family(other) == family(bid):
                                cst -= 0.2
                if cst < best[0]:
                    best = (cst, i, j)
        if best[1] is None:
            # everything blocked: fall back to the cheapest repeat
            i = next(q for q in range(n) if choice[q] is None)
            j = int(np.argmin(base[i]))
        else:
            i, j = best[1], best[2]
        bid = entries[j][0]
        choice[i] = bid
        taken[bid] = taken.get(bid, 0) + 1
        grand[bid] = grand.get(bid, 0) + sizes[i]
    return choice


def _gradient(region, biome_of, mz, entries, F, o, used, cont_biomes, km2):
    """Cell-wise best fit, smoothed (about 1.5 km), small patches merged into neighbours."""
    wmax = max(e[1] for e in entries)
    sc = []
    for bid, w, _, tr in entries:
        s = F["wet"] * tr[0] + F["high"] * tr[1] + F["coast"] * tr[2] + 0.5 * w / wmax - 0.3 * used.get(bid, 0)
        sc.append(ndimage.gaussian_filter(np.where(mz, s, 0.0), 3.0))
    pick = np.argmax(np.stack(sc), 0)
    lbl = np.full(mz.shape, -1, np.int64)
    nid = 0
    for j in range(len(entries)):
        comp, nc = ndimage.label(mz & (pick == j))
        lbl[comp > 0] = nid + comp[comp > 0] - 1
        nid += nc
    lbl = _merge_small(lbl.copy(), mz, int(np.ceil(4 / km2)))
    # after merging, take each patch's majority pick
    for r in np.unique(lbl[lbl >= 0]):
        cells = lbl == r
        j = int(np.bincount(pick[cells], minlength=len(entries)).argmax())
        rid = len(biome_of)
        biome_of.append(entries[j][0])
        region[cells] = rid
        cont_biomes.add(entries[j][0])



# climates that border each other on the ground: an edge biome may come from these when neither side's
# own family has one
NEAR = {"frozen": ("boreal",), "boreal": ("frozen", "cool"), "cool": ("temperate", "boreal"),
        "pnw": ("boreal", "temperate"), "temperate": ("cool", "steppe", "mediterranean"),
        "steppe": ("temperate", "cool"), "mediterranean": ("temperate", "steppe"), "arid": ("savanna", "steppe"),
        "savanna": ("arid", "tropical"), "tropical": ("savanna", "cloud"), "cloud": ("tropical",),
        "highland": ("temperate", "cool")}


# Never a forest edge: an orchard belongs at the foot of a mountain beside a forest (a pocket,
# accents.py), not on a birch forest's edge onto plains (user, 2026-12-05).
NOT_EDGE = {B + "orchard"}


def bridge(dense, open_):
    """A biome between a dense one and an open one: openness strictly in between, from the dense
    side's family first, then the open side's, then a neighbouring climate's; failing that, the dense family's most open
    member (sparse jungle between jungle and savanna). Common biomes only."""
    lo, hi = openness(dense), openness(open_)
    ok = lambda b, v: not v[2] and tier(b) in ("fabric", "regional") and b not in NOT_EDGE
    order = [family(dense), family(open_)] + list(NEAR.get(family(dense), ())) + list(NEAR.get(family(open_), ()))
    for fams in [(f,) for f in dict.fromkeys(order)]:
        cand = sorted((b for b, v in LOOK.items() if v[0] in fams and lo < v[1] < hi and ok(b, v)),
                      key=lambda b: (abs(LOOK[b][1] - (lo + 1)), b))
        if cand:
            return cand[0]
    cand = sorted((b for b, v in LOOK.items() if v[0] == family(dense) and lo < v[1] <= hi and ok(b, v)),
                  key=lambda b: (-LOOK[b][1], b))
    return cand[0] if cand else None


def ecotones(ids, land, zone):
    """Thin the forest edge where a dense biome meets open ground: one cell (512 blocks) of an
    in-between biome on the denser side."""
    out = ids.copy()
    cache = {}
    # small rare patches (under 2 km2: pockets) keep their edge, or the bridge can erase them whole
    # (cherry pockets at the rim of the sakura valley, 2026-12-06); unique places and large rare ones
    # get bridged (protecting small pieces of sakura put walls round it in frozen land)
    small = np.zeros(ids.shape, bool)
    for b in set(np.unique(ids).tolist()) - {""}:
        if tier(b) == "rare":
            lb, n = ndimage.label(ids == b)
            sz = np.bincount(lb.ravel())
            small |= (lb > 0) & (sz[lb] < 8)
    for dz, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        nb = np.full(ids.shape, "", dtype=object)
        src = ids[max(0, dz):ids.shape[0] + min(0, dz), max(0, dx):ids.shape[1] + min(0, dx)]
        nb[max(0, -dz):ids.shape[0] + min(0, -dz), max(0, -dx):ids.shape[1] + min(0, -dx)] = src
        ok = (ids != "") & (nb != "") & (ids != nb)
        for z, x in zip(*np.nonzero(ok)):
            a, b = ids[z, x], nb[z, x]
            if family(a) == family(b) or openness(b) - openness(a) < 2:
                continue
            if small[z, x]:
                continue
            key = (a, b)
            if key not in cache:
                cache[key] = bridge(a, b)
            if cache[key]:
                out[z, x] = cache[key]
    return out


# ---- drawing ----------------------------------------------------------------------------------
def draw_pair(geo, c, layouts, k, width=560):
    """One continent under several layouts, side by side, coloured by climate family."""
    from accents import draw
    n = geo["h"].shape[0]
    bx = box_of(c["labels"] == k, 3, n)
    mk = c["labels"] == k
    col = {b: colour(b) for b in LOOK}
    panels = [draw(geo, c, ids, bx, label, mk, col, width=width) for label, ids in layouts]
    W = sum(p.width for p in panels) + 14 * (len(panels) - 1)
    H = max(p.height for p in panels)
    sheet = Image.new("RGB", (W, H), (250, 250, 250))
    x = 0
    for p in panels:
        sheet.paste(p, (x, 0))
        x += p.width + 14
    return sheet


def legend_families():
    W, row = 1100, 22
    fams = list(FAMILIES)
    rows = []
    for f in fams:
        mem = sorted([b for b, v in LOOK.items() if v[0] == f], key=lambda b: (LOOK[b][1], b))
        rows.append((f, mem))
    H = 14 + sum(row * (1 + (len(m) + 5) // 6) for _, m in rows)
    im = Image.new("RGB", (W, H), (250, 250, 250))
    d = ImageDraw.Draw(im)
    y = 6
    for f, mem in rows:
        d.text((6, y), FAMILIES[f][0], fill=(20, 20, 20), font=font(13))
        y += row
        for i, b in enumerate(mem):
            x = 16 + (i % 6) * 180
            if i and i % 6 == 0:
                y += row
            d.rectangle((x, y + 2, x + 14, y + 16), fill=colour(b), outline=(60, 60, 60))
            d.text((x + 19, y + 1), b.split(":")[1].replace("_", " "), fill=(30, 30, 30), font=font(12))
        y += row
    return im
