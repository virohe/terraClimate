package com.terraclimate.climate;

import com.mojang.logging.LogUtils;
import net.minecraft.core.Holder;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.tags.TagKey;
import net.minecraft.world.level.biome.Biome;
import org.slf4j.Logger;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Checks at server start that each climate family's biomes carry the climate tags Terra Climate
 * gives them. The tags matter beyond worldgen: Cobblemon's {@code is_cold} spawns read
 * {@code c:is_cold}, which BWG fills from {@code biomeswevegone:climate/cold}. Our data pack edits
 * BWG's climate tags (adds, and NeoForge {@code remove} entries); this confirms the result as the
 * game loaded it. A biome that isn't installed is skipped.
 */
public final class ClimateTagCheck {
    private static final Logger LOGGER = LogUtils.getLogger();
    private static final String B = "biomeswevegone:";

    /** Family -> (members, tags each must have, tags none may have). */
    private record Family(List<String> members, List<String> must, List<String> never) {
    }

    private static final Map<String, Family> FAMILIES = Map.of(
            "cool rainforest", new Family(
                    List.of(B + "redwood_thicket", B + "forgotten_forest", B + "black_forest", B + "dacite_ridges", B + "dacite_shore"),
                    List.of("c:is_cold/overworld", "c:is_wet/overworld", "cobblemon:is_cold"),
                    List.of("c:is_hot/overworld", "c:is_temperate/overworld")),
            "temperate (dark forest pocket)", new Family(
                    List.of(B + "weeping_witch_forest"),
                    List.of("c:is_temperate/overworld"),
                    List.of("c:is_cold/overworld", "c:is_hot/overworld")));

    private ClimateTagCheck() {
    }

    /** Logs one line per family: agrees, or which biome is off which tag. Returns the problems. */
    public static List<String> run(MinecraftServer server) {
        Registry<Biome> reg = server.registryAccess().registryOrThrow(Registries.BIOME);
        List<String> problems = new ArrayList<>();
        FAMILIES.forEach((name, f) -> {
            List<String> off = new ArrayList<>();
            int present = 0;
            for (String id : f.members) {
                var holder = reg.getHolder(ResourceKey.create(Registries.BIOME, ResourceLocation.parse(id)));
                if (holder.isEmpty()) continue;
                present++;
                Holder<Biome> h = holder.get();
                for (String t : f.must) if (!h.is(tag(t))) off.add(id + " lacks " + t);
                for (String t : f.never) if (h.is(tag(t))) off.add(id + " has " + t);
            }
            if (off.isEmpty()) {
                LOGGER.info("[terra-climate] climate tags: {} agree ({} biomes)", name, present);
            } else {
                LOGGER.warn("[terra-climate] climate tags: {} disagree: {}", name, String.join("; ", off));
                problems.addAll(off);
            }
        });
        return problems;
    }

    private static TagKey<Biome> tag(String id) {
        return TagKey.create(Registries.BIOME, ResourceLocation.parse(id));
    }
}
