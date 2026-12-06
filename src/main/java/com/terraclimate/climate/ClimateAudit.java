package com.terraclimate.climate;

import com.google.gson.GsonBuilder;
import com.mojang.logging.LogUtils;
import com.terracontinental.plan.WorldPlan;
import net.minecraft.core.Holder;
import net.minecraft.core.QuartPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.biome.BiomeSource;
import net.minecraft.world.level.biome.Climate;
import net.minecraft.world.level.storage.LevelResource;
import org.slf4j.Logger;

import javax.imageio.ImageIO;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeMap;

/**
 * Evidence for tests (the realgen rig): the climate grid as a zone map, and, with
 * {@code -Dterraclimate.audit=true}, the biomes the game actually picks across the zones within
 * 64 km of spawn. Written to {@code <world>/terra_climate/}.
 */
public final class ClimateAudit {
    private static final Logger LOGGER = LogUtils.getLogger();
    /** The prototype's zone colours (prototype/climate_model.py), so its maps and these compare. */
    private static final int[] RGB = {0x284678, 0xECF4FA, 0xB0BEBA, 0x968C96, 0x34685C, 0xB07638, 0x125C3C,
            0x609E48, 0xBEB86E, 0xAAA046, 0xE2C480, 0xC6AA3C, 0x148C28, 0x60B0A0, 0xE89CC4, 0x3CEC96, 0x1EBEC8};
    private static final int REACH = 64_000;

    private ClimateAudit() {
    }

    private static Path dir(ServerLevel level) throws IOException {
        Path d = level.getServer().getWorldPath(LevelResource.ROOT).resolve("terra_climate");
        Files.createDirectories(d);
        return d;
    }

    /** zones.png (whole world, one pixel per cell) and climate.json (spawn climate, zone areas). */
    public static void writeGrid(ServerLevel level, ClimateModel.Result g) {
        try {
            Path d = dir(level);
            BufferedImage img = new BufferedImage(g.n, g.n, BufferedImage.TYPE_INT_RGB);
            double km2 = (g.step / 1000.0) * (g.step / 1000.0);
            double[] area = new double[ClimateModel.ZONES.length], reach = new double[ClimateModel.ZONES.length];
            for (int i = 0; i < g.n * g.n; i++) {
                int z = i / g.n, x = i % g.n;
                img.setRGB(x, z, RGB[g.zone[i]]);
                area[g.zone[i]] += km2;
                double bx = g.x0 + (double) x * g.step, bz = g.z0 + (double) z * g.step;
                if (Math.hypot(bx, bz) <= 60_000) reach[g.zone[i]] += km2;
            }
            ImageIO.write(img, "png", d.resolve("zones.png").toFile());
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("seed", level.getSeed());
            out.put("spawn_climate", g.spawnClimate.name().toLowerCase());
            Map<String, Long> a = new LinkedHashMap<>(), r = new LinkedHashMap<>();
            for (int z = 1; z < ClimateModel.ZONES.length; z++) {
                a.put(ClimateModel.ZONES[z], Math.round(area[z]));
                r.put(ClimateModel.ZONES[z], Math.round(reach[z]));
            }
            out.put("zones_km2", a);
            out.put("reach60_km2", r);
            out.put("harsh", g.report);
            Files.writeString(d.resolve("climate.json"), new GsonBuilder().setPrettyPrinting().create().toJson(out));
        } catch (IOException e) {
            LOGGER.warn("[terra-climate] could not write the zone map", e);
        }
    }

    /**
     * Samples the biome source at the estimated surface every 512 blocks within 64 km of spawn and
     * tallies the biome ids per climate zone (biomes.json), with a map coloured by zone where the
     * biome's own temperature agrees and red where it does not (biomes.png).
     */
    public static void biomes(ServerLevel level, ClimateProvider p) {
        long t0 = System.nanoTime();
        WorldPlan plan = WorldPlan.get(level);
        BiomeSource source = level.getChunkSource().getGenerator().getBiomeSource();
        Climate.Sampler sampler = level.getChunkSource().randomState().sampler();
        int step = 512, half = REACH / step, n = 2 * half + 1;
        BufferedImage img = new BufferedImage(n, n, BufferedImage.TYPE_INT_RGB);
        Map<String, Map<String, Integer>> perZone = new TreeMap<>();
        int land = 0, agree = 0;
        for (int iz = 0; iz < n; iz++) {
            for (int ix = 0; ix < n; ix++) {
                int x = (ix - half) * step, z = (iz - half) * step;
                byte zone = p.zoneAt(x, z);
                int y = plan == null ? 64 : Math.max(63, plan.estimateHeight(x, z));
                Holder<Biome> b = source.getNoiseBiome(QuartPos.fromBlock(x), QuartPos.fromBlock(y), QuartPos.fromBlock(z), sampler);
                String id = b.unwrapKey().map(k -> k.location().toString()).orElse("?");
                if (zone == ClimateModel.OCEAN) {
                    img.setRGB(ix, iz, RGB[0]);
                    continue;
                }
                land++;
                perZone.computeIfAbsent(ClimateModel.ZONES[zone], k -> new TreeMap<>()).merge(id, 1, Integer::sum);
                boolean ok = agrees(zone, b.value().getBaseTemperature());
                if (ok) agree++;
                img.setRGB(ix, iz, ok ? RGB[zone] : 0xFF0000);
            }
        }
        try {
            Path d = dir(level);
            ImageIO.write(img, "png", d.resolve("biomes.png").toFile());
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("land_points", land);
            out.put("temperature_agrees", agree);
            out.put("per_zone", perZone);
            Files.writeString(d.resolve("biomes.json"), new GsonBuilder().setPrettyPrinting().create().toJson(out));
        } catch (IOException e) {
            LOGGER.warn("[terra-climate] could not write the biome audit", e);
        }
        LOGGER.info("[terra-climate] biome audit: {} land points, {} with a biome temperature that fits the zone, {} ms",
                land, agree, (System.nanoTime() - t0) / 1_000_000L);
    }

    /** A loose check: frozen zones get cold biomes, hot zones warm ones, the rest in between. */
    static boolean agrees(byte zone, float t) {
        return switch (zone) {
            case ClimateModel.ICE, ClimateModel.TUNDRA -> t <= 0.15f;
            case ClimateModel.ALPINE -> true;
            case ClimateModel.BOREAL -> t <= 0.5f;
            case ClimateModel.TROPICAL, ClimateModel.SAVANNA, ClimateModel.CLOUD -> t >= 0.7f;
            case ClimateModel.ARID -> t >= 0.8f || t <= 0.35f;  // hot deserts or cold steppe-deserts
            default -> t > 0.15f;
        };
    }
}
