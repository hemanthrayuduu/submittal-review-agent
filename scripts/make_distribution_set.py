"""Draws the second made-up project: a distribution center with solar panels on its roof, and six submittals.

    uv run python scripts/make_distribution_set.py

It is set out like the first one (make_gate_set.py). The files are committed, so run this only to change them.
"""

from make_gate_set import FOLDER as GATE
from make_gate_set import SPEC_CSS, clauses, drawings, head, pdf, sheet

FOLDER = GATE / "distribution-center"
PROJECT = "KESTREL FLATS DISTRIBUTION CENTER"

ROOFTOP_1 = """
PART 1 - GENERAL
1.01 SUMMARY
A. Section includes gas heating, electric cooling packaged rooftop units for the warehouse and the offices.
1.02 SUBMITTALS
A. Product Data: Capacities, efficiencies, airflow, electrical data and weights.
1.03 WARRANTY
A. Manufacturer's warranty on compressors: 5 years minimum.
PART 2 - PRODUCTS
2.01 MANUFACTURERS
A. Basis-of-Design Product: Halden Climate; Model HR-50.
B. Comparable products by other manufacturers may be submitted if they meet the requirements of this Section.
"""
ROOFTOP_2 = """
2.02 PACKAGED ROOFTOP UNITS
A. Total Cooling Capacity: 50 tons minimum, rated to AHRI 340/360.
B. Cooling Efficiency: 10.0 EER and 14.0 IEER minimum.
C. Supply Airflow: 18,000 cfm minimum at 2.0 inches w.g. external static pressure.
D. Refrigerant: R-454B or R-32.
E. Gas Heating Output: 640 MBH minimum.
F. Economizer: 0 to 100 percent outdoor air.
G. Cabinet: Double wall, insulated to R-13 minimum.
H. Electrical: 480 V, three phase, 60 Hz.
I. Listing: UL 60335-2-40.
2.03 ROOF CURBS
A. Roof Curb: Galvanized steel, 14 inches high, by the unit manufacturer.
PART 3 - EXECUTION
3.01 INSTALLATION
A. Set units level on curbs before the roofing is flashed.
END OF SECTION
"""
BOARD_1 = """
PART 1 - GENERAL
1.01 SUMMARY
A. Section includes the main service switchboard.
1.02 SUBMITTALS
A. Product Data: Ratings, dimensions, and listings of the switchboard and its devices.
1.03 WARRANTY
A. Manufacturer's warranty: 18 months minimum from shipment.
PART 2 - PRODUCTS
2.01 MANUFACTURERS
A. Basis-of-Design Product: Ternmoor Electric; Type TSB-4000.
B. Subject to compliance with requirements, comparable products by the following are acceptable:
1. Dunmarrow Switchgear.
2. Voltmarsh Power.
"""
BOARD_2 = """
2.02 SWITCHBOARDS
A. Main Bus Rating: 4000 A, 480Y/277 V, three phase, four wire.
B. Short Circuit Current Rating: 100 kA minimum at 480 V.
C. Bus Material: Copper, tin plated.
D. Enclosure: Type 1, indoor, freestanding.
E. Main Circuit Breaker: Electronic trip, 100 percent rated, with ground fault protection.
F. Listing: UL 891.
PART 3 - EXECUTION
3.01 INSTALLATION
A. Anchor the switchboard to a 4 inch concrete housekeeping pad.
B. Torque bus joints to the manufacturer's values.
END OF SECTION
"""
MODULE_1 = """
PART 1 - GENERAL
1.01 SUMMARY
A. Section includes photovoltaic modules for the roof array.
1.02 SUBMITTALS
A. Product Data: Electrical ratings at standard test conditions, dimensions, and listings.
1.03 WARRANTY
A. Manufacturer's product warranty on modules: 12 years minimum.
B. Power output warranty: 85 percent of rated power minimum at year 25.
PART 2 - PRODUCTS
2.01 MANUFACTURERS
A. Basis-of-Design Product: Solmere Energy; Model SM-580.
B. Comparable products by other manufacturers may be submitted if they meet the requirements of this Section.
"""
MODULE_2 = """
2.02 PHOTOVOLTAIC MODULES
A. Rated Power: 570 W minimum at standard test conditions.
B. Module Efficiency: 22.0 percent minimum.
C. System Voltage Rating: 1000 V dc minimum.
D. Power Tolerance: Positive only.
E. Temperature Loss: 0.32 percent of maximum power per degree C, maximum.
F. Mechanical Load: Tested to 5400 Pa minimum on the front and 2400 Pa minimum on the rear.
G. Listing: UL 61730.
2.03 MOUNTING
A. Roof Mounting System: Ballasted, by the racking manufacturer.
PART 3 - EXECUTION
3.01 INSTALLATION
A. Keep modules 6 feet clear of the roof edge.
END OF SECTION
"""
INVERTER_1 = """
PART 1 - GENERAL
1.01 SUMMARY
A. Section includes string inverters for the roof array.
1.02 SUBMITTALS
A. Product Data: Input and output ratings, efficiency, and listings.
1.03 WARRANTY
A. Manufacturer's warranty: 10 years minimum.
PART 2 - PRODUCTS
2.01 MANUFACTURERS
A. Basis-of-Design Product: Voltmarsh Power; Model VS-100.
B. Subject to compliance with requirements, comparable products by the following are acceptable:
1. Corvane Controls.
2. Ternmoor Electric.
"""
INVERTER_2 = """
2.02 STRING INVERTERS
A. Rated Output: 100 kW minimum at 480 V, three phase.
B. Maximum Input Voltage: 1000 V dc.
C. Maximum Power Point Trackers: 6 minimum.
D. CEC Weighted Efficiency: 98.0 percent minimum.
E. Enclosure: Type 4X.
F. Total Harmonic Distortion: 3 percent maximum at rated power.
G. Listing: UL 1741, including Supplement SB.
H. Rapid Shutdown: Built in transmitter for module level shutdown.
PART 3 - EXECUTION
3.01 INSTALLATION
A. Mount inverters on racks clear of roof drainage.
END OF SECTION
"""

