"""Draws the gate set: one small project manual, two drawing sheets and eight submittals. Every name in it is made up.

    uv run python scripts/make_gate_set.py

The files are committed, so run this only to change them, and then record the answers again.
"""

from pathlib import Path

import pymupdf

FOLDER = Path(__file__).parents[1] / "gate"
CSS = """
body { font-family: sans-serif; font-size: 10pt; line-height: 1.35; }
h1 { font-size: 20pt; margin: 0 0 4pt 0; } h2 { font-size: 12pt; margin: 12pt 0 4pt 0; }
p { margin: 3pt 0; } .small { font-size: 8pt; color: #555; } .brand { color: #0a5c55; font-weight: bold; }
table { border-collapse: collapse; width: 100%; } td, th { border: 1px solid #999; padding: 3pt 5pt; text-align: left; }
.pick { background-color: #fff3b0; font-weight: bold; }
"""
SPEC_CSS = (
    "body { font-family: serif; font-size: 10.5pt; line-height: 1.3; } p { margin: 4pt 0; } .c { text-align: center; }"
)
INDENT = {"part": 0, "article": 0, "A": 24, "1": 50}


def pdf(path: Path, pages: list[str], css: str = CSS, size: tuple[int, int] = (612, 792)) -> None:
    doc = pymupdf.open()
    for html in pages:
        page = doc.new_page(width=size[0], height=size[1])
        left, _ = page.insert_htmlbox(pymupdf.Rect(54, 54, size[0] - 54, size[1] - 54), html, css=css, scale_low=1)
        if left < 0:
            raise SystemExit(f"{path.name}: a page is too full")
    doc.set_metadata({"title": path.stem, "producer": "", "creator": "", "creationDate": "", "modDate": ""})
    doc.subset_fonts()
    doc.save(path, garbage=4, deflate=True, no_new_id=True)


def clauses(text: str) -> str:
    """Spec text, one clause per line, set out the way offices print it."""
    out = []
    for line in filter(None, map(str.strip, text.strip().splitlines())):
        first = line.split()[0]
        kind = "part" if first == "PART" else "article" if first[0].isdigit() and "." in first[:-1] else first[0]
        indent = INDENT[kind] if kind in INDENT else INDENT["1"] if kind.isdigit() else INDENT["A"]
        weight = "bold" if kind in ("part", "article") else "normal"
        out.append(f'<p style="margin-left:{indent}pt;font-weight:{weight}">{line}</p>')
    return "".join(out)


def head(number: str, title: str) -> str:
    return f'<p class="c"><b>SECTION {number}</b></p><p class="c"><b>{title}</b></p>'


FLOOR_1 = """
PART 1 - GENERAL
1.01 SUMMARY
A. Section includes solid vinyl floor tile and its accessories.
1.02 SUBMITTALS
A. Product Data: For each type of product.
B. Samples: Full size tile of each color and pattern.
1.03 QUALITY ASSURANCE
A. Installer Qualifications: Trained by the tile manufacturer.
1.04 WARRANTY
A. Manufacturer's commercial wear warranty: 15 years minimum.
PART 2 - PRODUCTS
2.01 MANUFACTURERS
A. Basis-of-Design Product: Fennmark Flooring; Terrain 55.
B. Comparable products by other manufacturers may be submitted if they meet the requirements of this Section.
"""
FLOOR_2 = """
2.02 SOLID VINYL FLOOR TILE
A. Tile Standard: ASTM F1700, Class III, Type B.
B. Thickness: 0.125 inch minimum.
C. Wear Layer Thickness: 22 mil minimum.
D. Size: 18 by 18 inches.
E. Static Load Limit: 250 psi minimum, ASTM F970.
F. Critical Radiant Flux: 0.45 W/sq. cm minimum, ASTM E648.
G. Indoor Air Quality: FloorScore certified.
2.03 INSTALLATION MATERIALS
A. Adhesive: Water resistant type recommended by the tile manufacturer.
B. Trowelable Leveling Compound: Latex modified, portland cement based.
PART 3 - EXECUTION
3.01 INSTALLATION
A. Lay tile square with room axis.
B. Roll tile with a 100 pound roller.
END OF SECTION
"""
FAN_1 = """
PART 1 - GENERAL
1.01 SUMMARY
A. Section includes ceiling mounted exhaust fans and their controls.
1.02 SUBMITTALS
A. Product Data: Rated capacities, sound ratings and electrical characteristics.
1.03 WARRANTY
A. Manufacturer's warranty on fan motor: 3 years minimum.
PART 2 - PRODUCTS
2.01 MANUFACTURERS
A. Basis-of-Design Product: Aldergate Air; Model CX-110.
B. Subject to compliance with requirements, comparable products by the following are acceptable:
1. Corrin Ventilation.
2. Pell and Stroud.
"""
FAN_2 = """
2.02 CEILING MOUNTED EXHAUST FANS
A. Airflow: 110 cfm minimum at 0.25 inch w.g. external static pressure.
B. Sound Rating: 1.5 sones maximum at rated airflow.
C. Housing: Galvanized steel, 24 gauge minimum.
D. Motor: Electronically commutated, permanently lubricated.
E. Duct Connection: 6 inch round.
F. Listing: UL 507, suitable for damp locations.
2.03 CONTROLS
A. Occupancy Sensor Switch: Wall mounted, passive infrared, 0 to 30 minute delay.
PART 3 - EXECUTION
3.01 INSTALLATION
A. Support fans from structure, not from the ceiling grid.
END OF SECTION
"""


