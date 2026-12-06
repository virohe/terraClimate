# Terra Climate — design

*Approved 2026-11-29 (draft 2, with your answers in §12). A new mod for the Terra Incognita pack (NeoForge 1.21.1). It decides
where each climate lies, which biome grows there, and how the sky and weather feel. Terra
Continental (TC) keeps the land; Terra Towns (TT) keeps the settlements.*

---

## 1. Why this mod

Today a biome is chosen by two noises, temperature and humidity, that know nothing about the
land. The 2026-11-29 seed scans showed what that costs:

- About 84 surface biomes share the land, about 1.2% each. The ones you love most are among
  the rarest: BWG **fragment jungle** (karst pillars) is about 0.5% of land, **redwood
  thicket** 0.3–0.5%. On the spawn continent they drop to 0–0.2% and 0.1–0.5%.
- Fragment jungle lives only in one of BWG's three TerraBlender regions, about 24% of the
  map, and even there it needs the warm band and the wettest humidity band at the same time.
- Redwoods need warm, mid-humid, inland, low-erosion ground. BWG has no cool, wet redwood, so
  the Pacific Northwest look can't happen by chance.
- The temperature noise is continent-sized, so each continent sits in about one climate. One
  continent was a third jungle; several had no jungle at all.
- TC's spawn fix (`SpawnClimateMask`, temperature × 0.4 on the spawn continent) stops a frozen
  spawn, but it also keeps spawn out of the warm band almost entirely. Spawn comes out as
  weeping witch forest, temperate grove and dark forest, over and over.

The fix isn't another round of tuning noise weights. Climate should come from the geography TC
already builds, the way it does on Earth: oceans, mountains, latitude, wind.

## 2. Goals and non-goals

**Goals**

1. **Climates you can explain.** Standing anywhere, you can say why it is wet or dry, hot or
   cold: "west coast, mid-latitude, mountains behind it, so of course it's rainforest."
2. **Climates stretch across continents** the way real ones do. Travelling to find a climate is
   the adventure.
3. **No sudden, illogical bands.** Climate changes sharply only where Earth's does, at a ridge or
   a coast. Over open land it changes gradually, through transition biomes.
4. **Nothing you love is missing.** Every world has reachable temperate rainforest, tropical
   rainforest (with fragment jungle), desert and frozen land.
5. **Fragment jungle wherever it's warm and wet; redwoods and their kin wherever it's cool and
   wet.** Biome choice follows climate, not which mod's region a point fell into.
6. **Each continent has a character:** lush, volcanic, misty, ancient. A little sci-fi.
7. **A redwood coast at spawn is rare but possible**, about one world in ten, and gets the spawn
   hamlet when it happens.
8. **Weather is part of a climate:** fog, drizzle and overcast skies where it's wet.
9. **You choose before creating a world:** presets, zone sizes, spawn pull, which biomes appear.
10. **Room for more biome mods**, as long as they only add biomes.

**Non-goals**

- **Terrain.** TC owns every landform. Terra Climate reads the land and never shapes it.
- **Caves and caverns.** A separate later project. Cave biomes keep their current selection.
- **Survival temperature** (freezing, heat stroke) and **seasons.**
- **Old worlds and seeds.** As everywhere in this pack, early development: no compatibility.
- **Terralith or other terrain-reshaping biome mods.** Already decided against.
- **Terrain density-function optimization.** Deferred until climate and caves have settled.

## 3. The climate model

### 3.1 The idea in one picture

```
            NORTH  (cold)
   wind →→→→→→→→→→→→→→→→→→→→→→→   mid-latitude westerlies
   ~~~~~ |  wet  ▲▲▲  dry   steppe     |~~~~~
   ocean | rain- ▲▲▲  rain  cold in    | ocean
   ~~~~~ | forest▲▲▲ shadow winter-ish |~~~~~
         west coast  range  interior    east coast
            SOUTH  (warm)
```

Four forces, in the order they apply:

1. **Latitude** sets the baseline temperature, and the large-scale rain belts.
2. **Prevailing wind and the ocean** decide which coasts are mild and wet and which interiors are
   dry and extreme.
3. **Rain shadow**: mountains wring the moisture out of the wind, so the land behind them is dry.
4. **Altitude**: higher is colder. Peaks are alpine even in the tropics.

Put together, the Pacific Northwest is not a special case. It is what you get on any windward
coast at cool mid-latitude with mountains behind it, and the same rules give you Norway's
fjords (which TC already sculpts), the Atacama, the Amazon and Patagonia's dry side.

### 3.2 Latitude

TC's world is finite: a soft border at 150 km radius. That gives Terra Climate a north and a
south to work with.

- **North is cold, south is warm** (−z is north in Minecraft). Spawn sits at mid-latitude, about
  45°.