SUBMITTALS = {
    "solar-approved": [sheet("Solmere Energy", "SM series solar modules", "Submitted for this project: Model SM-580.", [
        ("At standard test conditions", "SM-570", "SM-580", "SM-590"),
        ("Maximum power (Pmax)", "570 W", "580 W", "590 W"),
        ("Module efficiency", "22.1%", "22.5%", "22.8%"),
        ("Voltage at Pmax", "42.6 V", "42.9 V", "43.2 V"),
        ("Current at Pmax", "13.38 A", "13.52 A", "13.66 A"),
        ("Power tolerance", "0 to +5 W", "0 to +5 W", "0 to +5 W"),
    ], "<h2>All models</h2><p>Cells: 144 half cut cells, n-type, glass on both sides.</p>"
       "<p>Size: 2278 x 1134 x 30 mm. Weight: 32 kg.</p>"
       "<p>Maximum system voltage: 1500 V dc.</p><p>Temperature coefficient of Pmax: -0.29% per degree C.</p>"
       "<p>Mechanical load: 5400 Pa front, 2400 Pa rear.</p><p>Listings: UL 61730, UL 61215.</p>"
       "<p>Warranty: 15 years on the product. At least 87.4% of rated power at year 30, and 89% at year 25.</p>",
       pick=2)],
    "solar-rejected": [sheet("Larkmere Solar", "HomeRay 410", "All black module for house roofs.", [
        ("Property", "Value"),
        ("Maximum power, STC", "410 W"),
        ("Module efficiency", "21.0%"),
        ("Power tolerance", "0 to +3%"),
        ("Maximum system voltage", "1000 V dc"),
        ("Temperature coefficient of Pmax", "-0.35% per degree C"),
        ("Tested load, front and rear", "5400 Pa and 2400 Pa"),
        ("Size", "1722 x 1134 x 30 mm"),
        ("Certifications", "UL 61730, UL 61215"),
        ("Product warranty", "25 years"),
        ("Power warranty", "83% of rated power at year 25"),
    ])],
    "inverter-noted": [sheet("Corvane Controls", "CV-110T string inverter", "For commercial roofs and carports.", [
        ("Property", "Value"),
        ("Rated AC output", "110 kW at 480 V, three phase"),
        ("Maximum DC input voltage", "1000 V"),
        ("MPP trackers", "10, with 2 strings each"),
        ("Peak efficiency / CEC efficiency", "98.8% / 98.5%"),
        ("Total harmonic distortion", "Less than 3% at rated power"),
        ("Enclosure", "Type 4X"),
        ("Operating temperature", "-30 to 60 degrees C"),
        ("Rapid shutdown", "Transmitter built in, for module level shutdown"),
        ("Listings", "UL 1741 with Supplement SB, IEEE 1547"),
        ("Warranty", "10 years, 20 years optional"),
    ])],
    "rooftop-approved": [
        sheet("Halden Climate", "HR series packaged rooftop units", "Submitted for this project: Model HR-50.", [
            ("Rated to AHRI 340/360", "HR-40", "HR-50", "HR-60"),
            ("Total cooling", "41 tons", "52 tons", "61 tons"),
            ("Full load efficiency", "10.6 EER", "10.4 EER", "10.1 EER"),
            ("Part load efficiency", "15.4 IEER", "15.1 IEER", "14.6 IEER"),
            ("Supply air at 2.0 in. w.g. external", "15,000 cfm", "18,500 cfm", "21,500 cfm"),
            ("Gas heat, input", "600 MBH", "800 MBH", "1,000 MBH"),
            ("Gas heat, output", "486 MBH", "648 MBH", "810 MBH"),
            ("Operating weight", "8,900 lb", "10,400 lb", "11,800 lb"),
        ], pick=2),
        "<h2>Construction, all models</h2><p>Refrigerant: R-454B.</p>"
        "<p>Cabinet: double wall galvanized steel with foam insulation, R-13.</p>"
        "<p>Economizer: 0 to 100% outdoor air, with barometric relief.</p>"
        "<p>Power supply: 480 V, three phase, 60 Hz, single point connection.</p>"
        "<p>Listing: UL 60335-2-40.</p><h2>Warranty</h2><p>Compressors: 5 years. Heat exchanger: 10 years. "
        'All other parts: 1 year.</p><p class="small">Sample document. The maker and the product do not exist.</p>',
    ],
    "rooftop-resubmit": [
        '<p class="brand">Morrowick Air</p><h1>RoofLine: comfort for big buildings</h1>'
        "<p>Warehouses never stand still, and neither does the weather. RoofLine units keep both under control, from "
        "the loading dock to the front office.</p><h2>Why owners choose RoofLine</h2>"
        "<p>Seven sizes, from small shops to the largest warehouses.</p>"
        "<p>Low impact R-32 refrigerant across the whole range.</p>"
        "<p>Economizers that use free cooling when they can.</p>"
        "<p>Hinged doors, so service is quick and safe.</p><h2>The range</h2>"
        "<p>RoofLine 20 for shops. RoofLine 35 for schools. RoofLine 50 for distribution centers.</p>"
        "<p>Ask your Morrowick representative for ratings and technical data.</p>"
        '<p class="small">Sample document. The maker and the products do not exist.</p>'
    ],
    "switchboard-rejected": [sheet("Dunmarrow Switchgear", "DS-4 service switchboard", "Front accessible lineup.", [
        ("Property", "Value"),
        ("Main bus", "4000 A, tin plated copper"),
        ("System", "480Y/277 V, three phase, four wire"),
        ("Short circuit current rating", "65 kA at 480 V"),
        ("Enclosure", "Type 1, indoor, freestanding"),
        ("Main device", "Insulated case breaker, electronic trip, 100% rated, with ground fault protection"),
        ("Depth", "48 in."),
        ("Listing", "UL 891"),
        ("Warranty", "24 months from shipment"),
    ])],
}  # fmt: skip

