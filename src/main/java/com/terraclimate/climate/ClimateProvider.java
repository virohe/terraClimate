package com.terraclimate.climate;

import com.terracontinental.api.ClimateHook;

/**
 * Serves the climate grid to Terra Continental's climate hook: temperature and vegetation in the
 * noise router's units, for every biome lookup.
 *
 * <p>Units: vanilla (and the biome mods' regions, which follow it) picks biomes from a table of
 * five temperature rows (split at -0.45, -0.15, 0.2, 0.55) by five humidity columns (-0.35, -0.1,
 * 0.1, 0.3). The rows are not a thermometer: row 3 holds savanna, forest and jungle, row 4 only
 * desert and badlands, at any humidity (the first rig run, 2026-11-30, sent hot wet land to
 * badlands and warm-temperate land to jungle by treating them as one). So the zones map to rows:
 * frozen (below -2.5 C) row 0, boreal (to 5 C) row 1, temperate (to 19 C) row 2, hot and wet
 * row 3, hot and dry row 4; and humidity is placed per row so boreal reads taiga, hot-but-not-wet
 * reads savanna, and the wettest reads jungle or dark forest.
 */
public final class ClimateProvider implements ClimateHook.Provider {

    /**
     * Patch variety, so zone edges wander instead of following the grid: a cheap value noise of
     * about 200 blocks, in router units. It replaced a share of TC's own climate noise, which cost a
     * full noise evaluation per biome lookup (pregen benchmark, world 95: 24.3 chunks/s against 26.1
     * without Terra Climate).
     */
    private static final double T_VARIETY = 0.04, W_VARIETY = 0.1;
    private static final int PATCH = 192;
    /**
     * Over open sea, a slower and stronger wander (currents bend sea temperature): the ocean
     * variants follow temperature, and with latitude alone their edges ran as straight east-west
     * lines across the whole map (rig biome map, seed 6703912849925116729).
     */
    private static final int OCEAN_PATCH = 1800;
    private static final double OCEAN_VARIETY = 0.14;
    private final long patchSeed;
    private static final double T_FROZEN = -2.5, T_BOREAL = 5, T_HOT = 19;
    private static final double W_ARID = 0.18, W_DRY = 0.38, W_WET = 0.95;

    // Humidity columns per row: wetness knots -> router values.
    private static final double[] W = {0, 0.18, 0.38, 0.62, 0.95, 1.6};
    private static final double[] W_TEMPERATE = {-1.0, -0.35, -0.1, 0.1, 0.3, 1.0};
    // Cold rows: middling wetness is taiga (column 3), very wet old-growth (4), dry plains (0-1).
    private static final double[] W_COLD = {-1.0, -0.36, 0.11, 0.2, 0.31, 1.0};
    // Hot rows: savanna (columns 0-1) up to the wet line, jungle (3-4) past it.
    private static final double[] W_HOT_K = {0, 0.38, 0.9, 0.95, 1.6};
    private static final double[] W_HOT = {-1.0, -0.34, -0.12, 0.12, 1.0};

    /**
     * Terra Continental's ground estimate (height = 128 x its value) and the sea level, for telling a
     * river biome on dry ground from a real river. Null until the level has loaded.
     */
    public volatile net.minecraft.world.level.levelgen.DensityFunction ground;
    public volatile int sea = 63;
    private final ClimateModel.Result grid;
    /** One-biome regions (biome_placement = regions), or null. */
    public volatile Regions regions;
    private final double lapse;
    private final float[] tempSea, wet;
    private final int n;
    private final double invStep, ox, oz;

    public ClimateProvider(ClimateModel.Result grid, double lapsePerBlock) {
        this.grid = grid;
        this.lapse = lapsePerBlock;
        this.n = grid.n;
        this.invStep = 1.0 / grid.step;
        this.ox = grid.x0;
        this.oz = grid.z0;
        this.tempSea = toFloat(grid.tempSea);
        this.wet = toFloat(grid.wet);
        this.patchSeed = grid.n * 31L + grid.x0;
    }

    @Override
    public boolean wantsFallback() {
        return false;
    }

    public double lapse() {
        return lapse;
    }

    public ClimateModel.Result grid() {
        return grid;
    }

    @Override
    public double sample(String channel, int x, int y, int z, double fallback) {
        double gx = (x - ox) * invStep, gz = (z - oz) * invStep;
        double t = bilinear(tempSea, gz, gx) - lapse * Math.max(0, y - ClimateModel.SEA);
        double w = bilinear(wet, gz, gx);
        if (ClimateHook.TEMPERATURE.equals(channel)) {
            double v = temperatureParam(t, w) + T_VARIETY * patch(x, z, 0x7E3A, PATCH);
            if (zoneAt(x, z) == ClimateModel.OCEAN) {
                v += OCEAN_VARIETY * (0.7 * patch(x, z, 0x0CEA, OCEAN_PATCH) + 0.3 * patch(x, z, 0x0CEB, OCEAN_PATCH / 3));
            }
            return v;
        }
        if (ClimateHook.VEGETATION.equals(channel)) {
            return humidityParam(t, w) + W_VARIETY * patch(x, z, 0x5C1D, PATCH);
        }
        return Double.NaN;
    }