- **Scale: 1° of latitude per 1 km** (decided). The Tropic of Cancer is then about 22 km
  south of spawn, the Arctic Circle 22 km north, the equator 45 km south and the pole 45 km north.
  North of the pole is ice cap. TC's land ends about 60 km from spawn, so at this scale it spans
  the equator to the Arctic; at 1° per 2 km (the first choice) the equator and the pole fell in
  open ocean and the 60 km reach held little frozen or tropical land (phase 1 maps, 2026-11-30).
- **South of the equator the world mirrors** into a southern hemisphere (decided): tropics
  again, then southern subtropical deserts toward the border.
- The scale is the default of a world setting (§9). Smaller zones put every climate closer to
  spawn; larger zones make the journey longer and each climate wider.
- **Latitude lines are not straight.** A very slow noise bends them by a few degrees, and the
  ocean bends them more (§3.3), so no climate edge runs dead east–west for long.

Latitude also gives Earth's rain belts, which matter as much as temperature:

| Belt | Latitude | Effect |
|---|---|---|
| Equatorial | 0–10° | Rain almost everywhere: tropical rainforest |
| Subtropical high | 20–35° | Sinking dry air: the great deserts, most of all on west coasts and interiors |
| Westerlies | 40–60° | Storms off the ocean: wet west coasts, drier interiors |
| Polar | 65°+ | Cold, and dry because cold air holds little water |

### 3.3 Prevailing wind and the ocean

Wind direction comes from latitude, as on Earth (decided: the same pattern in every world, so
it can be learned):

- **Trade winds** (0–30°) blow from the east, so east coasts are the wet ones in the tropics.
- **Westerlies** (30–60°) blow from the west, so west coasts are wet at mid-latitude.
- **Polar easterlies** (60°+) blow from the east again.

The model carries moisture with the wind:

- **Over the ocean**, air picks up moisture: more from warm seas, less from cold ones.
- **Over land**, it gradually rains out. The further inland, the drier.
- **The ocean moderates temperature.** Coasts are mild (warmer winters in the north, cooler in the
  south). Interiors are extreme. Minecraft has one temperature per place, not seasons, so
  "extreme" shows up as the interior being pushed one band further from temperate than the
  coast at the same latitude.
- **Only the sea is the sea.** Water bodies under 50 km² that the sea does not reach (lakes, river
  valleys below sea level) count as land: they lend no sea air and no coast (user, 2026-12-01).
- **The subtropical dry belt** (about 20–35°) rains out less on flat land whatever the sea
  supplies: sinking air, as off California, Morocco or Chile. A flat windward coast there comes out
  savanna or Mediterranean; mountains still wring rain out of it.

### 3.4 Rain shadow

As the wind meets a mountain range it rises, cools and rains. The windward slopes and the coast
in front of them are the wettest land in the world. Past the crest, the air sinks dry. TC already
knows its ranges, crest lines and giant peaks, so the shadow lands exactly behind the real
mountains you see.

- The wet-to-dry change at a crest is **sharp**, within a few hundred blocks, because that is what
  a crest does.
- A long gap between ranges, or a large lake, lets the air pick moisture up again.
- An isolated giant peak casts a short, narrow shadow; a long range casts a long one.

### 3.5 Altitude

Temperature falls with height above sea level. TC's heights are already in the noise router
(the `depth` function), so this term costs almost nothing.

- High ground is cooler: a warm coast can rise through temperate forest to spruce and then bare
  alpine rock and snow.
- Altitude gives a **cloud forest** band too: wet slopes in the warm belt at middle height. It is
  a natural home for misty biomes.

### 3.6 What comes out

For every point the model gives:

- **temperature** and **wetness**, scaled to Minecraft's own ranges (temperature −1…1 with its
  five bands, vegetation/humidity −1…1 with its five bands), so anything that reads them still
  works.
- **a climate zone**, a simplified Köppen class that biome placement uses (§7):

| Zone | Where it comes from |
|---|---|
| Ice cap | Only beyond about 80° and on high peaks (decided 2026-11-30): the rest of the frozen north is tundra and snowy taiga you can live in, rough |
| Tundra | Polar coasts and high plateaus |
| Boreal | Cold, moderately wet: taiga |
| **Cool rainforest** | Windward coast, 40–60°, mountains behind: redwood, PNW |
| Temperate | Mid-latitude, moderate rain: broadleaf and mixed forest |
| Continental / steppe | Mid-latitude interiors and rain shadows |
| Mediterranean | West coasts at 30–40°: dry summers, scrub, olive-like groves |
| Arid | Subtropical high, deep interiors, rain shadows in the warm belt |
| Savanna | Warm, with a dry season: the edge between arid and tropical |
| **Tropical rainforest** | Equatorial belt, and windward tropical coasts: jungle, fragment jungle |
| Cloud forest | Warm, wet slopes at middle height |
| Alpine | High ground at any latitude |

### 3.7 How it is computed

Biomes are picked per 4-block cell, many millions of times per world, before any chunk exists. So
the expensive part is done once:

