"""
Reference data: elements, base metals, master alloys, pure-metal additions
and alloy presets.

All compositions are in weight percent (wt%).  For every master alloy only the
alloying elements are listed; the remainder up to 100 % is the *balance*
element (e.g. Al in "Al-50Cu").  The key "Others" is used for unspecified
impurities of commercially pure metals.

NOTE: Compositions are NOMINAL.  Real master alloys are supplied with a
certificate of analysis (e.g. an "Al-10Sr" lot may analyse 9.8 % Sr).  For the
most accurate charge calculation, edit the composition in the program to match
the certificate of the lot you are actually using.
"""

OTHERS = "Others"

# Symbol -> name (elements that realistically appear in casting alloys)
ELEMENTS = {
    "Ag": "Silver", "Al": "Aluminium", "As": "Arsenic", "Au": "Gold",
    "B": "Boron", "Ba": "Barium", "Be": "Beryllium", "Bi": "Bismuth",
    "C": "Carbon", "Ca": "Calcium", "Cd": "Cadmium", "Ce": "Cerium",
    "Co": "Cobalt", "Cr": "Chromium", "Cu": "Copper", "Er": "Erbium",
    "Fe": "Iron", "Ga": "Gallium", "Gd": "Gadolinium", "Ge": "Germanium",
    "Hf": "Hafnium", "In": "Indium", "La": "Lanthanum", "Li": "Lithium",
    "Mg": "Magnesium", "Mn": "Manganese", "Mo": "Molybdenum", "N": "Nitrogen",
    "Na": "Sodium", "Nb": "Niobium", "Nd": "Neodymium", "Ni": "Nickel",
    "P": "Phosphorus", "Pb": "Lead", "Pd": "Palladium", "Pr": "Praseodymium",
    "Pt": "Platinum", "S": "Sulfur", "Sb": "Antimony", "Sc": "Scandium",
    "Se": "Selenium", "Si": "Silicon", "Sn": "Tin", "Sr": "Strontium",
    "Ta": "Tantalum", "Te": "Tellurium", "Ti": "Titanium", "V": "Vanadium",
    "W": "Tungsten", "Y": "Yttrium", "Zn": "Zinc", "Zr": "Zirconium",
}

# Base metals offered in step 1, with common commercial purity grades
BASE_METALS = [
    {"element": "Al", "name": "Aluminium", "purities": [99.99, 99.9, 99.85, 99.7, 99.5], "default": 99.7},
    {"element": "Cu", "name": "Copper", "purities": [99.99, 99.95, 99.9], "default": 99.9},
    {"element": "Mg", "name": "Magnesium", "purities": [99.95, 99.9, 99.8], "default": 99.9},
    {"element": "Zn", "name": "Zinc", "purities": [99.995, 99.99, 99.95], "default": 99.995},
    {"element": "Ni", "name": "Nickel", "purities": [99.98, 99.9, 99.5], "default": 99.9},
    {"element": "Sn", "name": "Tin", "purities": [99.99, 99.9, 99.85], "default": 99.9},
    {"element": "Pb", "name": "Lead", "purities": [99.99, 99.97, 99.9], "default": 99.97},
]


def _ma(id_, balance, comp, note="", group="master"):
    name = balance + "".join(f"-{_fmt(v)}{e}" for e, v in comp.items())
    return {"id": id_, "name": name, "balance": balance,
            "composition": dict(comp), "note": note, "group": group}


def _pure(element, purity, note=""):
    others = round(100.0 - purity, 6)
    comp = {OTHERS: others} if others > 0 else {}
    return {"id": f"pure-{element}", "name": f"Pure {element} ({_fmt(purity)}%)",
            "balance": element, "composition": comp, "note": note, "group": "pure"}


def _fmt(v):
    return f"{v:g}"