    /** Vanilla temperature row for a temperature (C) and wetness; see the class comment. */
    static double temperatureParam(double t, double w) {
        if (t < T_FROZEN) return Grid.interp(t, new double[]{-25, T_FROZEN}, new double[]{-1.0, -0.47});
        if (t < T_BOREAL) return Grid.interp(t, new double[]{T_FROZEN, T_BOREAL}, new double[]{-0.43, -0.17});
        if (t < T_HOT) return Grid.interp(t, new double[]{T_BOREAL, T_HOT}, new double[]{-0.13, 0.18});
        // Hot: row 3 (savanna to jungle) unless dry, row 4 (desert) below the dry line.
        double heat = ClimateModel.clamp((t - T_HOT) / 11.0, 0, 1);
        double dry = ClimateModel.clamp((W_DRY - w) / (W_DRY - W_ARID), 0, 1);
        return dry < 0.5 ? 0.22 + 0.3 * heat : 0.57 + 0.4 * heat;
    }

    /** Vanilla humidity column for a temperature (C) and wetness; see the class comment. */
    static double humidityParam(double t, double w) {
        if (t < T_BOREAL) return Grid.interp(w, W, W_COLD);
        if (t >= T_HOT) return Grid.interp(w, W_HOT_K, W_HOT);
        return Grid.interp(w, W, W_TEMPERATE);
    }

    /** Smooth value noise in [-1, 1] on a lattice of {@code size} blocks (BiomeTables' jitter). */
    public double noise(int x, int z, long salt, int size) {
        return patch(x, z, salt, size);
    }

    public long patchSeed() {
        return patchSeed;
    }

    /** True on the spawn continent's cells (false when the grid predates the spawn mask). */
    public boolean onSpawnContinent(int x, int z) {
        boolean[] s = grid.spawn;
        if (s == null) return false;
        int ix = (int) Math.round((x - ox) * invStep), iz = (int) Math.round((z - oz) * invStep);
        return ix >= 0 && iz >= 0 && ix < n && iz < n && s[iz * n + ix];
    }

    /** Smooth value noise in [-1, 1] on a lattice of {@code size} blocks. */
    private double patch(int x, int z, long salt, int size) {
        int gx = Math.floorDiv(x, size), gz = Math.floorDiv(z, size);
        double fx = (x - gx * (double) size) / size, fz = (z - gz * (double) size) / size;
        fx = fx * fx * (3 - 2 * fx);
        fz = fz * fz * (3 - 2 * fz);
        double a = lattice(gx, gz, salt), b = lattice(gx + 1, gz, salt);
        double c = lattice(gx, gz + 1, salt), d = lattice(gx + 1, gz + 1, salt);
        return (a + (b - a) * fx) * (1 - fz) + (c + (d - c) * fx) * fz;
    }

    private double lattice(int x, int z, long salt) {
        long h = (x * 0x9E3779B97F4A7C15L) ^ (z * 0xC2B2AE3D27D4EB4FL) ^ salt ^ patchSeed;
        h = (h ^ (h >>> 31)) * 0xBF58476D1CE4E5B9L;
        h ^= h >>> 29;
        return ((h >>> 11) * 0x1.0p-53) * 2 - 1;
    }

    /** Temperature (C, at sea level) and wetness at a block, for commands and maps. */
    public double tempAt(int x, int z) {
        return bilinear(tempSea, (z - oz) * invStep, (x - ox) * invStep);
    }

    public double wetAt(int x, int z) {
        return bilinear(wet, (z - oz) * invStep, (x - ox) * invStep);
    }

    /**
     * The region at a block, or -1. A block the grid calls sea (the grid is 512 blocks; coasts
     * wander) takes the region of a land cell next to it.
     */
    public int regionAt(int x, int z) {
        Regions r = regions;
        if (r == null) return -1;
        double fx = (x - ox) * invStep, fz = (z - oz) * invStep;
        int ix = (int) Math.round(fx), iz = (int) Math.round(fz);
        int id = r.at(iz, ix);
        if (id >= 0 || zoneAt(x, z) != ClimateModel.OCEAN) return id;
        int sx = fx >= ix ? 1 : -1, sz = fz >= iz ? 1 : -1;
        id = r.at(iz, ix + sx);
        if (id < 0) id = r.at(iz + sz, ix);
        if (id < 0) id = r.at(iz + sz, ix + sx);
        return id;
    }

    public byte zoneAt(int x, int z) {
        int ix = (int) Math.round((x - ox) * invStep), iz = (int) Math.round((z - oz) * invStep);
        if (ix < 0 || iz < 0 || ix >= n || iz >= n) return ClimateModel.OCEAN;
        return grid.zone[iz * n + ix];
    }

    private double bilinear(float[] f, double z, double x) {
        if (z < 0) z = 0;
        if (x < 0) x = 0;
        if (z > n - 1) z = n - 1;
        if (x > n - 1) x = n - 1;
        int z0 = (int) z, x0 = (int) x;
        int z1 = Math.min(z0 + 1, n - 1), x1 = Math.min(x0 + 1, n - 1);
        double tz = z - z0, tx = x - x0;
        double a = f[z0 * n + x0] * (1 - tx) + f[z0 * n + x1] * tx;
        double b = f[z1 * n + x0] * (1 - tx) + f[z1 * n + x1] * tx;
        return a * (1 - tz) + b * tz;
    }

    private static float[] toFloat(double[] d) {
        float[] f = new float[d.length];
        for (int i = 0; i < d.length; i++) f[i] = (float) d[i];
        return f;
    }
}
