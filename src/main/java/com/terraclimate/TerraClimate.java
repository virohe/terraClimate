package com.terraclimate;

import com.mojang.logging.LogUtils;
import com.terraclimate.climate.ClimateAudit;
import com.terraclimate.climate.ClimateModel;
import com.terraclimate.climate.ClimateProvider;
import com.terraclimate.climate.ClimateStore;
import com.terraclimate.climate.Regions;
import com.terracontinental.api.ClimateHook;
import com.terracontinental.plan.LoadingStatus;
import com.terracontinental.plan.WaterMap;
import com.terracontinental.plan.WorldPlan;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.level.LevelEvent;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import net.neoforged.neoforge.event.server.ServerStoppedEvent;
import org.slf4j.Logger;


/**
 * Terra Climate: climate from Terra Continental's geography (DESIGN.md). When the overworld
 * loads, the climate grid is computed from TC's water map (its ground estimate and lakes, never
 * biomes) and handed to TC's climate hook, which then feeds biome selection.
 */
@Mod(TerraClimate.MOD_ID)
public final class TerraClimate {
    public static final String MOD_ID = "terra_climate";
    private static final Logger LOGGER = LogUtils.getLogger();

    /** World radius the grid covers and its cell size: Terra Continental's water map, which it is built on. */
    public static final int RADIUS = WaterMap.RADIUS;
    public static final int STEP = WaterMap.STEP;

    private static volatile ClimateProvider active;
    /** The zone tables' provider (null unless biome_placement = tables): read by BiomeSourceMixin. */
    public static volatile ClimateProvider tables;

    public TerraClimate(IEventBus modEventBus, net.neoforged.fml.ModContainer container) {
        com.terraclimate.variety.VarietyRegistry.register(modEventBus);
        container.registerConfig(net.neoforged.fml.config.ModConfig.Type.COMMON, TerraClimateConfig.SPEC);
        NeoForge.EVENT_BUS.addListener(TerraClimate::onLevelLoad);
        NeoForge.EVENT_BUS.addListener(TerraClimateCommand::register);
        NeoForge.EVENT_BUS.addListener(TerraClimate::onServerStarted);
        NeoForge.EVENT_BUS.addListener(TerraClimate::onServerStopped);
    }

    public static ClimateProvider active() {
        return active;
    }

    private static void onLevelLoad(LevelEvent.Load event) {
        if (!(event.getLevel() instanceof ServerLevel level) || level.dimension() != Level.OVERWORLD) return;
        if (WorldPlan.get(level) == null) {
            LOGGER.warn("[terra-climate] the overworld does not use Terra Continental's terrain; climate left to the world");
            ClimateHook.set(null, 0);
            return;
        }
        long t0 = System.nanoTime();
        long seed = level.getSeed();
        ClimateModel model = TerraClimateConfig.model();
        ClimateModel.Result grid = ClimateStore.read(level.getServer(), seed);
        boolean fresh = grid == null;
        if (grid != null) {
            LOGGER.info("[terra-climate] climate grid read from the world in {} ms; spawn climate {}, biome placement {}",
                    (System.nanoTime() - t0) / 1_000_000L, grid.spawnClimate.name().toLowerCase(), grid.tables ? (grid.regionKm2 > 0 ? "regions " + grid.regionKm2 + " km2" : "tables") : "vanilla");
        } else {
            // The ground and its lakes come from Terra Continental's water map, which the biomes use
            // too, so the climate counts as land exactly the lakes that get land biomes.
            WaterMap water = WaterMap.get(level);
            int n = water.n;
            int origin = water.origin;
            double[] h = water.heights();
            boolean[] lakes = new boolean[n * n];
            for (int i = 0; i < lakes.length; i++) lakes[i] = water.isLake(i);
            LoadingStatus.prepProgress(0.92f);
            long t1 = System.nanoTime();
            LoadingStatus.message("Working out the climate: wind, rain and rain shadow");
            model.watcher = new LoadingPictures(n, origin);
            try {
                grid = model.run(h, lakes, n, WaterMap.STEP, origin, origin, seed);
            } finally {
                model.watcher = null;
            }
            LoadingPictures.zones(grid, n, origin);
            LoadingStatus.prepProgress(0.97f);
            grid.tables = TerraClimateConfig.tables();
            grid.regionKm2 = TerraClimateConfig.regionKm2();
            grid.report.add(0, "settings: " + TerraClimateConfig.describe());
            ClimateStore.write(level.getServer(), seed, grid);
            LOGGER.info("[terra-climate] climate grid {}x{} ({} km across): ground {} ms, model {} ms; spawn climate {}",
                    n, n, 2 * RADIUS / 1000, (t1 - t0) / 1_000_000L, (System.nanoTime() - t1) / 1_000_000L,
                    grid.spawnClimate.name().toLowerCase());
            ClimateAudit.writeGrid(level, grid);
        }
        for (String line : grid.report) LOGGER.info("[terra-climate] {}", line);
        ClimateProvider provider = new ClimateProvider(grid, model.lapsePerBlock);
        provider.ground = WorldPlan.groundFunction(level);
        provider.sea = level.getSeaLevel();
        if (grid.tables && grid.regionKm2 > 0) {
            LoadingStatus.message("Laying out the biomes");
            long t2 = System.nanoTime();
            java.util.Set<String> installed = new java.util.HashSet<>();
            level.registryAccess().registryOrThrow(net.minecraft.core.registries.Registries.BIOME).keySet()
                    .forEach(k -> installed.add(k.toString()));
            Regions regions = Regions.compute(grid, grid.regionKm2, installed, model.lapsePerBlock);
            provider.regions = regions;
            if (fresh) LoadingPictures.biomes(grid, regions);
            LOGGER.info("[terra-climate] biome layout in {} ms", (System.nanoTime() - t2) / 1_000_000L);
            for (String line : regions.report) LOGGER.info("[terra-climate] {}", line);
        }
        LoadingStatus.message(null);
        if (fresh) {
            LoadingStatus.prepProgress(1f);
            LoadingStatus.stagesDone();
        }
        active = provider;
        tables = grid.tables ? provider : null;
        ClimateHook.set(provider, seed);
    }

    private static void onServerStarted(ServerStartedEvent event) {
        com.terraclimate.climate.ClimateTagCheck.run(event.getServer());
        if (Boolean.getBoolean("terraclimate.audit") && active != null) {
            ClimateAudit.biomes(event.getServer().overworld(), active);
        }
    }

    private static void onServerStopped(ServerStoppedEvent event) {
        active = null;
        tables = null;
        ClimateHook.set(null, 0);
    }
}
