package com.terraclimate;

import com.terraclimate.climate.ClimateModel;
import com.terraclimate.climate.Regions;
import com.terracontinental.plan.LoadingStatus;
import com.terracontinental.plan.MapColors;

/**
 * Terra Climate's steps on the loading screen (TI-106, the user 2026-12-12: "for determining
 * climate, show the model simulating"): the moist air as the wind march carries it in off the sea,
 * the rain and rain shadow it leaves, the warmth, the zones, then the biome layout. Colours follow
 * the prototype's climate maps (prototype/climate_maps.py).
 */
final class LoadingPictures implements ClimateModel.Watcher {
    private final int n, origin;
    private boolean marching;

    LoadingPictures(int n, int origin) {
        this.n = n;
        this.origin = origin;
    }

    @Override
    public void moisture(double[] q, boolean[] land, int it, int iters) {
        if (!marching) {
            marching = true;
            LoadingStatus.stage("Carrying moist air in from the sea", n, n, origin, origin, TerraClimate.STEP);
        }
        int[] px = new int[q.length];
        for (int i = 0; i < q.length; i++) {
            double t = Math.min(1, q[i] / 0.8);
            px[i] = land[i] ? MapColors.mix(0xFF3A3024, 0xFF4FA8FF, t) : MapColors.mix(0xFF0B1626, 0xFF1E3E66, t);
        }
        LoadingStatus.paintAll(px);
        LoadingStatus.snapshot();
    }

    @Override
    public void rain(double[] wet, boolean[] land) {
        LoadingStatus.stage("Rain and rain shadow", n, n, origin, origin, TerraClimate.STEP);
        int[] px = new int[wet.length];
        for (int i = 0; i < wet.length; i++) {
            int c = ramp(wet[i], WET_AT, WET_RGB);
            px[i] = land[i] ? c : MapColors.mix(c, 0xFF000000, 0.6);
        }
        LoadingStatus.paintAll(px);
    }

    @Override
    public void warmth(double[] tempSea, double[] rel, boolean[] land) {
        LoadingStatus.stage("Warmth: latitude, the sea's mildness and height", n, n, origin, origin, TerraClimate.STEP);
        int[] px = new int[tempSea.length];
        for (int i = 0; i < tempSea.length; i++) {
            // Height cools the land as the model's zones see it (~6.5 per 1000 blocks).
            int c = ramp(tempSea[i] - 0.0065 * rel[i], TEMP_AT, TEMP_RGB);
            px[i] = land[i] ? c : MapColors.mix(c, 0xFF000000, 0.55);
        }
        LoadingStatus.paintAll(px);
    }

    /** The zones the model settled on, the land shaded by its height. */
    static void zones(ClimateModel.Result g, int n, int origin) {
        if (g.zone == null) return;
        LoadingStatus.stage("Climate zones", n, n, origin, origin, TerraClimate.STEP);
        int[] px = new int[g.zone.length];
        for (int i = 0; i < px.length; i++) {
            int z = g.zone[i] & 0xFF;
            int c = z < ZONE_RGB.length ? ZONE_RGB[z] : 0xFF808080;
            if (g.land[i]) c = MapColors.mix(c, 0xFFFFFFFF, Math.min(0.35, g.rel[i] / 2000.0));
            px[i] = c;
        }
        LoadingStatus.paintAll(px);
    }

    /** The biome layout: each region in its biome's atlas colour, the rest in its zone's. */
    static void biomes(ClimateModel.Result g, Regions r) {
        LoadingStatus.stage("Laying out the biomes", g.n, g.n, g.x0, g.z0, g.step);
        int[] colours = new int[r.biome.size()];
        for (int k = 0; k < colours.length; k++) colours[k] = MapColors.biome(r.biome.get(k));
        int[] px = new int[g.n * g.n];
        for (int i = 0; i < px.length; i++) {
            int k = r.region[i];
            int z = g.zone == null ? 0 : g.zone[i] & 0xFF;
            int zone = z < ZONE_RGB.length ? ZONE_RGB[z] : 0xFF808080;
            px[i] = k >= 0 ? colours[k] : g.land[i] ? MapColors.mix(zone, 0xFF000000, 0.3) : ZONE_RGB[0];
        }
        LoadingStatus.paintAll(px);
    }

    private static int ramp(double v, double[] at, int[] rgb) {
        if (v <= at[0]) return rgb[0];
        for (int k = 1; k < at.length; k++) {
            if (v <= at[k]) return MapColors.mix(rgb[k - 1], rgb[k], (v - at[k - 1]) / (at[k] - at[k - 1]));
        }
        return rgb[rgb.length - 1];
    }

    private static final double[] WET_AT = {0, 0.2, 0.45, 0.7, 1.0, 1.6};
    private static final int[] WET_RGB = {0xFFC8783C, 0xFFE6C878, 0xFFC8DC8C, 0xFF6EBE78, 0xFF288C6E, 0xFF14508C};
    private static final double[] TEMP_AT = {-25, -8, 0, 8, 15, 22, 30};
    private static final int[] TEMP_RGB = {0xFFF0F5FF, 0xFF7896DC, 0xFF5AAADC, 0xFF78C882, 0xFFE6DC64, 0xFFF08C3C, 0xFFB42828};
    /** ClimateModel.ZONES in order, the prototype's colours (climate_model.py). */
    private static final int[] ZONE_RGB = {0xFF284678, 0xFFECF4FA, 0xFFB0BEBA, 0xFF968C96, 0xFF34685C, 0xFFB07638,
            0xFF125C3C, 0xFF609E48, 0xFFBEB86E, 0xFFAAA046, 0xFFE2C480, 0xFFC6AA3C, 0xFF148C28, 0xFF60B0A0,
            0xFFE89CC4, 0xFF3CEC96, 0xFF1EBEC8};
}
