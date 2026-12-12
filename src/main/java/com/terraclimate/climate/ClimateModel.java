package com.terraclimate.climate;

import java.util.ArrayList;
import java.util.List;
import java.util.PriorityQueue;
import java.util.Random;
import java.util.stream.IntStream;

/**
 * The climate model (DESIGN.md §3, §5), ported from the prototype (prototype/climate_model.py),
 * which is where it is tuned: keep the two in step. Runs once per world on a coarse grid of TC's
 * ground estimate and never reads biomes (biomes come from climate, so reading them would loop).
 *
 * <p>Order of the forces: latitude (1 degree per km, spawn at 45 N, north is -z, mirrored south
 * of the equator), prevailing wind and the ocean (moisture carried downwind, coasts mild),
 * rain shadow (rising air rains out, sinking air is dry), altitude (applied per point by the
 * provider, from the real height). Then the spawn continent is pulled toward a climate rolled per
 * world, and continents that come out frozen or desert get habitable pockets.
 */
public final class ClimateModel {

    public static final int SEA = 63;
    /** Water bodies smaller than this the sea does not reach count as land: a lake or a river valley
     *  below sea level is not a coast and lends no sea air (user, 2026-12-01). */
    public double lakeKm2 = 50.0;

    // Zones (DESIGN.md §3.6), the prototype's order.
    public static final String[] ZONES = {"Ocean", "Ice cap", "Tundra", "Alpine", "Boreal", "Cool temperate",
            "Cool rainforest", "Temperate", "Continental steppe", "Mediterranean", "Arid", "Savanna",
            "Tropical rainforest", "Cloud forest", "Highland meadow", "Geothermal valley", "Oasis"};
    public static final byte OCEAN = 0, ICE = 1, TUNDRA = 2, ALPINE = 3, BOREAL = 4, COOL_TEMPERATE = 5,
            COOL_RAINFOREST = 6, TEMPERATE = 7, STEPPE = 8, MEDITERRANEAN = 9, ARID = 10, SAVANNA = 11,
            TROPICAL = 12, CLOUD = 13, HIGHLAND = 14, GEOTHERMAL = 15, OASIS = 16;

    /** Spawn climates (§5.2): share, target sea-level temperature, target wetness, wetness pull. */
    public enum SpawnClimate {
        TEMPERATE(0.64, 15.5, 0.75, 1.0),
        REDWOOD(0.10, 12.0, 1.45, 0.55),
        MEDITERRANEAN(0.10, 17.5, 0.45, 0.8),
        MAPLE(0.10, 7.5, 0.70, 0.7),
        CHERRY(0.06, 14.5, 0.80, 0.8);

        public final double share, temp, wet, wetPull;

        SpawnClimate(double share, double temp, double wet, double wetPull) {
            this.share = share;
            this.temp = temp;
            this.wet = wet;
            this.wetPull = wetPull;
        }
    }

    // Latitude
    double spawnLat = 45, kmPerDegree = 1.0, latBendDeg = 3, latBendKm = 90;
    // Temperature
    double tEquator = 27, tCurve = 0.0065;
    public double lapsePerBlock = 0.02;
    double[] contLat = {0, 25, 35, 50, 70, 90};
    double[] contShift = {1, 3, 0, -4, -6, -4};
    double maritimeKm = 12;
    // Moisture
    double rainKm = 45, liftBlocks = 320, liftGain = 0.6, sinkDry = 0.5, oceanPickup = 0.12;
    double recycleWarm = 0.55, recycleCool = 0.3;
    double[] beltLat = {0, 8, 18, 26, 33, 42, 52, 62, 72, 90};
    double[] beltRain = {1.8, 1.5, 0.75, 0.25, 0.35, 0.95, 1.1, 1.0, 0.6, 0.3};
    double convective = 0.5;
    // Zone thresholds
    double tIce = -9, tTundra = -2.5, tBoreal = 5, tCoolTemperate = 9.5, tCool = 13, tWarm = 19,
            alpineRise = 230, alpineT = 2, cloudRise = 110, iceLat = 80;
    double wArid = 0.18, wDry = 0.38, wMid = 0.62, wWet = 0.95;
    // Spawn
    double pullCore = 0.85, pullEdge = 0.55, pullKm = 12, spawnWetCeiling = 0.85;
    // Harsh lands
    double harshShare = 0.6, harshMinKm2 = 60, pocketShare = 0.17;

