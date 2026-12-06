package com.terraclimate.variety;

import com.mojang.serialization.Codec;
import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.core.BlockPos;
import net.minecraft.util.RandomSource;
import net.minecraft.world.level.levelgen.placement.PlacementContext;
import net.minecraft.world.level.levelgen.placement.PlacementModifier;
import net.minecraft.world.level.levelgen.placement.PlacementModifierType;

import java.util.stream.Stream;

/**
 * Tree density that varies across a forest: none in glades, up to {@code thick_density} times the
 * biome's own in thick stands, the biome's own between. A tree feature gets two of these round its
 * own placement (StandsModifier): {@code copies} first runs the biome's placement as many times as
 * the densest point of the chunk needs, {@code thin} last keeps each tree with the share its own
 * spot needs, so the density follows the noise block by block, not chunk by chunk.
 */
public final class StandPlacement extends PlacementModifier {
    public static final MapCodec<StandPlacement> CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
            Codec.BOOL.fieldOf("thin").forGetter(p -> p.thin),
            Stands.CODEC.forGetter(p -> p.stands)
    ).apply(i, StandPlacement::new));

    final boolean thin;
    final Stands stands;

    public StandPlacement(boolean thin, Stands stands) {
        this.thin = thin;
        this.stands = stands;
    }

    @Override
    public Stream<BlockPos> getPositions(PlacementContext ctx, RandomSource random, BlockPos pos) {
        long seed = ctx.getLevel().getSeed();
        int copies = stands.copies(seed, pos.getX() >> 4, pos.getZ() >> 4);
        if (!thin) return copies == 0 ? Stream.empty() : Stream.generate(() -> pos).limit(copies);
        double d = stands.density(seed, pos.getX(), pos.getZ());
        return random.nextDouble() * copies < d ? Stream.of(pos) : Stream.empty();
    }

    @Override
    public PlacementModifierType<?> type() {
        return VarietyRegistry.STANDS.get();
    }

    /** The stands' shape: which noise, its scale, and the shares of glade and thick stand. */
    public record Stands(String noise, double scale, double glades, double thick, double thickDensity, double edge) {
        public static final MapCodec<Stands> CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
                Codec.STRING.optionalFieldOf("noise", "stands").forGetter(Stands::noise),
                Codec.doubleRange(8, 4096).optionalFieldOf("scale", 96.0).forGetter(Stands::scale),
                Codec.doubleRange(0, 1).optionalFieldOf("glades", 0.15).forGetter(Stands::glades),
                Codec.doubleRange(0, 1).optionalFieldOf("thick", 0.2).forGetter(Stands::thick),
                Codec.doubleRange(1, 4).optionalFieldOf("thick_density", 2.0).forGetter(Stands::thickDensity),
                Codec.doubleRange(0.001, 0.5).optionalFieldOf("edge", 0.06).forGetter(Stands::edge)
        ).apply(i, Stands::new));

        /** Density multiplier at block x, z. */
        public double density(long seed, double x, double z) {
            double r = VarietyNoise.rank(seed, noise, x, z, scale);
            double up = VarietyNoise.smooth(glades, glades + edge, r);
            return up * (1 + (thickDensity - 1) * VarietyNoise.smooth(1 - thick - edge, 1 - thick, r));
        }

        /** How many runs of the biome's placement a chunk needs: its densest sampled point, rounded up. */
        int copies(long seed, int cx, int cz) {
            double max = 0;
            for (int i = 0; i <= 16; i += 8)
                for (int j = 0; j <= 16; j += 8) max = Math.max(max, density(seed, (cx << 4) + i, (cz << 4) + j));
            return (int) Math.ceil(max - 1e-9);
        }
    }
}