MASTER_ALLOYS = [
    # ---------------- Aluminium-based master alloys ----------------
    _ma("al-50cu", "Al", {"Cu": 50}, "Copper addition; dissolves much faster than pure Cu."),
    _ma("al-33cu", "Al", {"Cu": 33}, "Al-Cu eutectic composition; low melting point."),
    _ma("al-50si", "Al", {"Si": 50}, "Silicon addition; far quicker to dissolve than lump Si."),
    _ma("al-20si", "Al", {"Si": 20}, "Silicon addition (dilute)."),
    _ma("al-12si", "Al", {"Si": 12}, "Near-eutectic Al-Si."),
    _ma("al-10mn", "Al", {"Mn": 10}, "Manganese addition."),
    _ma("al-20mn", "Al", {"Mn": 20}, "Manganese addition (concentrated)."),
    _ma("al-10fe", "Al", {"Fe": 10}, "Iron addition."),
    _ma("al-20fe", "Al", {"Fe": 20}, "Iron addition (concentrated)."),
    _ma("al-10cr", "Al", {"Cr": 10}, "Chromium addition."),
    _ma("al-20ni", "Al", {"Ni": 20}, "Nickel addition."),
    _ma("al-10ni", "Al", {"Ni": 10}, "Nickel addition (dilute)."),
    _ma("al-10ti", "Al", {"Ti": 10}, "Titanium addition / grain refinement."),
    _ma("al-5ti", "Al", {"Ti": 5}, "Titanium addition / grain refinement."),
    _ma("al-5ti-1b", "Al", {"Ti": 5, "B": 1}, "Grain refiner (TiB2 nuclei). Usually added as a fixed %."),
    _ma("al-3ti-1b", "Al", {"Ti": 3, "B": 1}, "Grain refiner. Usually added as a fixed %."),
    _ma("al-3b", "Al", {"B": 3}, "Boron addition."),
    _ma("al-10sr", "Al", {"Sr": 10}, "Eutectic Si modifier."),
    _ma("al-15sr", "Al", {"Sr": 15}, "Eutectic Si modifier (concentrated)."),
    _ma("al-10zr", "Al", {"Zr": 10}, "Zirconium addition."),
    _ma("al-10v", "Al", {"V": 10}, "Vanadium addition."),
    _ma("al-2sc", "Al", {"Sc": 2}, "Scandium addition."),
    _ma("al-10ce", "Al", {"Ce": 10}, "Cerium addition."),
    _ma("al-10la", "Al", {"La": 10}, "Lanthanum addition."),
    _ma("al-10ca", "Al", {"Ca": 10}, "Calcium addition."),
    _ma("al-10sb", "Al", {"Sb": 10}, "Antimony (Si modifier)."),
    _ma("al-5be", "Al", {"Be": 5}, "Beryllium addition. Be is TOXIC: use proper controls."),
    # ---------------- Copper-based master alloys ----------------
    _ma("cu-15p", "Cu", {"P": 15}, "Phosphorus addition / deoxidiser."),
    _ma("cu-30mn", "Cu", {"Mn": 30}, "Manganese addition."),
    _ma("cu-10fe", "Cu", {"Fe": 10}, "Iron addition."),
    _ma("cu-10cr", "Cu", {"Cr": 10}, "Chromium addition."),
    _ma("cu-4be", "Cu", {"Be": 4}, "Beryllium addition. Be is TOXIC: use proper controls."),
    _ma("cu-50al", "Cu", {"Al": 50}, "Aluminium addition for bronzes."),
    # ---------------- Magnesium-based master alloys ----------------
    _ma("mg-30zr", "Mg", {"Zr": 30}, "Zirconium grain refiner for Al-free Mg alloys."),
    _ma("mg-30ca", "Mg", {"Ca": 30}, "Calcium addition."),
    _ma("mg-30y", "Mg", {"Y": 30}, "Yttrium addition."),
    _ma("mg-30nd", "Mg", {"Nd": 30}, "Neodymium addition."),
    _ma("mg-30gd", "Mg", {"Gd": 30}, "Gadolinium addition."),
    _ma("mg-30ce", "Mg", {"Ce": 30}, "Cerium addition."),
    _ma("mg-30la", "Mg", {"La": 30}, "Lanthanum addition."),
]

