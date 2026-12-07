"""
Accent pockets inside regions (user, 2026-12-01: "a pocket of weeping witch forest in the dark
forest, an orchard in an oak forest on the foothills of a mountain"). The regions of
region_tables.py stay the frame, one main biome each and none twice on a continent; inside each
region, a few small pockets of a companion biome sit where the land suits them:

    valley    low ground among higher ground (a hollow, a river flat)
    foothill  the lower slopes at the foot of higher terrain
    ridge     local high ground (a crest, a knoll)
    wet       the region's wettest ground (windward)
    dry       its driest ground (lee)
    lake      round a lake (water the sea does not reach)
    shore     along the sea coast
    any       anywhere (seeded)

Pockets may repeat a biome that is a main elsewhere: they are small (about 1 to 3 km2), so the
"no biome twice" rule stays a rule about regions.

    python terra-climate/prototype/accents.py out/geo_<seed>_*.npz ... [--size 25] [--out out/accents]
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_model import SEA, ClimateModel, mix64  # noqa: E402
from climate_maps import font, load  # noqa: E402
from biome_look import colour  # noqa: E402
from region_tables import B, M, assign, box_of, km2_cell  # noqa: E402

# main biome -> [(accent biome, where)]. Ids checked against the BWG jar in the instance (2026-12-01).
ACCENTS = {
    # Temperate
    M + "forest": [(B + "orchard", "foothill"), (M + "flower_forest", "valley"), (M + "birch_forest", "ridge"),
                   (M + "swamp", "lake"), (M + "plains", "dry")],
    M + "birch_forest": [(M + "old_growth_birch_forest", "wet"), (B + "orchard", "foothill"), (M + "meadow", "ridge"),
                         (M + "forest", "valley")],
    M + "flower_forest": [(B + "rose_fields", "dry"), (M + "meadow", "ridge"), (B + "orchard", "foothill")],
    B + "temperate_grove": [(M + "forest", "any"), (B + "zelkova_forest", "ridge"), (M + "flower_forest", "valley"),
                            (B + "cypress_swamplands", "lake")],
    B + "zelkova_forest": [(B + "temperate_grove", "valley"), (M + "meadow", "ridge"), (B + "orchard", "foothill"),
                           (B + "cypress_wetlands", "lake")],
    B + "orchard": [(M + "flower_forest", "valley"), (M + "plains", "dry"), (B + "rose_fields", "any")],
    M + "plains": [(M + "forest", "foothill"), (M + "sunflower_plains", "any"), (M + "flower_forest", "wet"),
                   (M + "forest", "ridge"), (M + "swamp", "lake")],
    M + "dark_forest": [(B + "weeping_witch_forest", "valley"), (B + "ebony_woods", "ridge"), (M + "swamp", "lake")],
    B + "cypress_swamplands": [(B + "cypress_wetlands", "lake"), (M + "swamp", "dry")],
    B + "cypress_wetlands": [(B + "cypress_swamplands", "dry")],
    # Cool temperate
    B + "maple_taiga": [(M + "birch_forest", "valley"), (B + "aspen_boreal", "ridge"), (B + "pumpkin_valley", "dry"),
                        (B + "pale_bog", "lake")],
    B + "pumpkin_valley": [(B + "maple_taiga", "foothill"), (M + "plains", "dry")],
    B + "cika_woods": [(B + "maple_taiga", "foothill"), (B + "coniferous_forest", "ridge")],
    # Boreal
    M + "taiga": [(B + "aspen_boreal", "dry"), (M + "old_growth_spruce_taiga", "wet"), (B + "pale_bog", "lake"),
                  (B + "canadian_shield", "ridge")],
    M + "old_growth_spruce_taiga": [(M + "taiga", "dry"), (B + "pale_bog", "lake"), (B + "eroded_borealis", "ridge")],
    M + "old_growth_pine_taiga": [(M + "taiga", "valley"), (B + "canadian_shield", "ridge")],
    B + "aspen_boreal": [(M + "taiga", "wet"), (B + "pale_bog", "lake"), (B + "canadian_shield", "ridge")],
    B + "coniferous_forest": [(M + "old_growth_spruce_taiga", "wet"), (B + "canadian_shield", "ridge"),
                              (B + "pale_bog", "lake")],
    # Cool rainforest
    B + "redwood_thicket": [(B + "dacite_ridges", "ridge"), (B + "forgotten_forest", "valley"),
                            (B + "dacite_shore", "shore"), (M + "old_growth_spruce_taiga", "wet")],
    B + "black_forest": [(B + "dacite_ridges", "ridge"), (B + "forgotten_forest", "valley")],
    B + "forgotten_forest": [(B + "black_forest", "ridge"), (M + "old_growth_spruce_taiga", "wet")],
    B + "dacite_ridges": [(M + "old_growth_spruce_taiga", "valley"), (B + "dacite_shore", "shore")],
    B + "dacite_shore": [(B + "dacite_ridges", "ridge")],
    B + "weeping_witch_forest": [(M + "dark_forest", "any")],
    # Tundra, ice
    M + "snowy_plains": [(M + "snowy_taiga", "valley"), (B + "eroded_borealis", "ridge")],
    M + "snowy_taiga": [(M + "snowy_plains", "dry"), (B + "frosted_taiga", "ridge")],
    B + "frosted_taiga": [(M + "snowy_taiga", "valley")],
    # Steppe
    B + "prairie": [(M + "sunflower_plains", "wet"), (B + "amaranth_grassland", "any"), (B + "allium_shrubland", "ridge")],
    B + "amaranth_grassland": [(B + "prairie", "dry"), (M + "sunflower_plains", "wet")],
    B + "allium_shrubland": [(B + "prairie", "valley"), (B + "rose_fields", "wet")],
    # Mediterranean
    B + "rose_fields": [(B + "orchard", "foothill"), (B + "allium_shrubland", "dry")],
    B + "coconino_meadow": [(B + "cika_woods", "wet"), (B + "firecracker_chaparral", "dry")],
    B + "firecracker_chaparral": [(B + "allium_shrubland", "wet")],
    # Arid
    M + "desert": [(B + "mojave_desert", "any"), (M + "badlands", "ridge"), (B + "atacama_outback", "dry")],
    B + "mojave_desert": [(M + "desert", "valley"), (B + "red_rock_valley", "ridge")],
    M + "badlands": [(M + "wooded_badlands", "wet"), (B + "sierra_badlands", "ridge")],
    M + "eroded_badlands": [(M + "badlands", "valley"), (B + "rugged_badlands", "ridge")],
    B + "red_rock_valley": [(B + "mojave_desert", "valley"), (B + "rugged_badlands", "ridge")],
    B + "atacama_outback": [(M + "desert", "wet")],
    B + "windswept_desert": [(M + "desert", "valley")],
    # Savanna
    M + "savanna": [(B + "baobab_savanna", "dry"), (M + "savanna_plateau", "ridge"), (B + "araucaria_savanna", "wet"),
                    (M + "windswept_savanna", "ridge")],
    B + "baobab_savanna": [(M + "savanna", "wet")],
    B + "araucaria_savanna": [(M + "savanna", "dry"), (M + "windswept_savanna", "ridge")],
    B + "ironwood_gour": [(M + "savanna", "valley")],
    # Tropical, cloud forest
    M + "jungle": [(M + "bamboo_jungle", "valley"), (M + "mangrove_swamp", "shore"), (B + "jacaranda_jungle", "foothill"),
                   (M + "sparse_jungle", "dry"), (B + "bayou", "lake")],
    B + "tropical_rainforest": [(M + "jungle", "any"), (B + "white_mangrove_marshes", "shore"), (B + "bayou", "lake")],
    B + "fragment_jungle": [(B + "crag_gardens", "ridge"), (M + "bamboo_jungle", "valley")],
    B + "jacaranda_jungle": [(M + "sparse_jungle", "dry")],
    M + "bamboo_jungle": [(M + "jungle", "ridge")],
    B + "crag_gardens": [(B + "enchanted_tangle", "valley")],
    # Highland meadow
    M + "cherry_grove": [(M + "meadow", "valley"), (B + "sakura_grove", "ridge")],
    # Cool temperate (rare)
    B + "skyris_vale": [(B + "maple_taiga", "foothill"), (B + "cika_woods", "ridge")],
    M + "meadow": [(M + "cherry_grove", "foothill")],
    # sakura grove holds the world's one geothermal valley (unique); cherry grove grows in its hollows
    # (user, 2026-12-06), as sakura grows on cherry's ridges where cherry has the region
    B + "sakura_grove": [(M + "cherry_grove", "valley"), (M + "meadow", "ridge")],
}

PER_KM2 = 8.0          # one pocket per this much region
MAX_POCKETS = 4
POCKET_KM2 = (0.8, 3.0)
# Open-ground pockets are where villages go: big enough for one with fields round it.
OPEN_POCKET_KM2 = (2.0, 4.0)
OPEN_POCKETS = {"minecraft:plains", "minecraft:sunflower_plains", "minecraft:snowy_plains"}
MIN_REGION_KM2 = 4.0
GAP = 3                # cells between pockets of one region


MASK64 = (1 << 64) - 1


def u01(h):
    """A mix64 output as a double in [0, 1) (Java: (h >>> 11) * 0x1.0p-53)."""
    return (h >> 11) * 2.0 ** -53


def pocket_hash(seed, rid, p):
    return mix64((int(seed) ^ (rid * 0x9E3779B97F4A7C15) ^ ((p + 1) * 0xC2B2AE3D27D4EB4F)) & MASK64)


def cell_noise(ph, shape):
    """u01(mix64(ph + i)) for every cell i in row order, vectorised."""
    with np.errstate(over="ignore"):
        z = np.uint64(ph) + np.arange(shape[0] * shape[1], dtype=np.uint64)
        z = z + np.uint64(0x9E3779B97F4A7C15)
        z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        z = z ^ (z >> np.uint64(31))
    return ((z >> np.uint64(11)).astype(np.float64) * 2.0 ** -53).reshape(shape)


def where_scores(geo, c):
    """Per cell, a score for each kind of place (higher suits it better)."""
    rel = c["rel"].astype(float)
    land = c["land"]
    # edges clamped (mode "nearest"), as the mod's Grid helpers
    local = ndimage.gaussian_filter(rel, 3.0, mode="nearest")
    high_near = ndimage.maximum_filter(rel, size=9, mode="nearest")
    lake = land & (rel <= 0)                        # water filled in as land: lakes, sunken valleys
    sea_d = ndimage.distance_transform_edt(land)
    lake_d = ndimage.distance_transform_edt(~lake) if lake.any() else np.full(rel.shape, 1e9)
    foothill = np.where(rel < 0.6 * high_near, high_near - rel, 0.0) * (rel > 8)
    return dict(valley=local - rel, ridge=rel - local, foothill=foothill, wet=c["wet"], dry=-c["wet"],
                lake=np.where(lake_d <= 3, -lake_d, -1e9), shore=np.where(sea_d <= 3, -sea_d, -1e9))


def place(geo, c, region, biome_of, seed):
    """accent[z, x] (-1 = none) into accent_of (biome ids), and per-region pocket lists."""
    km2 = km2_cell(geo)
    S = where_scores(geo, c)
    accent = np.full(region.shape, -1, np.int32)
    accent_of, pockets = [], {}
    for rid, main in enumerate(biome_of):
        opts = ACCENTS.get(main, [])
        cells = region == rid
        area = cells.sum() * km2
        if not opts or area < MIN_REGION_KM2:
            continue
        n = int(min(MAX_POCKETS, round(area / PER_KM2)))
        free = cells.copy()
        got = []
        for p in range(n):
            bid, where = opts[p % len(opts)]
            # hashed draws, the same in the mod (Regions.pockets): one stream per region and pocket
            ph = pocket_hash(seed, rid, p)
            noise = cell_noise(ph, region.shape)
            if where == "any":
                sc = noise
            else:
                sc = S[where] + noise * 1e-3
            sc = np.where(free, sc, -np.inf)
            if not np.isfinite(sc).any() or sc.max() <= -1e8:
                continue
            lo_km2, hi_km2 = OPEN_POCKET_KM2 if bid in OPEN_POCKETS else POCKET_KM2
            target = max(2, int(round((lo_km2 + (hi_km2 - lo_km2) * u01(mix64(ph ^ 0x5A17))) / km2)))
            seed_ix = np.unravel_index(np.argmax(sc), sc.shape)
            pocket = grow_by_score(seed_ix, free, sc, target)
            aid = len(accent_of)
            accent_of.append(bid)
            accent[pocket] = aid
            got.append(dict(biome=bid, where=where, km2=round(float(pocket.sum() * km2), 2)))
            # keep pockets apart
            free &= ~ndimage.binary_dilation(pocket, iterations=GAP)
        if got:
            pockets[rid] = got
    return accent, accent_of, pockets


def grow_by_score(seed_ix, allowed, score, target):
    """Grow from the seed over allowed cells, best-scoring neighbour first, kept compact."""
    import heapq
    out = np.zeros(allowed.shape, bool)
    z0, x0 = seed_ix
    heap = [(0.0, z0, x0)]
    seen = {seed_ix}
    span = np.nanmax(np.where(allowed & np.isfinite(score), score, np.nan)) - np.nanmin(
        np.where(allowed & np.isfinite(score), score, np.nan)) + 1e-9
    n = 0
    while heap and n < target:
        _, z, x = heapq.heappop(heap)
        out[z, x] = True
        n += 1
        for dz, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            zz, xx = z + dz, x + dx
            if 0 <= zz < out.shape[0] and 0 <= xx < out.shape[1] and (zz, xx) not in seen and allowed[zz, xx]:
                seen.add((zz, xx))
                d = np.hypot(zz - z0, xx - x0)
                heapq.heappush(heap, (-(score[zz, xx] / span) + 0.35 * d, zz, xx))
    return out


def biome_map(region, biome_of, accent, accent_of):
    """Biome id per cell ('' off the tables)."""
    ids = np.array(list(biome_of) + [""], dtype=object)[region]
    if accent_of:
        acc = np.array(list(accent_of) + [""], dtype=object)[accent]
        ids = np.where(accent >= 0, acc, ids)
    return ids


def walk_variety(ids, land, step, radius_km=3.0):
    """Median number of distinct biomes within radius_km of a land cell (what a walk meets)."""
    r = int(round(radius_km * 1000 / step))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    disk = (yy ** 2 + xx ** 2) <= r * r
    uniq = {b: i for i, b in enumerate(sorted(set(ids[land & (ids != "")])))}
    if not uniq:
        return 0.0
    code = np.full(ids.shape, -1)
    for b, i in uniq.items():
        code[ids == b] = i
    zs, xs = np.nonzero(land & (code >= 0))
    pick = np.random.default_rng(1).choice(len(zs), size=min(1500, len(zs)), replace=False)
    counts = []
    for j in pick:
        z, x = zs[j], xs[j]
        sl = code[max(0, z - r):z + r + 1, max(0, x - r):x + r + 1]
        dk = disk[r - (z - max(0, z - r)):r + (min(code.shape[0], z + r + 1) - z),
                  r - (x - max(0, x - r)):r + (min(code.shape[1], x + r + 1) - x)]
        v = sl[dk]
        counts.append(len(np.unique(v[v >= 0])))
    return float(np.median(counts))


def patch_noise(x, z, salt, size, patch_seed):
    """ClimateProvider.patch: smooth value noise in [-1, 1] on a lattice of size blocks."""
    gx, gz = np.floor_divide(x, size), np.floor_divide(z, size)
    fx, fz = (x - gx * size) / size, (z - gz * size) / size
    fx, fz = fx * fx * (3 - 2 * fx), fz * fz * (3 - 2 * fz)

    def lat(ax, az):
        with np.errstate(over="ignore"):
            h = (ax.astype(np.int64).astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15))                 ^ (az.astype(np.int64).astype(np.uint64) * np.uint64(0xC2B2AE3D27D4EB4F))                 ^ np.uint64(salt) ^ np.uint64(patch_seed & 0xFFFFFFFFFFFFFFFF)
            h = (h ^ (h >> np.uint64(31))) * np.uint64(0xBF58476D1CE4E5B9)
            h ^= h >> np.uint64(29)
        return (h >> np.uint64(11)).astype(np.float64) * 2.0 ** -53 * 2 - 1
    a, b, c, d = lat(gx, gz), lat(gx + 1, gz), lat(gx, gz + 1), lat(gx + 1, gz + 1)
    return (a + (b - a) * fx) * (1 - fz) + (c + (d - c) * fx) * fz


def draw(geo, c, ids, box, label, only, col, width=720):
    """One continent at block scale, the way the mod reads regions (BiomeTables.pick): each block
    looks up its 512-block cell from a position moved up to 300 blocks by 700-block noise."""
    (r0, r1), (c0, c1) = box
    step, x0, z0, n = int(geo["step"]), int(geo["x0"]), int(geo["z0"]), geo["h"].shape[0]
    span = max(r1 - r0, c1 - c0) * step
    bpp = max(8, int(np.ceil(span / width)))
    X = np.arange(x0 + c0 * step, x0 + c1 * step, bpp)
    Z = np.arange(z0 + r0 * step, z0 + r1 * step, bpp)
    XX, ZZ = np.meshgrid(X, Z)
    ps = n * 31 + x0
    jx = XX + np.trunc(300 * patch_noise(XX, ZZ, 0x51F1, 700, ps)).astype(np.int64)
    jz = ZZ + np.trunc(300 * patch_noise(XX, ZZ, 0x51F2, 700, ps)).astype(np.int64)
    fx, fz = (jx - x0) / step, (jz - z0) / step
    ix, iz = np.clip(np.floor(fx + 0.5).astype(int), 0, n - 1), np.clip(np.floor(fz + 0.5).astype(int), 0, n - 1)
    sub = np.where(only[iz, ix], ids[iz, ix], "").astype(object)
    # regionAt: a block over a sea cell takes a land neighbour's region
    sea = c["zone"][iz, ix] == 0
    sx, sz = np.where(fx >= ix, 1, -1), np.where(fz >= iz, 1, -1)
    for dz, dx in ((0, 1), (1, 0), (1, 1)):
        nz_, nx_ = np.clip(iz + sz * dz, 0, n - 1), np.clip(ix + sx * dx, 0, n - 1)
        cand = np.where(only[nz_, nx_], ids[nz_, nx_], "")
        sub = np.where(sea & (sub == "") & (cand != ""), cand, sub)
    # Ground from the 512-block heights, smoothed to the pixel grid. Land is the model's land (enclosed
    # water under 50 km2 counts as land): at 512 blocks a river or small lake is one or two cells, and
    # drawn from the heights alone it shows as a round pond where the game has a thin river.
    at = [(ZZ - z0) / step, (XX - x0) / step]
    h = ndimage.map_coordinates(geo["h"].astype(float), at, order=3, mode="nearest")
    land = ndimage.map_coordinates(c["land"].astype(float), at, order=1, mode="nearest") > 0.5
    h = np.where(land, np.maximum(h, SEA + 1), h)
    from biome_look import FAMILIES, LOOK
    fam_ix = {f: i for i, f in enumerate(FAMILIES)}
    present = sorted(dict.fromkeys(sub[(sub != "") & land].ravel().tolist()),
                     key=lambda b: (fam_ix.get(LOOK.get(b, ("steppe",))[0], 99), LOOK.get(b, ("", 9))[1], b))
    rgb = np.zeros(sub.shape + (3,))
    rgb[:] = (40, 70, 120)
    rgb[land] = (150, 150, 150)
    for b in present:
        rgb[(sub == b) & land] = col[b]
    edge = np.zeros(sub.shape, bool)
    edge[:, :-1] |= sub[:, :-1] != sub[:, 1:]
    edge[:-1, :] |= sub[:-1, :] != sub[1:, :]
    rgb[edge & land] *= 0.45
    rel = np.where(land, h - SEA, 0.0)
    gz, gx = np.gradient(rel)
    shade = 0.5 + np.clip((-gx - gz) * (step / bpp) / 60.0, -0.45, 0.45)
    rgb = np.where(land[..., None], np.clip(rgb * (0.75 + shade[..., None] * 0.5), 0, 255), rgb)
    coast = land & ~ndimage.binary_erosion(land)
    rgb[coast] = (30, 40, 50)
    im = Image.fromarray(rgb.astype(np.uint8))
    rows = (len(present) + 1) // 2
    out = Image.new("RGB", (im.width, im.height + 26 + 18 * rows), (250, 250, 250))
    out.paste(im, (0, 0))
    d = ImageDraw.Draw(out)
    d.text((4, im.height + 4), f"{label}  ({bpp} blocks per pixel)", fill=(30, 30, 30), font=font(14))
    for i, b in enumerate(present):
        x, y = 4 + (i % 2) * (im.width // 2), im.height + 24 + (i // 2) * 18
        d.rectangle((x, y + 2, x + 12, y + 14), fill=col[b], outline=(0, 0, 0))
        d.text((x + 17, y), b.split(":")[1].replace("_", " "), fill=(30, 30, 30), font=font(13))
    return out


def hash_id(s):
    h = 1469598103934665603
    for ch in s.encode():
        h = ((h ^ ch) * 1099511628211) & 0xFFFFFFFFFFFF
    return h


def run_seed(path, size, out_dir, panels=True):
    geo = load(path)
    seed = geo["seed"]
    c = ClimateModel().run(geo)
    region, biome_of, per = assign(geo, c, size, seed)
    accent, accent_of, pockets = place(geo, c, region, biome_of, seed)
    before = biome_map(region, biome_of, np.full(region.shape, -1), [])
    after = biome_map(region, biome_of, accent, accent_of)
    lab, land, km2 = c["labels"], c["land"], km2_cell(geo)
    ks, counts = np.unique(lab[lab > 0], return_counts=True)
    conts = []
    for k in ks[np.argsort(-counts)]:
        mk = lab == k
        if mk.sum() * km2 < 20:
            continue
        b0 = set(before[mk & (before != "")].tolist())
        b1 = set(after[mk & (after != "")].tolist())
        conts.append(dict(id=int(k), km2=round(float(mk.sum() * km2)), before=len(b0), after=len(b1),
                          accent_share=round(float(((accent >= 0) & mk).sum() / max(1, (mk & (before != "")).sum())) * 100, 1)))
    res = dict(seed=seed, continents=conts,
               walk_before=walk_variety(before, land, geo["step"]), walk_after=walk_variety(after, land, geo["step"]),
               pockets=sum(len(v) for v in pockets.values()),
               pocket_km2_median=float(np.median([p["km2"] for v in pockets.values() for p in v])) if pockets else 0)
    if panels:
        n = region.shape[0]
        spawn_k = int(np.bincount(lab[c["spawn"]]).argmax())
        other = [int(k) for k in ks[np.argsort(-counts)] if int(k) != spawn_k][:1]
        rows = []
        for k in [spawn_k] + other:
            bx = box_of(lab == k, 3, n)
            ct = next(x for x in conts if x["id"] == k)
            mk = lab == k
            names = list(dict.fromkeys(before[mk & (before != "")].ravel().tolist() + after[mk & (after != "")].ravel().tolist()))
            col = {b: colour(b) for b in names}
            rows.append([draw(geo, c, before, bx, f"regions only: {ct['before']} biomes", mk, col),
                         draw(geo, c, after, bx, f"with pockets: {ct['after']} biomes", mk, col)])
        W = max(sum(p.width for p in r) + 16 * len(r) for r in rows) + 10
        H = sum(max(p.height for p in r) + 30 for r in rows) + 40
        sheet = Image.new("RGB", (W, H), (250, 250, 250))
        d = ImageDraw.Draw(sheet)
        d.text((8, 6), f"Seed {seed}: ~{size:g} km2 regions, without and with accent pockets", fill=(0, 0, 0), font=font(17))
        y = 40
        for r in rows:
            x = 8
            for p in r:
                sheet.paste(p, (x, y))
                x += p.width + 16
            y += max(p.height for p in r) + 30
        sheet.save(os.path.join(out_dir, f"accents_{seed}.png"))
    return res


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("geo", nargs="+")
    ap.add_argument("--size", type=float, default=25)
    ap.add_argument("--out", default=os.path.join(HERE, "out", "accents"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    allr = {}
    for p in a.geo:
        r = run_seed(p, a.size, a.out)
        allr[str(r["seed"])] = r
        print(r["seed"], "walk", r["walk_before"], "->", r["walk_after"], "pockets", r["pockets"],
              [(x["km2"], x["before"], x["after"], x["accent_share"]) for x in r["continents"][:4]], flush=True)
        json.dump(allr, open(os.path.join(a.out, "summary.json"), "w"), indent=1, default=str)
    print("DONE", flush=True)