    // Settings (TerraClimateConfig); the defaults are the prototype's.
    /** A spawn climate for every world, or null to roll one per world. */
    public SpawnClimate forcedSpawn = null;
    /** Variant B (§5.3): warm each harsh continent's coast until it is this harsh (0.9), then pockets. NaN = off. */
    public double harshTarget = 0.9;
    /**
     * At most this many harsh continents per kind stay harsh (§5.3, user 2026-11-30); the rest are
     * warmed or watered under half harsh. Which stay: {@link #capStays}. 0 = whatever latitude gives.
     */
    public int harshCap = 1;
    double capLatDeg = 3, capSizeRatio = 1.25, capExposure = 0.05;
    /** Coverage (§5.1), "cold current": at least this much arid land (km²) within reachKm of spawn. NaN = off. */
    public double aridTargetKm2 = 25;
    public double reachKm = 60;

    /** The result: per cell (row-major, z north to south). */
    /**
     * Watches the model work, for the loading screen (TI-106): the moisture field as the wind march
     * carries it inland, then the rain and the warmth it settles on. Every method may be skipped.
     */
    public interface Watcher {
        default void moisture(double[] q, boolean[] land, int it, int iters) {}

        default void rain(double[] wet, boolean[] land) {}

        default void warmth(double[] tempSea, double[] rel, boolean[] land) {}
    }

    /** Frames of the wind march shown on the loading screen. */
    static final int MARCH_FRAMES = 22;
    /** Set by Terra Climate on a new world's load; null runs the model unwatched (tools, tests). */
    public Watcher watcher;

    public static final class Result {
        public int n, step, x0, z0;
        public long seed;
        public double[] tempSea, wet, rel;
        public boolean[] land;
        /** The spawn continent's cells (null in grids saved before it was kept). */
        public boolean[] spawn;
        /** Biome placement by the zone tables (fixed when the world is made, like the rest). */
        public boolean tables;
        /** With tables: the size of the one-biome regions (km²), or 0 for the older small patches. */
        public float regionKm2;
        public byte[] zone;
        /** Latitude (degrees) and the sea's influence (0..1) per cell, for the layout's redwood coast
         * (null in grids saved before format 4). */
        public double[] lat, maritime;
        public SpawnClimate spawnClimate;
        public final List<String> report = new ArrayList<>();
    }

    /**
     * @param h   ground height (blocks) per cell, row-major from (x0, z0), {@code step} apart
     * @param n   cells per side
     */
    public Result run(double[] h, int n, int step, int x0, int z0, long seed) {
        return run(h, null, n, step, x0, z0, seed);
    }

