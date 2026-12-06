"""
Export Terra Continental's geography for one seed: the ground-height estimate on a coarse grid
over the whole world, the same estimate TC's world plan uses (128 * terra_continental:depth at
y = 0), evaluated offline by TC's own previewer (terra-continental/preview), so the climate
prototype sees the real land of the current TC data with no game running.

    python terra-climate/prototype/geo_export.py <seed> [--radius 150000] [--step 512]

Writes terra-climate/prototype/out/geo_<seed>_r<radius>_s<step>.npz with
    h      ground height estimate (blocks), rows north to south (z ascending), columns west to east
    x0, z0 the block coordinate of h[0, 0]; step the grid spacing
The first evaluation of a seed takes about 2 minutes (TC places and solves its giants);
after that about 10,000 points a second.
"""
import argparse
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PREVIEW = os.path.join(HERE, "..", "..", "terra-continental", "preview")
sys.path.insert(0, PREVIEW)

import continental_terrain as ct  # noqa: E402
import mc_dfi  # noqa: E402


def export(seed, radius, step, out_dir):
    sim = ct.TerrainSim()
    coords = np.arange(-radius, radius + 1, step, dtype=np.float64)
    Z, X = np.meshgrid(coords, coords, indexing="ij")
    t = time.time()
    h = np.empty(X.shape, dtype=np.float32)
    band = 64
    for r0 in range(0, X.shape[0], band):
        sl = slice(r0, r0 + band)
        ctx = mc_dfi.Context(sim.reg, seed, X[sl].ravel(), Z[sl].ravel(), custom=sim._custom, Y=0.0)
        h[sl] = (128.0 * mc_dfi.evaluate("terra_continental:depth", ctx)).reshape(X[sl].shape)
        print(f"  seed {seed}: rows {min(r0 + band, X.shape[0])}/{X.shape[0]} ({time.time() - t:.0f} s)",
              flush=True)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"geo_{seed}_r{radius}_s{step}.npz")
    np.savez_compressed(path, h=h, x0=-radius, z0=-radius, step=step, seed=seed)
    print(f"wrote {path}: land {(h > 63).mean():.1%}, {time.time() - t:.0f} s")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int)
    ap.add_argument("--radius", type=int, default=150_000)
    ap.add_argument("--step", type=int, default=512)
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    a = ap.parse_args()
    export(a.seed, a.radius, a.step, a.out)
