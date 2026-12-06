package com.terraclimate;

import com.terraclimate.climate.ClimateModel;
import net.neoforged.neoforge.common.ModConfigSpec;

import java.util.Arrays;
import java.util.List;

/**
 * terra_climate-common.toml. Read when a world's climate is first computed; a world keeps the
 * climate it was made with (ClimateStore), so changing these affects new worlds only.
 */
public final class TerraClimateConfig {
    public static final ModConfigSpec SPEC;
    public static final ModConfigSpec.ConfigValue<String> SPAWN_CLIMATE;
    public static final ModConfigSpec.ConfigValue<String> HARSH_LANDS;
    public static final ModConfigSpec.IntValue HARSH_CAP;
    public static final ModConfigSpec.DoubleValue ARID_GUARANTEE_KM2;
    public static final ModConfigSpec.ConfigValue<String> BIOME_PLACEMENT;
    public static final ModConfigSpec.DoubleValue REGION_KM2;
    public static final ModConfigSpec.BooleanValue VARIETY;

    private static final List<String> SPAWNS = List.of("roll", "temperate", "redwood", "mediterranean", "maple", "cherry");

    static {
        ModConfigSpec.Builder b = new ModConfigSpec.Builder();
        b.push("climate");
        SPAWN_CLIMATE = b.comment("The spawn continent's climate: roll (per world: temperate 64%, redwood coast, Mediterranean,",
                        "maple and cherry highland about 10% each) or one of them for every world.")
                .define("spawn_climate", "roll", v -> v instanceof String s && SPAWNS.contains(s));
        HARSH_LANDS = b.comment("Continents that come out mostly frozen or desert: 'pockets' keeps them harsh with habitable",
                        "pockets; 'fringe' also warms (or waters) their coasts first, to about 90% harsh, before the pockets.")
                .define("harsh_lands", "fringe", v -> "pockets".equals(v) || "fringe".equals(v));
        HARSH_CAP = b.comment("At most this many continents per kind (frozen, desert) stay harsh; the others are warmed or",
                        "watered to under half. The one that stays: the poleward (for desert, nearest the subtropics),",
                        "then the larger, then the more sheltered from the sea, then the one with more geothermal basins.",
                        "0 = no cap: whatever latitude gives.")
                .defineInRange("harsh_cap", 1, 0, 10);
        ARID_GUARANTEE_KM2 = b.comment("At least this much arid land within 60 km of spawn, made by a cold current drying up to",
                        "three subtropical continents there. 0 turns it off.")
                .defineInRange("arid_guarantee_km2", 25.0, 0.0, 500.0);
        BIOME_PLACEMENT = b.comment("Who picks each land biome: regions (the climate's biome layout: each zone of a continent cut",
                        "into large regions matched to the land, special biomes one of a kind in the world, small pockets",
                        "of companion biomes inside, softened forest edges); vanilla (the game's own selection, fed",
                        "Terra Climate's temperature and wetness); tables (the zone tables in small patches).",
                        "New worlds only: a world keeps the placement it was made with.")
                .define("biome_placement", "regions", v -> "vanilla".equals(v) || "tables".equals(v) || "regions".equals(v));
        REGION_KM2 = b.comment("With biome_placement = regions: about how big each region is (km2). A zone with fewer",
                        "biomes than that would need gets bigger regions instead.")
                .defineInRange("region_km2", 25.0, 2.0, 400.0);
        b.pop();
        b.push("variety");
        VARIETY = b.comment("Variety inside a biome: forests in thick stands and open glades, groves of old trees, drifts",
                        "of one flower, fallen logs. Read at server start; affects chunks generated after.")
                .define("inside_biomes", true);
        b.pop();
        SPEC = b.build();
    }

    private TerraClimateConfig() {
    }

    /** A model set up from the settings (defaults when the config is not loaded yet). */
    public static ClimateModel model() {
        ClimateModel m = new ClimateModel();
        try {
            String s = SPAWN_CLIMATE.get();
            if (!"roll".equals(s)) m.forcedSpawn = ClimateModel.SpawnClimate.valueOf(s.toUpperCase());
            m.harshTarget = "fringe".equals(HARSH_LANDS.get()) ? 0.9 : Double.NaN;
            m.harshCap = HARSH_CAP.get();
            double a = ARID_GUARANTEE_KM2.get();
            m.aridTargetKm2 = a > 0 ? a : Double.NaN;
        } catch (IllegalStateException notLoaded) {
            // defaults
        }
        return m;
    }

    /** True when variety inside biomes is on (the default, also before the config loads). */
    public static boolean variety() {
        try {
            return VARIETY.get();
        } catch (IllegalStateException e) {
            return true;
        }
    }

    /** True when the zone tables pick the land biomes (as patches or regions). */
    public static boolean tables() {
        try {
            return !"vanilla".equals(BIOME_PLACEMENT.get());
        } catch (IllegalStateException e) {
            return false;
        }
    }

    /** The region size (km2) when biome_placement = regions, else 0. */
    public static float regionKm2() {
        try {
            return "regions".equals(BIOME_PLACEMENT.get()) ? REGION_KM2.get().floatValue() : 0f;
        } catch (IllegalStateException e) {
            return 0f;
        }
    }

    static String describe() {
        try {
            return "spawn_climate=" + SPAWN_CLIMATE.get() + ", harsh_lands=" + HARSH_LANDS.get() + ", harsh_cap=" + HARSH_CAP.get()
                    + ", arid_guarantee_km2=" + ARID_GUARANTEE_KM2.get() + ", biome_placement=" + BIOME_PLACEMENT.get()
                    + ("regions".equals(BIOME_PLACEMENT.get()) ? ", region_km2=" + REGION_KM2.get() : "");
        } catch (IllegalStateException e) {
            return "defaults";
        }
    }

    static String spawnNames() {
        return Arrays.toString(ClimateModel.SpawnClimate.values());
    }
}
