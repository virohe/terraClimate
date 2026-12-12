# Changelog

## 0.3.1 — 2026-12-12

Needs Terra Continental 0.22.0.

- **The climate reads Terra Continental's water map** instead of measuring the land itself. Terra
  Continental now measures the ground on the same 512-block grid and labels the lakes (water the sea
  does not reach, under its `lake_km2`, 50 km² by default), and gives those lakes land biomes
  instead of ocean. The climate counts the same lakes as land, so the two agree, and the land is
  measured once per world, not twice. The climate itself is unchanged: same heights, same lakes.
  The "Measuring the land" picture on the loading screen now comes from Terra Continental.

## 0.3.0 — 2026-12-12

Needs Terra Continental 0.20.0.

- **The climate shows its work on the loading screen** (TI-106). Each step posts a picture
  through Terra Continental's stage API:
  - **Measuring the land**: the ground as it is sampled (the coarse pass, then the fine pass
    near land). The view then zooms onto the land, because at 300 km the continents are specks.
  - **Carrying moist air in from the sea**: 22 frames of the wind march, as the moisture streams
    inland.
  - **Rain and rain shadow**, then **Warmth** (latitude, the sea's mildness, height).
  - **Climate zones**, in the prototype's colours.
  - **Laying out the biomes**, each region in its atlas colour.
  `ClimateModel` takes an optional `Watcher`; tools and tests run it unwatched.
- Built against Terra Continental 0.20.0 (the stage API), and requires it.

## 0.2.0 — 2026-12-06

The user's 2026-12-06 playtest finds (world 96). Every seed's biomes change a little.

- **Fallen logs only in old forests, and rarer** (TCL-2). An oak log lay in a birch-only Temperate
  Grove, there were too many, and they read as old growth. They now lie only in old growth birch,
  old growth pine and spruce taiga, BWG's black, forgotten and overgrowth woodlands, dark forest and
  redwood thicket, each with its own wood, a third as often. Aspen, maple, zelkova and ebony logs are
  gone.
- **Fewer glades** (TCL-4): open glades cover 7% of a forest instead of 15%.
- **Plains pockets big enough for a village** (TCL-3): plains, sunflower plains and snowy plains
  pockets are 2-4 km2 (other pockets stay 0.8-3). Prototype and mod changed together.
- **No windswept strips across the lowlands** (TCL-5): the game's windswept hills, gravelly hills
  and windswept forest no longer override the climate's biome; the region's own biome takes that
  rough ground.
- **No river biome on dry ground** (TI-113): where the game picks a river biome more than 3 blocks
  above the sea (river noise with no river under it), the climate's biome is used. In world 96 it
  made a bare "clearing" in a dark forest.
- **Loading messages** (TI-106): "Measuring the land for the climate", then the climate and biome
  layout steps, under the loading map.
- **Climate animation** (TCL-1): `prototype/animation/` is a page that plays the model's run (moist
  air on the wind, rain, warmth, zones); `frames.py` writes its data from a prototype heightfield.
- Built against Terra Continental 0.18.0.


## 0.1.1 — 2026-12-06

- Docs: DESIGN.md names Terra Continental's command `/terracontinental` (it was `/continental`).
  No change to the mod; built against Terra Continental 0.17.0.

## 0.1.0 — 2026-12-06

