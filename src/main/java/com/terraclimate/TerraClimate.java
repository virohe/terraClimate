package com.terraclimate;

import com.mojang.logging.LogUtils;
import com.terraclimate.climate.ClimateAudit;
import com.terraclimate.climate.ClimateModel;
import com.terraclimate.climate.ClimateProvider;
import com.terraclimate.climate.ClimateStore;
import com.terraclimate.climate.Regions;
import com.terracontinental.api.ClimateHook;
import com.terracontinental.plan.LoadingStatus;
import com.terracontinental.plan.WorldPlan;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.levelgen.DensityFunction;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.level.LevelEvent;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import net.neoforged.neoforge.event.server.ServerStoppedEvent;
import org.slf4j.Logger;

import java.util.stream.IntStream;

/**
 * Terra Climate: climate from Terra Continental's geography (DESIGN.md). When the overworld
 * loads, the climate grid is computed from TC's ground estimate (never from biomes) and handed
 * to TC's climate hook, which then feeds biome selection.
 */
@Mod(TerraClimate.MOD_ID)
public final class TerraClimate {
    public static final String MOD_ID = "terra_climate";
    private static final Logger LOGGER = LogUtils.getLogger();

    /** World radius the grid covers (TC's border radius) and its cell size, as in the prototype. */
    public static final int RADIUS = 150_000;
    public static final int STEP = 512;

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
            int n = 2 * (RADIUS / STEP) + 1;
            int origin = -(RADIUS / STEP) * STEP;
            LoadingStatus.message("Measuring the land for the climate");
            // The loading screen draws each step as it works (TI-106): the land as it's measured,
            // the moist air carried in off the sea, the rain, the warmth, the zones, the biomes.
            paintN = n;
            paintOrigin = origin;
            stageStarted = false;
            painting = true;
            double[] h = sampleGround(WorldPlan.groundFunction(level), n, origin);
            painting = false;
            LoadingStatus.prepProgress(0.92f);
            long t1 = System.nanoTime();
            LoadingStatus.message("Working out the climate: wind, rain and rain shadow");
            model.watcher = new LoadingPictures(n, origin);
            try {
                grid = model.run(h, n, STEP, origin, origin, seed);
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

    /**
     * TC's ground estimate on the grid. Evaluating it costs about a tenth of a millisecond, and land
     * is about 2% of the world, so the open sea is read at twice the spacing: every other cell first,
     * then the cells in between only near ground within 150 blocks of sea level (shelves and land);
     * deep sea in between is interpolated. The first version sampled every cell: 33 s on the rig.
     */
    static double[] sampleGround(DensityFunction ground, int n, int origin) {
        double[] h = new double[n * n];
        boolean[] exact = new boolean[n * n];
        int[] coarse = IntStream.range(0, n * n).filter(i -> (i / n) % 2 == 0 && (i % n) % 2 == 0).toArray();
        IntStream.of(coarse).parallel().forEach(i -> paintGround(i, h[i] = height(ground, i, n, origin)));
        for (int i : coarse) exact[i] = true;
        if (painting) viewLand(h, coarse, n);
        boolean[] near = new boolean[n * n];
        for (int i : coarse) {
            if (h[i] < ClimateModel.SEA - 150) continue;
            int z = i / n, x = i % n;
            for (int dz = -2; dz <= 2; dz++)
                for (int dx = -2; dx <= 2; dx++) {
                    int zz = z + dz, xx = x + dx;
                    if (zz >= 0 && xx >= 0 && zz < n && xx < n) near[zz * n + xx] = true;
                }
        }
        int[] fine = IntStream.range(0, n * n).filter(i -> near[i] && !exact[i]).toArray();
        IntStream.of(fine).parallel().forEach(i -> paintGround(i, h[i] = height(ground, i, n, origin)));
        for (int i : fine) exact[i] = true;
        for (int i = 0; i < n * n; i++) {
            if (exact[i]) continue;
            int z = i / n, x = i % n;
            int z0 = z & ~1, x0 = x & ~1, z1 = Math.min(z0 + 2, n - 1), x1 = Math.min(x0 + 2, n - 1);
            double tz = z1 == z0 ? 0 : (z - z0) / (double) (z1 - z0), tx = x1 == x0 ? 0 : (x - x0) / (double) (x1 - x0);
            double a = h[z0 * n + x0] * (1 - tx) + h[z0 * n + x1] * tx;
            double b = h[z1 * n + x0] * (1 - tx) + h[z1 * n + x1] * tx;
            h[i] = a * (1 - tz) + b * tz;
            paintGround(i, h[i]);
        }
        LOGGER.info("[terra-climate] ground sampled at {} of {} cells", coarse.length + fine.length, n * n);
        return h;
    }

    /** Whether sampleGround paints the loading screen (a new world's load, not the tools). */
    private static volatile boolean painting;

    private static volatile boolean stageStarted;
    private static int paintN, paintOrigin;

    /**
     * A measured cell on the loading screen, in the map's ground colours. The picture starts with
     * the first cell, not before: the first ground reads wait for the giant peaks to be solved, and
     * starting earlier would cut the giants' picture short and show a blank one for ~40 s.
     */
    private static void paintGround(int i, double h) {
        if (!painting) return;
        if (!stageStarted) {
            synchronized (TerraClimate.class) {
                if (!stageStarted) {
                    LoadingStatus.stage("Measuring the land for the climate", paintN, paintN, paintOrigin, paintOrigin, STEP);
                    LoadingStatus.prepProgress(0.8f);
                    stageStarted = true;
                }
            }
        }
        LoadingStatus.paint(i, WorldPlan.color(h <= ClimateModel.SEA, (int) Math.round(h), ClimateModel.SEA));
    }

    /**
     * Zooms the loading screen's climate pictures onto the land the coarse pass found, with a
     * margin: at 300 km the continents are specks (TI-106 smoke test, 2026-12-12).
     */
    private static void viewLand(double[] h, int[] measured, int n) {
        // The middle 90% of the land each way: islets scattered to the grid's edge would otherwise
        // stretch the box over the whole grid.
        int[] xs = new int[measured.length], zs = new int[measured.length];
        int k = 0;
        for (int i : measured) {
            if (h[i] <= ClimateModel.SEA) continue;
            xs[k] = i % n;
            zs[k++] = i / n;
        }
        if (k < 8) return;
        java.util.Arrays.sort(xs, 0, k);
        java.util.Arrays.sort(zs, 0, k);
        int x0 = xs[k / 20], x1 = xs[k - 1 - k / 20], z0 = zs[k / 20], z1 = zs[k - 1 - k / 20];
        int size = Math.min(n, Math.max(Math.max(x1 - x0, z1 - z0) * 125 / 100, 96));
        int cx = (x0 + x1) / 2, cz = (z0 + z1) / 2;
        int vx = Math.max(0, Math.min(n - size, cx - size / 2)), vz = Math.max(0, Math.min(n - size, cz - size / 2));
        LoadingStatus.view(vx, vz, size);
    }

    private static double height(DensityFunction ground, int i, int n, int origin) {
        int x = origin + (i % n) * STEP, z = origin + (i / n) * STEP;
        return 128.0 * ground.compute(new DensityFunction.SinglePointContext(x, 0, z));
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
