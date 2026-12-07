package com.terraclimate.climate;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;
import java.util.Set;
import java.util.TreeSet;

/**
 * The biome layout (biome_placement = regions; prototype ecoregions.py's proposal, same steps, cell
 * for cell). User, 2026-12-03: special biomes should feel one-of-a-kind and a walk should pull you
 * on through related, changing forest.
 *
 * <ol>
 * <li>The cool rainforest climate only where it is most extreme (a quarter of it, the wettest and most
 * sea-fed stretches between 38 and 60 degrees); the rest falls back to boreal or temperate.</li>
 * <li>Tiers: every biome is unique (one place per world), rare (two continents at most), regional
 * (half the continents with its climate) or fabric (everywhere its climate is). Sites go to the
 * best-fitting continents world-wide.</li>
 * <li>Each zone of a continent is cut into regions of about {@code km2}; regions are matched to the
 * allowed biomes by wetness, height and coast, a unique biome first and grown over neighbouring
 * regions up to {@link #GRAND_KM2}, dense forest kept off open ground where another choice fits.</li>
 * <li>Pockets: a few small patches of a companion biome inside each region, where the land suits them
 * (a hollow, a ridge, a lake shore ...); unique and rare pockets only on their allotted continents.</li>
 * <li>Ecotones: where a dense forest still meets open ground, one cell (512 blocks) of an in-between
 * biome on the forest's side.</li>
 * </ol>
 *
 * <p>Computed when the world loads, from the saved grid (values rounded as saved, so a reopened world
 * gets the same layout) and the biomes installed. Random draws are hashes of the seed, the same in the
 * prototype.
 */
public final class Regions {
    static final double USED_PENALTY = 0.8, REGIONAL_SHARE = 0.5, GRAND_MIN_KM2 = 8.0, GRAND_KM2 = 30.0;
    static final double PER_KM2 = 8.0, MIN_REGION_KM2 = 4.0, POCKET_MIN_KM2 = 0.8, POCKET_MAX_KM2 = 3.0;
    /** Open-ground pockets are where villages go: big enough for one with fields round it. */
    static final double OPEN_POCKET_MIN_KM2 = 2.0, OPEN_POCKET_MAX_KM2 = 4.0;
    static final java.util.Set<String> OPEN_POCKETS = java.util.Set.of("minecraft:plains", "minecraft:sunflower_plains", "minecraft:snowy_plains");
    static final int MAX_POCKETS = 4, GAP = 3;
    private static final long G1 = 0x9E3779B97F4A7C15L, G2 = 0xC2B2AE3D27D4EB4FL;

    /** Biome per grid cell, as an index into {@link #biome} (-1: the game's own pick). */
    public final int[] region;
    public final List<String> biome = new ArrayList<>();
    public final List<String> report = new ArrayList<>();
    /** The biome id per cell ("" where the game picks), for checks against the prototype. */
    final String[] ids;
    private final int n;

    private Regions(int n) {
        this.n = n;
        this.region = new int[n * n];
        this.ids = new String[n * n];
        Arrays.fill(region, -1);
        Arrays.fill(ids, "");
    }

    public int at(int iz, int ix) {
        if (ix < 0 || iz < 0 || ix >= n || iz >= n) return -1;
        return region[iz * n + ix];
    }

    /** The layout's working state. */
    private static final class Ctx {
        int n, N;
        double cellKm2;
        long seed;
        boolean[] land;
        double[] wet, rel;
        byte[] zone;
        int[] lab;
        boolean[] spawnK;
        int spawnFirst = -1;
        String sig;
        double[] fWet, fHigh, fCoast;
        Set<String> installed;
        /** Cells of each continent and zone ({@code k << 8 | zone}), row order. */
        Map<Long, int[]> cells = new HashMap<>();
    }

