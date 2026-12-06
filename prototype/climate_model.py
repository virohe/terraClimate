"""
Terra Climate's climate model, prototype (DESIGN.md §3, §5). Pure numpy on a geography grid from
geo_export.py; no biomes are read or placed.

    model = ClimateModel()                       # every constant below is a tunable
    c = model.run(geo)                           # geo: dict with h, x0, z0, step, seed
    c["temp"], c["wet"], c["zone"], ...

Order of the forces, as in the design:
1. latitude: baseline temperature and the rain belts (1 degree per 1 km, spawn at 45 N,
   north is -z; south of the equator the world mirrors into a southern hemisphere);
2. prevailing wind and the ocean: winds by latitude (trades, westerlies, polar easterlies);
   moisture is picked up over the sea and carried downwind, coasts are mild, interiors extreme;
3. rain shadow: rising air over a slope rains out, the air sinking past a crest is dry;
4. altitude: colder with height.
Then (§5.2, §5.3): the spawn continent is pulled toward a climate rolled per world, and
continents that come out frozen or desert get habitable pockets.
"""
import heapq
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

SEA = 63

# Zones (DESIGN.md §3.6); the index is what c["zone"] holds.
ZONES = [
    # name,                  RGB
    ("Ocean",               (40, 70, 120)),
    ("Ice cap",             (236, 244, 250)),
    ("Tundra",              (176, 190, 186)),
    ("Alpine",              (150, 140, 150)),
    ("Boreal",              (52, 104, 92)),
    ("Cool temperate",      (176, 118, 56)),      # maple and birch: cool, not snowy
    ("Cool rainforest",     (18, 92, 60)),
    ("Temperate",           (96, 158, 72)),
    ("Continental steppe",  (190, 184, 110)),
    ("Mediterranean",       (170, 160, 70)),
    ("Arid",                (226, 196, 128)),
    ("Savanna",             (198, 170, 60)),
    ("Tropical rainforest", (20, 140, 40)),
    ("Cloud forest",        (96, 176, 160)),
    ("Highland meadow",     (232, 156, 196)),     # cherry and meadow on high ground (cherry spawn)
    ("Geothermal valley",   (60, 236, 150)),      # pocket: hot springs in frozen land
    ("Oasis",               (30, 190, 200)),      # pocket: spring-fed basin in desert
]
Z = {name: i for i, (name, _) in enumerate(ZONES)}
FROZEN = (Z["Tundra"], Z["Ice cap"])

# Spawn climates (§5.2): share of worlds, target sea-level temperature, target wetness, and how
# hard wetness is pulled (below 1 the rain shadows survive: a redwood coast, a drier interior).
SPAWN_CLIMATES = {
    "temperate":     (0.64, 15.5, 0.75, 1.0),
    "redwood":       (0.10, 12.0, 1.45, 0.55),
    "mediterranean": (0.10, 17.5, 0.45, 0.8),
    "maple":         (0.10, 7.5, 0.70, 0.7),
    "cherry":        (0.06, 14.5, 0.80, 0.8),
}


def value_noise(shape, cells, seed, octaves=3):
    """Smooth noise in [-1, 1] on a square grid: `cells` grid points per noise cell at the first
    octave. The mod's Grid.valueNoise exactly (java.util.Random lattice, smoothstep blend), so the
    latitude wobble is the same in both (they drew it differently until 2026-12-01: zones agreed on
    89% of land)."""
    n = shape[0]
    rnd = JavaRandom(seed)
    out = np.zeros((n, n))
    amp, total = 1.0, 0.0
    idx = np.arange(n, dtype=np.float64)
    for o in range(octaves):
        c = max(2.0, cells / (1 << o))
        m = int(n / c) + 4
        coarse = np.array([rnd.next_double() * 2 - 1 for _ in range(m * m)]).reshape(m, m)
        z = idx / c
        z0 = z.astype(int)
        t = z - z0
        t = t * t * (3 - 2 * t)
        # rows: z (first index), columns: x
        a = coarse[z0][:, z0] * (1 - t)[None, :] + coarse[z0][:, z0 + 1] * t[None, :]
        b = coarse[z0 + 1][:, z0] * (1 - t)[None, :] + coarse[z0 + 1][:, z0 + 1] * t[None, :]
        out += amp * (a * (1 - t)[:, None] + b * t[:, None])
        total += amp
        amp *= 0.5
    return out / total