def sheet(
    maker: str, name: str, line: str, rows: list[tuple[str, ...]], notes: str = "", pick: int | None = None
) -> str:
    """A data sheet. The first row holds the column titles. `pick` marks the submitted column."""

    def cell(row: int, col: int, text: str) -> str:  # fmt: skip
        tag, mark = ("th" if row == 0 else "td"), (' class="pick"' if col == pick else "")
        return f"<{tag}{mark}>{text}</{tag}>"

    body = "".join("<tr>" + "".join(cell(r, c, t) for c, t in enumerate(row)) + "</tr>" for r, row in enumerate(rows))
    return (
        f'<p class="brand">{maker}</p><h1>{name}</h1><p>{line}</p><h2>Technical data</h2><table>{body}</table>{notes}'
        '<p class="small">Sample document. The maker and the product do not exist.</p>'
    )


SUBMITTALS = {
    "floor-approved": [sheet("Fennmark Flooring", "Terrain 55", "Solid vinyl tile for commercial interiors.", [
        ("Property", "Test method", "Value"),
        ("Classification", "ASTM F1700", "Class III, Type B, embossed surface"),
        ("Overall thickness", "ASTM F386", "3.2 mm (0.126 in.)"),
        ("Wear layer", "ASTM F410", "0.022 in. (0.56 mm)"),
        ("Tile size", "ASTM F2055", "18 in. x 18 in."),
        ("Static load limit", "ASTM F970", "Passes, 1,500 psi"),
        ("Critical radiant flux", "ASTM E648", "0.62 W/cm2, Class I"),
        ("Indoor air quality", "CDPH v1.2", "FloorScore certified"),
        ("Warranty", "", "20 year limited commercial wear warranty"),
    ], "<p>Install with Fennmark FT-9 water resistant adhesive.</p>")],
    "floor-noted": [sheet("Calder &amp; Rowe", "Slate Line 30", "Heavy traffic solid vinyl tile.", [
        ("Property", "Value"),
        ("ASTM F1700", "Class III (printed film), Type B (embossed)"),
        ("Total thickness", "0.140 in. (3.5 mm)"),
        ("Wear layer", "30 mil (0.76 mm)"),
        ("Format", "18 x 18 in. square edge"),
        ("Static load, ASTM F970", "2,000 psi"),
        ("Radiant panel, ASTM E648", "0.70 W/cm2"),
        ("Certifications", "FloorScore certified, NSF/ANSI 332 Gold"),
        ("Commercial wear warranty", "20 years"),
    ])],
    "floor-resubmit": [
        '<p class="brand">Fennmark Flooring</p><h1>The Terrain collection</h1>'
        "<p>Bring the quiet of a forest path indoors. Terrain pairs honest stone and timber looks with the resilience "
        "that busy buildings ask for.</p><h2>Why designers choose Terrain</h2><p>Forty two colors in five families.</p>"
        "<p>18 in. x 18 in. tiles that turn, mix and inset.</p><p>FloorScore certified for healthier rooms.</p>"
        "<p>Made for schools, libraries, clinics and shops.</p><h2>The collection</h2>"
        "<p>Terrain 20 for light use. Terrain 40 for offices. Terrain 55 for corridors and lobbies.</p>"
        "<p>Ask your Fennmark representative for samples and technical data.</p>"
        '<p class="small">Sample document. The maker and the products do not exist.</p>'
    ],
    "floor-rejected": [sheet("Brightwater Home", "Cozy Plank Click", "Floating vinyl plank for the home.", [
        ("Property", "Value"),
        ("Standard", "ASTM F1700, Class III, Type A smooth"),
        ("Total thickness", "4.2 mm (0.165 in.)"),
        ("Wear layer", "12 mil (0.3 mm)"),
        ("Plank size", "6 in. x 36 in."),
        ("Static load, ASTM F970", "250 psi"),
        ("Critical radiant flux, ASTM E648", "0.45 W/cm2 or more, Class I"),
        ("Air quality", "FloorScore certified"),
        ("Warranty", "25 year residential, 5 year light commercial"),
    ])],
    "fan-approved": [sheet("Aldergate Air", "CX series ceiling fans", "Submitted for this project: Model CX-110.", [
        ("", "CX-80", "CX-110", "CX-150"),
        ("Airflow at 0.25 in. w.g.", "80 cfm", "115 cfm", "150 cfm"),
        ("Sound at 0.25 in. w.g.", "0.8 sones", "1.1 sones", "1.9 sones"),
        ("Duct collar", "4 in. round", "6 in. round", "6 in. round"),
        ("Power", "9 W", "14 W", "27 W"),
    ], "<h2>Construction, all models</h2><p>Housing: 22 gauge galvanized steel.</p>"
       "<p>Motor: electronically commutated (EC), permanently lubricated.</p>"
       "<p>Listing: UL 507, damp and wet locations over a tub or shower.</p>"
       "<p>Warranty: 5 years on motor, 3 years on all other parts.</p>", pick=2)],
    "fan-noted": [sheet("Corrin Ventilation", "Quiet Six 120", "Ceiling exhaust fan with a DC motor.", [
        ("Property", "Value"),
        ("Rated airflow", "120 cfm at 0.25 in. w.g."),
        ("Loudness", "1.3 sones at 120 cfm"),
        ("Housing", "Galvanized steel, 24 gauge"),
        ("Motor", "Brushless EC type, permanently lubricated bearings"),
        ("Outlet", "6 in. round duct"),
        ("Listing", "UL 507, suitable for damp locations"),
        ("Warranty", "6 years, motor and parts"),
    ])],
    "fan-resubmit": [
        '<p class="brand">Aldergate Air</p><h1>CX series: installation instructions</h1>'
        "<p>Models CX-80, CX-110, CX-150</p>"
        "<h2>Before you begin</h2><p>Turn off power at the panel. Two people are needed to lift the housing.</p>"
        "<h2>Step 1. Frame the opening</h2><p>Set joist brackets level with the finished ceiling.</p>"
        "<h2>Step 2. Hang the housing</h2><p>Fasten the four corner screws. Never hang it from the ceiling grid.</p>"
        "<h2>Step 3. Connect the duct</h2><p>CX-80 uses a 4 in. collar. CX-110 and CX-150 use a 6 in. round collar. "
        "Seal the joint with foil tape.</p><h2>Step 4. Wire the fan</h2><p>Connect to a 120 V, 15 A circuit.</p>"
        '<p class="small">Sample document. The maker and the products do not exist.</p>',
        "<h2>Step 5. Fit the grille</h2><p>Push the springs into the slots until the grille sits flush.</p>"
        "<h2>Cleaning</h2><p>Vacuum the grille twice a year. The motor needs no oil.</p>"
        "<h2>If the fan does not run</h2><p>Check the breaker, the wall control and the plug inside the housing.</p>",
    ],
    "fan-rejected": [sheet("Pell and Stroud", "PS-90 Builder", "Low cost bath fan.", [
        ("Property", "Value"),
        ("Airflow", "90 cfm at 0.10 in. w.g., 68 cfm at 0.25 in. w.g."),
        ("Sound", "2.5 sones at 0.25 in. w.g."),
        ("Housing", "Galvanized steel, 26 gauge"),
        ("Motor", "Shaded pole, sleeve bearings"),
        ("Duct", "4 in. round"),
        ("Listing", "UL 507, suitable for damp locations"),
        ("Warranty", "1 year"),
    ])],
}  # fmt: skip