    public static Regions compute(ClimateModel.Result g, double km2Target, Set<String> installed, double lapsePerBlock) {
        int n = g.n, N = n * n;
        Ctx c = new Ctx();
        c.n = n;
        c.N = N;
        double km = g.step / 1000.0;
        c.cellKm2 = km * km;
        c.seed = g.seed;
        c.installed = installed;
        c.land = new boolean[N];
        c.wet = new double[N];
        c.rel = new double[N];
        for (int i = 0; i < N; i++) {
            c.land[i] = g.zone[i] != ClimateModel.OCEAN;
            c.wet[i] = (float) g.wet[i];
            c.rel[i] = (float) g.rel[i];
        }
        c.lab = Grid.label(c.land, n);
        int maxLab = 0;
        for (int l : c.lab) maxLab = Math.max(maxLab, l);
        int[] count = new int[maxLab + 1];
        c.spawnK = new boolean[maxLab + 1];
        for (int i = 0; i < N; i++) {
            count[c.lab[i]]++;
            if (g.spawn != null && g.spawn[i] && c.lab[i] > 0) c.spawnK[c.lab[i]] = true;
        }
        for (int k = 1; k <= maxLab; k++) {
            if (c.spawnK[k]) {
                c.spawnFirst = k;
                break;
            }
        }
        String climate = g.spawnClimate == null ? "" : g.spawnClimate.name().toLowerCase();
        c.sig = Ecology.SIGNATURE.get(climate);
        c.zone = strictRainforest(g, c, climate, lapsePerBlock);
        features(c, g.step);
        Map<Long, List<Integer>> cl = new HashMap<>();
        for (int i = 0; i < N; i++) {
            if (c.lab[i] > 0) cl.computeIfAbsent(((long) c.lab[i] << 8) | (c.zone[i] & 0xFF), k -> new ArrayList<>()).add(i);
        }
        for (Map.Entry<Long, List<Integer>> e : cl.entrySet()) c.cells.put(e.getKey(), e.getValue().stream().mapToInt(Integer::intValue).toArray());

        Map<String, Set<Integer>> allowed = allocate(c, count, maxLab);

        // Regions, continent by continent (largest first), zone by zone.
        int[] reg = new int[N];
        Arrays.fill(reg, -1);
        List<String> regionBiome = new ArrayList<>();
        Integer[] order = new Integer[maxLab];
        for (int k = 1; k <= maxLab; k++) order[k - 1] = k;
        Arrays.sort(order, (a, b) -> count[b] != count[a] ? Integer.compare(count[b], count[a]) : Integer.compare(a, b));
        Map<String, Integer> used = new HashMap<>();
        for (int k : order) {
            Set<String> contBiomes = new LinkedHashSet<>();
            for (Map.Entry<Byte, List<ZoneTables.Entry>> zt : ZoneTables.TABLES.entrySet()) {
                int[] pts = c.cells.get(((long) k << 8) | (zt.getKey() & 0xFF));
                if (pts == null) continue;
                List<ZoneTables.Entry> table = new ArrayList<>();
                for (ZoneTables.Entry e : zt.getValue()) if (installed.contains(e.id())) table.add(e);
                if (table.isEmpty()) continue;
                final int kk = k;
                List<ZoneTables.Entry> entries = filter(table, e -> tier(e).equals("fabric") || allowed.getOrDefault(e.id(), Set.of()).contains(kk));
                if (entries.isEmpty()) entries = filter(table, e -> tier(e).equals("fabric"));
                if (entries.isEmpty()) entries = filter(table, e -> tier(e).equals("regional"));
                if (c.spawnK[k] && entries.stream().anyMatch(ZoneTables.Entry::cozy)) entries = filter(entries, ZoneTables.Entry::cozy);
                Set<String> must = new HashSet<>();
                for (ZoneTables.Entry e : entries) {
                    String t = tier(e);
                    if ((t.equals("unique") || t.equals("rare")) && allowed.getOrDefault(e.id(), Set.of()).contains(k)) must.add(e.id());
                }
                if (c.spawnK[k] && c.sig != null) must.add(c.sig);
                if (entries.isEmpty()) {
                    entries = filter(table, e -> !tier(e).equals("unique") && !tier(e).equals("rare"));
                    if (entries.isEmpty()) entries = table;
                }
                int want = (int) Math.max(1, Math.rint(pts.length * c.cellKm2 / km2Target));
                int[] lbl = cluster(pts, n, Math.max(1, Math.min(want, entries.size())));
                int m = 0;
                for (int l : lbl) m = Math.max(m, l + 1);
                double[] w = new double[m], h = new double[m], co = new double[m], sizes = new double[m];
                int[] size = new int[m];
                for (int p = 0; p < lbl.length; p++) {
                    int i = pts[p], r = lbl[p];
                    w[r] += c.fWet[i];
                    h[r] += c.fHigh[i];
                    co[r] += c.fCoast[i];
                    size[r]++;
                }
                for (int r = 0; r < m; r++) {
                    w[r] /= size[r];
                    h[r] /= size[r];
                    co[r] /= size[r];
                    sizes[r] = size[r] * c.cellKm2;
                }
                double[][] feats = new double[m][3];
                if (m > 1) {
                    double[] fw = rank(w), fh = rank(h), fc = rank(co);
                    for (int r = 0; r < m; r++) feats[r] = new double[]{fw[r], fh[r], fc[r]};
                }
                int[][] adj = adjacency(pts, lbl, m, n);
                String[] choice = assign(entries, feats, sizes, adj, used, contBiomes, must);
                int base = regionBiome.size();
                for (int r = 0; r < m; r++) {
                    regionBiome.add(choice[r]);
                    contBiomes.add(choice[r]);
                }
                for (int p = 0; p < lbl.length; p++) reg[pts[p]] = base + lbl[p];
            }
            for (String id : contBiomes) used.merge(id, 1, Integer::sum);
        }

        String[] ids = new String[N];
        for (int i = 0; i < N; i++) ids[i] = reg[i] >= 0 ? regionBiome.get(reg[i]) : "";
        int pockets = pockets(c, reg, regionBiome, allowed, ids);
        String[] out = ecotones(c, ids);

        Regions res = new Regions(n);
        Map<String, Integer> index = new LinkedHashMap<>();
        for (int i = 0; i < N; i++) {
            res.ids[i] = out[i];
            if (out[i].isEmpty()) continue;
            Integer ix = index.get(out[i]);
            if (ix == null) {
                ix = res.biome.size();
                index.put(out[i], ix);
                res.biome.add(out[i]);
            }
            res.region[i] = ix;
        }
        int continents = 0;
        for (int k : order) {
            if (count[k] * c.cellKm2 < 20) continue;
            continents++;
            Set<String> b = new TreeSet<>();
            for (int i = 0; i < N; i++) if (c.lab[i] == k && !out[i].isEmpty()) b.add(out[i]);
            res.report.add(String.format("layout: continent %d (%.0f km2%s): %d biomes", k, count[k] * c.cellKm2,
                    c.spawnK[k] ? ", spawn" : "", b.size()));
        }
        res.report.add(0, String.format("layout: regions of about %.0f km2: %d regions, %d pockets, %d biomes, %d continents over 20 km2",
                km2Target, regionBiome.size(), pockets, res.biome.size(), continents));
        return res;
    }