1. **A climate grid for the whole world**, computed when the world is created, alongside TC's
   world plan, and saved in the world. About 512 blocks per cell: 586 × 586 cells for the 300 km
   world, roughly the same work as TC's plan (~15–20 s, shown on the loading map).
   - The wind march (moisture carried cell to cell) and rain shadows are done here, on the grid.
   - The grid reads TC's land itself (height, coast, ranges), **never biomes**. Biomes come from
     climate, so reading them back would be circular.
2. **Per point**, the grid is interpolated and two cheap local terms are added: altitude from the
   router's height, and a little patch noise so zone edges look natural, not pixelated.
3. **Sharp edges stay sharp.** Where the grid jumps (a crest, a coast), the edge follows TC's crest
   line or coastline instead of being blurred across a grid cell.

## 4. Continent traits

Each continent gets one trait from the plan, seeded per world. A trait nudges the physics; it
never overrides it. A misty continent at the equator is a misty jungle, not a misty taiga.

| Trait | Nudge | Feel |
|---|---|---|
| **Lush** | Wetter by about one band | Dense forest everywhere, few dry patches |
| **Volcanic** | Warmer, basalt and ash biomes favoured, ash haze | Sci-fi, hostile, dramatic |
| **Misty** | Fog and overcast more often, cloud forest at lower height | Brooding, PNW at any latitude |
| **Ancient / old-growth** | Giant-tree biomes favoured (redwood, old-growth spruce and birch, mega jungle) | Primeval |
| **Bright / open** | Drier by a band, meadows and savanna favoured | Open views, easy travel |
| **None** | — | Plain physics. Most continents. |

- A trait shifts temperature or wetness by **at most one band** and changes which biomes are
  favoured within a zone. It can't move a continent into a climate its geography rules out.
- A sky tint and fog colour per trait (§8) is where the sci-fi feel comes through without
  breaking the logic.
- **No strange continents, but strange biomes where they make sense** (decided). The trait list
  stays natural; the odd, otherworldly biomes from BWG and other mods are kept and placed in the
  climate that fits them (glowing or alien-looking flora in a misty cloud forest or a volcanic
  coast, say), not gathered onto one weird continent.
- Traits are a guarantee tool too (§5).

## 5. Coverage guarantees and the rare spawn coast

### 5.1 Every major climate is reachable

After computing the grid, the plan takes a census of the land within **60 km of spawn**
(decided). It requires at least a minimum area of each of:

- cool rainforest
- tropical rainforest (fragment jungle eligible)
- arid
- frozen (tundra or ice cap)

If one is missing it adjusts, in this order, each step small and seeded:

1. Shift the latitude offset slightly (move the whole world a degree or two).
2. Give a suitable continent a trait (Lush on a warm coast, for instance).
3. As a last resort, nudge the wind on one continent.

This is the same pattern TC uses to guarantee its rare villages on every continent. The census
runs at world creation and is logged, so a map sweep can count how often each step was needed.

**Measured (2026-11-30, 26 seeds at 1° per km).** Cool rainforest, tropical and frozen land are
always in reach (at least 61 km² each). Arid is not: 9 seeds have under 60 km², the worst 10.
Two fixes were tried on those 9:

- the latitude shift (step 1) works on 6, and on one seed needed −3°, which left the spawn coast
  29% cozy and broke the hamlet ring;
