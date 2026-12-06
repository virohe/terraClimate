"""
Variety inside a biome (user, 2026-12-05: "I like the idea, lets try it"). Reference for the mod's
com.terraclimate.variety.VarietyNoise: the same noise, so the thresholds set here as shares of the
ground hold in game, and a quick top-down preview of what a forest's stands and glades look like.

The noise is value noise on a hashed lattice (splitmix64, as climate_model.mix64), three octaves,
turned into a rank 0..1 through the table RANKS (the noise's own distribution), so a data file can
say "glades on 15% of the forest" instead of a raw noise level.

    python prototype/variety.py            # prints RANKS for the Java class, writes out/variety/*.png
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from climate_model import mix64  # noqa: E402

M64 = (1 << 64) - 1
KX, KZ = 0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F
OCTAVES = ((1.0, 1.0), (0.5, 2.0), (0.25, 4.0))   # (amplitude, frequency multiplier)


def salt_of(name):
    """Java's String.hashCode, as a long: the salt for a named noise (stands, old_groves, ...)."""
    h = 0
    for ch in name:
        h = (31 * h + ord(ch)) & 0xFFFFFFFF
    return h - (1 << 32) if h >= 1 << 31 else h


def _lattice(seed, salt, ix, iz):
    k = (seed ^ (salt * 0x632BE59BD9B4E019)) & M64
    k ^= (ix * KX) & M64
    k ^= (iz * KZ) & M64
    return (mix64(k) >> 11) * 2.0 ** -53


def _fade(t):
    return t * t * t * (t * (t * 6 - 15) + 10)


def value(seed, salt, x, z, scale):
    """fbm of value noise, 0..1 (mean 0.5), at block x, z; features about `scale` blocks across."""
    total = 0.0
    for o, (amp, fq) in enumerate(OCTAVES):
        fx, fz = x * fq / scale, z * fq / scale
        ix, iz = int(np.floor(fx)), int(np.floor(fz))
        tx, tz = _fade(fx - ix), _fade(fz - iz)
        s = salt + o
        a = _lattice(seed, s, ix, iz) * (1 - tx) + _lattice(seed, s, ix + 1, iz) * tx
        b = _lattice(seed, s, ix, iz + 1) * (1 - tx) + _lattice(seed, s, ix + 1, iz + 1) * tx
        total += amp * (a * (1 - tz) + b * tz)
    return total / sum(a for a, _ in OCTAVES)


def rank_table(n=33, samples=200_000, seed=12345):
    """value -> rank: the noise level below which a share k/(n-1) of the ground lies."""
    rng = np.random.default_rng(1)
    xs = rng.uniform(-1e6, 1e6, samples)
    zs = rng.uniform(-1e6, 1e6, samples)
    v = np.array([value(seed, 7, x, z, 100.0) for x, z in zip(xs, zs)])
    return np.quantile(v, np.linspace(0, 1, n))


RANKS = None


def rank(v):
    return float(np.interp(v, RANKS, np.linspace(0, 1, len(RANKS))))


def smooth(a, b, t):
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    u = (t - a) / (b - a)
    return u * u * (3 - 2 * u)


def stand_density(r, glades=0.15, thick=0.20, thick_density=2.0, edge=0.06):
    """Tree density multiplier at rank r: none in glades, double in thick stands, 1 between."""
    up = smooth(glades, glades + edge, r)
    return up * (1 + (thick_density - 1) * smooth(1 - thick - edge, 1 - thick, r))


def preview(seed, size=512, path=None):
    """Stands and glades of a forest, one pixel per block: dark = thick, white = glade."""
    salt = salt_of("stands")
    img = np.zeros((size, size), np.float32)
    for z in range(size):
        for x in range(size):
            img[z, x] = stand_density(rank(value(seed, salt, x, z, 96.0)))
    rgb = np.stack([255 - img * 100, 255 - img * 60, 255 - img * 110], -1).clip(0, 255).astype(np.uint8)
    if path:
        Image.fromarray(rgb).save(path)
    return img


if __name__ == "__main__":
    RANKS = rank_table()
    print("RANKS = {" + ", ".join(f"{v:.5f}" for v in RANKS) + "}")
    os.makedirs(os.path.join(HERE, "out", "variety"), exist_ok=True)
    # check values against Java: print a few samples
    for x, z in ((0, 0), (100, -37), (-5000, 2222)):
        print(f"value(42, stands, {x}, {z}, 96) = {value(42, salt_of('stands'), x, z, 96.0):.9f}")
    d = preview(42, 384, os.path.join(HERE, "out", "variety", "stands_seed42.png"))
    print(f"mean density {d.mean():.3f}, glade share {(d < 0.05).mean():.3f}, thick share {(d > 1.9).mean():.3f}")