    private static String tier(ZoneTables.Entry e) {
        return Ecology.tier(e.id());
    }

    private static <T> List<T> filter(List<T> l, java.util.function.Predicate<T> p) {
        List<T> out = new ArrayList<>();
        for (T t : l) if (p.test(t)) out.add(t);
        return out;
    }

    // ---- 1. the redwood coast ------------------------------------------------------------------

    /**
     * The zones with the cool rainforest only where it is most extreme: whole stretches, the wettest
     * and most sea-fed first (a third of the weight outside 38..60 degrees), until a quarter of its area
     * is kept, at least one stretch of 15 km2 where there is one; a redwood spawn keeps its own. The
     * rest becomes boreal where it is cold (under 5 C), temperate where it is mild. On Earth this climate
     * covers well under 1% of the land. Grids saved before format 4 keep it all.
     */
    static byte[] strictRainforest(ClimateModel.Result g, Ctx c, String climate, double lapse) {
        int n = c.n, N = c.N;
        byte[] zone = g.zone.clone();
        if (g.lat == null || g.maritime == null) return zone;
        boolean[] cr = new boolean[N];
        boolean any = false;
        for (int i = 0; i < N; i++) {
            cr[i] = zone[i] == ClimateModel.COOL_RAINFOREST && c.land[i];
            any |= cr[i];
        }
        if (!any) return zone;
        int[] comp = Grid.label(cr, n);
        int nc = 0;
        for (int l : comp) nc = Math.max(nc, l);
        double[] score = new double[nc + 1], lat = new double[nc + 1];
        int[] size = new int[nc + 1];
        for (int i = 0; i < N; i++) {
            if (comp[i] == 0) continue;
            score[comp[i]] += c.wet[i] * (0.5 + (float) g.maritime[i]);
            lat[comp[i]] += (float) g.lat[i];
            size[comp[i]]++;
        }
        Set<Integer> keep = new HashSet<>();
        if (climate.equals("redwood") && g.spawn != null) {
            for (int i = 0; i < N; i++) if (g.spawn[i] && comp[i] > 0) keep.add(comp[i]);
        }
        List<double[]> rows = new ArrayList<>();
        for (int i = 1; i <= nc; i++) {
            double la = lat[i] / size[i];
            rows.add(new double[]{score[i] / size[i] * (38 <= la && la <= 60 ? 1.0 : 0.3), size[i], i});
        }
        rows.sort(Comparator.<double[]>comparingDouble(r -> r[0]).thenComparingDouble(r -> r[1]).thenComparingDouble(r -> r[2]).reversed());
        int total = 0;
        for (int i = 1; i <= nc; i++) total += size[i];
        double kept = 0;
        for (double[] r : rows) if (keep.contains((int) r[2])) kept += r[1];
        if (keep.isEmpty()) {
            for (double[] r : rows) {
                if (r[1] * c.cellKm2 >= 15) {
                    keep.add((int) r[2]);
                    kept += r[1];
                    break;
                }
            }
        }
        for (double[] r : rows) {
            if (kept >= 0.25 * total) break;
            if (keep.add((int) r[2])) kept += r[1];
        }
        for (int i = 0; i < N; i++) {
            if (!cr[i] || keep.contains(comp[i])) continue;
            double temp = (float) g.tempSea[i] - lapse * c.rel[i];
            zone[i] = temp < 5.0 ? ClimateModel.BOREAL : ClimateModel.TEMPERATE;
        }
        return zone;
    }

    // ---- 2. where each biome may stand -----------------------------------------------------------

    /** Wetness, height and coast nearness per cell, standardised over the world's land (about -1..1). */
    static void features(Ctx c, int step) {
        c.fWet = standardise(c.wet, c.land);
        c.fHigh = standardise(c.rel, c.land);
        double[] d = Grid.distance(c.land, c.n);
        c.fCoast = new double[c.N];
        for (int i = 0; i < c.N; i++) c.fCoast[i] = clamp(1 - d[i] * step / 1000.0 / 3.0, 0, 1) * 2 - 1;
    }

    private static double[] standardise(double[] f, boolean[] land) {
        int m = 0;
        for (boolean b : land) if (b) m++;
        double[] v = new double[m];
        for (int i = 0, j = 0; i < f.length; i++) if (land[i]) v[j++] = f[i];
        Arrays.sort(v);
        double lo = percentile(v, 0.05), hi = percentile(v, 0.95);
        double[] out = new double[f.length];
        for (int i = 0; i < f.length; i++) out[i] = clamp((f[i] - lo) / Math.max(1e-9, hi - lo), 0, 1) * 2 - 1;
        return out;
    }

    /** numpy's linear percentile of sorted values, its interpolation step included. */
    static double percentile(double[] sorted, double q) {
        if (sorted.length == 0) return 0;
        double idx = q * (sorted.length - 1);
        int lo = (int) Math.floor(idx), hi = Math.min(lo + 1, sorted.length - 1);
        double t = idx - lo, a = sorted[lo], b = sorted[hi], d = b - a;
        return t >= 0.5 ? b - d * (1 - t) : a + d * t;
    }

