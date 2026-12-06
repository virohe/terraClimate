package com.terraclimate;

import com.mojang.brigadier.CommandDispatcher;
import com.terraclimate.climate.ClimateModel;
import com.terraclimate.climate.ClimateProvider;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

/**
 * /terraclimate: the climate where you stand (zone, temperature at your height, wetness) and the
 * world's spawn climate. Read-only, so open to every player.
 */
final class TerraClimateCommand {
    private TerraClimateCommand() {
    }

    static void register(RegisterCommandsEvent event) {
        CommandDispatcher<CommandSourceStack> d = event.getDispatcher();
        d.register(Commands.literal("terraclimate").executes(ctx -> {
            ClimateProvider p = TerraClimate.active();
            CommandSourceStack src = ctx.getSource();
            if (p == null) {
                src.sendFailure(Component.literal("Terra Climate is not active in this world."));
                return 0;
            }
            BlockPos pos = BlockPos.containing(src.getPosition());
            double tSea = p.tempAt(pos.getX(), pos.getZ());
            double t = tSea - p.lapse() * Math.max(0, pos.getY() - ClimateModel.SEA);
            String zone = ClimateModel.ZONES[p.zoneAt(pos.getX(), pos.getZ())];
            src.sendSuccess(() -> Component.literal(String.format(
                    "Zone: %s. Temperature %.1f C here (%.1f C at sea level), wetness %.2f (1 = a Pacific Northwest coast). Spawn climate: %s.",
                    zone, t, tSea, p.wetAt(pos.getX(), pos.getZ()), p.grid().spawnClimate.name().toLowerCase())), false);
            return 1;
        }));
    }
}
