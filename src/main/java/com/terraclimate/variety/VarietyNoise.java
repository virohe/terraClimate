package com.terraclimate.variety;

import net.minecraft.util.Mth;

/**
 * The noise behind variety inside a biome: value noise on a hashed lattice, three octaves, seeded by
 * the world seed and a named salt, returned as a rank 0..1 (the share of the ground below this
 * point's value), so a data file can say "glades on 15% of the forest". Mirrors
 * prototype/variety.py, which made RANKS and checks the values.
 */
public final class VarietyNoise {
    /** The fbm's quantiles at 0, 1/32 .. 1 (prototype/variety.py rank_table). */
    private static final double[] RANKS = {0.02398, 0.23114, 0.27092, 0.29895, 0.32139, 0.34111, 0.35898,
            0.37534, 0.39069, 0.40562, 0.42006, 0.43356, 0.44695, 0.46028, 0.47347, 0.48637, 0.49936, 0.51249,
            0.52577, 0.53885, 0.55222, 0.56596, 0.57971, 0.59361, 0.60855, 0.62416, 0.64036, 0.65838, 0.67814,
            0.69996, 0.72827, 0.76739, 0.95916};
    private static final long KX = 0x9E3779B97F4A7C15L, KZ = 0xC2B2AE3D27D4EB4FL;
    private static final double[][] OCTAVES = {{1.0, 1.0}, {0.5, 2.0}, {0.25, 4.0}};

    private VarietyNoise() {
    }

    static long mix64(long z) {
        z += 0x9E3779B97F4A7C15L;
        z = (z ^ (z >>> 30)) * 0xBF58476D1CE4E5B9L;
        z = (z ^ (z >>> 27)) * 0x94D049BB133111EBL;
        return z ^ (z >>> 31);
    }

    private static double lattice(long seed, long salt, long ix, long iz) {
        long k = seed ^ (salt * 0x632BE59BD9B4E019L);
        k ^= ix * KX;
        k ^= iz * KZ;
        return (mix64(k) >>> 11) * 0x1.0p-53;
    }

    private static double fade(double t) {
        return t * t * t * (t * (t * 6 - 15) + 10);
    }

    /** fbm 0..1 at block x, z, features about {@code scale} blocks across. */
    public static double value(long seed, long salt, double x, double z, double scale) {
        double total = 0, amps = 0;
        for (int o = 0; o < OCTAVES.length; o++) {
            double amp = OCTAVES[o][0], fq = OCTAVES[o][1];
            double fx = x * fq / scale, fz = z * fq / scale;
            long ix = (long) Math.floor(fx), iz = (long) Math.floor(fz);
            double tx = fade(fx - ix), tz = fade(fz - iz);
            long s = salt + o;
            double a = Mth.lerp(tx, lattice(seed, s, ix, iz), lattice(seed, s, ix + 1, iz));
            double b = Mth.lerp(tx, lattice(seed, s, ix, iz + 1), lattice(seed, s, ix + 1, iz + 1));
            total += amp * Mth.lerp(tz, a, b);
            amps += amp;
        }
        return total / amps;
    }

    /** The share of the ground whose value is below v. */
    public static double rank(double v) {
        if (v <= RANKS[0]) return 0;
        int n = RANKS.length - 1;
        if (v >= RANKS[n]) return 1;
        int lo = 0, hi = n;
        while (hi - lo > 1) {
            int mid = (lo + hi) >>> 1;
            if (RANKS[mid] <= v) lo = mid;
            else hi = mid;
        }
        return (lo + (v - RANKS[lo]) / (RANKS[hi] - RANKS[lo])) / n;
    }

    public static double rank(long seed, String noise, double x, double z, double scale) {
        return rank(value(seed, noise.hashCode(), x, z, scale));
    }

    /** 0 at or below a, 1 at or above b, smooth between. */
    public static double smooth(double a, double b, double t) {
        if (t <= a) return 0;
        if (t >= b) return 1;
        double u = (t - a) / (b - a);
        return u * u * (3 - 2 * u);
    }
}