    private static double clamp(double v, double lo, double hi) {
        return v < lo ? lo : v > hi ? hi : v;
    }

    static double u01(long h) {
        return (h >>> 11) * 0x1.0p-53;
    }

    /**
     * Which continents may use each non-fabric biome: the best-fitting ones world-wide (its climate's
     * best 25 km2 there, a little for room), one for a unique biome (which needs room for
     * {@link #GRAND_MIN_KM2}), two for a rare one, half of those with its climate for a regional one.
     * The spawn climate's signature biome is on the spawn continent.
     */
    static Map<String, Set<Integer>> allocate(Ctx c, int[] count, int maxLab) {
        Map<String, List<Byte>> homes = new LinkedHashMap<>();
        Map<String, List<double[]>> traits = new HashMap<>();
        for (Map.Entry<Byte, List<ZoneTables.Entry>> zt : ZoneTables.TABLES.entrySet()) {
            for (ZoneTables.Entry e : zt.getValue()) {
                if (!c.installed.contains(e.id())) continue;
                homes.computeIfAbsent(e.id(), k -> new ArrayList<>()).add(zt.getKey());
                traits.computeIfAbsent(e.id(), k -> new ArrayList<>()).add(new double[]{e.wet(), e.high(), e.coast()});
            }
        }
        List<Integer> conts = new ArrayList<>();
        for (int k = 1; k <= maxLab; k++) if (count[k] * c.cellKm2 >= 10) conts.add(k);
        int top = Math.max(1, (int) (25 / c.cellKm2));
        Map<String, Set<Integer>> allowed = new HashMap<>();
        for (Map.Entry<String, List<Byte>> h : homes.entrySet()) {
            String bid = h.getKey(), t = Ecology.tier(bid);
            if (t.equals("fabric")) continue;
            List<double[]> fits = new ArrayList<>();
            for (int k : conts) {
                double best = Double.NEGATIVE_INFINITY;
                for (int z = 0; z < h.getValue().size(); z++) {
                    int[] pts = c.cells.get(((long) k << 8) | (h.getValue().get(z) & 0xFF));
                    int nc = pts == null ? 0 : pts.length;
                    if (nc * c.cellKm2 < (t.equals("unique") ? GRAND_MIN_KM2 : 6)) continue;
                    double[] tr = traits.get(bid).get(z);
                    double[] s = new double[nc];
                    for (int p = 0; p < nc; p++) {
                        int i = pts[p];
                        s[p] = c.fWet[i] * tr[0] + c.fHigh[i] * tr[1] + c.fCoast[i] * tr[2];
                    }
                    Arrays.sort(s);
                    int m = Math.min(top, nc);
                    double sum = 0;
                    for (int p = nc - 1; p >= nc - m; p--) sum += s[p];
                    best = Math.max(best, sum / m + 0.15 * Math.min(1.0, nc * c.cellKm2 / 40));
                }
                if (best != Double.NEGATIVE_INFINITY) {
                    double nudge = 0.05 * u01(ClimateModel.mix64(c.seed ^ (k * G1) ^ (long) bid.hashCode()));
                    fits.add(new double[]{best + nudge, k});
                }
            }
            if (fits.isEmpty()) continue;
            fits.sort(Comparator.<double[]>comparingDouble(r -> r[0]).thenComparingDouble(r -> r[1]).reversed());
            int n = t.equals("unique") ? 1 : t.equals("rare") ? Math.min(2, fits.size())
                    : Math.max(1, (int) Math.rint(REGIONAL_SHARE * fits.size()));
            List<Integer> chosen = new ArrayList<>();
            for (int i = 0; i < n; i++) chosen.add((int) fits.get(i)[1]);
            if (bid.equals(c.sig) && c.spawnFirst > 0) {
                List<Integer> ch = new ArrayList<>();
                ch.add(c.spawnFirst);
                if (!t.equals("unique")) {
                    List<Integer> rest = new ArrayList<>();
                    for (int k : chosen) if (!c.spawnK[k]) rest.add(k);
                    ch.addAll(rest.subList(0, Math.max(0, Math.min(rest.size(), n - 1))));
                }
                chosen = ch;
            }
            allowed.put(bid, new LinkedHashSet<>(chosen));
        }
        return allowed;
    }

    // ---- 3. regions ------------------------------------------------------------------------------

    /** Regions next to each other within the zone (4-neighbours), ascending. */
    static int[][] adjacency(int[] pts, int[] lbl, int m, int n) {
        Map<Integer, Integer> at = new HashMap<>();
        for (int p = 0; p < pts.length; p++) at.put(pts[p], lbl[p]);
        List<TreeSet<Integer>> adj = new ArrayList<>();
        for (int r = 0; r < m; r++) adj.add(new TreeSet<>());
        for (int p = 0; p < pts.length; p++) {
            int i = pts[p], a = lbl[p];
            Integer right = (i % n) < n - 1 ? at.get(i + 1) : null, down = at.get(i + n);
            for (Integer b : new Integer[]{right, down}) {
                if (b != null && b != a) {
                    adj.get(a).add(b);
                    adj.get(b).add(a);
                }
            }
        }
        int[][] out = new int[m][];
        for (int r = 0; r < m; r++) out[r] = adj.get(r).stream().mapToInt(Integer::intValue).toArray();
        return out;
    }

