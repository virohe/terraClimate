package com.terraclimate.climate;

import net.minecraft.core.Holder;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.biome.BiomeSource;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.WeakHashMap;

/**
 * Phase 3 (DESIGN.md §7.1, option B), behind the setting {@code biome_placement = "tables"}: Terra
 * Climate picks the surface land biome from its zone's table instead of leaving it to vanilla's and
 * the biome mods' selection. Oceans, rivers, beaches and shores, mountain peaks and slopes, mushroom
 * fields and cave biomes keep what the game picked. First tables: studies/phase3-zone-tables.md.
 *
 * <p>With a region size (biome_placement = regions) each zone is cut into large one-biome regions
 * per continent ({@link Regions}). Without one (the first version, "tables"), biomes are spread in patches about {@link #CELL} blocks across (a jittered lattice, the nearest
 * point's biome); the zone is read at a jittered position so zone edges wander. On the spawn
 * continent only biomes on Terra Towns' cozy list are used where the zone has any, so the hamlet
 * ring keeps its sites (cozy coast study, finding 1). A biome that isn't installed is skipped.
 */
public final class BiomeTables {

    // 320 read as salt-and-pepper on the rig biome map (seed 6703912849925116729); biomes span 500-1500 blocks.
    static final int CELL = 768;
    private static final int JITTER = 300;
    private static final int WARP = 260;

    /**
     * Ids whose path contains one of these keep the game's own pick. Not the windswept hills: the game
     * puts them on rough ground anywhere, which drew strips of them across the climate's forests and
     * plains; the region's own biome takes that ground.
     */
    private static final String[] KEEP = {"ocean", "river", "beach", "shore", "peaks", "slopes", "mushroom",
            "caves", "deep_dark", "lush_stacks", "dead_sea", "dacite", "basalt_barrera", "rainbow_beach",
            "stony"};
    /**
     * Vanilla's mountain biomes kept by exact id: matching "grove" and "meadow" by substring also kept
     * BWG's temperate grove and Coconino meadow wherever the game had picked them (first tables run).
     */
    private static final Set<String> KEEP_IDS = Set.of("minecraft:grove", "minecraft:meadow");

    private BiomeTables() {
    }

    /** Per biome source: id -> holder of every biome it can return (null when it isn't an overworld source). */
    private static final Map<BiomeSource, Map<String, Holder<Biome>>> HOLDERS = new WeakHashMap<>();

    private static Map<String, Holder<Biome>> holders(BiomeSource source) {
        synchronized (HOLDERS) {
            return HOLDERS.computeIfAbsent(source, s -> {
                Map<String, Holder<Biome>> m = new HashMap<>();
                for (Holder<Biome> h : s.possibleBiomes()) h.unwrapKey().ifPresent(k -> m.put(k.location().toString(), h));
                return m.containsKey("minecraft:plains") ? m : Map.of();
            });
        }
    }

    private static final Map<Holder<Biome>, Boolean> KEEPS = new java.util.concurrent.ConcurrentHashMap<>();

    private static boolean keep(Holder<Biome> b) {
        return KEEPS.computeIfAbsent(b, h -> {
            String full = h.unwrapKey().map(k -> k.location().toString()).orElse("minecraft:ocean");
            if (KEEP_IDS.contains(full)) return true;
            String id = full.substring(full.indexOf(':') + 1);
            for (String k : KEEP) if (id.contains(k)) return true;
            return false;
        });
    }

    /** The biome at block (x, z): the zone's pick, or {@code original} where the game's pick stands. */
    public static Holder<Biome> pick(BiomeSource source, Holder<Biome> original, int x, int z, ClimateProvider p) {
        if (keep(original) && !strayRiver(original, x, z, p)) return original;
        Map<String, Holder<Biome>> hs = holders(source);
        if (hs.isEmpty()) return original;
        int jx = x + (int) (JITTER * p.noise(x, z, 0x51F1, 700)), jz = z + (int) (JITTER * p.noise(x, z, 0x51F2, 700));
        if (p.regions != null) {
            int r = p.regionAt(jx, jz);
            Holder<Biome> h = r < 0 ? null : hs.get(p.regions.biome.get(r));
            return h != null ? h : original;
        }
        byte zone = p.zoneAt(jx, jz);
        List<ZoneTables.Entry> table = ZoneTables.TABLES.get(zone);
        if (table == null) return original;
        boolean cozyOnly = p.onSpawnContinent(jx, jz) && table.stream().anyMatch(ZoneTables.Entry::cozy);
        int total = 0;
        for (ZoneTables.Entry e : table) if ((!cozyOnly || e.cozy()) && hs.containsKey(e.id())) total += e.weight();
        if (total == 0) return original;
        // Warped, so patch edges wave instead of running as the lattice's straight cell walls
        // (rig biome map at CELL 768, seed 6703912849925116729).
        int wx = x + (int) (WARP * p.noise(x, z, 0x3A11, 500)), wz = z + (int) (WARP * p.noise(x, z, 0x3A12, 500));
        long cell = nearestCell(wx, wz, p.patchSeed());
        int r = (int) Math.floorMod(cell, (long) total);
        for (ZoneTables.Entry e : table) {
            if ((cozyOnly && !e.cozy()) || !hs.containsKey(e.id())) continue;
            r -= e.weight();
            if (r < 0) return hs.get(e.id());
        }
        return original;
    }

    /**
     * The game's river biome on ground well above the sea: its river noise without a river under it,
     * which read as a bare clearing in the forest (playtest 2026-12-06). Real rivers lie at sea level.
     */
    private static boolean strayRiver(Holder<Biome> b, int x, int z, ClimateProvider p) {
        var ground = p.ground;
        if (ground == null || !b.is(net.minecraft.tags.BiomeTags.IS_RIVER)) return false;
        double h = 128.0 * ground.compute(new net.minecraft.world.level.levelgen.DensityFunction.SinglePointContext(x, 0, z));
        return h > p.sea + 3;
    }

    /** Hash of the nearest point of a jittered CELL lattice: one value per patch. */
    private static long nearestCell(int x, int z, long seed) {
        int cx = Math.floorDiv(x, CELL), cz = Math.floorDiv(z, CELL);
        long best = 0;
        double bd = Double.MAX_VALUE;
        for (int dz = -1; dz <= 1; dz++) {
            for (int dx = -1; dx <= 1; dx++) {
                long h = ClimateModel.mix64(((cx + dx) * 0x9E3779B97F4A7C15L) ^ ((cz + dz) * 0xC2B2AE3D27D4EB4FL) ^ seed);
                double px = (cx + dx + ((h & 0xFFFF) / 65536.0)) * CELL, pz = (cz + dz + (((h >>> 16) & 0xFFFF) / 65536.0)) * CELL;
                double d = (px - x) * (px - x) + (pz - z) * (pz - z);
                if (d < bd) {
                    bd = d;
                    best = h >>> 32;
                }
            }
        }
        return best;
    }

    static Set<Byte> zones() {
        return ZoneTables.TABLES.keySet();
    }
}
