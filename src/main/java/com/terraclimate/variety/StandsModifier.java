package com.terraclimate.variety;

import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import com.terraclimate.TerraClimateConfig;
import net.minecraft.core.Holder;
import net.minecraft.core.HolderSet;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.levelgen.GenerationStep;
import net.minecraft.world.level.levelgen.feature.ConfiguredFeature;
import net.minecraft.world.level.levelgen.feature.TreeFeature;
import net.minecraft.world.level.levelgen.feature.WeightedPlacedFeature;
import net.minecraft.world.level.levelgen.feature.configurations.RandomBooleanFeatureConfiguration;
import net.minecraft.world.level.levelgen.feature.configurations.RandomFeatureConfiguration;
import net.minecraft.world.level.levelgen.feature.configurations.SimpleRandomFeatureConfiguration;
import net.minecraft.world.level.levelgen.placement.PlacedFeature;
import net.minecraft.world.level.levelgen.placement.PlacementModifier;
import net.neoforged.neoforge.common.world.BiomeModifier;
import net.neoforged.neoforge.common.world.ModifiableBiomeInfo;

import java.util.ArrayList;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;

/**
 * Gives the listed biomes' tree features stands and glades (StandPlacement): every vegetal feature
 * whose configured feature is a tree, or a selector that can pick one, is replaced by a copy with the
 * stand placement round its own. One copy per original, shared by every biome that has it, so the
 * features keep one order across biomes (the game refuses a feature order that differs).
 */
public final class StandsModifier implements BiomeModifier {
    public static final MapCodec<StandsModifier> CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
            Biome.LIST_CODEC.fieldOf("biomes").forGetter(m -> m.biomes),
            StandPlacement.Stands.CODEC.forGetter(m -> m.stands)
    ).apply(i, StandsModifier::new));

    final HolderSet<Biome> biomes;
    final StandPlacement.Stands stands;
    private final Map<PlacedFeature, Holder<PlacedFeature>> wrapped = new IdentityHashMap<>();

    public StandsModifier(HolderSet<Biome> biomes, StandPlacement.Stands stands) {
        this.biomes = biomes;
        this.stands = stands;
    }

    @Override
    public void modify(Holder<Biome> biome, Phase phase, ModifiableBiomeInfo.BiomeInfo.Builder builder) {
        if (phase != Phase.MODIFY || !biomes.contains(biome) || !TerraClimateConfig.variety()) return;
        List<Holder<PlacedFeature>> features = builder.getGenerationSettings().getFeatures(GenerationStep.Decoration.VEGETAL_DECORATION);
        for (int i = 0; i < features.size(); i++) {
            PlacedFeature f = features.get(i).value();
            if (isTree(f.feature(), 0)) features.set(i, wrap(f));
        }
    }

    private synchronized Holder<PlacedFeature> wrap(PlacedFeature f) {
        return wrapped.computeIfAbsent(f, k -> {
            List<PlacementModifier> mods = new ArrayList<>();
            mods.add(new StandPlacement(false, stands));
            mods.addAll(k.placement());
            mods.add(new StandPlacement(true, stands));
            return Holder.direct(new PlacedFeature(k.feature(), List.copyOf(mods)));
        });
    }

    /** A tree, or a selector that can place one (dark forest's mix of trees and huge mushrooms counts). */
    static boolean isTree(Holder<ConfiguredFeature<?, ?>> holder, int depth) {
        if (depth > 4) return false;
        ConfiguredFeature<?, ?> cf = holder.value();
        if (cf.feature() instanceof TreeFeature) return true;
        ResourceLocation type = BuiltInRegistries.FEATURE.getKey(cf.feature());
        if (type != null && type.getPath().contains("tree")) return true;  // Oh The Trees You'll Grow's tree_from_nbt
        if (cf.config() instanceof RandomFeatureConfiguration r) {
            if (isTree(r.defaultFeature.value().feature(), depth + 1)) return true;
            for (WeightedPlacedFeature w : r.features) if (isTree(w.feature.value().feature(), depth + 1)) return true;
        } else if (cf.config() instanceof SimpleRandomFeatureConfiguration s) {
            for (Holder<PlacedFeature> p : s.features) if (isTree(p.value().feature(), depth + 1)) return true;
        } else if (cf.config() instanceof RandomBooleanFeatureConfiguration b) {
            return isTree(b.featureTrue.value().feature(), depth + 1) || isTree(b.featureFalse.value().feature(), depth + 1);
        }
        return false;
    }

    @Override
    public MapCodec<? extends BiomeModifier> codec() {
        return VarietyRegistry.STANDS_MODIFIER.get();
    }
}