    /**
     * Greedy region-biome matching. Non-fabric biomes take one region each (a unique one may take
     * neighbouring regions up to {@link #GRAND_KM2}: one large place); fabric biomes may repeat when
     * regions outnumber biomes, preferably not side by side. A dense forest beside open ground of
     * another climate costs more, a neighbour of the same family a little less.
     */
    static String[] assign(List<ZoneTables.Entry> entries, double[][] feats, double[] sizes, int[][] adj,
                           Map<String, Integer> used, Set<String> contBiomes, Set<String> must) {
        int n = feats.length, E = entries.size();
        int wmax = 0;
        for (ZoneTables.Entry e : entries) wmax = Math.max(wmax, e.weight());
        double[][] base = new double[n][E];
        for (int j = 0; j < E; j++) {
            ZoneTables.Entry e = entries.get(j);
            for (int i = 0; i < n; i++) {
                double fit = feats[i][0] * e.wet() + feats[i][1] * e.high() + feats[i][2] * e.coast();
                base[i][j] = -(fit + 0.4 * e.weight() / wmax) + 0.8 * used.getOrDefault(e.id(), 0);
                if (contBiomes.contains(e.id())) base[i][j] += 3.0;
                // a unique biome outranks the rare ones: in a small zone (the one redwood coast holds two
                // or three regions) the rare companions become its pockets instead
                if (must.contains(e.id())) base[i][j] -= Ecology.tier(e.id()).equals("unique") ? 8.0 : 4.0;
            }
        }
        String[] choice = new String[n];
        Map<String, Integer> taken = new HashMap<>();
        Map<String, Double> grand = new HashMap<>();
        int left = n;
        while (left > 0) {
            double best = Double.POSITIVE_INFINITY;
            int bi = -1, bj = -1;
            for (int i = 0; i < n; i++) {
                if (choice[i] != null) continue;
                for (int j = 0; j < E; j++) {
                    String bid = entries.get(j).id();
                    double cst = base[i][j];
                    String t = Ecology.tier(bid);
                    if (taken.containsKey(bid)) {
                        if (t.equals("unique")) {
                            if (grand.getOrDefault(bid, 0.0) + sizes[i] > GRAND_KM2 || !nextTo(choice, adj[i], bid)) continue;
                            // growing never takes the last regions a waiting rare biome needs (sakura grove
                            // swallowed whole highland zones, leaving cherry grove in 2 worlds of 26)
                            int waiting = 0;
                            for (String mb : must) {
                                if (!taken.containsKey(mb) && Ecology.tier(mb).equals("rare") && entries.stream().anyMatch(e -> e.id().equals(mb))) waiting++;
                            }
                            if (waiting > 0 && left <= waiting) continue;
                            cst -= 1.0;
                        } else if (!t.equals("fabric") && taken.size() < E) {
                            continue;
                        } else {
                            cst += 1.5 * taken.get(bid);
                            if (nextTo(choice, adj[i], bid)) cst += 2.0;
                        }
                    }
                    for (int q : adj[i]) {
                        String other = choice[q];
                        if (other == null) continue;
                        if (!Ecology.family(other).equals(Ecology.family(bid))
                                && Math.abs(Ecology.openness(other) - Ecology.openness(bid)) > 1) cst += 1.2;
                        else if (Ecology.family(other).equals(Ecology.family(bid))) cst -= 0.2;
                    }
                    if (cst < best) {
                        best = cst;
                        bi = i;
                        bj = j;
                    }
                }
            }
            if (bi < 0) {
                // everything blocked: the cheapest repeat
                for (int i = 0; i < n; i++) {
                    if (choice[i] == null) {
                        bi = i;
                        break;
                    }
                }
                bj = 0;
                for (int j = 1; j < E; j++) if (base[bi][j] < base[bi][bj]) bj = j;
            }
            String bid = entries.get(bj).id();
            choice[bi] = bid;
            taken.merge(bid, 1, Integer::sum);
            grand.merge(bid, sizes[bi], Double::sum);
            left--;
        }
        return choice;
    }

    private static boolean nextTo(String[] choice, int[] adj, String bid) {
        for (int q : adj) if (bid.equals(choice[q])) return true;
        return false;
    }

    /** Each value's place among the values, -1 (lowest) .. 1 (highest); 0 when there is one. */
    static double[] rank(double[] v) {
        int m = v.length;
        double[] out = new double[m];
        if (m == 1) return out;
        Integer[] idx = new Integer[m];
        for (int i = 0; i < m; i++) idx[i] = i;
        Arrays.sort(idx, (a, b) -> Double.compare(v[a], v[b]));
        for (int r = 0; r < m; r++) out[idx[r]] = r / (double) (m - 1) * 2 - 1;
        return out;
    }