    /**
     * @param lakes water per cell that counts as land (a lake), as Terra Continental's water map
     *              labels it; null to label lakes here, by {@link #lakeKm2} (the prototype's way)
     */
    public Result run(double[] h, boolean[] lakes, int n, int step, int x0, int z0, long seed) {
        Result r = new Result();
        r.n = n;
        r.seed = seed;
        r.step = step;
        r.x0 = x0;
        r.z0 = z0;
        double km = step / 1000.0;
        int N = n * n;
        boolean[] land = new boolean[N];
        double[] rel = new double[N];
        for (int i = 0; i < N; i++) land[i] = h[i] > SEA || (lakes != null && lakes[i]);
        if (lakes == null) fillLakes(land, n, km * km);
        for (int i = 0; i < N; i++) rel[i] = land[i] ? Math.max(h[i] - SEA, 0) : 0;
        double[] relief = Grid.gaussian(rel, n, 2.0);

        // Latitude, wind, baseline temperature, rain belts
        double[] bend = Grid.valueNoise(n, latBendKm * 1000.0 / step, seed ^ 0x5EEDL, 2);
        double[] lat = new double[N], u = new double[N], v = new double[N], t0 = new double[N], belt = new double[N];
        for (int i = 0; i < N; i++) {
            int z = i / n;
            double bz = z0 + (double) z * step;
            lat[i] = spawnLat - (bz / 1000.0) / kmPerDegree + latBendDeg * bend[i];
            double a = Math.min(90, Math.abs(lat[i]));
            double uu = -Math.sin(Math.toRadians(6.0 * a));
            double north = lat[i] + 1e-9 >= 0 ? 1 : -1;
            double vv = ((a < 30 || a > 60) ? 0.45 : -0.35) * north;
            double mag = Math.max(1e-6, Math.hypot(uu, vv));
            u[i] = uu / mag;
            v[i] = vv / mag;
            t0[i] = tEquator - tCurve * a * a;
            belt[i] = Grid.interp(a, beltLat, beltRain);
        }

        // Orographic lift and sinking along the wind
        double[] rate = new double[N], capacity = new double[N], recycle = new double[N];
        double pickup = 1 - Math.pow(1 - oceanPickup, km);
        double keep = Math.pow(0.5, km / maritimeKm);
        IntStream.range(0, N).parallel().forEach(i -> {
            int z = i / n, x = i % n;
            double rise = (relief[i] - Grid.bilinear(relief, n, z - v[i], x - u[i])) / km;
            double lift = Math.max(0, rise) / liftBlocks;
            double sink = Math.max(0, -rise) / liftBlocks;
            capacity[i] = clamp((t0[i] + 6.0) / 30.0, 0.25, 1.0);
            double rt = belt[i] * km / rainKm + liftGain * lift;
            rt = rt * (1.0 - sinkDry * clamp(sink, 0, 1));
            rate[i] = clamp(rt, 0, 0.9);
            recycle[i] = t0[i] > 16 ? recycleWarm : recycleCool;
        });

        // The wind march: moisture and the ocean's mildness carried downwind
        double[] q = new double[N], o = new double[N], rain = new double[N];
        for (int i = 0; i < N; i++) {
            q[i] = land[i] ? 0 : capacity[i];
            o[i] = land[i] ? 0 : 1;
        }
        double[] q2 = new double[N], o2 = new double[N];
        int iters = (int) (n * 1.2);
        for (int it = 0; it < iters; it++) {
            final double[] qa = q, oa = o, qb = q2, ob = o2;
            IntStream.range(0, n).parallel().forEach(z -> {
                for (int x = 0; x < n; x++) {
                    int i = z * n + x;
                    double zz = z - v[i], xx = x - u[i];
                    double qu = Grid.bilinear(qa, n, zz, xx);
                    double rn = land[i] ? qu * rate[i] : qu * 0.02;
                    rain[i] = rn;
                    qb[i] = land[i] ? qu - rn * (1.0 - recycle[i]) : qu + (capacity[i] - qu) * pickup;
                    ob[i] = land[i] ? Grid.bilinear(oa, n, zz, xx) * keep : 1.0;
                }
            });
            double[] t = q; q = q2; q2 = t;
            t = o; o = o2; o2 = t;
            if (watcher != null && (it % Math.max(1, iters / MARCH_FRAMES) == 0 || it == iters - 1)) {
                watcher.moisture(q, land, it, iters);
            }
        }

        // Wetness and temperature at sea level
        double ref = km / rainKm;
        double[] dist = Grid.distance(land, n);
        double[] wet = new double[N], tempSea = new double[N], maritime = new double[N];
        for (int i = 0; i < N; i++) {
            wet[i] = rain[i] / ref + (land[i] && t0[i] > 20 ? convective * Math.max(0, belt[i] - 1.0) : 0);
            double iso = Math.exp(-dist[i] * km / (maritimeKm * 0.6));
            maritime[i] = clamp(Math.max(o[i], 0.6 * iso), 0, 1);
            double a = Math.min(90, Math.abs(lat[i]));
            tempSea[i] = t0[i] + (1 - maritime[i]) * Grid.interp(a, contLat, contShift);
        }

        if (watcher != null) {
            watcher.rain(wet, land);
            watcher.warmth(tempSea, rel, land);
        }

        // Spawn pull (§5.2)
        int[] lab = Grid.label(land, n);
        int spawnLabel = spawnLabel(lab, n, x0, z0, step, land);
        SpawnClimate sc = forcedSpawn != null ? forcedSpawn : rollSpawn(seed);
        double[] pull = new double[N];
        boolean[] spawnMask = new boolean[N];
        for (int i = 0; i < N; i++) spawnMask[i] = lab[i] == spawnLabel && spawnLabel > 0;
        boolean[] notSpawn = new boolean[N];
        for (int i = 0; i < N; i++) notSpawn[i] = !spawnMask[i];
        double[] off = Grid.distance(notSpawn, n);
        for (int i = 0; i < N; i++) {
            int z = i / n, x = i % n;
            double d = Math.hypot(x0 + (double) x * step, z0 + (double) z * step) / 1000.0;
            double w = pullEdge + (pullCore - pullEdge) * Math.exp(-d / pullKm);
            pull[i] = w * Math.exp(-off[i] * km / 3.0);
            tempSea[i] += pull[i] * (sc.temp - tempSea[i]);
            wet[i] += sc.wetPull * pull[i] * (sc.wet - wet[i]);
            if (sc != SpawnClimate.REDWOOD) {
                double over = Math.max(0, wet[i] - spawnWetCeiling);
                wet[i] -= clamp(pull[i] / 0.5, 0, 1) * 0.75 * over;
            }
        }

        byte[] zone = new byte[N];
        final SpawnClimate spawn = sc;
        java.util.function.IntConsumer rezone = i -> {
            double temp = tempSea[i] - lapsePerBlock * rel[i];
            zone[i] = zone(temp, tempSea[i], wet[i], rel[i], lat[i], maritime[i], land[i],
                    spawn == SpawnClimate.MEDITERRANEAN && pull[i] > 0.3);
            if (spawn == SpawnClimate.CHERRY && pull[i] > 0.3 && rel[i] > 70 && rel[i] < alpineRise && temp > tBoreal) {
                zone[i] = HIGHLAND;
            }
        };
        for (int i = 0; i < N; i++) rezone.accept(i);

        if (harshCap > 0) capHarsh(r, lab, spawnLabel, zone, tempSea, wet, lat, maritime, rel, n, km, seed, rezone);
        if (!Double.isNaN(harshTarget)) fringe(r, lab, spawnLabel, zone, tempSea, wet, dist, n, km, rezone);
        if (!Double.isNaN(aridTargetKm2)) coldCurrent(r, lab, spawnLabel, zone, wet, lat, n, step, x0, z0, rezone);

        // Harsh lands and pockets (§5.3): pockets warm or water the cells they claim, so the
        // biomes there follow the pocket's climate.
        pockets(r, lab, spawnLabel, zone, rel, tempSea, wet, n, step, seed);

        r.tempSea = tempSea;
        r.wet = wet;
        r.rel = rel;
        r.land = land;
        r.zone = zone;
        r.lat = lat;
        r.maritime = maritime;
        r.spawn = spawnMask;
        r.spawnClimate = sc;
        return r;
    }

