"""
Writes Terra Climate's variety data (src/main/resources/data/terra_climate/...): which biomes get
stands and glades, old-tree groves, flower drifts and fallen logs. Biome lists come from biome_look
(openness 0..2 = wooded), so a biome moved between families keeps its variety.

    python prototype/variety_data.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from biome_look import LOOK  # noqa: E402

B, M = "biomeswevegone:", "minecraft:"
DATA = os.path.join(HERE, "..", "src", "main", "resources", "data", "terra_climate")


def write(rel, obj):
    p = os.path.join(DATA, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", newline="\n") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def tag(name, biomes):
    """A biome tag; BWG entries optional, so the pack loads without BWG."""
    vals = [b if b.startswith(M) else {"id": b, "required": False} for b in sorted(biomes)]
    write(f"tags/worldgen/biome/variety/{name}.json", {"values": vals})
    return f"#terra_climate:variety/{name}"


def bwg_only(obj):
    return {"neoforge:conditions": [{"type": "neoforge:mod_loaded", "modid": "biomeswevegone"}], **obj}


def ground(*mods, heightmap="MOTION_BLOCKING_NO_LEAVES"):
    """Placement on the forest floor (under the canopy: these run after the biome's own trees)."""
    return [*mods, {"type": "minecraft:in_square"},
            {"type": "minecraft:surface_water_depth_filter", "max_water_depth": 0},
            {"type": "minecraft:heightmap", "heightmap": heightmap}]


# Stands and glades: every wooded biome
wooded = [b for b, (fam, op, wet) in LOOK.items() if op <= 2]
write("neoforge/biome_modifier/stands.json", {
    "type": "terra_climate:stands", "biomes": tag("stands", wooded),
    "noise": "stands", "scale": 96.0, "glades": 0.15, "thick": 0.2, "thick_density": 2.0, "edge": 0.06})

# Old-tree groves: a few big trees together on about an eighth of the forest
OLD = {
    "oak": ("minecraft:fancy_oak_bees_0002", "minecraft:oak_sapling", [M + "forest", M + "flower_forest", B + "temperate_grove"]),
    "birch": ("minecraft:super_birch_bees_0002", "minecraft:birch_sapling", [M + "birch_forest"]),
    "spruce": ("minecraft:mega_spruce", "minecraft:spruce_sapling", [M + "taiga", M + "snowy_taiga", B + "coniferous_forest"]),
}
for wood, (feature, sapling, biomes) in OLD.items():
    write(f"worldgen/placed_feature/old_grove_{wood}.json", {
        "feature": feature,
        "placement": ground({"type": "minecraft:count", "count": 3}) + [
            {"type": "terra_climate:patch", "noise": "old_groves", "scale": 160.0, "from": 0.88, "edge": 0.04},
            {"type": "minecraft:biome"},
            {"type": "minecraft:block_predicate_filter",
             "predicate": {"type": "minecraft:would_survive", "state": {"Name": sapling, "Properties": {"stage": "0"}}}}]})
    write(f"neoforge/biome_modifier/old_grove_{wood}.json", {
        "type": "terra_climate:add_features", "biomes": tag(f"old_grove_{wood}", biomes),
        "features": f"terra_climate:old_grove_{wood}"})

# Flower drifts: one flower over a stretch of ground (the species changes every hundred-odd blocks)
FLOWERS = ["poppy", "dandelion", "oxeye_daisy", "cornflower", "azure_bluet", "lily_of_the_valley", "allium"]
write("worldgen/placed_feature/flower_drift.json", {
    "feature": {"type": "minecraft:random_patch", "config": {
        "tries": 48, "xz_spread": 6, "y_spread": 2,
        "feature": {"feature": {"type": "minecraft:simple_block", "config": {"to_place": {
            "type": "minecraft:noise_provider", "seed": 2345, "noise": {"firstOctave": 0, "amplitudes": [1.0]},
            "scale": 0.008, "states": [{"Name": M + f} for f in FLOWERS]}}},
            "placement": [{"type": "minecraft:block_predicate_filter",
                           "predicate": {"type": "minecraft:matching_blocks", "blocks": "minecraft:air"}}]}}},
    "placement": ground({"type": "minecraft:count", "count": 3}) + [
        {"type": "terra_climate:patch", "noise": "flower_drifts", "scale": 64.0, "from": 0.82, "edge": 0.05},
        {"type": "minecraft:biome"}]})
write("neoforge/biome_modifier/flower_drift.json", {
    "type": "terra_climate:add_features",
    "biomes": tag("flower_drift", [M + "forest", M + "birch_forest", M + "old_growth_birch_forest", M + "plains",
                                   M + "sunflower_plains", B + "temperate_grove", B + "prairie", B + "zelkova_forest"]),
    "features": "terra_climate:flower_drift"})

# Fallen logs: in the thicker half of the forest, about one every few chunks
LOGS = {
    "oak": (M + "oak_log", [M + "forest", M + "flower_forest", B + "temperate_grove", B + "overgrowth_woodlands"]),
    "dark_oak": (M + "dark_oak_log", [M + "dark_forest"]),
    "birch": (M + "birch_log", [M + "birch_forest", M + "old_growth_birch_forest"]),
    "spruce": (M + "spruce_log", [M + "taiga", M + "snowy_taiga", M + "old_growth_spruce_taiga", M + "old_growth_pine_taiga",
                                  B + "coniferous_forest", B + "black_forest", B + "forgotten_forest", B + "frosted_coniferous_forest"]),
    "redwood": (B + "redwood_log", [B + "redwood_thicket"]),
    "maple": (B + "maple_log", [B + "maple_taiga"]),
    "zelkova": (B + "zelkova_log", [B + "zelkova_forest"]),
    "aspen": (B + "aspen_log", [B + "aspen_boreal"]),
    "ebony": (B + "ebony_log", [B + "ebony_woods"]),
}
for wood, (log, biomes) in LOGS.items():
    modded = log.startswith(B)
    feat = {
        "feature": {"type": "terra_climate:fallen_log", "config": {
            "log": {"type": "minecraft:simple_state_provider", "state": {"Name": log, "Properties": {"axis": "y"}}},
            "length": {"type": "minecraft:uniform", "min_inclusive": 4, "max_inclusive": 7}, "decoration": 0.3}},
        "placement": ground({"type": "minecraft:rarity_filter", "chance": 3}) + [
            {"type": "terra_climate:patch", "noise": "stands", "scale": 96.0, "from": 0.5, "edge": 0.1},
            {"type": "minecraft:biome"}]}
    mod = {"type": "terra_climate:add_features", "biomes": tag(f"fallen_log_{wood}", biomes),
           "features": f"terra_climate:fallen_log_{wood}"}
    write(f"worldgen/placed_feature/fallen_log_{wood}.json", bwg_only(feat) if modded else feat)
    write(f"neoforge/biome_modifier/fallen_log_{wood}.json", bwg_only(mod) if modded else mod)

print("wooded biomes with stands:", len(wooded))