    /**
     * Deterministic k-means on cell coordinates (the prototype's cluster): farthest-point start,
     * ten Lloyd steps; labels renumbered 0..m-1 without the empty clusters.
     */
    static int[] cluster(int[] pts, int n, int want) {
        int P = pts.length;
        int[] lbl = new int[P];
        if (want <= 1 || P <= want) return lbl;
        double[] pz = new double[P], px = new double[P];
        double mz = 0, mx = 0;
        for (int p = 0; p < P; p++) {
            pz[p] = pts[p] / n;
            px[p] = pts[p] % n;
            mz += pz[p];
            mx += px[p];
        }
        mz /= P;
        mx /= P;
        int first = 0;
        double bd = -1;
        for (int p = 0; p < P; p++) {
            double d = (pz[p] - mz) * (pz[p] - mz) + (px[p] - mx) * (px[p] - mx);
            if (d > bd) {
                bd = d;
                first = p;
            }
        }
        double[] cz = new double[want], cx = new double[want];
        cz[0] = pz[first];
        cx[0] = px[first];
        double[] dmin = new double[P];
        for (int p = 0; p < P; p++) dmin[p] = (pz[p] - cz[0]) * (pz[p] - cz[0]) + (px[p] - cx[0]) * (px[p] - cx[0]);
        for (int s = 1; s < want; s++) {
            int far = 0;
            for (int p = 1; p < P; p++) if (dmin[p] > dmin[far]) far = p;
            cz[s] = pz[far];
            cx[s] = px[far];
            for (int p = 0; p < P; p++) {
                dmin[p] = Math.min(dmin[p], (pz[p] - cz[s]) * (pz[p] - cz[s]) + (px[p] - cx[s]) * (px[p] - cx[s]));
            }
        }
        for (int it = 0; it <= 10; it++) {
            for (int p = 0; p < P; p++) {
                int best = 0;
                double b = Double.MAX_VALUE;
                for (int s = 0; s < want; s++) {
                    double d = (pz[p] - cz[s]) * (pz[p] - cz[s]) + (px[p] - cx[s]) * (px[p] - cx[s]);
                    if (d < b) {
                        b = d;
                        best = s;
                    }
                }
                lbl[p] = best;
            }
            if (it == 10) break;
            double[] sz = new double[want], sx = new double[want];
            int[] cnt = new int[want];
            for (int p = 0; p < P; p++) {
                sz[lbl[p]] += pz[p];
                sx[lbl[p]] += px[p];
                cnt[lbl[p]]++;
            }
            for (int s = 0; s < want; s++) {
                if (cnt[s] > 0) {
                    cz[s] = sz[s] / cnt[s];
                    cx[s] = sx[s] / cnt[s];
                }
            }
        }
        int[] remap = new int[want];
        Arrays.fill(remap, -1);
        boolean[] seen = new boolean[want];
        for (int l : lbl) seen[l] = true;
        int next = 0;
        for (int s = 0; s < want; s++) if (seen[s]) remap[s] = next++;
        for (int p = 0; p < P; p++) lbl[p] = remap[lbl[p]];
        return lbl;
    }

    // ---- 4. pockets ------------------------------------------------------------------------------

    /** Per cell, a score for each kind of place (higher suits it better). */
    static Map<String, double[]> whereScores(Ctx c) {
        int n = c.n, N = c.N;
        double[] local = Grid.gaussian(c.rel, n, 3.0);
        double[] highNear = new double[N];
        for (int z = 0; z < n; z++) {
            for (int x = 0; x < n; x++) {
                double m = Double.NEGATIVE_INFINITY;
                for (int dz = -4; dz <= 4; dz++)
                    for (int dx = -4; dx <= 4; dx++) m = Math.max(m, c.rel[Grid.clamp(z + dz, n) * n + Grid.clamp(x + dx, n)]);
                highNear[z * n + x] = m;
            }
        }
        boolean[] notLake = new boolean[N];
        boolean anyLake = false;
        for (int i = 0; i < N; i++) {
            boolean lake = c.land[i] && c.rel[i] <= 0;
            notLake[i] = !lake;
            anyLake |= lake;
        }
        double[] seaD = Grid.distance(c.land, n);
        double[] lakeD = anyLake ? Grid.distance(notLake, n) : null;
        double[] valley = new double[N], ridge = new double[N], foot = new double[N], wet = new double[N], dry = new double[N],
                lake = new double[N], shore = new double[N];
        for (int i = 0; i < N; i++) {
            double r = c.rel[i];
            valley[i] = local[i] - r;
            ridge[i] = r - local[i];
            foot[i] = (r < 0.6 * highNear[i] ? highNear[i] - r : 0.0) * (r > 8 ? 1 : 0);
            wet[i] = c.wet[i];
            dry[i] = -c.wet[i];
            double ld = lakeD == null ? 1e9 : lakeD[i];
            lake[i] = ld <= 3 ? -ld : -1e9;
            shore[i] = seaD[i] <= 3 ? -seaD[i] : -1e9;
        }
        Map<String, double[]> s = new HashMap<>();
        s.put("valley", valley);
        s.put("ridge", ridge);
        s.put("foothill", foot);
        s.put("wet", wet);
        s.put("dry", dry);
        s.put("lake", lake);
        s.put("shore", shore);
        return s;
    }