    /** What decides which harsh continent stays harsh (prototype's cap_traits). */
    record CapTraits(int k, boolean frozen, double km2, double lat, double latScore, double exposure, int basins) {
    }

    /**
     * The cap: per kind, keep harshCap harsh continents and warm (frozen) or water (desert) the
     * rest until under half harsh. Who stays is decided by {@link #capStays}.
     */
    private void capHarsh(Result r, int[] lab, int spawnLabel, byte[] zone, double[] tempSea, double[] wet,
                          double[] lat, double[] maritime, double[] rel, int n, double km, long seed,
                          java.util.function.IntConsumer rezone) {
        List<int[]> harsh = harsh(lab, spawnLabel, zone, n, km * km);
        if (harsh.size() < 2) return;
        double[] basin = basin(rel, n);
        for (int kind = 0; kind < 2; kind++) {
            List<CapTraits> group = new ArrayList<>();
            for (int[] h : harsh) {
                if (h[1] != kind) continue;
                int k = h[0], c = 0;
                double la = 0, ex = 0;
                boolean[] deep = new boolean[lab.length];
                for (int i = 0; i < lab.length; i++) {
                    if (lab[i] != k) continue;
                    c++;
                    la += Math.abs(lat[i]);
                    ex += maritime[i];
                    deep[i] = basin[i] > 60;
                }
                la /= c;
                int basins = 0;
                for (int l : Grid.label(deep, n)) basins = Math.max(basins, l);
                group.add(new CapTraits(k, kind == 0, c * km * km, la, kind == 0 ? la : -Math.abs(la - 27), ex / c, basins));
            }
            List<CapTraits> kept = new ArrayList<>();
            for (int t = 0; t < Math.min(harshCap, group.size()); t++) {
                CapTraits best = null;
                for (CapTraits g : group) {
                    if (kept.contains(g)) continue;
                    if (best == null || capStays(g, best, seed) != null && capStays(g, best, seed).startsWith("+")) best = g;
                }
                kept.add(best);
            }
            for (CapTraits g : group) {
                if (kept.contains(g)) continue;
                String why = capStays(kept.get(0), g, seed).substring(1);
                int steps = 0;
                while (steps < 12 && harshShareOf(lab, g.k, zone, g.frozen) >= 0.5) {
                    for (int i = 0; i < lab.length; i++) {
                        if (lab[i] != g.k) continue;
                        if (g.frozen) {
                            // A warm current brings rain too: warmed dry interiors turn steppe, not
                            // sand desert at 60+ degrees (defaults study, seed -1176432393012171443).
                            tempSea[i] += 1.5;
                            wet[i] = Math.max(wet[i], wArid + 0.04);
                        } else {
                            wet[i] += 0.1;
                        }
                        rezone.accept(i);
                    }
                    steps++;
                }
                r.report.add(String.format("cap: %s continent %d (%.0f km2) softened in %d steps; continent %d stays (%s)",
                        g.frozen ? "frozen" : "desert", g.k, g.km2, steps, kept.get(0).k, why));
            }
        }
    }