class JavaRandom:
    """java.util.Random: the 48-bit LCG and nextDouble."""
    M = (1 << 48) - 1

    def __init__(self, seed):
        self.s = (seed ^ 0x5DEECE66D) & self.M

    def next(self, bits):
        self.s = (self.s * 0x5DEECE66D + 0xB) & self.M
        return self.s >> (48 - bits)

    def next_double(self):
        return ((self.next(26) << 27) + self.next(27)) * (1.0 / (1 << 53))


@dataclass
class ClimateModel:
    # Latitude (§3.2)
    spawn_lat: float = 45.0
    km_per_degree: float = 1.0
    lat_bend_deg: float = 3.0          # slow wobble so no band runs dead straight
    lat_bend_km: float = 90.0
    # Temperature (deg C, annual mean feel)
    t_equator: float = 27.0
    t_curve: float = 0.0065            # T0 = t_equator - t_curve * lat^2 (-26 at the pole)
    lapse_per_block: float = 0.02      # Minecraft relief is compressed: 0 C near y 560 at 45 deg
    # Interior vs coast: shift of a fully continental place, by |latitude|
    cont_lat: tuple = (0, 25, 35, 50, 70, 90)
    cont_shift: tuple = (1.0, 3.0, 0.0, -4.0, -6.0, -4.0)
    maritime_km: float = 12.0          # downwind e-fold of the ocean's mildness
    # Moisture (§3.3, §3.4)
    rain_km: float = 45.0              # downwind e-fold of rain-out over flat land
    lift_blocks: float = 320.0         # a rise this steep in one km rains out about half the air
    lift_gain: float = 0.6
    sink_dry: float = 0.5              # sinking air past a crest rains this much less
    ocean_pickup: float = 0.12         # per km over the sea
    recycle_warm: float = 0.55         # share of rain that re-evaporates (forests), warm
    recycle_cool: float = 0.3
    belt_lat: tuple = (0, 8, 18, 26, 33, 42, 52, 62, 72, 90)
    belt_rain: tuple = (1.8, 1.5, 0.75, 0.25, 0.35, 0.95, 1.1, 1.0, 0.6, 0.3)
    convective: float = 0.5            # extra local rain in the equatorial belt (B > 1, warm)
    iterations: int = 0                # 0 = enough to cross the grid
    # Zone thresholds
    zone_t: dict = field(default_factory=lambda: dict(
        ice=-9.0, tundra=-2.5, boreal=5.0, cool_temperate=9.5, cool=13.0, warm=19.0,
        alpine_rise=230.0, alpine_t=2.0, cloud_rise=110.0, ice_lat=80.0))
    zone_w: dict = field(default_factory=lambda: dict(arid=0.18, dry=0.38, mid=0.62, wet=0.95))
    # Spawn (§5.2): "roll" draws from SPAWN_CLIMATES by seed, or name one; None turns the pull off.
    spawn_climate: object = "roll"
    pull_core: float = 0.85            # blend toward the target at spawn
    pull_edge: float = 0.55            # ... and at the far side of the spawn continent
    pull_km: float = 12.0
    # Spawn climates other than the redwood coast squash wetness above this (to a quarter), so
    # only the very wettest windward slopes stay cool rainforest: a redwood spawn stays rare.
    spawn_wet_ceiling: float = 0.85
    # Harsh lands (§5.3)
    harsh_share: float = 0.6           # this frozen (or 0.1 less arid) makes a continent harsh
    harsh_min_km2: float = 60.0
    # At most this many harsh continents per kind stay harsh (None = whatever latitude gives). Which
    # ones stay: cap_order (poleward for frozen, nearest the subtropics for desert, then larger,
    # then more sheltered from the sea, then more geothermal basins, then the seed).
    harsh_cap: object = 1
    cap_lat_deg: float = 3.0           # latitudes closer than this count as the same
    cap_size_ratio: float = 1.25       # sizes closer than this count as the same
    cap_exposure: float = 0.05         # mean maritime closer than this counts as the same
    pocket_share: float = 0.17         # pocket land as a share of a harsh continent, at most about
    pockets_on: bool = True
    # Variant: a mild coastal fringe on harsh continents (a warm current along the shore), raised
    # just enough to bring each one down to this harsh share. None = off (pockets only).
    harsh_target: object = 0.9
    # Coverage (§5.1), variant "cold current": when the land within reach_km of spawn holds less
    # arid than this, dry one subtropical continent there (a cold current offshore, the Atacama's
    # cause) just enough. None = off.
    arid_target_km2: object = 25.0
    reach_km: float = 60.0
    fringe_km: float = 1.5
    # Water bodies smaller than this that the sea does not reach count as land: a lake or a river
    # valley below sea level is not a coast and lends no sea air (user, 2026-12-01).
    lake_km2: float = 50.0

    # ------------------------------------------------------------------------------------------

    def latitude(self, geo):
        h = geo["h"]
        n_z, n_x = h.shape
        step = geo["step"]
        z = geo["z0"] + np.arange(n_z) * step
        lat = self.spawn_lat - (z / 1000.0) / self.km_per_degree
        lat = np.repeat(lat[:, None], n_x, axis=1)
        cells = self.lat_bend_km * 1000.0 / step
        bend = self.lat_bend_deg * value_noise(h.shape, cells, int(geo["seed"]) ^ 0x5EED, octaves=2)
        return lat + bend

    def wind(self, lat):
        """Unit wind vector (u east, v south) per cell, from latitude, both hemispheres."""
        a = np.clip(np.abs(lat), 0, 90)
        u = -np.sin(np.radians(6.0 * a))                 # trades and polar easterlies blow west
        north = np.sign(lat + 1e-9)                       # +1 north of the equator
        # Meridional: trades and polar easterlies toward the equator, westerlies poleward.
        toward_eq = np.where((a < 30) | (a > 60), 0.45, -0.35)
        v = toward_eq * north                             # +z is south: equator is south in the north
        mag = np.maximum(np.hypot(u, v), 1e-6)
        return u / mag, v / mag

    def physics(self, geo):
        """Latitude, wind, moisture and temperature before the spawn pull and pockets."""
        h = geo["h"].astype(np.float64)
        step = float(geo["step"])
        km = step / 1000.0
        land = fill_lakes(h > SEA, km * km, self.lake_km2)
        ocean = ~land
        rel = np.where(land, np.maximum(h - SEA, 0.0), 0.0)
        relief = ndimage.gaussian_filter(rel, 2.0)        # the wind sees ranges, not single cells

        lat = self.latitude(geo)
        a = np.clip(np.abs(lat), 0, 90)
        u, v = self.wind(lat)
        t0 = self.t_equator - self.t_curve * a ** 2
        belt = np.interp(a, self.belt_lat, self.belt_rain)

        # Upwind sample positions, one cell back along the wind.
        n_z, n_x = h.shape
        zz, xx = np.meshgrid(np.arange(n_z, dtype=np.float64), np.arange(n_x, dtype=np.float64),
                             indexing="ij")
        up = np.array([zz - v, xx - u])

        def upwind(f):
            return ndimage.map_coordinates(f, up, order=1, mode="nearest")

        # Orographic lift and sinking along the wind, blocks per km.
        rise = (relief - upwind(relief)) / km
        lift = np.clip(rise, 0, None) / self.lift_blocks
        sink = np.clip(-rise, 0, None) / self.lift_blocks

        # Sea temperature sets how much the air can take up (warm seas carry more water).
        capacity = np.clip((t0 + 6.0) / 30.0, 0.25, 1.0)
        rate = belt * km / self.rain_km + self.lift_gain * lift
        rate = rate * (1.0 - self.sink_dry * np.clip(sink, 0, 1))
        rate = np.clip(rate, 0.0, 0.9)
        recycle = np.where(t0 > 16, self.recycle_warm, self.recycle_cool)
        pickup = 1.0 - (1.0 - self.ocean_pickup) ** km
        keep = 0.5 ** (km / self.maritime_km)

        q = np.where(ocean, capacity, 0.0)                # moisture in the air
        o = ocean.astype(np.float64)                      # the ocean's influence (mildness)
        rain = np.zeros_like(h)
        iters = self.iterations or int(max(n_z, n_x) * 1.2)
        for _ in range(iters):
            qu = upwind(q)
            rain = np.where(land, qu * rate, qu * 0.02)
            q = np.where(ocean, qu + (capacity - qu) * pickup, qu - rain * (1.0 - recycle))
            o = np.where(ocean, 1.0, upwind(o) * keep)

        # Wetness: rain relative to a flat coast at belt 1 fed by a full sea (about 1 = PNW coast).
        ref = km / self.rain_km
        wet = rain / ref
        wet += self.convective * np.clip(belt - 1.0, 0, None) * (t0 > 20) * land
        # A little blur across the coast so the isotropic distance to the sea also counts.
        dist_km = ndimage.distance_transform_edt(land) * km
        iso = np.exp(-dist_km / (self.maritime_km * 0.6))
        maritime = np.clip(np.maximum(o, 0.6 * iso), 0, 1)
        temp_sea = t0 + (1.0 - maritime) * np.interp(a, self.cont_lat, self.cont_shift)
        return dict(lat=lat, u=u, v=v, temp_sea=temp_sea, wet=wet, maritime=maritime, land=land,
                    rel=rel, belt=belt)

    def run(self, geo, base=None):
        """The whole model. `base` = a physics() result to reuse (it is not modified)."""
        p = base if base is not None else self.physics(geo)
        c = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in p.items()}
        land = c["land"]

        # Spawn pull (§5.2)
        lab, _ = ndimage.label(land)
        spawn = spawn_component(lab, geo)
        climate = self.pick_spawn_climate(geo["seed"])
        med_ok = None
        pull = np.zeros(land.shape)
        if climate is not None:
            _, t_target, w_target, w_pull = SPAWN_CLIMATES[climate]
            pull = self.pull_weight(geo, spawn)
            c["temp_sea"] = c["temp_sea"] + pull * (t_target - c["temp_sea"])
            c["wet"] = c["wet"] + w_pull * pull * (w_target - c["wet"])
            if climate != "redwood":
                over = np.clip(c["wet"] - self.spawn_wet_ceiling, 0, None)
                c["wet"] = c["wet"] - np.clip(pull / 0.5, 0, 1) * 0.75 * over
            if climate == "mediterranean":
                med_ok = pull > 0.3
        c.update(spawn=spawn, pull=pull, spawn_climate=climate, labels=lab, med_ok=med_ok)
        self.rezone(c)
        if self.harsh_cap is not None:
            self.cap_harsh(c, geo)
        if self.harsh_target is not None:
            self.fringe(c, geo)
        if self.arid_target_km2 is not None:
            self.cold_current(c, geo)
        c["harsh"], c["pocket_list"] = [], []
        c["pockets"] = np.zeros(land.shape, bool)
        self.pockets(c, geo, dry_run=not self.pockets_on)
        return c

    def rezone(self, c):
        c["temp"] = c["temp_sea"] - self.lapse_per_block * c["rel"]
        c["zone"] = self.zones(c["temp"], c["temp_sea"], c["wet"], c["rel"], c["lat"],
                               c["maritime"], c["land"], c["med_ok"])
        if c["spawn_climate"] == "cherry":
            hi = ((c["pull"] > 0.3) & (c["rel"] > 70) & (c["rel"] < self.zone_t["alpine_rise"])
                  & (c["temp"] > self.zone_t["boreal"]))
            c["zone"][hi] = Z["Highland meadow"]

    def zones(self, temp, temp_sea, wet, rel, lat, maritime, land, med_ok=None):
        t, w = self.zone_t, self.zone_w
        a = np.abs(lat)
        zone = np.full(temp.shape, Z["Temperate"], dtype=np.int8)
        cool = temp < t["cool"]
        warm = temp >= t["warm"]
        mid_t = ~cool & ~warm

        # Cool (boreal .. cool temperate)
        zone[cool & (wet >= w["wet"])] = Z["Cool rainforest"]
        zone[cool & (wet < w["dry"])] = Z["Continental steppe"]
        zone[cool & (wet < w["arid"])] = Z["Arid"]
        # Warm-temperate
        med_lat = (a > 28) & (a < 44)
        if med_ok is not None:
            med_lat = med_lat | med_ok
        med = mid_t & (wet < w["mid"]) & (wet >= w["arid"]) & med_lat & (maritime > 0.35)
        zone[mid_t & (wet >= w["wet"]) & (maritime > 0.3)] = Z["Cool rainforest"]
        zone[mid_t & (wet < w["dry"])] = Z["Continental steppe"]
        zone[med] = Z["Mediterranean"]
        zone[mid_t & (wet < w["arid"])] = Z["Arid"]
        # Hot
        zone[warm & (wet >= w["wet"])] = Z["Tropical rainforest"]
        zone[warm & (wet < w["wet"])] = Z["Savanna"]
        zone[warm & (wet < w["dry"])] = Z["Arid"]
        # Cloud forest: warm lowlands' wet slopes at middle height
        zone[(temp_sea >= t["warm"]) & (rel > t["cloud_rise"]) & (wet >= w["mid"])
             & (temp > t["cool"])] = Z["Cloud forest"]
        # Cool temperate: maple and birch between boreal and temperate, where it is not too dry
        zone[(temp < t["cool_temperate"]) & (zone == Z["Temperate"])] = Z["Cool temperate"]
        # Cold
        zone[temp < t["boreal"]] = Z["Boreal"]
        zone[temp < t["tundra"]] = Z["Tundra"]
        zone[(rel > t["alpine_rise"]) & (temp < t["alpine_t"])] = Z["Alpine"]
        # Ice cap only far north and on high peaks; elsewhere frozen land is tundra (2026-11-30)
        zone[(temp < t["ice"]) & ((a > t["ice_lat"]) | (rel > t["alpine_rise"]))] = Z["Ice cap"]
        zone[~land] = Z["Ocean"]
        return zone

    # -- spawn (§5.2) ----------------------------------------------------------------------------

    def pick_spawn_climate(self, seed):
        """By share, from a splitmix64 hash of the seed: the same as the mod's rollSpawn."""
        if self.spawn_climate in (None, "off"):
            return None
        if self.spawn_climate != "roll":
            return self.spawn_climate
        pick = (mix64(int(seed) ^ 0x5BA3) >> 11) * 2.0 ** -53
        total = sum(v[0] for v in SPAWN_CLIMATES.values())
        pick *= total
        for name, v in SPAWN_CLIMATES.items():
            pick -= v[0]
            if pick < 0:
                return name
        return "temperate"

    def pull_weight(self, geo, spawn):
        step = geo["step"]
        km = step / 1000.0
        n_z, n_x = spawn.shape
        zz, xx = np.meshgrid(geo["z0"] + np.arange(n_z) * step, geo["x0"] + np.arange(n_x) * step,
                             indexing="ij")
        d = np.hypot(xx, zz) / 1000.0
        w = self.pull_edge + (self.pull_core - self.pull_edge) * np.exp(-d / self.pull_km)
        off = ndimage.distance_transform_edt(~spawn) * km      # fade a few km offshore
        return w * np.exp(-off / 3.0)

    # -- harsh lands (§5.3) ----------------------------------------------------------------------

    def harsh_continents(self, c, geo):
        """[(label, kind, km2, share)] for continents that are mostly frozen or desert."""
        km2 = (geo["step"] / 1000.0) ** 2
        lab, zone = c["labels"], c["zone"]
        spawn_k = set(np.unique(lab[c["spawn"]]).tolist())
        out = []
        ids, counts = np.unique(lab[lab > 0], return_counts=True)
        for k, n in zip(ids, counts):
            if n * km2 < self.harsh_min_km2 or int(k) in spawn_k:
                continue
            zk = zone[lab == k]
            frozen = np.isin(zk, FROZEN).mean()
            arid = (zk == Z["Arid"]).mean()
            if frozen >= self.harsh_share:
                out.append((int(k), "frozen", float(n * km2), float(frozen)))
            elif arid >= self.harsh_share - 0.1:
                out.append((int(k), "desert", float(n * km2), float(arid)))
        return out

    def cap_traits(self, c, geo, k, kind, area):
        """What decides which harsh continent stays harsh: (latitude score, km2, exposure, basins)."""
        m = c["labels"] == k
        a = float(np.abs(c["lat"][m]).mean())
        # Frozen: the poleward one is the most logical; desert: the one nearest the subtropical belt.
        lat_score = a if kind == "frozen" else -abs(a - 27.0)
        exposure = float(c["maritime"][m].mean())
        rel_s = ndimage.gaussian_filter(c["rel"], 1.0)
        basin = ndimage.maximum_filter(rel_s, size=13) - rel_s
        basins = int(ndimage.label(m & (basin > 60))[1])
        return dict(continent=k, kind=kind, km2=round(area), lat=round(a, 1), lat_score=lat_score,
                    exposure=round(exposure, 3), basins=basins)

    def cap_stays(self, p, q, seed):
        """True when harsh continent p has the better claim to stay harsh than q, and why."""
        if abs(p["lat_score"] - q["lat_score"]) > self.cap_lat_deg:
            return p["lat_score"] > q["lat_score"], "poleward" if p["kind"] == "frozen" else "subtropical"
        big, small = max(p["km2"], q["km2"]), max(1, min(p["km2"], q["km2"]))
        if big / small > self.cap_size_ratio:
            return p["km2"] > q["km2"], "larger"
        if abs(p["exposure"] - q["exposure"]) > self.cap_exposure:
            return p["exposure"] < q["exposure"], "sheltered"
        if p["basins"] != q["basins"]:
            return p["basins"] > q["basins"], "geothermal"
        return (mix64(int(seed) ^ p["continent"]) > mix64(int(seed) ^ q["continent"])), "seed"

    def cap_harsh(self, c, geo):
        """Keep harsh_cap harsh continents per kind (cap_stays decides which); warm or water the rest
        until they are under half harsh."""
        harsh = self.harsh_continents(c, geo)
        c["capped"], c["cap_kept"] = [], []
        seed = geo["seed"]
        for kind in ("frozen", "desert"):
            group = [self.cap_traits(c, geo, k, kind, area) for k, kd, area, _ in harsh if kd == kind]
            kept, why = [], {}
            for _ in range(min(self.harsh_cap, len(group))):
                rest = [g for g in group if g not in kept]
                best = rest[0]
                for g in rest[1:]:
                    wins, reason = self.cap_stays(g, best, seed)
                    if wins:
                        best = g
                kept.append(best)
            for g in group:
                if g in kept:
                    reasons = [self.cap_stays(g, o, seed)[1] for o in group if o is not g]
                    c["cap_kept"].append(dict(g, why=sorted(set(reasons))))
                    continue
                k = g["continent"]
                m = c["labels"] == k
                for _ in range(12):
                    if kind == "frozen":
                        # A warm current brings rain too: warmed dry interiors turn steppe, not sand
                        # desert at 60+ degrees (defaults study, seed -1176432393012171443).
                        c["temp_sea"][m] += 1.5
                        c["wet"][m] = np.maximum(c["wet"][m], self.zone_w["arid"] + 0.04)
                    else:
                        c["wet"][m] += 0.1
                    self.rezone(c)
                    zk = c["zone"][m]
                    share = np.isin(zk, FROZEN).mean() if kind == "frozen" else (zk == Z["Arid"]).mean()
                    if share < 0.5:
                        break
                c["capped"].append(dict(g, why=self.cap_stays(kept[0], g, seed)[1]))

    def reach_mask(self, geo, shape):
        step = geo["step"]
        zz, xx = np.meshgrid(geo["z0"] + np.arange(shape[0]) * step, geo["x0"] + np.arange(shape[1]) * step,
                             indexing="ij")
        return np.hypot(xx, zz) <= self.reach_km * 1000

    def cold_current(self, c, geo):
        """Coverage variant: dry the best subtropical continent in reach until arid is covered."""
        km2 = (geo["step"] / 1000.0) ** 2
        near = self.reach_mask(geo, c["land"].shape)
        arid_now = lambda: float(((c["zone"] == Z["Arid"]) & near).sum() * km2)
        c["cold_current"] = None
        if arid_now() >= self.arid_target_km2:
            return
        lab = c["labels"]
        spawn_k = set(np.unique(lab[c["spawn"]]).tolist())
        cands = []
        for k in np.unique(lab[near & c["land"]]):
            if k == 0 or int(k) in spawn_k:
                continue
            m = lab == k
            inside = (m & near).sum() * km2
            if inside < 15:
                continue
            a = np.abs(c["lat"][m]).mean()
            # Subtropical (about 27 degrees) and already dry rank first; size within reach helps.
            cands.append((-abs(a - 27) / 6 - c["wet"][m].mean() + 0.3 * np.log(inside), int(k), round(float(a), 1)))
        before = arid_now()
        dried = []
        # The best candidate first; when one continent cannot carry it, the next (at most three).
        for _, k, a in sorted(cands, reverse=True)[:3]:
            m = lab == k
            steps = 0
            while arid_now() < self.arid_target_km2 and steps < 12:
                c["wet"][m] *= 0.8
                self.rezone(c)
                steps += 1
            dried.append(dict(continent=k, steps=steps, lat=a))
            if arid_now() >= self.arid_target_km2:
                break
        c["cold_current"] = dict(continents=dried, arid_before=round(before), arid_after=round(arid_now()))

    def fringe(self, c, geo):
        """Variant: warm each harsh continent's coast until its harsh share reaches harsh_target."""
        km = geo["step"] / 1000.0
        coast_km = ndimage.distance_transform_edt(c["land"]) * km
        shape = np.exp(-coast_km / self.fringe_km)
        c["fringe"] = []
        for k, kind, area, share in self.harsh_continents(c, geo):
            m = c["labels"] == k
            added = 0.0
            for _ in range(20):
                zk = c["zone"][m]
                now = np.isin(zk, FROZEN).mean() if kind == "frozen" else (zk == Z["Arid"]).mean()
                if now <= self.harsh_target:
                    break
                if kind == "frozen":
                    c["temp_sea"][m] += 1.0 * shape[m]
                else:
                    c["wet"][m] += 0.08 * shape[m]
                added += 1
                self.rezone(c)
            c["fringe"].append(dict(continent=k, kind=kind, steps=added))

    def pockets(self, c, geo, dry_run=False):
        """Habitable pockets in harsh continents: one big, three to five medium, small ones."""
        step = geo["step"]
        km2 = (step / 1000.0) ** 2
        lab, zone, rel = c["labels"], c["zone"], c["rel"]
        # The mod's java.util.Random stream, drawn in the same order (noise per cell, then each harsh
        # continent's plan by label), so both put the pockets in the same places.
        rnd = JavaRandom(int(geo["seed"]) ^ 0x90C4E7)
        rel_s = ndimage.gaussian_filter(rel, 1.0)
        # Basin depth: how far a cell sits below the high ground round it (about 3 km).
        basin = ndimage.maximum_filter(rel_s, size=13) - rel_s
        ocean = ~c["land"]
        bay = ndimage.uniform_filter(ocean.astype(float), size=13)
        coast_d = ndimage.distance_transform_edt(c["land"])
        noise = np.array([rnd.next_double() for _ in range(rel.size)]).reshape(rel.shape)
        taken = np.zeros(rel.shape, bool)
        pocket_mask = np.zeros(rel.shape, bool)
        for k, kind, area, share in self.harsh_continents(c, geo):
            m = lab == k
            entry = dict(continent=k, kind=kind, km2=round(area),
                         harsh_pct_before=round(share * 100, 1))
            c["harsh"].append(entry)
            if dry_run:
                continue
            budget = self.pocket_share * m.sum()
            scale = area / 200.0
            plan = []
            if area >= 80:
                plan.append(("big", 6 + rnd.next_double() * 7))
            for _ in range(int(np.clip(np.floor(4 * scale + 0.5), 1, 5))):         # Math.round
                plan.append(("medium", 1.2 + rnd.next_double() * 2.6))
            for _ in range(int(np.floor(10 * scale + 0.5))):
                plan.append(("small", 0.25 + rnd.next_double() * 0.55))
            used = 0
            high = m & (rel_s > 150)
            for i, (size, target_km2) in enumerate(plan):
                cells = max(1, int(round(target_km2 / km2)))
                if used + cells > budget * 1.2:
                    break
                if kind == "frozen":
                    if size == "medium" and i % 2 == 0:
                        pk = "Sheltered sea valley"
                        score = ((np.clip(bay, 0.15, 0.55) - 0.15) * 3 * (coast_d <= 3)
                                 * np.clip(1 - rel_s / 150, 0, 1))
                    else:
                        pk = "Geothermal valley"
                        score = (np.clip(basin / 80, 0, 1.5) * (coast_d >= 2)
                                 * np.clip(1 - rel_s / 200, 0, 1))
                else:
                    if size == "big" and high.sum() >= cells:
                        pk = "Sky island"
                        score = np.clip(rel_s / 250, 0, 1.5)
                    else:
                        pk = "Desert oasis"
                        score = (np.clip(basin / 80, 0, 1.5) * (coast_d >= 2)
                                 * np.clip(1 - rel_s / 200, 0, 1))
                score = (score + 0.25 * noise) * (m & ~taken)
                if score.max() <= 0.05:
                    continue
                seed_ix = tuple(int(i_) for i_ in np.unravel_index(np.argmax(score), score.shape))
                region = grow(seed_ix, m & ~taken, rel_s, cells, prefer_high=(pk == "Sky island"))
                taken |= ndimage.binary_dilation(region, iterations=3)
                pocket_mask |= region
                used += int(region.sum())
                zone[region] = self.pocket_zone(pk, c, region)
                c["pocket_list"].append(dict(continent=k, kind=pk, size=size,
                                             km2=round(float(region.sum() * km2), 2),
                                             at_km=[round((geo["x0"] + seed_ix[1] * step) / 1000, 1),
                                                    round((geo["z0"] + seed_ix[0] * step) / 1000, 1)]))
            zk = zone[m]
            after = np.isin(zk, FROZEN).mean() if kind == "frozen" else (zk == Z["Arid"]).mean()
            entry.update(harsh_pct_after=round(float(after) * 100, 1),
                         pocket_km2=round(used * km2, 1))
        c["pockets"] = pocket_mask

    def pocket_zone(self, kind, c, region):
        if kind == "Geothermal valley":
            return Z["Geothermal valley"]
        if kind == "Desert oasis":
            return Z["Oasis"]
        if kind == "Sheltered sea valley":
            return Z["Boreal"]
        # Sky island: the range catches cloud; forest by each cell's temperature (as the mod), so
        # its warm lower slopes are cloud forest and its cool top temperate
        return np.where(c["temp"][region] >= self.zone_t["cool"], Z["Cloud forest"], Z["Temperate"])