- a **cold current** (a trait: a cold offshore current, the Atacama's cause) that dries the best
  subtropical continent in reach, then up to two more, works on all 9 (61–73 km²), and in game on
  Sinnoh (14 → 70 km², real desert). It costs some tropical land on a few seeds.

The mod has the cold current as the setting `arid_guarantee_km2` (0 = off). Waiting on your pick.

### 5.2 Spawn: a rolled climate and a pull

`SpawnClimateMask` today squeezes the whole spawn continent toward the middle of the temperate
band. Terra Climate replaces it with a **spawn climate rolled per world** and a **pull** toward it.

**The roll.** Each world draws its spawn climate (decided 2026-11-30: almost always temperate,
with rare alternatives to explore):

| Spawn climate | Share (to tune) | Look |
|---|---|---|
| Temperate | most worlds | Broadleaf and mixed forest, plains, meadows |
| Redwood coast | 1 in 10 (decided) | Cool rainforest on the windward coast |
| Mediterranean | rare | Warm dry coast: scrub, olive and cypress look, chaparral |
| Maple / boreal edge | rare | Autumn maple and birch, cool but not snowy |
| Cherry highland | rare | Cherry groves and meadows on high ground near spawn |

**The pull.** The spawn continent's temperature and wetness are nudged toward the rolled
climate, strongest at spawn and fading over the continent, so the physics still shows (rain
shadows, a drier interior) but the coast reads as the chosen climate.

**The hamlet coast is non-negotiable** (decided 2026-11-30). Terra Towns rings the spawn
continent's coast with hamlets, and its coast finder (`CoastalSpawnFinder`) accepts only a fixed
list of cozy biomes. The pull has to leave enough cozy coast for the whole ring. Each alternative
spawn climate needs its coastal biomes to count as cozy. The options to look into (open):

- extend the cozy list biome by biome (Mediterranean and new biome mods' mild biomes);
- or make "cozy" a climate rule: Terra Climate tells Terra Towns which zones are settle-able,
  and a biome counts when its zone does, so new biome mods need no list edits.

The prototype measures, for each spawn climate, the share of the spawn continent's coast that
lands in its settle-able zones. TC chooses the hamlet coast today (`SpawnVillagePlanner`), so TC
exposes a hook for Terra Climate to score coasts (§6.2); TC itself never depends on Terra Climate.

### 5.3 Harsh lands and their pockets

Latitude alone can make whole continents unlivable: on seed 6703912849925116729 two continents
of about 200 km² come out 100% tundra and ice cap. Hot and dry is milder in the phase 1 maps
(no large continent mostly desert), but the same rules cover it.

**A harsh continent stays harsh, with pockets** (decided 2026-11-30): about 70–85% frozen or
desert, so it reads as the far north or the great desert, holding habitable pockets worth sailing
to. How many harsh continents a world has is whatever latitude gives; a cap of one each is an
experiment to try.

**Pockets per harsh continent of about 200 km²** (decided): one big (5–15 km², a hidden land),
three to five medium (1–4 km², a valley or basin a town fits in), and a scatter of small ones
(under 1 km²: a hot spring, an oasis) to find while crossing.

**What makes a pocket.** All four kinds (decided), each with a cause the player can see:

| Kind | Where | Look |
|---|---|---|
| Geothermal valley | Any low basin in frozen land | Steaming hot springs, lush ground among the ice |
| Sheltered sea valley | Fjord heads and low coastal valleys open to the sea | Boreal or temperate forest inside a frozen land |
| Desert oasis | Low basins in desert, spring-fed | Water, palms, grass |
| Sky island | High ranges in desert that catch rain | Cool forest on the mountains above dry plains |

**Mythic but explained** (decided): a pocket may be clearly out of place (flower meadows and
cherry by a glacier, jungle in a desert basin) as long as its cause shows (steam, springs, the
range catching cloud). The land of Ariani is the model.

**Settlement**: Terra Towns' villages on a harsh continent favor its pockets, but enough pockets
stay unsettled to explore (decided).

## 6. The mod boundary with Terra Continental

Terra Climate depends on TC, one way. TC doesn't know Terra Climate exists. TT only sees biomes.

### 6.1 What moves from TC to Terra Climate

| Piece | Where it is in TC today |
|---|---|
| `SpawnClimateMask` | `density/SpawnClimateMask.java` |
| Its config | `[biomes] temperate_spawn_strength / _inner_factor / _outer_factor` |
| The climate density functions | `data/terra_continental/worldgen/density_function/climate/` (`temperature_large`, `vegetation_large`, `large/`, `climates/`) |
| The router's climate entries | `resourcepacks/terrain`: `noise_router/temperature` (with the spawn blend) and `noise_router/vegetation` |
| The world-type copies of those | the climate parts of `noise_settings/overworld_large` and `overworld_climates`, regenerated by `make_world_types.py` |

TC keeps a plain noise climate as a fallback, so it still runs alone (decided). Terra Climate
overrides it when installed.

### 6.2 What TC must expose

A small read-only API that Terra Climate calls:

- **Land**: height and land/ocean at any point, from the terrain itself (continentalness and
  depth), **not** from the biome. Today the plan's land test reads the ocean biome; that is fine
  for TC, but Terra Climate needs one that doesn't loop back through climate.
- **Ranges**: crest lines and giant peaks (`GiantRange`), for rain shadow and sharp edges.
- **Continents**: the list of continents with their land, coasts and the spawn continent
  (what `/terracontinental continents` reports).
- **The world**: seed, border radius, sea level.
- **Lifecycle**: a "plan is building / ready" hook, so the climate grid is computed in the same
  loading screen, shown on the loading map, and saved next to `world_plan.dat`.
- **Spawn coast scoring**: a hook where Terra Climate rates the candidate coasts the spawn-village
  planner considers.

**Built so far (phase 2, 2026-11-30).** Two pieces were enough to run:

- the ground estimate already public (`WorldPlan.groundFunction`): Terra Climate samples it on its
  own grid, so its land test never reads biomes;
- **the climate hook** (`api/ClimateHook`, density-function type `terra_continental:climate_hook`):
  the router's temperature and the vegetation base go through it. With no provider set it is TC's
  own climate, unchanged; Terra Climate sets a provider when the overworld loads. A provider that
  doesn't need TC's value says so, and TC skips its noise.

Spawn coast scoring was not needed: with the pull, Terra Towns found all 8 hamlet sites on every
rig run (five seeds, five spawn climates).

### 6.3 Things to be careful about

- TC's world types copy the noise settings. Overriding the router entries in one place is not
  enough; the copies must change too, and `WorldTypeCheck` must agree.
- Load order: Terra Climate's data has to win over TC's for the moved files, or TC should simply
  stop shipping them once Terra Climate exists.
- TC's tools that read biomes (`/terracontinental biome_map`, `dump_biomes`, the AFK pregen's stored
  biomes) keep working, because they read whatever biome source is in place.

## 7. Biome placement by zone

### 7.1 How a biome is chosen

Two possible ways:

- **A. Feed the computed temperature and wetness into Minecraft's normal biome selection** and
  let vanilla, BWG and other TerraBlender regions pick. Simple and compatible, but the regions
  still compete: fragment jungle would stay locked in its 24% region.
- **B. Terra Climate picks the surface biome itself** from a table: zone → list of biomes with
  weights, spread in patches by a variety noise. Oceans, beaches, rivers, peaks, mushroom islands
  and cave biomes are still chosen the normal way, from the terrain noises.

**Decided: B.** It is the only way to say "fragment jungle wherever it's warm and wet".
The table is data (JSON, one file per zone), so adding a biome mod means adding table entries.

Examples of the starting table:

| Zone | Biomes (first ideas) |
|---|---|
| Cool rainforest | BWG redwood thicket, coniferous forest, old-growth spruce taiga, BWG maple forest, mossy and fern forests, rocky stony shores on the coast |
| Temperate | forest, birch and old-growth birch, BWG temperate grove, dark forest, meadow edges |
| Tropical rainforest | **BWG fragment jungle**, jungle, bamboo jungle, BWG rainforest |
| Cloud forest | sparse/misty jungles, BWG weeping witch forest, mossy highlands |
| Arid | desert, badlands, BWG red rock and dune biomes |
| Savanna | savanna, windswept savanna, BWG baobab and prairie |
| Boreal | taiga, snowy taiga, BWG boreal |
| Tundra / ice cap | snowy plains, ice spikes, frozen peaks |

Transitions are part of the table: each zone lists which biomes it blends through toward each
neighbour, so savanna sits between desert and jungle, not a hard line.

**One biome per region (user, 2026-11-30; built 2026-12-01).** The first tables spread a zone's
biomes in patches about 770 blocks across, so a continent repeated each of them dozens of times
and read as noise. Now, per continent, each zone's land is cut into regions of about
`region_km2` (deterministic k-means on the grid), and each region gets its own biome:

- **No repeats**: a zone never gets more regions than the biomes its continent has not used yet,
  so a small table makes bigger regions instead of repeats.
- **Geography picks the biome**: each table entry says what kind of region suits it (dry or wet,
  low or high, inland or coastal), and regions are matched to biomes by their rank among the
  zone's regions (the wettest region gets the wettest biome).
- **Spread across continents**: a biome another continent already has costs more, so continents
  differ.
- **Rare villages get no help** (user, 2026-12-01): a forgotten village or a pumpkin patch is a
  find, not a guarantee, and no part of the town game. Their host biomes are ordinary entries;
  the placement and the climate never bend for them.
- **Spawn continent**: only Terra Towns' cozy biomes, where the zone has any.

**Pockets inside regions (proposed, prototype `accents.py`).** One biome per region leaves big
plain stretches: an oak forest region meeting a plains region along a line. The user wants
texture inside a region instead: a pocket of weeping witch forest in a dark forest, an orchard
on the foothills of an oak forest. So each region keeps its main biome, and gets one small
pocket (about 1 to 3 km²) per 8 km² of region, at most four, each a companion biome from the main
biome's accent list, sited by the land: `valley` (low ground among higher), `foothill` (lower
slopes at the foot of high ground), `ridge`, `wet` (windward), `dry` (lee), `lake`, `shore`, or
`any`. Pockets may repeat a biome that is a main elsewhere; "no biome twice" stays a rule about
regions. On 26 seeds at 25 km² regions this lifts what a 3 km walk meets from 4 biomes to 5
(median), and a continent's biomes (100 km² and up) from 10 to 18, with pockets of a median
1.6 km² covering 16% of the land.