    /**
     * "+reason" when p has the better claim than q to stay harsh, "-reason" when not (user,
     * 2026-11-30): the most logical place first (poleward for ice, nearest the subtropical belt for
     * desert), then the larger, then the one more sheltered from the sea (the other is open to
     * milder ocean air), then the one with more geothermal basins, then the seed.
     */
    String capStays(CapTraits p, CapTraits q, long seed) {
        if (Math.abs(p.latScore - q.latScore) > capLatDeg) {
            return (p.latScore > q.latScore ? "+" : "-") + (p.frozen ? "poleward" : "subtropical");
        }
        double big = Math.max(p.km2, q.km2), small = Math.max(1, Math.min(p.km2, q.km2));
        if (big / small > capSizeRatio) return (p.km2 > q.km2 ? "+" : "-") + "larger";
        if (Math.abs(p.exposure - q.exposure) > capExposure) return (p.exposure < q.exposure ? "+" : "-") + "sheltered";
        if (p.basins != q.basins) return (p.basins > q.basins ? "+" : "-") + "geothermal";
        return (Long.compareUnsigned(mix64(seed ^ p.k), mix64(seed ^ q.k)) > 0 ? "+" : "-") + "seed";
    }

    /** How far each cell sits below the high ground round it (about 3 km), on smoothed relief. */
    static double[] basin(double[] rel, int n) {
        double[] relS = Grid.gaussian(rel, n, 1.0);
        double[] basin = new double[n * n];
        IntStream.range(0, n * n).parallel().forEach(i -> {
            int z = i / n, x = i % n;
            double mx = relS[i];
            for (int dz = -6; dz <= 6; dz++)
                for (int dx = -6; dx <= 6; dx++)
                    mx = Math.max(mx, relS[Grid.clamp(z + dz, n) * n + Grid.clamp(x + dx, n)]);
            basin[i] = mx - relS[i];
        });
        return basin;
    }

    /** Variant B: warm (frozen) or water (desert) each harsh continent's coast until it is harshTarget harsh. */
    private void fringe(Result r, int[] lab, int spawnLabel, byte[] zone, double[] tempSea, double[] wet,
                        double[] coastDist, int n, double km, java.util.function.IntConsumer rezone) {
        for (int[] h : harsh(lab, spawnLabel, zone, n, km * km)) {
            int k = h[0];
            boolean frozen = h[1] == 0;
            int steps = 0;
            while (steps < 20 && harshShareOf(lab, k, zone, frozen) > harshTarget) {
                for (int i = 0; i < lab.length; i++) {
                    if (lab[i] != k) continue;
                    double shape = Math.exp(-coastDist[i] * km / 1.5);
                    if (frozen) tempSea[i] += shape;
                    else wet[i] += 0.08 * shape;
                    rezone.accept(i);
                }
                steps++;
            }
            r.report.add(String.format("fringe on continent %d: %d steps", k, steps));
        }
    }

    /** Coverage, "cold current": dry up to three subtropical continents in reach until arid is covered. */
    private void coldCurrent(Result r, int[] lab, int spawnLabel, byte[] zone, double[] wet, double[] lat, int n,
                             int step, int x0, int z0, java.util.function.IntConsumer rezone) {
        double km2 = (step / 1000.0) * (step / 1000.0);
        boolean[] near = new boolean[lab.length];
        for (int i = 0; i < lab.length; i++) {
            near[i] = Math.hypot(x0 + (double) (i % n) * step, z0 + (double) (i / n) * step) <= reachKm * 1000;
        }
        java.util.function.DoubleSupplier arid = () -> {
            int c = 0;
            for (int i = 0; i < zone.length; i++) if (near[i] && zone[i] == ARID) c++;
            return c * km2;
        };
        double before = arid.getAsDouble();
        if (before >= aridTargetKm2) return;
        int maxLab = 0;
        for (int l : lab) maxLab = Math.max(maxLab, l);
        double[] inside = new double[maxLab + 1], latSum = new double[maxLab + 1], wetSum = new double[maxLab + 1];
        int[] count = new int[maxLab + 1];
        for (int i = 0; i < lab.length; i++) {
            int k = lab[i];
            if (k == 0) continue;
            count[k]++;
            latSum[k] += Math.abs(lat[i]);
            wetSum[k] += wet[i];
            if (near[i]) inside[k] += km2;
        }
        List<double[]> cands = new ArrayList<>();
        for (int k = 1; k <= maxLab; k++) {
            if (k == spawnLabel || inside[k] < 15) continue;
            double a = latSum[k] / count[k];
            cands.add(new double[]{-Math.abs(a - 27) / 6 - wetSum[k] / count[k] + 0.3 * Math.log(inside[k]), k});
        }
        cands.sort((p, q) -> Double.compare(q[0], p[0]));
        int used = 0;
        for (double[] c : cands) {
            if (used == 3 || arid.getAsDouble() >= aridTargetKm2) break;
            int k = (int) c[1];
            for (int s = 0; s < 12 && arid.getAsDouble() < aridTargetKm2; s++) {
                for (int i = 0; i < lab.length; i++) {
                    if (lab[i] != k) continue;
                    wet[i] *= 0.8;
                    rezone.accept(i);
                }
            }
            used++;
        }
        r.report.add(String.format("cold current: arid within %.0f km %.0f -> %.0f km2 (%d continents)",
                reachKm, before, arid.getAsDouble(), used));
    }

