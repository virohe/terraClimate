package com.terraclimate.variety;

import com.mojang.serialization.MapCodec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import com.terraclimate.TerraClimateConfig;
import net.minecraft.core.Holder;
import net.minecraft.core.HolderSet;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.levelgen.GenerationStep;
import net.minecraft.world.level.levelgen.placement.PlacedFeature;
import net.neoforged.neoforge.common.world.BiomeModifier;
import net.neoforged.neoforge.common.world.ModifiableBiomeInfo;

/**
 * NeoForge's add_features, switched by terra_climate-common.toml [variety] inside_biomes like the
 * stands: old-tree groves, flower drifts and fallen logs come and go together.
 */
public record AddFeaturesModifier(HolderSet<Biome> biomes, HolderSet<PlacedFeature> features, GenerationStep.Decoration step)
        implements BiomeModifier {
    public static final MapCodec<AddFeaturesModifier> CODEC = RecordCodecBuilder.mapCodec(i -> i.group(
            Biome.LIST_CODEC.fieldOf("biomes").forGetter(AddFeaturesModifier::biomes),
            PlacedFeature.LIST_CODEC.fieldOf("features").forGetter(AddFeaturesModifier::features),
            GenerationStep.Decoration.CODEC.optionalFieldOf("step", GenerationStep.Decoration.VEGETAL_DECORATION).forGetter(AddFeaturesModifier::step)
    ).apply(i, AddFeaturesModifier::new));

    @Override
    public void modify(Holder<Biome> biome, Phase phase, ModifiableBiomeInfo.BiomeInfo.Builder builder) {
        if (phase != Phase.ADD || !biomes.contains(biome) || !TerraClimateConfig.variety()) return;
        var list = builder.getGenerationSettings().getFeatures(step);
        features.forEach(list::add);
    }

    @Override
    public MapCodec<? extends BiomeModifier> codec() {
        return VarietyRegistry.ADD_FEATURES.get();
    }
}