SHEETS = (
    ("A-601", "FINISHES", "ROOM FINISH SCHEDULE",
     [("ROOM", "FLOOR", "BASE", "WALLS"), ("101 LOBBY", "VT-1", "RB-1", "P-1"),
      ("104 READING ROOM", "VT-1", "RB-1", "P-2")],
     "VT-1: SOLID VINYL TILE, FENNMARK TERRAIN 55, 18 X 18, COLOR SLATE 12"),
    ("M-601", "MECHANICAL SCHEDULES", "EXHAUST FAN SCHEDULE",
     [("MARK", "SERVES", "CFM", "S.P. IN. W.G.", "SONES", "BASIS OF DESIGN"),
      ("EF-1", "PUBLIC TOILET 110", "110", "0.25", "1.5", "ALDERGATE CX-110"),
      ("EF-2", "STAFF TOILET 112", "110", "0.25", "1.5", "ALDERGATE CX-110")],
     "EXHAUST FANS EF-1 AND EF-2 RUN FROM OCCUPANCY SENSORS"),
)  # fmt: skip


def drawings(path: Path, project: str, sheets: tuple) -> None:
    """Sheets with a schedule each, and enough around them that the crop has to be chosen."""
    doc = pymupdf.open()
    for number, name, title, rows, note in sheets:
        page = doc.new_page(width=2592, height=1728)
        page.draw_rect(pymupdf.Rect(36, 36, 2556, 1692), width=3)
        page.insert_text((1950, 1640), f"{number}  {name}", fontsize=28)
        page.insert_text((1950, 1590), project, fontsize=18)
        x, y, wide = 1500, 260, 170
        page.insert_text((x, y - 24), title, fontsize=18)
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                box = pymupdf.Rect(x + c * wide, y + r * 34, x + (c + 1) * wide, y + (r + 1) * 34)
                page.draw_rect(box, width=1)
                page.insert_text((box.x0 + 6, box.y1 - 11), text, fontsize=12)
        page.insert_text((x, y + len(rows) * 34 + 40), f"NOTE 1. {note}", fontsize=12)
        for i in range(6):
            page.draw_rect(pymupdf.Rect(120 + i * 190, 900, 300 + i * 190, 1300), width=2)
            page.insert_text((140 + i * 190, 1100), f"ROOM {101 + i}", fontsize=14)
    doc.set_metadata({"title": "Drawings", "producer": "", "creator": "", "creationDate": "", "modDate": ""})
    doc.save(path, garbage=4, deflate=True, no_new_id=True)