def mix64(z):
    """splitmix64 on a 64-bit two's-complement value (Java's long arithmetic)."""
    M = (1 << 64) - 1
    z = (z + 0x9E3779B97F4A7C15) & M
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M
    return z ^ (z >> 31)


def fill_lakes(land, cell_km2, lake_km2):
    """Land with every water body under lake_km2 filled in (4-connected, as ndimage.label)."""
    lab, _ = ndimage.label(~land)
    sizes = np.bincount(lab.ravel())
    return land | ((lab > 0) & (sizes[lab] * cell_km2 < lake_km2))


def spawn_component(lab, geo):
    """The land component at spawn, or the nearest one."""
    step = geo["step"]
    cz, cx = -geo["z0"] // step, -geo["x0"] // step
    k = lab[cz, cx]
    if k == 0:
        _, (iz, ix) = ndimage.distance_transform_edt(lab == 0, return_indices=True)
        k = lab[iz[cz, cx], ix[cz, cx]]
    return lab == k


def grow(seed_ix, allowed, rel, cells, prefer_high=False):
    """Grow a region from a seed cell over allowed land, lowest ground first (highest for sky
    islands), with a pull toward the seed so pockets stay compact."""
    region = np.zeros(allowed.shape, bool)
    sign = -1.0 if prefer_high else 1.0
    heap = [(0.0, seed_ix)]
    seen = {seed_ix}
    n = 0
    z0, x0 = seed_ix
    while heap and n < cells:
        _, (z, x) = heapq.heappop(heap)
        region[z, x] = True
        n += 1
        for dz, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (z + dz, x + dx)
            if q in seen or not (0 <= q[0] < allowed.shape[0] and 0 <= q[1] < allowed.shape[1]):
                continue
            seen.add(q)
            if allowed[q]:
                d = np.hypot(q[0] - z0, q[1] - x0)
                heapq.heappush(heap, (sign * rel[q] / 40.0 + d * 0.6, q))
    return region