    /**
     * A few pockets of a companion biome in every region of {@link #MIN_REGION_KM2} or more (one per
     * {@link #PER_KM2}, at most {@link #MAX_POCKETS}, 0.8 to 3 km2 each, kept apart), where the land suits
     * them. A unique or rare pocket stays only on its allotted continents; one that lives only in pockets
     * takes the first continents its pockets land on (one for unique, two for rare). Writes {@code ids}.
     */
    static int pockets(Ctx c, int[] reg, List<String> regionBiome, Map<String, Set<Integer>> allowed, String[] ids) {
        int n = c.n, N = c.N;
        Map<String, double[]> S = whereScores(c);
        List<List<Integer>> cellsOf = new ArrayList<>();
        for (int r = 0; r < regionBiome.size(); r++) cellsOf.add(new ArrayList<>());
        for (int i = 0; i < N; i++) if (reg[i] >= 0) cellsOf.get(reg[i]).add(i);
        int[] accent = new int[N];
        Arrays.fill(accent, -1);
        List<String> accentOf = new ArrayList<>();
        List<int[]> accentCells = new ArrayList<>();
        boolean[] free = new boolean[N];
        double[] sc = new double[N];
        for (int rid = 0; rid < regionBiome.size(); rid++) {
            List<Ecology.Pocket> opts = new ArrayList<>();
            for (Ecology.Pocket p : Ecology.ACCENTS.getOrDefault(regionBiome.get(rid), List.of())) {
                if (c.installed.contains(p.biome())) opts.add(p);
            }
            List<Integer> cells = cellsOf.get(rid);
            double area = cells.size() * c.cellKm2;
            if (opts.isEmpty() || area < MIN_REGION_KM2) continue;
            int np = (int) Math.min(MAX_POCKETS, Math.rint(area / PER_KM2));
            for (int i : cells) free[i] = true;
            for (int p = 0; p < np; p++) {
                Ecology.Pocket opt = opts.get(p % opts.size());
                long ph = ClimateModel.mix64(c.seed ^ (rid * G1) ^ ((p + 1) * G2));
                double[] where = S.get(opt.where());
                int seedCell = -1;
                double best = Double.NEGATIVE_INFINITY, lo = Double.POSITIVE_INFINITY;
                for (int i : cells) {
                    if (!free[i]) continue;
                    double noise = u01(ClimateModel.mix64(ph + i));
                    sc[i] = where == null ? noise : where[i] + noise * 1e-3;
                    if (sc[i] > best) {
                        best = sc[i];
                        seedCell = i;
                    }
                    lo = Math.min(lo, sc[i]);
                }
                if (seedCell < 0 || best <= -1e8) continue;
                boolean open = OPEN_POCKETS.contains(opt.biome());
                double loKm2 = open ? OPEN_POCKET_MIN_KM2 : POCKET_MIN_KM2, hiKm2 = open ? OPEN_POCKET_MAX_KM2 : POCKET_MAX_KM2;
                int target = Math.max(2, (int) Math.rint((loKm2 + (hiKm2 - loKm2) * u01(ClimateModel.mix64(ph ^ 0x5A17))) / c.cellKm2));
                int[] pocket = grow(seedCell, free, sc, target, best - lo + 1e-9, n);
                int aid = accentOf.size();
                accentOf.add(opt.biome());
                accentCells.add(pocket);
                for (int i : pocket) accent[i] = aid;
                // keep pockets apart
                for (int i : pocket) {
                    int z = i / n, x = i % n;
                    for (int dz = -GAP; dz <= GAP; dz++) {
                        for (int dx = -GAP + Math.abs(dz); dx <= GAP - Math.abs(dz); dx++) {
                            int zz = z + dz, xx = x + dx;
                            if (zz >= 0 && xx >= 0 && zz < n && xx < n) free[zz * n + xx] = false;
                        }
                    }
                }
            }
            for (int i : cells) free[i] = false;
        }
        // pockets keep the rarity
        Map<String, Set<Integer>> granted = new HashMap<>();
        int kept = 0;
        for (int aid = 0; aid < accentOf.size(); aid++) {
            String b = accentOf.get(aid), t = Ecology.tier(b);
            int[] pc = accentCells.get(aid);
            if (t.equals("unique") || t.equals("rare")) {
                Map<Integer, Integer> votes = new HashMap<>();
                for (int i : pc) votes.merge(c.lab[i], 1, Integer::sum);
                int kk = 0, bv = -1;
                for (Map.Entry<Integer, Integer> v : new java.util.TreeMap<>(votes).entrySet()) {
                    if (v.getValue() > bv) {
                        bv = v.getValue();
                        kk = v.getKey();
                    }
                }
                boolean ok;
                if (!allowed.containsKey(b)) {
                    Set<Integer> gr = granted.computeIfAbsent(b, x -> new HashSet<>());
                    if (!gr.contains(kk) && gr.size() < (t.equals("unique") ? 1 : 2)) gr.add(kk);
                    ok = gr.contains(kk);
                } else {
                    ok = allowed.get(b).contains(kk);
                }
                if (!ok) continue;
            }
            for (int i : pc) ids[i] = b;
            kept++;
        }
        return kept;
    }

