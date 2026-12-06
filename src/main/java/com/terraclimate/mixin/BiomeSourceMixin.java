package com.terraclimate.mixin;

import com.llamalad7.mixinextras.injector.wrapmethod.WrapMethod;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.terraclimate.TerraClimate;
import com.terraclimate.climate.BiomeTables;
import com.terraclimate.climate.ClimateProvider;
import net.minecraft.core.Holder;
import net.minecraft.core.QuartPos;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.biome.Climate;
import net.minecraft.world.level.biome.MultiNoiseBiomeSource;
import org.spongepowered.asm.mixin.Mixin;

/**
 * With biome_placement = tables, the surface land biome comes from Terra Climate's zone tables
 * (BiomeTables); everything else, and every world without the setting, keeps the game's pick.
 */
@Mixin(MultiNoiseBiomeSource.class)
public abstract class BiomeSourceMixin {

    @WrapMethod(method = "getNoiseBiome(IIILnet/minecraft/world/level/biome/Climate$Sampler;)Lnet/minecraft/core/Holder;")
    private Holder<Biome> terraClimate$zoneTables(int x, int y, int z, Climate.Sampler sampler,
                                                  Operation<Holder<Biome>> original) {
        Holder<Biome> b = original.call(x, y, z, sampler);
        ClimateProvider p = TerraClimate.tables;
        if (p == null) return b;
        return BiomeTables.pick((MultiNoiseBiomeSource) (Object) this, b, QuartPos.toBlock(x), QuartPos.toBlock(z), p);
    }
}
