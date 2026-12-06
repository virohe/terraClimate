"""
How each table biome looks on a map and on the ground (user, 2026-12-03: "re-color the maps to use
like-colors for different biome-climates so that the climate influence and biome type is clearly
visible").

FAMILY   the climate a biome belongs to: one hue per family, so a map reads by climate first and
         by biome second (shades of the family hue).
OPEN     how open the ground is, 0 dense forest .. 4 bare (sand, rock, ice). A border between two
         biomes reads as a transition when the openness changes by at most 1 step and as a wall
         when it jumps (dense forest straight onto open grass).
"""
import colorsys

B, M = "biomeswevegone:", "minecraft:"

# family -> (label, hue 0..1, saturation, lightness range): one hue per family, members spread over
# the lightness range (dense forest darkest)
FAMILIES = {
    "frozen":        ("Frozen (ice cap, tundra)", 0.60, 0.12, (0.40, 0.85)),
    "boreal":        ("Boreal", 0.50, 0.32, (0.25, 0.70)),
    "pnw":           ("Cool rainforest (redwood coast)", 0.38, 0.65, (0.12, 0.40)),
    "cool":          ("Cool temperate (maple, birch)", 0.07, 0.75, (0.32, 0.72)),
    "temperate":     ("Temperate", 0.22, 0.55, (0.32, 0.78)),
    "steppe":        ("Steppe and plains", 0.155, 0.50, (0.50, 0.80)),
    "mediterranean": ("Mediterranean", 0.80, 0.45, (0.35, 0.75)),
    "arid":          ("Arid", 0.025, 0.55, (0.35, 0.75)),
    "savanna":       ("Savanna", 0.10, 0.85, (0.38, 0.62)),
    "tropical":      ("Tropical rainforest", 0.44, 0.85, (0.22, 0.55)),
    "cloud":         ("Cloud forest", 0.57, 0.60, (0.40, 0.70)),
    "highland":      ("Highland meadow (cherry)", 0.93, 0.55, (0.45, 0.80)),
}