def main() -> None:
    (FOLDER / "submittals").mkdir(parents=True, exist_ok=True)
    cover = (
        '<p class="c">&nbsp;</p><p class="c"><b>PROJECT MANUAL</b></p><p class="c"><b>RIVERBEND BRANCH LIBRARY</b></p>'
        '<p class="c">A sample project. The building and all makers named in it are made up.</p>'
    )
    contents = (
        "<p><b>TABLE OF CONTENTS</b></p><p>DIVISION 09 - FINISHES</p><p>09 65 19 RESILIENT TILE FLOORING</p>"
        "<p>DIVISION 23 - HEATING, VENTILATING AND AIR CONDITIONING</p><p>23 34 23 HVAC POWER VENTILATORS</p>"
    )
    pages = [
        cover, contents, head("09 65 19", "RESILIENT TILE FLOORING") + clauses(FLOOR_1), clauses(FLOOR_2),
        head("23 34 23", "HVAC POWER VENTILATORS") + clauses(FAN_1), clauses(FAN_2),
    ]  # fmt: skip
    pdf(FOLDER / "spec.pdf", pages, SPEC_CSS)
    drawings(FOLDER / "drawings.pdf", "RIVERBEND BRANCH LIBRARY", SHEETS)
    for name, sheets in SUBMITTALS.items():
        pdf(FOLDER / "submittals" / f"{name}.pdf", sheets)


if __name__ == "__main__":
    main()
