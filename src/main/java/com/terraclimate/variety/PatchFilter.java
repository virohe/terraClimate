package com.terraclimate.variety;

import com.mojang.serialization.Codec;
import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.core.BlockPos;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.levelgen.placement.PlacementContext;
import net.minecraft.world.level.levelgen.placement.PlacementFilter;
import net.minecraft.world.level.levelgen.placement.PlacementModifierType;

/**
 * Keeps a feature only in patches of the ground: where a named noise's rank lies between
 * {@code from} and {@code to}, fading over {@code edge}. Old-tree groves, flower drifts and fallen
 * logs use it; the same noise name and scale as the stands puts them in the thick stands.
 */
public final class PatchFilter extends PlacementFilter {
    public static final MapCodec<PatchFilter> CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
            Codec.STRING.fieldOf("noise").forGetter(p -> p.noise),
            Codec.doubleRange(8, 4096).optionalFieldOf("scale", 128.0).forGetter(p -> p.scale),
            Codec.doubleRange(0, 1).optionalFieldOf("from", 0.0).forGetter(p -> p.from),
            Codec.doubleRange(0, 1).optionalFieldOf("to", 1.0).forGetter(p -> p.to),
            Codec.doubleRange(0.001, 0.5).optionalFieldOf("edge", 0.05).forGetter(p -> p.edge)
    ).apply(i, PatchFilter::new));

    final String noise;
    final double scale, from, to, edge;

    public PatchFilter(String noise, double scale, double from, double to, double edge) {
        this.noise = noise;
        this.scale = scale;
        this.from = from;
        this.to = to;
        this.edge = edge;
    }

    @Override
    protected boolean shouldPlace(PlacementContext ctx, RandomSource random, BlockPos pos) {
        double r = VarietyNoise.rank(ctx.getLevel().getSeed(), noise, pos.getX(), pos.getZ(), scale);
        double p = (from <= 0 ? 1 : VarietyNoise.smooth(from, from + edge, r)) * (to >= 1 ? 1 : 1 - VarietyNoise.smooth(to - edge, to, r));
        return p >= 1 || random.nextDouble() < p;
    }

    @Override
    public PlacementModifierType<?> type() {
        return VarietyRegistry.PATCH.get();
    }
}