    /** {label, 0 frozen / 1 desert} for continents that are mostly frozen or desert (not spawn's). */
    private List<int[]> harsh(int[] lab, int spawnLabel, byte[] zone, int n, double km2) {
        int maxLab = 0;
        for (int l : lab) maxLab = Math.max(maxLab, l);
        int[] count = new int[maxLab + 1], frozen = new int[maxLab + 1], arid = new int[maxLab + 1];
        for (int i = 0; i < lab.length; i++) {
            if (lab[i] == 0) continue;
            count[lab[i]]++;
            if (zone[i] == TUNDRA || zone[i] == ICE) frozen[lab[i]]++;
            if (zone[i] == ARID) arid[lab[i]]++;
        }
        List<int[]> out = new ArrayList<>();
        for (int k = 1; k <= maxLab; k++) {
            if (k == spawnLabel || count[k] * km2 < harshMinKm2) continue;
            if (frozen[k] >= harshShare * count[k]) out.add(new int[]{k, 0});
            else if (arid[k] >= (harshShare - 0.1) * count[k]) out.add(new int[]{k, 1});
        }
        return out;
    }

    private static double harshShareOf(int[] lab, int k, byte[] zone, boolean frozen) {
        int c = 0, h = 0;
        for (int i = 0; i < lab.length; i++) {
            if (lab[i] != k) continue;
            c++;
            if (frozen ? (zone[i] == TUNDRA || zone[i] == ICE) : zone[i] == ARID) h++;
        }
        return c == 0 ? 0 : h / (double) c;
    }

    byte zone(double temp, double tempSea, double wet, double rel, double lat, double maritime, boolean land,
              boolean medOk) {
        if (!land) return OCEAN;
        double a = Math.abs(lat);
        if (temp < tIce && (a > iceLat || rel > alpineRise)) return ICE;
        if (rel > alpineRise && temp < alpineT) return ALPINE;
        if (temp < tTundra) return TUNDRA;
        if (temp < tBoreal) return BOREAL;
        boolean cool = temp < tCool, warm = temp >= tWarm, midT = !cool && !warm;
        byte z = TEMPERATE;
        if (cool) {
            if (wet >= wWet) z = COOL_RAINFOREST;
            else if (wet < wArid) z = ARID;
            else if (wet < wDry) z = STEPPE;
        } else if (midT) {
            boolean medLat = (a > 28 && a < 44) || medOk;
            if (wet < wArid) z = ARID;
            else if (wet < wMid && medLat && maritime > 0.35) z = MEDITERRANEAN;
            else if (wet < wDry) z = STEPPE;
            else if (wet >= wWet && maritime > 0.3) z = COOL_RAINFOREST;
        } else {
            if (wet < wDry) z = ARID;
            else if (wet < wWet) z = SAVANNA;
            else z = TROPICAL;
        }
        if (tempSea >= tWarm && rel > cloudRise && wet >= wMid && temp > tCool) z = CLOUD;
        if (z == TEMPERATE && temp < tCoolTemperate) z = COOL_TEMPERATE;
        return z;
    }

    /**
     * The world's spawn climate, by share. A splitmix64 hash of the seed, the same as the prototype's
     * (prototype/climate_model.py pick_spawn_climate), so its maps and the game agree; java.util.Random's
     * first draw clustered (6 Mediterranean spawns in 26 seeds against a 10% share).
     */
    public static SpawnClimate rollSpawn(long seed) {
        double pick = (mix64(seed ^ 0x5BA3L) >>> 11) * 0x1.0p-53;
        double total = 0;
        for (SpawnClimate c : SpawnClimate.values()) total += c.share;
        pick *= total;
        for (SpawnClimate c : SpawnClimate.values()) {
            pick -= c.share;
            if (pick < 0) return c;
        }
        return SpawnClimate.TEMPERATE;
    }

