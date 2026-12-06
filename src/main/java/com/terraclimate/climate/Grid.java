package com.terraclimate.climate;

import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.stream.IntStream;

/**
 * Small array helpers for the climate grid: the numpy/scipy operations the prototype uses
 * (prototype/climate_model.py), on square row-major double grids (index = z * n + x).
 */
final class Grid {
    private Grid() {
    }

    /** Bilinear sample at fractional (z, x), clamped to the edges (scipy's mode="nearest"). */
    static double bilinear(double[] f, int n, double z, double x) {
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

    /** Separable gaussian blur (sigma in cells, truncated at 4 sigma), edges clamped. */
    static double[] gaussian(double[] f, int n, double sigma) {
        int r = (int) Math.ceil(4 * sigma);
        double[] k = new double[2 * r + 1];
        double sum = 0;
        for (int i = -r; i <= r; i++) {
            k[i + r] = Math.exp(-0.5 * i * i / (sigma * sigma));
            sum += k[i + r];
        }
        for (int i = 0; i < k.length; i++) k[i] /= sum;
        double[] tmp = new double[f.length], out = new double[f.length];
        IntStream.range(0, n).parallel().forEach(z -> {
            for (int x = 0; x < n; x++) {
                double s = 0;
                for (int i = -r; i <= r; i++) s += k[i + r] * f[z * n + clamp(x + i, n)];
                tmp[z * n + x] = s;
            }
        });
        IntStream.range(0, n).parallel().forEach(z -> {
            for (int x = 0; x < n; x++) {
                double s = 0;
                for (int i = -r; i <= r; i++) s += k[i + r] * tmp[clamp(z + i, n) * n + x];
                out[z * n + x] = s;
            }
        });
        return out;
    }

    static int clamp(int i, int n) {
        return i < 0 ? 0 : i >= n ? n - 1 : i;
    }

    /**
     * Euclidean distance (cells) from every cell where {@code inside} is true to the nearest cell
     * where it is false (scipy's distance_transform_edt); cells outside are 0. Felzenszwalb and
     * Huttenlocher's separable squared transform.
     */
    static double[] distance(boolean[] inside, int n) {
        // Large but finite, and small enough that adding q^2 (up to ~4e5) keeps its precision.
        final double INF = 1e12;
        double[] g = new double[n * n];
        for (int i = 0; i < g.length; i++) g[i] = inside[i] ? INF : 0;
        double[] colPass = new double[n * n];
        IntStream.range(0, n).parallel().forEach(x -> {
            double[] col = new double[n], d = new double[n];
            for (int z = 0; z < n; z++) col[z] = g[z * n + x];
            edt1(col, d, n);
            for (int z = 0; z < n; z++) colPass[z * n + x] = d[z];
        });
        double[] out = new double[n * n];
        IntStream.range(0, n).parallel().forEach(z -> {
            double[] row = new double[n], d = new double[n];
            System.arraycopy(colPass, z * n, row, 0, n);
            edt1(row, d, n);
            for (int x = 0; x < n; x++) out[z * n + x] = Math.sqrt(d[x]);
        });
        return out;
    }

    private static void edt1(double[] f, double[] d, int n) {
        int[] v = new int[n];
        double[] zz = new double[n + 1];
        int k = 0;
        v[0] = 0;
        zz[0] = Double.NEGATIVE_INFINITY;
        zz[1] = Double.POSITIVE_INFINITY;
        for (int q = 1; q < n; q++) {
            double s;
            while (true) {
                s = ((f[q] + (double) q * q) - (f[v[k]] + (double) v[k] * v[k])) / (2.0 * q - 2.0 * v[k]);
                if (s <= zz[k] && k > 0) k--;
                else break;
            }
            if (s <= zz[k]) {
                // k == 0 and the new parabola wins everywhere
                v[0] = q;
                zz[0] = Double.NEGATIVE_INFINITY;
                zz[1] = Double.POSITIVE_INFINITY;
                continue;
            }
            k++;
            v[k] = q;
            zz[k] = s;
            zz[k + 1] = Double.POSITIVE_INFINITY;
        }
        k = 0;
        for (int q = 0; q < n; q++) {
            while (zz[k + 1] < q) k++;
            double dq = q - v[k];
            d[q] = dq * dq + f[v[k]];
        }
    }

    /** 4-connected components of {@code mask}: labels 1..count, 0 outside. */
    static int[] label(boolean[] mask, int n) {
        int[] lab = new int[n * n];
        int next = 0;
        ArrayDeque<Integer> q = new ArrayDeque<>();
        for (int i = 0; i < lab.length; i++) {
            if (!mask[i] || lab[i] != 0) continue;
            next++;
            lab[i] = next;
            q.add(i);
            while (!q.isEmpty()) {
                int c = q.poll();
                int z = c / n, x = c % n;
                if (x > 0) visit(mask, lab, q, c - 1, next);
                if (x < n - 1) visit(mask, lab, q, c + 1, next);
                if (z > 0) visit(mask, lab, q, c - n, next);
                if (z < n - 1) visit(mask, lab, q, c + n, next);
            }
        }
        return lab;
    }

    private static void visit(boolean[] mask, int[] lab, ArrayDeque<Integer> q, int i, int l) {
        if (mask[i] && lab[i] == 0) {
            lab[i] = l;
            q.add(i);
        }
    }

    /** Linear interpolation through (xs, ys), clamped at both ends (numpy.interp). */
    static double interp(double v, double[] xs, double[] ys) {
        if (v <= xs[0]) return ys[0];
        for (int i = 1; i < xs.length; i++) {
            if (v <= xs[i]) {
                double t = (v - xs[i - 1]) / (xs[i] - xs[i - 1]);
                return ys[i - 1] + t * (ys[i] - ys[i - 1]);
            }
        }
        return ys[ys.length - 1];
    }

    /** Smooth value noise in [-1, 1] (the prototype's value_noise, its own random lattice). */
    static double[] valueNoise(int n, double cells, long seed, int octaves) {
        double[] out = new double[n * n];
        java.util.Random rnd = new java.util.Random(seed);
        double amp = 1, total = 0;
        for (int o = 0; o < octaves; o++) {
            double c = Math.max(2.0, cells / (1 << o));
            int m = (int) (n / c) + 4;
            double[] coarse = new double[m * m];
            for (int i = 0; i < coarse.length; i++) coarse[i] = rnd.nextDouble() * 2 - 1;
            final double cc = c, a = amp;
            IntStream.range(0, n).parallel().forEach(z -> {
                for (int x = 0; x < n; x++) {
                    out[z * n + x] += a * smooth(coarse, m, z / cc, x / cc);
                }
            });
            total += amp;
            amp *= 0.5;
        }
        for (int i = 0; i < out.length; i++) out[i] /= total;
        return out;
    }

    private static double smooth(double[] f, int m, double z, double x) {
        int z0 = (int) z, x0 = (int) x;
        double tz = z - z0, tx = x - x0;
        tz = tz * tz * (3 - 2 * tz);
        tx = tx * tx * (3 - 2 * tx);
        double a = f[z0 * m + x0] * (1 - tx) + f[z0 * m + x0 + 1] * tx;
        double b = f[(z0 + 1) * m + x0] * (1 - tx) + f[(z0 + 1) * m + x0 + 1] * tx;
        return a * (1 - tz) + b * tz;
    }

    static double[] copy(double[] f) {
        return Arrays.copyOf(f, f.length);
    }
}