Region edges follow the 512-block grid, jittered by noise so they wave. The prototype
(`region_tables.py`) and the mod (`Regions`) give the same biome on every cell for the same grid.


### 7.2 Other biome mods

Prefer mods that only **add biomes through TerraBlender**: Biomes O' Plenty and Regions
Unexplored are the first two to try (decided). Avoid terrain-reshaping mods.

Each new mod passes these checks before it joins the pack:

1. **Cobblemon spawn tags.** Critical: a biome missing from Cobblemon's spawn biome tags has no
   Pokémon at all. Every biome Terra Climate can place must be in at least one tag. A script lists
   any that aren't, and the pack adds tag entries where needed.
2. **Generation cost** on `tools/pregen_bench.sh`. BWG's terrain passes once took 78% of
   generation time; a new mod must not repeat that.
3. **TT's lists**: spawn-hamlet biomes and village biomes, so towns and hamlets can stand in the
   new biomes.
4. **Surface rules and features** still work when the biome is placed by Terra Climate rather
   than by its own region.
5. **Fits a zone.** A biome that fits no climate (floating islands, say) can be left out with a
   toggle (§9).

#### Variety without bloat (research, 2026-12-01)

With one biome per region (§7.1), a biome mod only has to **register** its biomes: Terra Climate
places them by id, so the mod's own placement and terrain never run. What a new mod still costs is
its blocks, and the biomes that repeat a type the pack already has.