SHEETS = (
    ("M-601", "MECHANICAL SCHEDULES", "ROOFTOP UNIT SCHEDULE",
     [("MARK", "SERVES", "TONS", "SUPPLY CFM", "E.S.P. IN. W.G.", "BASIS OF DESIGN"),
      ("RTU-1", "WAREHOUSE NORTH", "50", "18,000", "2.0", "HALDEN HR-50"),
      ("RTU-2", "WAREHOUSE SOUTH", "50", "18,000", "2.0", "HALDEN HR-50"),
      ("RTU-3", "SORTING HALL", "50", "18,000", "2.0", "HALDEN HR-50")],
     "ALL ROOFTOP UNITS HAVE ECONOMIZERS AND 480 V, THREE PHASE POWER"),
    ("E-601", "ELECTRICAL SCHEDULES", "SOLAR AND SERVICE EQUIPMENT SCHEDULE",
     [("MARK", "ITEM", "RATING", "VOLTAGE", "QUANTITY", "BASIS OF DESIGN"),
      ("PV-1", "SOLAR MODULE", "580 W", "1000 V DC", "4,400", "SOLMERE SM-580"),
      ("INV-1", "STRING INVERTER", "100 KW", "480 V AC", "20", "VOLTMARSH VS-100"),
      ("MSB-1", "SWITCHBOARD", "4000 A", "480Y/277 V", "1", "TERNMOOR TSB-4000")],
     "AVAILABLE FAULT CURRENT AT MSB-1 IS 82 KA"),
)  # fmt: skip