    /** Grow from the seed over free cells, best-scoring neighbour first, kept compact. */
    static int[] grow(int seed, boolean[] free, double[] score, int target, double span, int n) {
        int z0 = seed / n, x0 = seed % n;
        PriorityQueue<double[]> heap = new PriorityQueue<>((a, b) -> {
            int c = Double.compare(a[0], b[0]);
            if (c != 0) return c;
            c = Double.compare(a[1], b[1]);
            return c != 0 ? c : Double.compare(a[2], b[2]);
        });
        heap.add(new double[]{0.0, z0, x0});
        Set<Integer> seen = new HashSet<>();
        seen.add(seed);
        List<Integer> out = new ArrayList<>();
        int[][] dirs = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
        while (!heap.isEmpty() && out.size() < target) {
            double[] h = heap.poll();
            int z = (int) h[1], x = (int) h[2];
            out.add(z * n + x);
            for (int[] d : dirs) {
                int zz = z + d[0], xx = x + d[1];
                if (zz < 0 || xx < 0 || zz >= n || xx >= n) continue;
                int j = zz * n + xx;
                if (!free[j] || !seen.add(j)) continue;
                double dist = Math.sqrt((double) (zz - z0) * (zz - z0) + (double) (xx - x0) * (xx - x0));
                heap.add(new double[]{-(score[j] / span) + 0.35 * dist, zz, xx});
            }
        }
        return out.stream().mapToInt(Integer::intValue).toArray();
    }

    // ---- 5. ecotones -----------------------------------------------------------------------------

    /**
     * Thin the forest edge where a dense biome meets open ground of another climate (openness two
     * steps or more apart): one cell of an in-between biome on the denser side. Small rare patches
     * (pockets under 2 km2) keep their edge, or the bridge can erase them whole (cherry pockets at the
     * rim of the sakura valley, 2026-12-06).
     */
    static String[] ecotones(Ctx c, String[] ids) {
        int n = c.n, N = c.N;
        boolean[] small = new boolean[N];
        Set<String> present = new TreeSet<>();
        for (String s : ids) if (!s.isEmpty()) present.add(s);
        for (String b : present) {
            if (!Ecology.tier(b).equals("rare")) continue;
            boolean[] m = new boolean[N];
            for (int i = 0; i < N; i++) m[i] = ids[i].equals(b);
            int[] lb = Grid.label(m, n);
            int mx = 0;
            for (int l : lb) mx = Math.max(mx, l);
            int[] sz = new int[mx + 1];
            for (int l : lb) sz[l]++;
            for (int i = 0; i < N; i++) if (lb[i] > 0 && sz[lb[i]] < 8) small[i] = true;
        }
        String[] out = ids.clone();
        Map<String, String> cache = new HashMap<>();
        int[][] dirs = {{0, 1}, {0, -1}, {1, 0}, {-1, 0}};
        for (int i = 0; i < N; i++) {
            String a = ids[i];
            if (a.isEmpty() || small[i]) continue;
            int z = i / n, x = i % n;
            for (int[] d : dirs) {
                int zz = z + d[0], xx = x + d[1];
                if (zz < 0 || xx < 0 || zz >= n || xx >= n) continue;
                String b = ids[zz * n + xx];
                if (b.isEmpty() || b.equals(a)) continue;
                if (Ecology.family(a).equals(Ecology.family(b)) || Ecology.openness(b) - Ecology.openness(a) < 2) continue;
                String key = a + "|" + b;
                String br = cache.computeIfAbsent(key, k -> {
                    String v = bridge(a, b, c.installed);
                    return v == null ? "" : v;
                });
                if (!br.isEmpty()) out[i] = br;
            }
        }
        return out;
    }

    /**
     * A biome between a dense one and an open one: openness strictly in between, from the dense side's
     * family first, then the open side's, then a neighbouring climate's; failing that, the dense
     * family's most open member (sparse jungle between jungle and savanna). Common biomes only.
     */
    static String bridge(String dense, String open, Set<String> installed) {
        int lo = Ecology.openness(dense), hi = Ecology.openness(open);
        List<String> order = new ArrayList<>();
        order.add(Ecology.family(dense));
        order.add(Ecology.family(open));
        order.addAll(Ecology.NEAR.getOrDefault(Ecology.family(dense), List.of()));
        order.addAll(Ecology.NEAR.getOrDefault(Ecology.family(open), List.of()));
        for (String fam : new LinkedHashSet<>(order)) {
            String best = null;
            int bk = Integer.MAX_VALUE;
            for (Map.Entry<String, Ecology.Look> e : Ecology.LOOK.entrySet()) {
                Ecology.Look v = e.getValue();
                if (!v.family().equals(fam) || v.open() <= lo || v.open() >= hi || !edgeOk(e.getKey(), v, installed)) continue;
                int k = Math.abs(v.open() - (lo + 1));
                if (k < bk || (k == bk && e.getKey().compareTo(best) < 0)) {
                    bk = k;
                    best = e.getKey();
                }
            }
            if (best != null) return best;
        }
        String best = null;
        int bo = -1;
        String fam = Ecology.family(dense);
        for (Map.Entry<String, Ecology.Look> e : Ecology.LOOK.entrySet()) {
            Ecology.Look v = e.getValue();
            if (!v.family().equals(fam) || v.open() <= lo || v.open() > hi || !edgeOk(e.getKey(), v, installed)) continue;
            if (v.open() > bo || (v.open() == bo && e.getKey().compareTo(best) < 0)) {
                bo = v.open();
                best = e.getKey();
            }
        }
        return best;
    }

    private static boolean edgeOk(String b, Ecology.Look v, Set<String> installed) {
        String t = Ecology.tier(b);
        return !v.wetland() && (t.equals("fabric") || t.equals("regional")) && !Ecology.NOT_EDGE.contains(b) && installed.contains(b);
    }
}