| Mod (1.21.1 NeoForge) | Biomes | New blocks | Repeats BWG | Licence | Notes |
|---|---|---|---|---|---|
| Biomes O' Plenty | ~50 overworld | many: about a dozen wood sets | about a dozen (redwood, coniferous, jacaranda, maple, orchard, prairie, pumpkin patch, aspen, rainforest, shrubland, crag, tundra) | its own licence (modpack use: to verify in the jar) | TerraBlender, surface rules come with it |
| Regions Unexplored | 64–71 | many: about 20 wood sets | heavy (redwood, maple, baobab, palm, willow, pine, joshua, ...) | listed as MIT on one Modrinth page and ARR on another: check | TerraBlender |
| Terralith | ~95 | **none** (vanilla blocks only) | few | Stardust Labs licence (modpack use: to verify) | ships its own noise settings: its **surface rules** would have to be merged into TC's terrain, or its biomes come out as plain grass and stone |
| WWOO | none new | none | n/a | CC-BY-NC-ND 4.0 | reworks the vanilla biomes' features; vanilla clients can join |

**Can Terralith's terrain sit on top of ours?** (user, 2026-12-01) Not as such. Terralith has no
per-biome terrain to lift out: its landforms come from its noise settings, one global density
whose splines read continentalness, erosion and ridges, and vanilla picks the biome from the same
numbers. Shape and biome line up because both follow the noise, not because a biome carries a
shape. On TC's world those numbers describe TC's land, so Terralith's splines would replace TC's
terrain rather than sit on it. What can come across:
- everything that rides with the biome: surface rules (its look: coloured terracotta, calcite,
  snow caps, moss), features (trees, boulders, and the spikes or hoodoos that are features), and
  colours;
- a few signature landforms rebuilt as overlays in TC's own terrain, keyed to Terra Climate's
  region grid: a region adds a local term (terraces, a spire field, a basin) at whatever height
  it sits, emitted as scalars combined by vanilla `add`/`mul` (never wrapping `depth`: the 4x
  slowdown). One small port per landform, each judged on its own.
Which Terralith landforms are density and which are features is from memory, not checked in the
jar: the spike settles it.

**BWG's blocks in BOP and RU's repeated biomes?** (user, 2026-12-01) Possible, as data. Their
trees and ground cover are configured features in the jar's data, with the trunk and leaf blocks
as fields, so a pack datapack can override, say, BOP's redwood tree features to use BWG's redwood
log and leaves. BOP's redwood forest then becomes a second redwood forest (other tree shapes,
density, undergrowth) in the one redwood wood. Costs: one override per feature (two to five per
biome), redone whenever the mod changes those files; any tree built in code rather than from a
configured feature can't be retargeted; the mod's own wood blocks still exist (hidden from the
recipe viewer). To verify in the jars before relying on it. **Proposal:** drop repeats by default
(policy 1 below), and swap blocks only for the few BOP or RU biomes whose layout clearly adds
something.