- The biome layout in the mod (user, 2026-12-06: "let's build the mod!"), now the default
  (`biome_placement = "regions"`): the prototype's proposal, step for step. The cool rainforest only
  on its most extreme quarter (the rest boreal or temperate), tiers (unique biomes in one place per
  world, rare on two continents at most, regional on half the continents with their climate, fabric
  everywhere), regions matched to the land with neighbours in mind and unique places grown up to
  30 km2, companion pockets inside regions where the ground suits them, and softened forest edges.
  `Regions` replaces the one-biome-per-region layout; `ZoneTables.java` and the new `Ecology.java`
  are written from the prototype by `prototype/layout_data.py`, so the two keep one set of tables.
  The prototype's random draws (pocket places and sizes, the nudge between near-equal sites) are
  now seeded hashes the mod reproduces; mod and prototype agree on every land cell of 26 seeds.
  Saved grids are format 4 (latitude and the sea's influence, for the redwood coast); older grids
  keep their whole cool rainforest. The layout takes about half a second when a world loads.
- Prototype, the user's tier sheet applied (2026-12-06): red rock valley unique, cherry grove rare,
  bamboo jungle and bayou regional, rose fields fabric. Six biomes placed for the first time where
  their biome tags put them: skyris vale (rare, cool temperate table), cypress swamplands and
  wetlands (regional, lake pockets in temperate grove and zelkova forest), mangrove swamp (rare,
  jungle shore pocket), rugged badlands (regional, badlands ridges), windswept savanna (rare,
  savanna plateau ridges). `biome_look.GAME_PLACED` records the family of the 14 biomes the game
  places by terrain (peaks, slopes, hills, coasts), for a later climate-aware choice. The stands
  biome tag gains the four new wooded biomes. Fixed: a rare biome that lives only in pockets never
  got a continent, so its pockets were always removed (ebony woods 0 -> 25 worlds of 26, white
  mangrove marshes 0 -> 20); a unique biome no longer spreads over the last regions a rare one is
  waiting for. Cherry grove (now rare) grows as hollows in the sakura valley (user, 2026-12-06):
  sakura, unique, holds the world's one geothermal valley, which left cherry in 2 worlds of 26; small
  rare pockets keep their edge (the forest-edge bridge erased them whole). On 26 seeds: cherry in 23
  worlds, new biomes in 10 (skyris vale) to 24 (rugged badlands), walls 5%, 93% of changes soft.
- Variety inside a biome (user, 2026-12-05: "lets try it"), on by default, `[variety] inside_biomes`
  in terra_climate-common.toml. Every wooded biome's trees grow in stands: open glades on about 15%
  of the forest, thick stands at twice the density on about 20%, the biome's own density between,
  following a noise about 100 blocks across (`terra_climate:stands`, wrapped round each biome's own
  tree placement, so BWG and vanilla forests alike). Groves of old trees (big oaks, tall birches,
  giant spruces) on about an eighth of some forests; drifts of one flower in temperate forests and
  plains; fallen logs (`terra_climate:fallen_log`, with moss and mushrooms) in the thicker half of
  most forests. `prototype/variety.py` is the noise's reference and preview; `variety_data.py`
  writes the data files from the climate families. Rig, same seed with it on and off: glades and
  thick stands show in dark and birch forest, 72 fallen logs in 1,400 chunks of dark forest (none
  off), flowers on top in a birch forest 15 -> 328.
- Tier list as a spreadsheet (`prototype/tier_list.xlsx`, written by `tier_sheet.py`) for the user to rearrange, laid out like the report's tier table (families down, tiers across, one biome per cell in its map colour). It suggests a family and tier for 20 unplaced biomes from their biome tags (italic, with the tags as a comment); `--from` rebuilds it keeping an edited sheet's moves.
- Climate tags for the cool rainforest family (user, 2026-12-05): redwood thicket, forgotten forest,
  black forest, dacite ridges and dacite shore are all BWG climate cold and wet (BWG had redwood as
  hot and forgotten forest as temperate); weeping witch forest is temperate instead of cold. These
  feed `c:is_cold`, which Cobblemon's cold spawns read. The mod now loads after BWG so the tag
  removals apply, and checks the families at every server start (one log line each).
- Prototype, distribution (user, 2026-12-05): the cool rainforest family regrouped (black forest out
  of cool temperate, forgotten forest out of temperate, weeping witch forest to temperate, dacite
  ridges and shore added, with their own pockets on the redwood coast); a complete tier list for
  all 70 placeable biomes, checked, with nine more fabric biomes; orchard is never a forest edge,
  only a foothill pocket; a unique biome outranks rare ones in its zone and needs room for 8 km2
  (grows to 30 at most); `scale_study.py` gives the size reference. On 26 seeds: redwood thicket
  one place in every world, walls 4%, 94% of changes soft, 11 biomes per continent.
- Prototype distribution study (user, 2026-12-03: special biomes should feel one-of-a-kind,
  walks should pull you on): `biome_look.py` gives every table biome a climate family (one map
  hue per family) and an openness step; `distribution_study.py` measures places per biome,
  border kinds (same family, soft step, wall), 6 km walks and biomes per continent on 26 seeds;
  `ecoregions.py` tries the layout options (tiers, strict cool rainforest, provinces, basins,
  gradient, neighbours, ecotones) and a combined proposal. Pocket maps use the family colours.
  Prototype only; the mod is unchanged.
- Prototype matches the mod exactly again: its latitude wobble and its pocket draws now use the
  mod's `java.util.Random` stream, and a sky-island pocket picks cloud forest or temperate per
  cell, as the mod does. Zones and region biomes agree on every land cell of 26 seeds (they
  agreed on 89% of land before; the mod's output is unchanged).
- Lakes and river valleys below sea level are not coast: water bodies under 50 km2 that the sea
  does not reach count as land for the climate, so they lend no sea air and no maritime mildness
  (user, 2026-12-01, from the continent explorer).
- New defaults (user, 2026-11-30): harsh lands get the warm coastal fringe (`harsh_lands = fringe`),
  the arid guarantee is on at 25 km2 within 60 km (`arid_guarantee_km2 = 25`), and at most one
  harsh continent per kind stays harsh (`harsh_cap = 1`; which one: poleward or nearest the
  subtropics, then larger, then more sheltered, then more geothermal basins, then the seed). A
  frozen continent the cap softens gets rain with its warmth, so its dry interior turns steppe
  rather than sand desert at 60 degrees north (`defaults_study.py`, 26 seeds).
- Biome placement `regions` (phase 3, experimental): each zone of a continent is cut into large
  regions with one biome each and no biome twice on a continent, matched to the regions by
  wetness, height and coast; `region_km2` sets the size. Rare villages' host biomes get no
  help: a rare village is a find, not a guarantee (user, 2026-12-01). Same regions as the
  prototype (`region_tables.py`) cell for cell, given the same climate grid.
  The tables move to `ZoneTables` (plain data). Saved grids are format 3 (region size).
- Design doc (DESIGN.md), approved 2026-11-29.
- Phase 1: climate-map prototype on Terra Continental's real geography (`prototype/`).
- Prototype: `compare_scales.py` puts two latitude scales side by side on the same land.
- Latitude scale is now 1° per 1 km (was 1° per 2 km), after the phase 1 maps: DESIGN.md §3.2, §12 and the prototype default.
- DESIGN.md: spawn climate roll and pull (§5.2), harsh lands and their pockets (§5.3), ice cap only far north and on peaks; decisions 12-22.
- Prototype phase 1b: spawn climate roll and pull, cool temperate and highland meadow zones, ice cap
  only far north and on peaks, harsh lands with pockets (geothermal valleys, sheltered sea valleys,
  desert oases, sky islands), the warm-fringe and cap-one-each variants (`night_batch.py`), and the
  spawn coast's cozy share and hamlet-ring arcs in the census.
- Phase 2 start: the mod. Builds the climate grid when the overworld loads (TC's ground estimate,
  never biomes), a Java port of the prototype model that matches it cell for cell, and serves
  temperature and vegetation through Terra Continental's climate hook, with altitude from each
  lookup's own height. Writes `<world>/terra_climate/` evidence (zone map; biome audit with
  `-Dterraclimate.audit=true`).
- The climate maps onto vanilla's biome table by row (frozen, boreal, temperate, hot-wet, hot-dry),
  not as a thermometer: the first rig run put jungle-climate land in badlands and warm-temperate
  land in jungle. Rig, seed 6703912849925116729: tropical rainforest now gets jungle, BWG tropical
  rainforest and fragment jungle; arid gets desert and badlands.
- The climate grid is saved in the world (`data/terra_climate/climate_grid.dat`) and read back on
  every load (175 ms), checked only against the seed, so a world keeps its climate through updates.
  The open sea is sampled at twice the spacing. Most of the first-load time is Terra Continental's
  giant solve, which every new world pays anyway.
- The spawn climate roll is a splitmix64 hash of the seed in both the mod and the prototype, so
  their maps agree (java.util.Random's first draw gave 6 Mediterranean spawns in 26 seeds).
- Prototype: arid coverage (§5.1) has two candidate fixes, a latitude shift and a "cold current"
  trait that dries one subtropical continent in reach (`coverage_study.py`).
- Settings (`terra_climate-common.toml`, new worlds only): `spawn_climate` (roll or one for every
  world), `harsh_lands` (`pockets`, or `fringe`: variant B, a warm coast first), and
  `arid_guarantee_km2` (the cold-current coverage fix; 0 = off). Both options match the prototype
  cell for cell.
- `/terraclimate`: the zone, temperature and wetness where you stand, and the spawn climate.
- Prototype: the cold current dries up to three continents when one cannot carry the target.
- Patch variety (the wander along zone edges) comes from a cheap local noise instead of TC's climate
  noise, so the hook no longer evaluates TC's noise per lookup. Pregen benchmark on world 95: 24.3-24.4
  chunks/s with Terra Climate (either way) against 26.1 with Terra Continental alone; the lookups
  themselves cost about 0.15 ms a chunk, so the gap is most likely the biomes it picks there.
- Checked on the rig, seed 6703912849925116729: cave biomes unchanged (lush, dripstone and deep dark
  within a few tenths of a percent at every height). Rare villages: fewer sites (forgotten 1 -> 0,
  abandoned 11 -> 8), since the climate makes BWG's forgotten forest rarer near spawn.
- Over open sea the temperature wanders more (a 1.8 km noise): the ocean variants follow temperature,
  and by latitude alone their edges ran as straight east-west lines (rig biome map, seed
  6703912849925116729).
- Rare villages, three seeds on the rig with and without Terra Climate: abandoned 27 vs 30 sites,
  forgotten 1 vs 2, pumpkin patches 9 vs 17. For phase 3's tables.
- Phase 3, experimental and off by default: `biome_placement = "tables"` lets Terra Climate pick each
  surface land biome from its zone's table (`BiomeTables`, first tables from
  `studies/phase3-zone-tables.md`), in patches about 768 blocks across; oceans, rivers, beaches,
  peaks, mushroom fields and caves keep the game's pick, and the spawn continent uses only biomes on
  Terra Towns' cozy list. Saved with the world's climate, so a world keeps its placement. Rig, seed
  6703912849925116729: fragment jungle is the commonest tropical biome, redwood thicket the
  commonest on the cool rainforest coast, 8 of 8 hamlets.
- The grid file (format 2) also keeps the spawn continent's cells and the placement; format 1
  files are still read.