# biome -> (family, openness 0 dense .. 4 bare, wetland)
LOOK = {
    # frozen
    M + "ice_spikes": ("frozen", 4, False), B + "shattered_glacier": ("frozen", 4, False),
    M + "snowy_plains": ("frozen", 3, False), B + "crimson_tundra": ("frozen", 3, False),
    M + "snowy_taiga": ("frozen", 1, False), B + "frosted_taiga": ("frozen", 1, False),
    B + "frosted_coniferous_forest": ("frozen", 1, False),
    # boreal
    M + "taiga": ("boreal", 1, False), M + "old_growth_spruce_taiga": ("boreal", 0, False),
    M + "old_growth_pine_taiga": ("boreal", 0, False), B + "aspen_boreal": ("boreal", 2, False),
    B + "coniferous_forest": ("boreal", 1, False), B + "canadian_shield": ("boreal", 3, False),
    B + "eroded_borealis": ("boreal", 3, False), B + "pale_bog": ("boreal", 2, True),
    # cool rainforest
    B + "redwood_thicket": ("pnw", 0, False), B + "forgotten_forest": ("pnw", 0, False),
    B + "black_forest": ("pnw", 0, False), B + "dacite_ridges": ("pnw", 1, False), B + "dacite_shore": ("pnw", 3, False),
    # cool temperate
    B + "maple_taiga": ("cool", 1, False), M + "birch_forest": ("cool", 1, False),
    B + "pumpkin_valley": ("cool", 3, False),
    B + "cika_woods": ("cool", 1, False), B + "skyris_vale": ("cool", 1, False),
    # temperate
    M + "forest": ("temperate", 1, False), M + "flower_forest": ("temperate", 2, False),
    B + "temperate_grove": ("temperate", 1, False), B + "zelkova_forest": ("temperate", 1, False),
    B + "weeping_witch_forest": ("temperate", 0, False), B + "orchard": ("temperate", 2, False),
    M + "dark_forest": ("temperate", 0, False), M + "old_growth_birch_forest": ("temperate", 1, False),
    B + "ebony_woods": ("temperate", 0, False), M + "swamp": ("temperate", 1, True),
    B + "cypress_swamplands": ("temperate", 1, True), B + "cypress_wetlands": ("temperate", 1, True),
    # steppe
    M + "plains": ("steppe", 3, False), M + "sunflower_plains": ("steppe", 3, False),
    B + "prairie": ("steppe", 3, False), B + "amaranth_grassland": ("steppe", 3, False),
    # mediterranean
    B + "allium_shrubland": ("mediterranean", 3, False), B + "rose_fields": ("mediterranean", 3, False),
    B + "coconino_meadow": ("mediterranean", 2, False), B + "firecracker_chaparral": ("mediterranean", 3, False),
    # arid
    M + "desert": ("arid", 4, False), M + "badlands": ("arid", 4, False), M + "eroded_badlands": ("arid", 4, False),
    B + "mojave_desert": ("arid", 4, False), B + "red_rock_valley": ("arid", 4, False),
    B + "atacama_outback": ("arid", 4, False), B + "windswept_desert": ("arid", 4, False),
    M + "wooded_badlands": ("arid", 3, False), B + "sierra_badlands": ("arid", 4, False),
    B + "rugged_badlands": ("arid", 4, False),
    # savanna
    M + "savanna": ("savanna", 2, False), B + "baobab_savanna": ("savanna", 2, False),
    B + "araucaria_savanna": ("savanna", 2, False), B + "ironwood_gour": ("savanna", 2, False),
    M + "savanna_plateau": ("savanna", 2, False), M + "windswept_savanna": ("savanna", 3, False),
    # tropical
    M + "jungle": ("tropical", 0, False), M + "bamboo_jungle": ("tropical", 0, False),
    B + "tropical_rainforest": ("tropical", 0, False), B + "fragment_jungle": ("tropical", 0, False),
    B + "jacaranda_jungle": ("tropical", 1, False), M + "sparse_jungle": ("tropical", 2, False),
    B + "bayou": ("tropical", 1, True), B + "white_mangrove_marshes": ("tropical", 1, True),
    M + "mangrove_swamp": ("tropical", 1, True),
    # cloud forest
    B + "crag_gardens": ("cloud", 1, False), B + "enchanted_tangle": ("cloud", 0, False),
    # highland, geothermal
    M + "cherry_grove": ("highland", 1, False), M + "meadow": ("highland", 3, False),
    B + "sakura_grove": ("highland", 1, False), B + "overgrowth_woodlands": ("temperate", 0, False),
}

# Biomes the game itself places by terrain (summits, slopes, hills, coasts), with the family their
# biome tags put them in (user's tier sheet, 2026-12-06). Not used yet: a climate-aware choice of
# which peak or coast appears would read these.
GAME_PLACED = {
    M + "frozen_peaks": "frozen", M + "jagged_peaks": "frozen", M + "snowy_slopes": "frozen",
    B + "howling_peaks": "boreal", M + "grove": "boreal", M + "windswept_hills": "boreal",
    M + "windswept_gravelly_hills": "boreal", M + "windswept_forest": "cool",
    M + "stony_peaks": "mediterranean", B + "red_rock_peaks": "arid", B + "dead_sea": "arid",
    B + "rainbow_beach": "tropical", B + "basalt_barrera": "tropical", B + "lush_stacks": "tropical",
}


def family(b):
    return LOOK.get(b, ("steppe", 3, False))[0]


def openness(b):
    return LOOK.get(b, ("steppe", 3, False))[1]


def colours():
    """biome -> RGB: the family's hue, each member a different lightness (dense forests darker)."""
    out = {}
    for fam, (_, hue, sat, (lo, hi)) in FAMILIES.items():
        members = sorted([b for b, v in LOOK.items() if v[0] == fam], key=lambda b: (LOOK[b][1], b))
        n = len(members)
        for i, b in enumerate(members):
            light = lo + (hi - lo) * (i / (n - 1)) if n > 1 else (lo + hi) / 2
            # alternate a small hue shift so neighbours of one family still tell apart
            h = (hue + (0.02 if i % 2 else -0.02)) % 1.0
            r, g, bl = colorsys.hls_to_rgb(h, light, sat)
            out[b] = (int(r * 255), int(g * 255), int(bl * 255))
    return out


COLOURS = colours()


def colour(b):
    return COLOURS.get(b, (128, 128, 128))