    static long mix64(long z) {
        z += 0x9E3779B97F4A7C15L;
        z = (z ^ (z >>> 30)) * 0xBF58476D1CE4E5B9L;
        z = (z ^ (z >>> 27)) * 0x94D049BB133111EBL;
        return z ^ (z >>> 31);
    }

    /** The land component at spawn, or the nearest one. */
    static int spawnLabel(int[] lab, int n, int x0, int z0, int step, boolean[] land) {
        int cx = -x0 / step, cz = -z0 / step;
        if (lab[cz * n + cx] > 0) return lab[cz * n + cx];
        int best = 0;
        double bd = Double.MAX_VALUE;
        for (int i = 0; i < lab.length; i++) {
            if (lab[i] == 0) continue;
            double d = Math.hypot(i % n - cx, i / n - cz);
            if (d < bd) {
                bd = d;
                best = lab[i];
            }
        }
        return best;
    }

    private void pockets(Result r, int[] lab, int spawnLabel, byte[] zone, double[] rel, double[] tempSea,
                         double[] wet, int n, int step, long seed) {
        int N = n * n;
        double km2 = (step / 1000.0) * (step / 1000.0);
        int maxLab = 0;
        for (int l : lab) maxLab = Math.max(maxLab, l);
        int[] count = new int[maxLab + 1], frozen = new int[maxLab + 1], arid = new int[maxLab + 1];
        for (int i = 0; i < N; i++) {
            if (lab[i] == 0) continue;
            count[lab[i]]++;
            if (zone[i] == TUNDRA || zone[i] == ICE) frozen[lab[i]]++;
            if (zone[i] == ARID) arid[lab[i]]++;
        }
        double[] relS = Grid.gaussian(rel, n, 1.0);
        double[] basin = basin(rel, n);
        boolean[] land = new boolean[N];
        for (int i = 0; i < N; i++) land[i] = lab[i] > 0;
        double[] coastD = Grid.distance(land, n);
        double[] bay = new double[N];
        IntStream.range(0, N).parallel().forEach(i -> {
            int z = i / n, x = i % n, s = 0;
            for (int dz = -6; dz <= 6; dz++)
                for (int dx = -6; dx <= 6; dx++)
                    if (!land[Grid.clamp(z + dz, n) * n + Grid.clamp(x + dx, n)]) s++;
            bay[i] = s / 169.0;
        });
        Random rnd = new Random(seed ^ 0x90C4E7L);
        double[] noise = new double[N];
        for (int i = 0; i < N; i++) noise[i] = rnd.nextDouble();
        boolean[] taken = new boolean[N];
        for (int k = 1; k <= maxLab; k++) {
            double area = count[k] * km2;
            if (k == spawnLabel || area < harshMinKm2) continue;
            String kind;
            double share;
            if (frozen[k] >= harshShare * count[k]) {
                kind = "frozen";
                share = frozen[k] / (double) count[k];
            } else if (arid[k] >= (harshShare - 0.1) * count[k]) {
                kind = "desert";
                share = arid[k] / (double) count[k];
            } else {
                continue;
            }
            double budget = pocketShare * count[k];
            double scale = area / 200.0;
            List<double[]> plan = new ArrayList<>(); // {sizeClass 0 big 1 medium 2 small, km2}
            if (area >= 80) plan.add(new double[]{0, 6 + rnd.nextDouble() * 7});
            int mediums = (int) Math.max(1, Math.min(5, Math.round(4 * scale)));
            for (int j = 0; j < mediums; j++) plan.add(new double[]{1, 1.2 + rnd.nextDouble() * 2.6});
            for (int j = 0; j < Math.round(10 * scale); j++) plan.add(new double[]{2, 0.25 + rnd.nextDouble() * 0.55});
            int highCount = 0;
            for (int i = 0; i < N; i++) if (lab[i] == k && relS[i] > 150) highCount++;
            int used = 0, made = 0;
            for (int j = 0; j < plan.size(); j++) {
                int size = (int) plan.get(j)[0];
                int cells = (int) Math.max(1, Math.round(plan.get(j)[1] / km2));
                if (used + cells > budget * 1.2) break;
                int pk; // 0 geothermal, 1 sea valley, 2 oasis, 3 sky island
                if (kind.equals("frozen")) pk = (size == 1 && j % 2 == 0) ? 1 : 0;
                else pk = (size == 0 && highCount >= cells) ? 3 : 2;
                int best = -1;
                double bs = 0.05;
                for (int i = 0; i < N; i++) {
                    if (lab[i] != k || taken[i]) continue;
                    double s;
                    if (pk == 1) {
                        s = (clamp(bay[i], 0.15, 0.55) - 0.15) * 3 * (coastD[i] <= 3 ? 1 : 0) * clamp(1 - relS[i] / 150, 0, 1);
                    } else if (pk == 3) {
                        s = clamp(relS[i] / 250, 0, 1.5);
                    } else {
                        s = clamp(basin[i] / 80, 0, 1.5) * (coastD[i] >= 2 ? 1 : 0) * clamp(1 - relS[i] / 200, 0, 1);
                    }
                    s += 0.25 * noise[i];
                    if (s > bs) {
                        bs = s;
                        best = i;
                    }
                }
                if (best < 0) continue;
                boolean[] region = grow(best, lab, k, taken, relS, n, cells, pk == 3);
                for (int i = 0; i < N; i++) {
                    if (!region[i]) continue;
                    used++;
                    // The pocket's climate: geothermal and sea valleys mild, oases and sky islands wet.
                    switch (pk) {
                        case 0 -> {
                            zone[i] = GEOTHERMAL;
                            tempSea[i] = Math.max(tempSea[i], 14.0 + lapsePerBlock * rel[i]);
                            wet[i] = Math.max(wet[i], 0.8);
                        }
                        case 1 -> {
                            zone[i] = BOREAL;
                            tempSea[i] = Math.max(tempSea[i], 2.0 + lapsePerBlock * rel[i]);
                            wet[i] = Math.max(wet[i], 0.6);
                        }
                        case 2 -> {
                            zone[i] = OASIS;
                            wet[i] = Math.max(wet[i], 0.75);
                        }
                        default -> {
                            wet[i] = Math.max(wet[i], 1.0);
                            zone[i] = tempSea[i] - lapsePerBlock * rel[i] >= tCool ? CLOUD : TEMPERATE;
                        }
                    }
                }
                dilateInto(region, taken, n, 3);
                made++;
            }
            r.report.add(String.format("%s continent %d: %.0f km2, %.0f%% harsh, %d pockets (%.1f km2)",
                    kind, k, area, share * 100, made, used * km2));
        }
    }

