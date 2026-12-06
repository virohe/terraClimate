package com.terraclimate.climate;

import com.mojang.logging.LogUtils;
import net.minecraft.server.MinecraftServer;
import net.minecraft.world.level.storage.LevelResource;
import org.jetbrains.annotations.Nullable;
import org.slf4j.Logger;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;

/**
 * The climate grid saved in the world ({@code data/terra_climate/climate_grid.dat}).
 *
 * <p>A world keeps the climate it was made with: the saved grid is read back on every load and is
 * checked only against the seed, never against mod versions or settings. Biomes come from it, so
 * recomputing it after an update (a retuned model, a new Terra Continental) would change the
 * biomes of chunks not yet generated, and they would no longer join the old ones.
 */
public final class ClimateStore {
    private static final Logger LOGGER = LogUtils.getLogger();
    /** File layout version; older layouts are still read (2 added the spawn continent's cells, 3 the region size,
     * 4 latitude and the sea's influence). */
    private static final int FORMAT = 4;

    private ClimateStore() {
    }

    static Path file(MinecraftServer server) {
        return server.getWorldPath(LevelResource.ROOT).resolve("data").resolve("terra_climate").resolve("climate_grid.dat");
    }

    @Nullable
    public static ClimateModel.Result read(MinecraftServer server, long seed) {
        Path f = file(server);
        if (!Files.isRegularFile(f)) return null;
        try (DataInputStream in = new DataInputStream(new GZIPInputStream(Files.newInputStream(f)))) {
            int format = in.readInt();
            long s = in.readLong();
            if (format < 1 || format > FORMAT || s != seed) {
                LOGGER.warn("[terra-climate] {} is for another seed or layout ({} / {}); computing the climate again",
                        f.getFileName(), s, format);
                return null;
            }
            ClimateModel.Result r = new ClimateModel.Result();
            r.seed = s;
            r.n = in.readInt();
            r.step = in.readInt();
            r.x0 = in.readInt();
            r.z0 = in.readInt();
            r.spawnClimate = ClimateModel.SpawnClimate.valueOf(in.readUTF());
            int N = r.n * r.n;
            r.tempSea = new double[N];
            r.wet = new double[N];
            r.rel = new double[N];
            r.land = new boolean[N];
            r.zone = new byte[N];
            for (int i = 0; i < N; i++) r.tempSea[i] = in.readFloat();
            for (int i = 0; i < N; i++) r.wet[i] = in.readFloat();
            for (int i = 0; i < N; i++) r.rel[i] = in.readFloat();
            in.readFully(r.zone);
            for (int i = 0; i < N; i++) r.land[i] = r.zone[i] != ClimateModel.OCEAN;
            int lines = in.readInt();
            for (int i = 0; i < lines; i++) r.report.add(in.readUTF());
            if (format >= 2) {
                byte[] sp = new byte[N];
                in.readFully(sp);
                r.spawn = new boolean[N];
                for (int i = 0; i < N; i++) r.spawn[i] = sp[i] != 0;
                r.tables = in.readBoolean();
            }
            if (format >= 3) r.regionKm2 = in.readFloat();
            if (format >= 4) {
                r.lat = new double[N];
                r.maritime = new double[N];
                for (int i = 0; i < N; i++) r.lat[i] = in.readFloat();
                for (int i = 0; i < N; i++) r.maritime[i] = in.readFloat();
            }
            return r;
        } catch (IOException | RuntimeException e) {
            LOGGER.warn("[terra-climate] couldn't read {}: {}", f.getFileName(), e.toString());
            return null;
        }
    }

    public static void write(MinecraftServer server, long seed, ClimateModel.Result r) {
        Path f = file(server);
        try {
            Files.createDirectories(f.getParent());
            Path tmp = f.resolveSibling(f.getFileName() + ".tmp");
            try (DataOutputStream out = new DataOutputStream(new GZIPOutputStream(Files.newOutputStream(tmp)))) {
                out.writeInt(FORMAT);
                out.writeLong(seed);
                out.writeInt(r.n);
                out.writeInt(r.step);
                out.writeInt(r.x0);
                out.writeInt(r.z0);
                out.writeUTF(r.spawnClimate.name());
                for (double v : r.tempSea) out.writeFloat((float) v);
                for (double v : r.wet) out.writeFloat((float) v);
                for (double v : r.rel) out.writeFloat((float) v);
                out.write(r.zone);
                out.writeInt(r.report.size());
                for (String s : r.report) out.writeUTF(s);
                byte[] sp = new byte[r.n * r.n];
                if (r.spawn != null) for (int i = 0; i < sp.length; i++) sp[i] = (byte) (r.spawn[i] ? 1 : 0);
                out.write(sp);
                out.writeBoolean(r.tables);
                out.writeFloat(r.regionKm2);
                for (double v : r.lat) out.writeFloat((float) v);
                for (double v : r.maritime) out.writeFloat((float) v);
            }
            Files.move(tmp, f, StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException e) {
            LOGGER.warn("[terra-climate] couldn't save the climate grid: {}", e.toString());
        }
    }
}
