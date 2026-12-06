"""
Writes prototype/tier_list.xlsx from the tier sets (user, 2026-12-05: easier to rearrange in a
sheet), laid out like the report's tier table: climate families down, tiers across, one biome per
cell in its map colour, so a biome moves by dragging its cell. A second sheet holds the reference
columns (openness, wetland, pockets).

    python prototype/tier_sheet.py prototype/tier_list.xlsx [--from edited.xlsx]

--from keeps the families and tiers of an edited sheet (the user's moves win over the prototype's
sets and the suggestions), so the sheet can be rebuilt without losing them.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ecoregions as e  # noqa: E402
from accents import ACCENTS  # noqa: E402
from biome_look import FAMILIES, GAME_PLACED, LOOK, colour  # noqa: E402
import colorsys  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.comments import Comment  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402

OUT = sys.argv[1]
EDITED = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else None
F = "Arial"
TIERS = [("unique", "Unique (one place per world)"), ("rare", "Rare (at most two continents)"),
         ("regional", "Regional (about half the continents with the climate)"),
         ("fabric", "Fabric (everywhere the climate is)"),
         ("not placed", "Not placed (the game puts it: peaks, slopes, hills, coasts)")]
# installed land biomes Terra Climate leaves alone, and why
NOT_PLACED = {
    "biomeswevegone:basalt_barrera": "coast", "biomeswevegone:dead_sea": "coast", "biomeswevegone:lush_stacks": "coast",
    "biomeswevegone:rainbow_beach": "beach", "biomeswevegone:howling_peaks": "peaks", "biomeswevegone:red_rock_peaks": "peaks",
    "minecraft:frozen_peaks": "peaks", "minecraft:jagged_peaks": "peaks", "minecraft:stony_peaks": "peaks",
    "minecraft:snowy_slopes": "slopes", "minecraft:grove": "mountain side", "minecraft:windswept_hills": "hills",
    "minecraft:windswept_gravelly_hills": "hills", "minecraft:windswept_forest": "hills", "minecraft:mushroom_fields": "islands",
    "biomeswevegone:cypress_swamplands": "", "biomeswevegone:cypress_wetlands": "", "biomeswevegone:skyris_vale": "",
    "biomeswevegone:rugged_badlands": "", "minecraft:mangrove_swamp": "", "minecraft:windswept_savanna": ""}

# Where the unplaced biomes would go, from their biome tags and climate values (2026-12-06): the
# first six are ordinary land biomes; the rest stay where the game puts them (peaks, slopes, hills,
# coasts) and their family says which climate's peak or coast they would be. Not in the prototype yet.
SUGGEST = {
    "biomeswevegone:cypress_swamplands": ("temperate", "regional", "temperate, wet, swamp, dense: a wetland beside swamp"),
    "biomeswevegone:cypress_wetlands": ("temperate", "regional", "the same tags as cypress swamplands: wetland beside it"),
    "minecraft:mangrove_swamp": ("tropical", "rare", "warm, wet, swamp: low tropical coasts beside bayou and mangrove marshes"),
    "biomeswevegone:rugged_badlands": ("arid", "regional", "hot, dry, badlands, sparse: beside badlands and sierra badlands"),
    "minecraft:windswept_savanna": ("savanna", "rare", "hot, dry, savanna, windswept, tagged rare: high ground in savanna plateau"),
    "biomeswevegone:skyris_vale": ("cool", "rare", "cold, dense forest, magical, floral: a magical vale (could be highland or cloud forest)"),
    "biomeswevegone:howling_peaks": ("boreal", "not placed", "cold, conifer forest, peak: boreal mountain tops"),
    "minecraft:frozen_peaks": ("frozen", "not placed", "cold, icy, peak"),
    "minecraft:jagged_peaks": ("frozen", "not placed", "cold, snowy, peak"),
    "minecraft:stony_peaks": ("mediterranean", "not placed", "hot, bare peak: warm mountain tops"),
    "biomeswevegone:red_rock_peaks": ("arid", "not placed", "hot, dry, badlands peak: arid mountain tops"),
    "minecraft:snowy_slopes": ("frozen", "not placed", "cold, snowy slope"),
    "minecraft:grove": ("boreal", "not placed", "cold, conifer slope"),
    "minecraft:windswept_hills": ("boreal", "not placed", "cool, sparse hills"),
    "minecraft:windswept_gravelly_hills": ("boreal", "not placed", "cool, sparse hills, tagged rare"),
    "minecraft:windswept_forest": ("cool", "not placed", "cool hills with deciduous trees"),
    "biomeswevegone:rainbow_beach": ("tropical", "not placed", "hot, wet, sandy beach: tropical shores"),
    "biomeswevegone:basalt_barrera": ("tropical", "not placed", "hot, wet, stony beach: tropical or volcanic shores"),
    "biomeswevegone:lush_stacks": ("tropical", "not placed", "warm sea stacks with flowers: tropical coasts"),
    "biomeswevegone:dead_sea": ("arid", "not placed", "hot, dead sea: arid coasts"),
}


def read_edited(path):
    """biome id -> (family key or None, tier) from an edited sheet, matched by its cell text."""
    from openpyxl import load_workbook
    ws = load_workbook(path)["Tier list"]
    fam_by_label = {v[0]: k for k, v in FAMILIES.items()}
    tier_by_label = {label: t for t, label in TIERS}
    tier_by_label.update({label.split(" (")[0]: t for t, label in TIERS})
    band = {}
    for rng in ws.merged_cells.ranges:
        if rng.min_col == 1 and rng.min_row > 4:
            for r in range(rng.min_row, rng.max_row + 1):
                band[r] = ws.cell(rng.min_row, 1).value
    by_name = {name(b): b for b in set(LOOK) | set(NOT_PLACED)}
    out, fam = {}, None
    for r in range(5, ws.max_row + 1):
        fam = band.get(r) or ws.cell(r, 1).value or fam
        for c in range(2, 2 + len(TIERS)):
            v = ws.cell(r, c).value
            if not v:
                continue
            b = by_name.get(str(v).split(" (")[0].strip())
            hdr = ws.cell(4, c).value or ""
            t = tier_by_label.get(hdr, tier_by_label.get(hdr.split(" (")[0]))
            if b and t:
                out[b] = (fam_by_label.get(fam), t)
    return out



def family_of(b):
    if b in EDITS:
        return EDITS[b][0]
    if b in LOOK:
        return LOOK[b][0]
    if b in GAME_PLACED:
        return GAME_PLACED[b]
    return SUGGEST[b][0] if b in SUGGEST else None


def tier_of(b):
    if b in EDITS:
        return EDITS[b][1]
    return e.tier(b) if b in every else (SUGGEST[b][1] if b in SUGGEST else "not placed")


def rgb_of(b):
    if b in LOOK:
        return colour(b)
    f = family_of(b)
    if f is None:
        return (200, 200, 200)
    _, hue, sat, (lo, hi) = FAMILIES[f]
    r, g, bl = colorsys.hls_to_rgb(hue, (lo + hi) / 2 + 0.1, sat * 0.6)
    return (r * 255, g * 255, bl * 255)


def name(b):
    return b.split(":")[1].replace("_", " ").capitalize()


every = e.tier_check()
# an unplaced biome still where the first sheet had it (no family) takes its suggestion
EDITS = {b: v for b, v in (read_edited(EDITED) if EDITED else {}).items()
         if not (b in SUGGEST and v == (None, "not placed"))}
thin = Side(style="thin", color="FFFFFF")
band = Side(style="medium", color="44546A")
wb = Workbook()
ws = wb.active
ws.title = "Tier list"
ws["A1"] = "Terra Climate tier list"
ws["A1"].font = Font(name=F, bold=True, size=14)
ws["A2"] = ("Drag a biome's cell to another tier (column) or climate family (band of rows); each family has a spare "
            "empty row. Add a comment to a cell for anything else. Cell colour is the biome's map colour. Italic: "
            "suggested from the biome's tags, not in the prototype yet; a comment gives the tags behind a placement. Not placed: the game puts it "
            "(peaks, slopes, hills, coasts); its family would say which climate's peak or coast it is.")
ws["A2"].font = Font(name=F, size=10, italic=True)
ws.merge_cells("A2:F2")
ws["A2"].alignment = Alignment(wrap_text=True, vertical="top")
ws.row_dimensions[2].height = 44

H = 4
for c, (_, label) in enumerate([("", "Climate family")] + TIERS, 1):
    cell = ws.cell(H, c, label)
    cell.font = Font(name=F, bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="44546A")
    cell.alignment = Alignment(wrap_text=True, vertical="center")
ws.row_dimensions[H].height = 30

everyone = sorted(every | set(NOT_PLACED))
bands = [(f, FAMILIES[f][0], [b for b in everyone if family_of(b) == f]) for f in FAMILIES]
bands.append((None, "No family yet", [b for b in everyone if family_of(b) is None]))
r = H + 1
for fam, label, members in bands:
    cols = {t: [b for b in members if tier_of(b) == t] for t, _ in TIERS}
    height = max(len(v) for v in cols.values()) + 1  # + a spare row
    ws.cell(r, 1, label).font = Font(name=F, bold=True, size=10)
    ws.cell(r, 1).alignment = Alignment(vertical="top", wrap_text=True)
    if height > 1:
        ws.merge_cells(start_row=r, start_column=1, end_row=r + height - 1, end_column=1)
    for ci, (t, _) in enumerate(TIERS, 2):
        for k in range(height):
            cell = ws.cell(r + k, ci)
            if k < len(cols[t]):
                b = cols[t][k]
                rgb = rgb_of(b)
                hexc = "%02X%02X%02X" % tuple(int(v) for v in rgb)
                dark = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2] < 140
                cell.value = name(b) + (f" ({NOT_PLACED[b]})" if NOT_PLACED.get(b) else "")
                cell.fill = PatternFill("solid", fgColor=hexc)
                pending = b in SUGGEST and b not in LOOK and b not in GAME_PLACED
                cell.font = Font(name=F, size=10, color="FFFFFF" if dark else "000000", italic=pending)
                if b in SUGGEST:
                    cell.comment = Comment(("Suggested from its tags: " if pending else "Placed from its tags: ") + SUGGEST[b][2], "Claude")
            else:
                cell.font = Font(name=F, size=10)
            cell.border = Border(left=thin, right=thin, top=band if k == 0 else thin,
                                 bottom=band if k == height - 1 else thin)
    for k in range(height):
        ws.cell(r + k, 1).border = Border(top=band if k == 0 else None, bottom=band if k == height - 1 else None)
    r += height
for col, w in zip("ABCDEF", [30, 24, 26, 26, 26, 30]):
    ws.column_dimensions[col].width = w
ws.freeze_panes = f"B{H + 1}"

# reference sheet: the facts behind each biome, not for editing
ref = wb.create_sheet("Reference")
hosts = {}
for host, lst in ACCENTS.items():
    for b, place in lst:
        hosts.setdefault(b, []).append(f"{name(host).lower()} ({place})")
OPEN = {0: "0 dense forest", 1: "1 forest", 2: "2 open wood", 3: "3 open ground", 4: "4 bare"}
hdr = ["Biome", "Biome id", "Openness", "Wetland", "Pocket in (host, place)"]
for c, h in enumerate(hdr, 1):
    cell = ref.cell(1, c, h)
    cell.font = Font(name=F, bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="44546A")
for i, b in enumerate(sorted(set(LOOK) | set(NOT_PLACED), key=name), 2):
    op, wet = (LOOK[b][1], LOOK[b][2]) if b in LOOK else (None, False)
    for c, v in enumerate([name(b), b, OPEN.get(op, ""), "yes" if wet else "", ", ".join(hosts.get(b, []))], 1):
        ref.cell(i, c, v).font = Font(name=F, size=10)
for col, w in zip("ABCDE", [26, 40, 15, 9, 70]):
    ref.column_dimensions[col].width = w
ref.freeze_panes = "A2"
wb.save(OUT)
print(OUT, "written")
