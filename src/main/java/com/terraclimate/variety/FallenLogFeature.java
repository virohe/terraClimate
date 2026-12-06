package com.terraclimate.variety;

import com.mojang.serialization.Codec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.tags.BlockTags;
import net.minecraft.util.RandomSource;
import net.minecraft.util.valueproviders.IntProvider;
import net.minecraft.world.level.WorldGenLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.DoublePlantBlock;
import net.minecraft.world.level.block.RotatedPillarBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.DoubleBlockHalf;
import net.minecraft.world.level.levelgen.feature.Feature;
import net.minecraft.world.level.levelgen.feature.FeaturePlaceContext;
import net.minecraft.world.level.levelgen.feature.configurations.FeatureConfiguration;
import net.minecraft.world.level.levelgen.feature.stateproviders.BlockStateProvider;

/**
 * A fallen trunk lying on the forest floor (1.21.1 has none of its own): a run of logs along x or z,
 * on ground that is solid under most of it, with moss or a mushroom on some logs. Placed only where
 * every log fits among air and small plants; writes with known shape, so nothing drops.
 */
public final class FallenLogFeature extends Feature<FallenLogFeature.Config> {
    private static final int FLAGS = Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE;

    public record Config(BlockStateProvider log, IntProvider length, float decoration) implements FeatureConfiguration {
        public static final Codec<Config> CODEC = RecordCodecBuilder.create(i -> i.group(
                BlockStateProvider.CODEC.fieldOf("log").forGetter(Config::log),
                IntProvider.codec(2, 16).fieldOf("length").forGetter(Config::length),
                Codec.floatRange(0, 1).optionalFieldOf("decoration", 0.3f).forGetter(Config::decoration)
        ).apply(i, Config::new));
    }

    public FallenLogFeature() {
        super(Config.CODEC);
    }

    @Override
    public boolean place(FeaturePlaceContext<Config> ctx) {
        WorldGenLevel level = ctx.level();
        RandomSource random = ctx.random();
        Config c = ctx.config();
        BlockPos origin = ctx.origin();
        Direction dir = random.nextBoolean() ? Direction.EAST : Direction.SOUTH;
        int len = c.length().sample(random);
        int unsupported = 0;
        for (int i = 0; i < len; i++) {
            BlockPos p = origin.relative(dir, i);
            if (!fits(level.getBlockState(p))) return false;
            BlockState below = level.getBlockState(p.below());
            if (!below.isFaceSturdy(level, p.below(), Direction.UP) || below.is(BlockTags.LEAVES)) unsupported++;
        }
        if (unsupported * 3 > len || !level.getBlockState(origin.below()).is(BlockTags.DIRT)) return false;
        for (int i = 0; i < len; i++) {
            BlockPos p = origin.relative(dir, i);
            clear(level, p);
            BlockState log = c.log().getState(random, p);
            if (log.hasProperty(RotatedPillarBlock.AXIS)) log = log.setValue(RotatedPillarBlock.AXIS, dir.getAxis());
            level.setBlock(p, log, FLAGS);
            BlockPos up = p.above();
            if (random.nextFloat() < c.decoration() && level.getBlockState(up).isAir()) {
                float pick = random.nextFloat();
                BlockState top = pick < 0.6f ? Blocks.MOSS_CARPET.defaultBlockState()
                        : pick < 0.8f ? Blocks.BROWN_MUSHROOM.defaultBlockState() : Blocks.RED_MUSHROOM.defaultBlockState();
                level.setBlock(up, top, FLAGS);
            }
        }
        return true;
    }

    private static boolean fits(BlockState s) {
        return s.isAir() || (s.canBeReplaced() && s.getFluidState().isEmpty());
    }

    /** Clears a small plant; both halves of a tall one, so no half is left floating. */
    private static void clear(WorldGenLevel level, BlockPos p) {
        BlockState s = level.getBlockState(p);
        if (s.getBlock() instanceof DoublePlantBlock && s.getValue(DoublePlantBlock.HALF) == DoubleBlockHalf.LOWER
                && level.getBlockState(p.above()).is(s.getBlock())) {
            level.setBlock(p.above(), Blocks.AIR.defaultBlockState(), FLAGS);
        }
        if (!s.isAir()) level.setBlock(p, Blocks.AIR.defaultBlockState(), FLAGS);
    }
}
