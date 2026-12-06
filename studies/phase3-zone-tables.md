# Phase 3 proposal: zone tables

*Drafted on the night of 2026-11-30 from the rig runs, for decision 4 on the report page. Not
started: this is what phase 3 would build if you say go.*

## Why phase 2 is not enough

Phase 2 feeds Terra Climate's temperature and wetness into vanilla's biome selection, and vanilla
plus BWG's TerraBlender region pick the biome. The climate now lands in the right place (tropical
land gets jungle and fragment jungle, arid gets desert), but *which* biome a zone gets is not ours:

| Zone | What it got in game (rig, 5 seeds) | What it should look like |
|---|---|---|
| Cool rainforest | weeping witch forest, dark forest, temperate grove | **redwood thicket**, coniferous forest, old-growth spruce |
| Mediterranean | sunflower plains, prairie, temperate grove, weeping witch forest | allium shrubland, rose fields, orchard, cika woods, chaparral inland |
| Boreal | Coconino meadow, old-growth pine taiga, plains, pumpkin valley | taiga, old-growth spruce/pine, BWG aspen boreal, maple taiga |
| Temperate | weeping witch forest, prairie, sunflower plains, temperate grove | forest, birch, flower forest, temperate grove, zelkova, black forest |
| Geothermal pocket | temperate grove, weeping witch forest, prairie | something visibly odd and warm: cherry/sakura, flower forest, lush stacks-like, crag gardens |

And three rare villages lose sites, because their host biomes got rarer near spawn (rig, three
seeds with and without Terra Climate): pumpkin patches 9 vs 17 sites (hosts: BWG pumpkin valley,
cika woods), forgotten villages 1 vs 2 (forgotten forest), abandoned villages 27 vs 30.

## What phase 3 builds (design §7.1, option B)

For every land point, after the climate is known, Terra Climate picks the surface biome itself
from its zone's table: a list of biomes with weights, spread in patches by a variety noise.
Oceans, beaches, rivers, peaks, caves and mushroom islands still come from vanilla's selection.

Mechanism: a biome-source wrapper (or a mixin on `MultiNoiseBiomeSource.getNoiseBiome`) that
asks the original source first and replaces the answer only when it is a surface land biome and
the point is above the cave band. TC's `CaveBiomeContainmentMixin` and stored-biome reads stay as
they are.

## First tables (from the biomes this pack has: vanilla + BWG 2.6.4)

Weights are first guesses; ★ = on Terra Towns' cozy list (usable on the spawn coast);
R = hosts a rare village.

| Zone | Biomes |
|---|---|
| Ice cap | ice spikes 3, frozen peaks (high) 2, BWG shattered glacier 2, snowy plains 1 |
| Tundra | snowy plains 3, snowy taiga 2, BWG frosted taiga 1, BWG frosted coniferous 1, BWG crimson tundra 1 |
| Alpine | (from vanilla's peaks: jagged, frozen, stony peaks, meadow below) |
| Boreal | taiga 3, old-growth spruce 1, old-growth pine 1, BWG aspen boreal 2, BWG coniferous forest 2, BWG maple taiga ★ 1 |
| Cool temperate | birch ★ 3, BWG maple taiga ★ 2, BWG black forest ★ 1, BWG pumpkin valley ★ R 1, BWG cika woods ★ R 1 |
| Cool rainforest | BWG redwood thicket ★ 4, BWG coniferous forest 2, old-growth spruce 2, BWG weeping witch forest R 1 |
| Temperate | forest ★ 3, birch ★ 2, flower forest ★ 1, BWG temperate grove ★ 2, BWG zelkova ★ 1, BWG forgotten forest ★ R 1, BWG orchard ★ 1, plains ★ 1, dark forest ★ 1 |
| Continental steppe | plains ★ 2, BWG prairie ★ 3, BWG amaranth grassland ★ 1, BWG allium shrubland ★ 1 |
| Mediterranean | BWG allium shrubland ★ 2, BWG rose fields ★ 2, BWG orchard ★ 1, BWG Coconino meadow ★ 1, BWG cika woods ★ R 1, BWG firecracker chaparral 1 (inland only: not cozy) |
| Arid | desert 3, badlands 1, eroded badlands 1, BWG Mojave desert 2, BWG red rock valley R 1, BWG atacama outback 1, BWG windswept desert 1 |
| Savanna | savanna 2, BWG baobab savanna 2, BWG araucaria savanna 2, BWG ironwood gour 1 |
| Tropical rainforest | jungle 2, bamboo jungle 1, BWG tropical rainforest 2, **BWG fragment jungle 2**, BWG jacaranda jungle 1, BWG crag gardens 1 |
| Cloud forest | sparse jungle 1, BWG crag gardens 2, BWG weeping witch forest R 1, BWG enchanted tangle 1 |
| Highland meadow | cherry grove ★ 3, meadow ★ 2, BWG sakura grove ★ 1 |
| Geothermal valley | cherry grove 1, flower forest 2, BWG sakura grove 1, BWG enchanted tangle 1, BWG overgrowth woodlands 1 (mythic: "jungle by a glacier" is possible if you want it louder) |
| Oasis | BWG prairie 1, savanna 1, jungle edge (sparse jungle) 1 (no true oasis biome in the pack; Biomes O' Plenty has one, phase 4) |

On the spawn continent's coast only ★ entries are used, which keeps the hamlet ring (cozy study,
finding 1). Rare-village hosts get a floor: each continent with a zone that lists a host keeps at
least one patch of it, so the per-continent rare villages find a site.

## Checks phase 3 would add

- The biome audit per zone (already in the mod) gains a pass/fail: the share of each zone's
  points that land on a biome from its table.
- Rare-village sites with and without, on the three rig seeds (tonight's numbers as the baseline).
- Cobblemon: each zone's table covers the spawn tags the pack's Pokémon need (design §7).
