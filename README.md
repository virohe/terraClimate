# Terra Climate (`terra_climate`)

NeoForge 1.21.1 mod for the Terra Incognita pack, in early development. It decides **where each
climate lies**, from the geography Terra Continental builds: latitude, prevailing wind and ocean,
rain shadow behind the ranges, and altitude. Then it decides **which biome grows in each climate**,
and how fog, overcast skies and rain feel there. Terra Continental keeps the land; Terra Towns
keeps the settlements.

Design: [DESIGN.md](DESIGN.md) (approved 2026-11-29).

Requires Terra Continental 0.16.0 or later (its climate hook). Oh The Biomes We've Gone is optional:
without it the layout uses the vanilla biomes it can.

What it does in a new world:

- **Climate.** When the overworld first loads, a climate grid (512 blocks a cell) is computed from
  Terra Continental's land and saved in the world, so a world keeps its climate through updates.
  Temperature and wetness reach the biome choice through Terra Continental's climate hook.
- **Biome layout** (`biome_placement = "regions"`, the default). Each climate zone of a continent
  is cut into regions matched to the land. Special biomes are rare on purpose: a unique biome has
  one place in the world, a rare one at most two continents. Small pockets of companion biomes
  grow inside regions where the ground suits them, and forest edges onto open ground soften
  through an in-between biome.
- **Variety inside biomes** (`[variety] inside_biomes`, on): forests in thick stands and open
  glades, groves of old trees, drifts of one flower, fallen logs.

Settings are in `config/terra_climate-common.toml`; the climate settings apply to new worlds only.
`/terraclimate` tells you the zone, temperature and wetness where you stand.

The Python prototype in `prototype/` is the layout's reference: `prototype/layout_data.py` writes
the mod's tables from it, and the mod reproduces it cell for cell.