**Policy.**
1. **One canonical biome per type.** When two mods both have a redwood forest, the tables list
   one (BWG's, since its blocks are already in the pack); the other never generates. Its blocks
   still exist, so they are hidden from the recipe viewer (EMI/JEI hide lists), not removed.
2. **Block budget.** A mod joins only if what it adds that the tables will actually place is worth
   its blocks: count the biomes it brings that fill a gap (a zone with fewer than four biomes, or
   none like bog, muskeg, volcanic plains, lavender fields) against its wood sets and blocks.
3. **Terra Climate's own variants first** where a gap can be filled from existing blocks: a
   datapack biome is just features and colours (an aspen tundra, a birch-and-maple hillside, a
   sparse redwood savanna edge). Free in blocks, and they fit the zones exactly.

**Recommendation.** Order the trials: (1) Terra Climate's own datapack variants; (2) Terralith,
for the most variety at no block cost, if merging its surface rules into TC's terrain proves
contained (a spike: place five Terralith biomes with tables and see what they look like);
(3) Biomes O' Plenty for the novel biomes BWG lacks, its duplicates left out of the tables;
(4) Regions Unexplored last, since it overlaps BWG the most. This revisits the earlier "BOP and
RU first" decision; nothing is installed until the user picks.

## 8. Atmosphere: fog, overcast, rain

### 8.1 Fog and overcast (client-side, safe)

- Vanilla varies fog **colour** by biome but not fog **density**. Terra Climate adds density:
  thicker, greyer fog in cool rainforest and cloud forest; morning fog in wet valleys; ash haze
  on volcanic continents.
- **Overcast**: a greyer sky and darker clouds in wet zones, eased in and out as you travel.
- All of this is client-side rendering. It changes no gameplay and can't desync anything.
- To check: how it combines with shader packs (which often draw their own fog) and Distant
  Horizons' fog settings. It must look right with DH on at long range.

### 8.2 Rain: not decided

Vanilla rain is one switch for the whole world. Each biome already decides whether rain shows
as rain, snow or nothing (deserts), but not *how often* it rains.

| Option | What it does | Cost and risk |
|---|---|---|
| **1. Local rain that only looks real** | When the world is clear, wet zones still show drizzle and hear rain; when it rains, wet zones pour, dry zones stay clear. | Client-side, safe. But gameplay still follows global weather: crops, lightning, Cobblemon's rain-only spawns. |
| **2. Real regional weather** | The server tracks weather per region; "is it raining here" answers per place. | Reaches deep into the game (`isRainingAt`, mob and Pokémon spawning, farmland). May conflict with other mods. Much bigger. |

**Decided:** build option 1 first, live with it, and decide on option 2 later.

## 9. The creation screen and presets

Built last, once the model is settled. A Terra Climate tab on the world-creation screen:

- **Presets**
  - *Balanced*: the default; every climate within reach, spawn mostly temperate.
  - *Pacific Northwest*: spawn on a cool rainforest coast, more of it, more fog.
  - *Tropical archipelago*: spawn at low latitude, warm seas, jungle and fragment jungle near.
    (Islands themselves are TC's terrain; this preset can pair with a TC setting.)
- **Zone size**: kilometres per degree of latitude (§3.2).
- **Frequency**: how often traits appear, how much patch variety inside a zone.
- **Spawn pull**: from "always temperate" to "wherever the physics put it".
- **Biome toggles**: per biome and per mod, with a warning if a toggle breaks a coverage guarantee
  (turning off every tropical biome, for instance).

Settings are stored in the world, so each world remembers how it was made. Config files hold the
defaults. (WorldWeaver's creation-screen setting must stay off, as it already is.)

## 10. Measuring

"Tests beat eyeballs" applies here too. Each change is judged on:

1. **Map sweeps.** The biome map export (`/terracontinental biome_map_settings … 64000 130 <seed>`)
   over a fixed set of seeds, at least the two scanned on 2026-11-29 and ideally 10–20. From each:
   - share of each zone, and of the loved biomes (fragment jungle, redwood thicket, rainforest)
   - coverage guarantee: every major climate present within reach, and which fix steps ran
   - **spawn coast rate**: how many seeds put the spawn hamlet on a cool rainforest coast
     (target about 1 in 10)
   - **edge logic**: how much of each zone boundary lies on a crest or a coast, and that no
     boundary jumps more than one band over open land
   - climate maps as PNGs for your eyes, beside the biome maps
2. **The pregen bench** (`tools/pregen_bench.sh`): generation speed must not drop. Climate lookup
   should be close to free; extra biome mods are where cost could come from.
3. **Cobblemon spawn coverage**: every placeable biome is in a Cobblemon spawn tag.
4. **The TT harness and the realgen rig**: hamlets and villages still stand, in the new biomes.

## 11. Phases

| Phase | What | You judge |
|---|---|---|
| 0 | Project set up: `terra-climate/`, branch off `main`, row in Open branches, this doc as `terra-climate/DESIGN.md` | — |
| 1 | **Climate map prototype.** Export TC's real geography (height, land, ranges, continents) for several seeds from the rig, run the climate model on it, draw temperature, wetness and zone maps. No biome placement. | Do the zones look logical? |
| 1b | **Spawn and zones in the prototype.** The spawn roll and pull (§5.2), harsh lands and pockets (§5.3), ice cap only far north and on peaks. Measured on the same seeds. | The maps again |
| 2 | **Climate in the game.** The grid in Java, computed with the world plan, feeding temperature and wetness into the normal biome selection. Spawn pull replaces `SpawnClimateMask`; TC's climate pieces move over. *Started 2026-11-30: running on the rig and installed in the instance (see the progress doc); TC's climate stays as the fallback rather than moving.* | Fly a world |
| 3 | **Biome placement.** Zone tables, transitions, continent traits, coverage guarantees, Cobblemon tag check. | Fragment jungle and redwoods where they belong |
| 4 | **More biome mods.** Try Biomes O' Plenty and Regions Unexplored through the checks in §7.2. | Which to keep |
| 5 | **Atmosphere.** Fog density, overcast, local rain (option 1). | How it feels, with shaders and DH |
| 6 | **Creation screen** and presets. | — |

Phase 1 is meant to be fast to iterate: the geography is exported once per seed, and the model
can be rerun in seconds while tuning.

## 12. Decisions and what's still open

Your answers, 2026-11-29:

| # | Question | Decision |
|---|---|---|
| 1 | Latitude scale | 1° per 1 km: tropics and Arctic about 22 km from spawn, equator and pole about 45 km (changed from 1° per 2 km after the phase 1 maps, 2026-11-30) |
| 2 | Beyond the equator | A mirrored southern hemisphere: tropics again, then southern deserts toward the border |
| 3 | Wind | Earth-like by latitude, the same in every world: westerlies at spawn, trade winds in the tropics |
| 4 | Biome placement | B: Terra Climate picks land biomes from its zone tables |
| 5 | Rain | Client-side local rain first; real regional weather decided later |
| 6 | Redwood spawn coast | One world in ten |
| 7 | Coverage reach | Every major climate within 60 km of spawn |
| 8 | Extra biome mods | Try Biomes O' Plenty and Regions Unexplored first |
| 9 | Traits | The list as it is: no strange continents, but strange biomes kept where their climate fits |
| 10 | Naming | Mod id `terra_climate`, tags `tcl-vX.Y.Z`, public repo `terraClimate` |
| 11 | TC alone | TC keeps a plain noise climate as a fallback; Terra Climate overrides it |

Your answers, 2026-11-30 (zones and spawn, §5.2–5.3):

| # | Question | Decision |
|---|---|---|
| 12 | Harsh continents | Stay harsh (70–85%) with pockets |
| 13 | Pocket kinds | Geothermal valleys, sheltered sea valleys, desert oases, sky islands |
| 14 | Pocket look | Mythic but explained |
| 15 | Pockets per ~200 km² | One big, three to five medium, a scatter of small |
| 16 | Settling pockets | Villages favor pockets; enough left unsettled to explore |
| 17 | Geothermal sites | Any low basin in frozen land |
| 18 | Spawn climate | Almost always temperate; try redwood coast (1 in 10), Mediterranean, maple / boreal edge, cherry highland |
| 19 | Hamlet coast | Non-negotiable: the spawn continent's coast must hold the full hamlet ring |
| 20 | How many harsh continents | Whatever latitude gives; a cap of one each as an experiment |
| 21 | Ice cap | Only beyond about 80° and on high peaks |
| 22 | Cool rainforest elsewhere | Judge on the phase 1b maps |

Your answers, 2026-11-30 (after the overnight maps):

| # | Question | Decision |
|---|---|---|
| 23 | Harsh lands | B, the warm coastal fringe, then pockets (default `harsh_lands = fringe`) |
| 24 | Arid coverage | The cold current, at 25 km² within 60 km (only a real gap triggers it; default `arid_guarantee_km2 = 25`) |
| 25 | Cap on harsh continents | One per kind (`harsh_cap = 1`). Which stays: the most logical place (poleward for ice, nearest the subtropics for desert, more than 3° apart), else the larger (more than 25%), else the one more sheltered from the sea (the other is open to milder ocean air), else the one with more geothermal basins, else the seed |
| 26 | Biome placement | Terra Climate takes more control: each zone of a continent is cut into large regions, one biome each, no biome twice on a continent (§7.1); region size by experiment |
| 27 | Biome variety | Open to research (§7.2): duplicates across biome mods, block bloat |

Still open, to settle as the work gets there:

- **Region size** (`region_km2`): 8, 15, 25 and 40 km² tried on 26 seeds and the rig; 25 proposed.
- **Regions as the default placement**, and the patch version removed.
- **The spawn climate's signature biome** under "no repeats": the redwood coast keeps 48% redwood
  thicket, but the maple edge got 8% maple taiga (and 21% redwood: its wet windward coast is cool
  rainforest) and the Mediterranean 7% rose fields. Proposal: let the signature biome take several
  regions on the spawn continent.
- **Which variety to try first** (§7.2): own datapack variants, a Terralith spike, then BOP
  (user agreed the order, 2026-12-01; reorders decision 8).
- **Pockets inside regions** (§7.1, proposed): port to the mod once the user has looked.

- **Rare villages lose sites** (settled, user 2026-12-01): accepted. Rare villages are finds, not
  guarantees; placement does not bend for them.

- **What counts as cozy** for the hamlet ring (§5.2): a longer biome list, or a climate rule
  that Terra Climate hands to Terra Towns.
- **Spawn roll shares** for the rare spawn climates, after the maps.

- **Real regional weather** (§8.2), after living with client-side rain.
- **How fog and overcast look with shaders and Distant Horizons** (§8.1), checked in phase 5.
- **Which strange biomes fit which climate**, decided per biome when the zone tables are written
  (phase 3) and again for each new biome mod (phase 4).
