# Cozy coast study: Terra Towns' hamlet ring and the spawn climates

*Night of 2026-11-30. Question (DESIGN.md §5.2): can each rolled spawn climate keep the full
ring of hamlets round the spawn coast, and should "cozy" stay a biome list or become a climate
rule? The coast placement itself is non-negotiable (decided).*

## How Terra Towns decides today

`CoastalSpawnFinder` traces the spawn continent's coast and places **8 hamlets at even intervals
along it** (`CANDIDATE_COUNT`). A site passes the strict rules when:

1. its biome, and every point within 10 blocks, is on the **cozy list**;
2. the shore band 22–50 blocks out, in 8 directions, is all ocean, river, beach or cozy;
3. land at 96 and 192 blocks has a **base temperature between 0.15 and 1.5** (no snowy biomes,
   no deserts, no badlands);
4. it is backed by a continent, flat enough, with room for 20 house plots.

If no site passes anywhere, a relaxed pass accepts any land biome with a temperature in 0.15–1.5.

The cozy list: vanilla plains, sunflower plains, meadow, forest, flower forest, birch and old-growth
birch forest, dark forest, cherry grove, savanna, savanna plateau; BWG allium shrubland, amaranth
grassland, black forest, cika woods, Coconino meadow, ebony woods, enchanted tangle, forgotten
forest, maple taiga, orchard, overgrowth woodlands, prairie, pumpkin valley, redwood thicket,
rose fields, sakura grove, skyris vale, temperate grove, zelkova forest.

## What each spawn climate needs

The instance runs BWG 2.6.4 (55 biomes); Biomes O' Plenty and Regions Unexplored are not
installed. Base temperatures below are the biomes' own (what rule 3 reads).

| Spawn climate | Its coast's zones | Cozy biomes already there | Missing or failing |
|---|---|---|---|
| Temperate | Temperate, cool temperate | plains, forest, birch, flower forest, meadow, BWG temperate grove, zelkova, black forest | none |
| Redwood coast | Cool rainforest, temperate | BWG redwood thicket (0.9) | other cool-rainforest biomes (coniferous forest, old-growth spruce) are not cozy, so the coast's table must lean on redwood thicket |
| Mediterranean | Mediterranean, temperate | BWG allium shrubland, rose fields, orchard, Coconino meadow, cika woods (all 0.35–0.8) | BWG firecracker chaparral (2.0) fails rule 3; vanilla savanna (2.0) is on the list but fails rule 3 too |
| Maple / boreal edge | Cool temperate | BWG maple taiga (0.25), black forest, birch | BWG aspen boreal (0.5) and vanilla taiga are not cozy |
| Cherry highland | Temperate, highland meadow | cherry grove, BWG sakura grove, meadow | none |

**Finding 1.** Every spawn climate can be served from biomes already on the list, if Terra
Climate's zone tables (phase 3) pick cozy biomes on the spawn coast. No change to Terra Towns
is needed for the climates tried tonight.

**Finding 2 (a Terra Towns bug, outside this branch).** Vanilla savanna and savanna plateau are on
the cozy list, but their base temperature is 2.0, so rule 3 rejects any site with savanna 96 or 192
blocks inland. A savanna coast can never host a strict-rules hamlet; it passes only the relaxed
pass. Either drop savanna from the list or widen rule 3 for it.

## The two options for "cozy"

**A. Keep the list, extend it per biome mod.** Simple, and Terra Towns stays independent of Terra
Climate. Every new biome mod needs a list review (Biomes O' Plenty and Regions Unexplored in
phase 4 would add maybe 15–25 entries).

**B. A climate rule.** Terra Climate tells Terra Towns which zones are settle-able (temperate, cool
temperate, highland meadow, Mediterranean, the redwood coast) and a biome counts as cozy where its
zone does. New biome mods need no list edits. Costs: Terra Towns gains an optional dependency on
a Terra Climate API (a soft one, like TC's climate hook), and the cozy test then means "settle-able
climate" rather than "pleasant biome": a stony shore or a swamp in a temperate zone would pass
unless the list still filters them.

**Recommendation: both, layered.** Keep the list as the filter for *what a hamlet stands on*
(no swamps, no stony shores), and let Terra Climate's zone tables put cozy biomes on the spawn
coast (finding 1). Revisit B only if phase 4's biome mods make the list unwieldy.

## Measured on the prototype maps

26 seeds, each spawn climate forced in turn. Median, worst in brackets. "Cozy today" is the share
of the spawn coast in zones today's list covers; "with tables" adds Mediterranean and steppe, which
the zone tables can fill with cozy BWG biomes (finding 1). Arcs: of the 8 equal arcs of coast where
the ring's hamlets go, how many hold at least 30% cozy coast.

| Spawn climate | Cozy today | With tables | Arcs today | Arcs with tables | Coast cool rainforest |
|---|---|---|---|---|---|
| No pull (physics only) | 75% (52) | 92% (59) | 7 (5) | 8 (6) | 34% (max 45) |
| Temperate | 100% (80) | 100% (100) | 8 (7) | 8 (7) | 14% (max 24) |
| Redwood coast | 100% (93) | 100% (93) | 8 (7) | 8 (7) | 51% (max 63) |
| Mediterranean | 48% (36) | 100% (90) | 6 (3) | 8 (7) | 15% (max 26) |
| Maple / boreal edge | 97% (78) | 97% (78) | 8 (7) | 8 (7) | 22% (max 33) |
| Cherry highland | 100% (79) | 100% (99) | 8 (7) | 8 (7) | 16% (max 24) |

- Every spawn climate except Mediterranean keeps 7–8 arcs with today's list; Mediterranean drops to
  as few as 3 arcs today and recovers to 7–8 once its biomes are cozy ones.
- The redwood coast is a real difference: about half its coast is cool rainforest against 14–21%
  for the other climates (the wettest slopes keep some everywhere).

## Checked in game (realgen rig, full modpack)

| Seed | Spawn climate | Hamlets | What the coast's zone got |
|---|---|---|---|
| 6703912849925116729 | temperate | 8 of 8, strict rules | temperate grove, prairie, sunflower plains, birch, dark forest |
| 4151832666630476678 | Mediterranean | 8 of 8, strict rules | sunflower plains, weeping witch forest, prairie, temperate grove |
| -336770348883202105 | redwood | 8 of 8, strict rules | weeping witch forest, dark forest, temperate grove; **no redwood thicket** |

In game the ring held on all three, even Mediterranean: with phase 2 feeding vanilla's selection,
its zone gets BWG's dry-temperate biomes, which are cozy. The catch is the look: neither the
Mediterranean nor the redwood spawn *looks* like itself yet, because which biome a zone gets is
still vanilla's and BWG's choice. That is phase 3 (zone tables). When the tables arrive, finding 1
says which biomes to pick so the ring keeps working.
