package com.terraclimate.variety;

import com.mojang.serialization.MapCodec;
import com.terraclimate.TerraClimate;
import net.minecraft.core.registries.Registries;
import net.minecraft.world.level.levelgen.feature.Feature;
import net.minecraft.world.level.levelgen.placement.PlacementModifierType;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.common.world.BiomeModifier;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;
import net.neoforged.neoforge.registries.NeoForgeRegistries;

/** Variety inside a biome: the placement types, the fallen-log feature and the stands biome modifier. */
public final class VarietyRegistry {
    private static final DeferredRegister<PlacementModifierType<?>> PLACEMENTS =
            DeferredRegister.create(Registries.PLACEMENT_MODIFIER_TYPE, TerraClimate.MOD_ID);
    private static final DeferredRegister<Feature<?>> FEATURES = DeferredRegister.create(Registries.FEATURE, TerraClimate.MOD_ID);
    private static final DeferredRegister<MapCodec<? extends BiomeModifier>> MODIFIERS =
            DeferredRegister.create(NeoForgeRegistries.Keys.BIOME_MODIFIER_SERIALIZERS, TerraClimate.MOD_ID);

    public static final DeferredHolder<PlacementModifierType<?>, PlacementModifierType<StandPlacement>> STANDS =
            PLACEMENTS.register("stands", () -> () -> StandPlacement.CODEC);
    public static final DeferredHolder<PlacementModifierType<?>, PlacementModifierType<PatchFilter>> PATCH =
            PLACEMENTS.register("patch", () -> () -> PatchFilter.CODEC);
    public static final DeferredHolder<Feature<?>, FallenLogFeature> FALLEN_LOG = FEATURES.register("fallen_log", FallenLogFeature::new);
    public static final DeferredHolder<MapCodec<? extends BiomeModifier>, MapCodec<StandsModifier>> STANDS_MODIFIER =
            MODIFIERS.register("stands", () -> StandsModifier.CODEC);
    public static final DeferredHolder<MapCodec<? extends BiomeModifier>, MapCodec<AddFeaturesModifier>> ADD_FEATURES =
            MODIFIERS.register("add_features", () -> AddFeaturesModifier.CODEC);

    private VarietyRegistry() {
    }

    public static void register(IEventBus modBus) {
        PLACEMENTS.register(modBus);
        FEATURES.register(modBus);
        MODIFIERS.register(modBus);
    }
}