    private static boolean[] grow(int seedIx, int[] lab, int k, boolean[] taken, double[] rel, int n, int cells,
                                  boolean high) {
        boolean[] region = new boolean[n * n];
        boolean[] seen = new boolean[n * n];
        int sz = seedIx / n, sx = seedIx % n;
        double sign = high ? -1 : 1;
        PriorityQueue<double[]> heap = new PriorityQueue<>((a, b) -> Double.compare(a[0], b[0]));
        heap.add(new double[]{0, seedIx});
        seen[seedIx] = true;
        int got = 0;
        while (!heap.isEmpty() && got < cells) {
            int c = (int) heap.poll()[1];
            region[c] = true;
            got++;
            int z = c / n, x = c % n;
            int[][] nb = {{z + 1, x}, {z - 1, x}, {z, x + 1}, {z, x - 1}};
            for (int[] p : nb) {
                if (p[0] < 0 || p[1] < 0 || p[0] >= n || p[1] >= n) continue;
                int q = p[0] * n + p[1];
                if (seen[q]) continue;
                seen[q] = true;
                if (lab[q] == k && !taken[q]) {
                    double d = Math.hypot(p[0] - sz, p[1] - sx);
                    heap.add(new double[]{sign * rel[q] / 40.0 + d * 0.6, q});
                }
            }
        }
        return region;
    }

    private static void dilateInto(boolean[] region, boolean[] taken, int n, int r) {
        for (int i = 0; i < region.length; i++) {
            if (!region[i]) continue;
            int z = i / n, x = i % n;
            for (int dz = -r; dz <= r; dz++)
                for (int dx = -r; dx <= r; dx++)
                    if (Math.abs(dz) + Math.abs(dx) <= r) taken[Grid.clamp(z + dz, n) * n + Grid.clamp(x + dx, n)] = true;
        }
    }

    static double clamp(double v, double lo, double hi) {
        return v < lo ? lo : v > hi ? hi : v;
    }

    /** Fills every water body under {@link #lakeKm2} (4-connected, as the prototype's ndimage.label). */
    void fillLakes(boolean[] land, int n, double cellKm2) {
        boolean[] water = new boolean[land.length];
        for (int i = 0; i < land.length; i++) water[i] = !land[i];
        int[] lab = Grid.label(water, n);
        int max = 0;
        for (int l : lab) max = Math.max(max, l);
        int[] size = new int[max + 1];
        for (int l : lab) size[l]++;
        for (int i = 0; i < land.length; i++) {
            if (lab[i] > 0 && size[lab[i]] * cellKm2 < lakeKm2) land[i] = true;
        }
    }
}