PURE_METALS = [
    _pure("Al", 99.7, "Commercially pure aluminium ingot."),
    _pure("Cu", 99.9, "Cathode / electrolytic copper."),
    _pure("Mg", 99.9, "Add late, plunged under the melt surface; oxidises readily."),
    _pure("Zn", 99.99, "Low melting point; volatile in copper alloys."),
    _pure("Si", 99.5, "Lump silicon; dissolves slowly (m.p. 1414 °C)."),
    _pure("Sn", 99.9, "Low melting point; dissolves easily."),
    _pure("Pb", 99.9, "Free-machining addition. Pb is toxic."),
    _pure("Bi", 99.9, "Free-machining addition."),
    _pure("Ni", 99.9, "Electrolytic nickel."),
    _pure("Mn", 99.7, "Electrolytic manganese flake."),
    _pure("Fe", 99.8, "Low-carbon iron."),
    _pure("Ag", 99.9, "Silver addition."),
    _pure("Li", 99.9, "Very reactive: needs protective atmosphere."),
]

ALL_ADDITIONS = MASTER_ALLOYS + PURE_METALS

# Alloy presets: nominal / mid-range compositions (wt%).  These are starting
# points only — always check the specification you are casting to.
PRESETS = [
    {"id": "a356", "name": "A356 (Al-7Si-0.35Mg)", "base": "Al", "target": {"Si": 7.0, "Mg": 0.35}},
    {"id": "a357", "name": "A357 (Al-7Si-0.55Mg)", "base": "Al", "target": {"Si": 7.0, "Mg": 0.55}},
    {"id": "a413", "name": "A413 / LM6 (Al-12Si)", "base": "Al", "target": {"Si": 12.0}},
    {"id": "319", "name": "319 (Al-6Si-3.5Cu)", "base": "Al", "target": {"Si": 6.0, "Cu": 3.5}},
    {"id": "2024", "name": "2024 (Al-4.4Cu-1.5Mg-0.6Mn)", "base": "Al", "target": {"Cu": 4.4, "Mg": 1.5, "Mn": 0.6}},
    {"id": "6061", "name": "6061 (Al-1Mg-0.6Si-0.28Cu-0.2Cr)", "base": "Al",
     "target": {"Mg": 1.0, "Si": 0.6, "Cu": 0.28, "Cr": 0.2}},
    {"id": "6063", "name": "6063 (Al-0.7Mg-0.4Si)", "base": "Al", "target": {"Mg": 0.7, "Si": 0.4}},
    {"id": "7075", "name": "7075 (Al-5.6Zn-2.5Mg-1.6Cu-0.23Cr)", "base": "Al",
     "target": {"Zn": 5.6, "Mg": 2.5, "Cu": 1.6, "Cr": 0.23}},
    {"id": "cuzn30", "name": "CuZn30 cartridge brass", "base": "Cu", "target": {"Zn": 30.0}},
    {"id": "cuzn37", "name": "CuZn37 yellow brass", "base": "Cu", "target": {"Zn": 37.0}},
    {"id": "cusn10", "name": "CuSn10 tin bronze", "base": "Cu", "target": {"Sn": 10.0}},
    {"id": "az91", "name": "AZ91 (Mg-9Al-0.7Zn-0.2Mn)", "base": "Mg", "target": {"Al": 9.0, "Zn": 0.7, "Mn": 0.2}},
    {"id": "am60", "name": "AM60 (Mg-6Al-0.3Mn)", "base": "Mg", "target": {"Al": 6.0, "Mn": 0.3}},
    {"id": "zamak3", "name": "Zamak 3 (Zn-4Al-0.04Mg)", "base": "Zn", "target": {"Al": 4.0, "Mg": 0.04}},
    {"id": "zamak5", "name": "Zamak 5 (Zn-4Al-1Cu-0.05Mg)", "base": "Zn", "target": {"Al": 4.0, "Cu": 1.0, "Mg": 0.05}},
]


def library_payload():
    return {
        "elements": ELEMENTS,
        "base_metals": BASE_METALS,
        "additions": ALL_ADDITIONS,
        "presets": PRESETS,
        "others_key": OTHERS,
    }