def main() -> None:
    (FOLDER / "submittals").mkdir(parents=True, exist_ok=True)
    cover = (
        f'<p class="c">&nbsp;</p><p class="c"><b>PROJECT MANUAL</b></p><p class="c"><b>{PROJECT}</b></p>'
        '<p class="c">A sample project. The building and all makers named in it are made up.</p>'
    )
    contents = (
        "<p><b>TABLE OF CONTENTS</b></p><p>DIVISION 23 - HEATING, VENTILATING AND AIR CONDITIONING</p>"
        "<p>23 74 16 PACKAGED ROOFTOP AIR-CONDITIONING UNITS</p><p>DIVISION 26 - ELECTRICAL</p>"
        "<p>26 24 13 SWITCHBOARDS</p><p>26 31 00 PHOTOVOLTAIC COLLECTORS</p>"
        "<p>DIVISION 48 - ELECTRICAL POWER GENERATION</p><p>48 19 16 ELECTRICAL POWER GENERATION INVERTERS</p>"
    )
    pages = [cover, contents]
    for number, title, first, second in (
        ("23 74 16", "PACKAGED ROOFTOP AIR-CONDITIONING UNITS", ROOFTOP_1, ROOFTOP_2),
        ("26 24 13", "SWITCHBOARDS", BOARD_1, BOARD_2),
        ("26 31 00", "PHOTOVOLTAIC COLLECTORS", MODULE_1, MODULE_2),
        ("48 19 16", "ELECTRICAL POWER GENERATION INVERTERS", INVERTER_1, INVERTER_2),
    ):
        pages += [head(number, title) + clauses(first), clauses(second)]
    pdf(FOLDER / "spec.pdf", pages, SPEC_CSS)
    drawings(FOLDER / "drawings.pdf", PROJECT, SHEETS)
    for name, sheets in SUBMITTALS.items():
        pdf(FOLDER / "submittals" / f"{name}.pdf", sheets)


if __name__ == "__main__":
    main()
