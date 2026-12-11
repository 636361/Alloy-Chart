"""
Master-alloy suggestion.

For each target element the program picks an addition using normal foundry
practice (preference lists below), subject to three rules:

1. The addition must actually be able to supply the element at a higher
   concentration than the target.
2. It must not bring in elements that are neither the base metal nor in the
   target (e.g. Al-10Mn is offered for Mn in a magnesium alloy only when Al is
   also a target, as in AZ91 / AM60).
3. The final set must be feasible (total additions smaller than the melt).
   If not, a more concentrated option is tried automatically.
"""

from .library import OTHERS, ELEMENTS
from .calculator import calculate, InputError

PREFERENCES = {
    "Al": {
        "Cu": ["al-50cu", "al-33cu", "pure-Cu"],
        "Si": ["al-50si", "al-20si", "al-12si", "pure-Si"],
        "Mg": ["pure-Mg"], "Zn": ["pure-Zn"],
        "Mn": ["al-10mn", "al-20mn", "pure-Mn"],
        "Fe": ["al-10fe", "al-20fe", "pure-Fe"],
        "Cr": ["al-10cr"], "Ni": ["al-20ni", "al-10ni", "pure-Ni"],
        "Ti": ["al-10ti", "al-5ti"], "B": ["al-3b"],
        "Sr": ["al-10sr", "al-15sr"], "Zr": ["al-10zr"], "V": ["al-10v"],
        "Sc": ["al-2sc"], "Ce": ["al-10ce"], "La": ["al-10la"], "Ca": ["al-10ca"],
        "Sb": ["al-10sb"], "Be": ["al-5be"],
        "Sn": ["pure-Sn"], "Pb": ["pure-Pb"], "Bi": ["pure-Bi"], "Ag": ["pure-Ag"], "Li": ["pure-Li"],
    },
    "Cu": {
        "Zn": ["pure-Zn"], "Sn": ["pure-Sn"], "Pb": ["pure-Pb"], "Bi": ["pure-Bi"],
        "Ni": ["pure-Ni"], "P": ["cu-15p"], "Mn": ["cu-30mn", "pure-Mn"],
        "Fe": ["cu-10fe", "pure-Fe"], "Cr": ["cu-10cr"], "Be": ["cu-4be"],
        "Al": ["pure-Al", "cu-50al"], "Si": ["pure-Si"], "Ag": ["pure-Ag"],
    },
    "Mg": {
        "Al": ["pure-Al"], "Zn": ["pure-Zn"], "Mn": ["al-10mn", "al-20mn", "pure-Mn"],
        "Zr": ["mg-30zr"], "Ca": ["mg-30ca"], "Y": ["mg-30y"], "Nd": ["mg-30nd"],
        "Gd": ["mg-30gd"], "Ce": ["mg-30ce"], "La": ["mg-30la"],
        "Si": ["pure-Si"], "Cu": ["pure-Cu"], "Ni": ["pure-Ni"], "Li": ["pure-Li"],
    },
    "Zn": {
        "Al": ["pure-Al"], "Cu": ["al-50cu", "pure-Cu"], "Mg": ["pure-Mg"],
        "Pb": ["pure-Pb"], "Sn": ["pure-Sn"], "Ni": ["pure-Ni"], "Ag": ["pure-Ag"],
    },
}

REASONS = {
    ("Al", "Cu"): "Copper has a high melting point and dissolves slowly as pure metal; an Al-Cu master alloy dissolves quickly at normal melt temperature.",
    ("Al", "Si"): "Lump silicon (m.p. 1414 °C) dissolves slowly; a concentrated Al-Si master alloy dissolves easily and keeps the addition small.",
    ("Al", "Mg"): "Magnesium is normally added as pure metal, late in the melt, plunged below the surface (it oxidises readily — consider a recovery below 100 %).",
    ("Al", "Zn"): "Zinc melts at 420 °C and dissolves readily, so it is added as pure metal.",
    ("Al", "Mn"): "Manganese dissolves very slowly as pure metal; Al-Mn master alloy is standard practice.",
    ("Al", "Fe"): "Iron is added through an Al-Fe master alloy; pure iron dissolves very slowly in aluminium.",
    ("Al", "Cr"): "Chromium is a high-melting element and is added through Al-Cr master alloy.",
    ("Al", "Ti"): "Titanium is added through Al-Ti master alloy (also acts as a grain refiner).",
    ("Al", "Sr"): "Strontium (eutectic modifier) is added through Al-Sr master alloy.",
    ("Al", "Zr"): "Zirconium is a high-melting element and is added through Al-Zr master alloy.",
    ("Al", "Ni"): "Nickel is added through Al-Ni master alloy for quick dissolution.",
    ("Cu", "Zn"): "Zinc is added as pure metal near the end of melting — it boils at 907 °C, so expect some loss (set a recovery below 100 %).",
    ("Cu", "Sn"): "Tin melts at 232 °C and dissolves readily, so it is added as pure metal.",
    ("Cu", "P"): "Phosphorus is added through Cu-P master alloy (also deoxidises the melt).",
    ("Mg", "Al"): "Aluminium dissolves readily in molten magnesium and is added as pure metal.",
    ("Mg", "Zn"): "Zinc dissolves readily and is added as pure metal.",
    ("Mg", "Mn"): "Manganese is commonly introduced through Al-Mn master alloy in Al-containing Mg alloys; its aluminium is counted towards the Al target automatically.",
    ("Mg", "Zr"): "Zirconium (grain refiner for Al-free Mg alloys) is added through a Mg-Zr master alloy.",
    ("Zn", "Al"): "Aluminium is added as pure metal.",
    ("Zn", "Cu"): "Copper is added through Al-Cu master alloy, which dissolves far more easily than pure copper; its aluminium is counted towards the Al target automatically.",
    ("Zn", "Mg"): "Magnesium is added as pure metal in very small amounts (oxidation loss is likely — consider a recovery below 100 %).",
}


def _elements_of(add):
    """All elements brought in by an addition (excluding 'Others')."""
    els = {e for e, v in add["composition"].items() if v > 0 and e != OTHERS}
    if sum(v for e, v in add["composition"].items() if e != add["balance"]) < 100:
        els.add(add["balance"])
    return els


def _supply_pct(add, el):
    if el == add["balance"]:
        return 100.0 - sum(v for e, v in add["composition"].items() if e != add["balance"])
    return add["composition"].get(el, 0.0)


def _candidates(base_el, el, targets, library):
    by_id = {a["id"]: a for a in library}
    allowed = set(targets) | {base_el}
    ordered = [by_id[i] for i in PREFERENCES.get(base_el, {}).get(el, []) if i in by_id]
    # generic fallback: any library entry that supplies `el`
    rest = [a for a in library if a not in ordered and _supply_pct(a, el) > 0]
    rest.sort(key=lambda a: (a["balance"] != base_el and a["balance"] != el,   # base- or pure-based first
                             len(_elements_of(a)),                              # simplest
                             -_supply_pct(a, el)))                              # most concentrated
    out = []
    for a in ordered + rest:
        if not _elements_of(a) <= allowed:
            continue
        if _supply_pct(a, el) <= targets[el]:
            continue
        out.append(a)
    return out


def suggest(base_el, targets, library, base_payload=None, extra=None):
    """Return {'ok', 'selected': [...], 'reasons': {...}, 'unavailable': [...]}."""
    targets = {e: float(v) for e, v in targets.items() if float(v) > 0 and e != base_el}
    cands = {e: _candidates(base_el, e, targets, library) for e in targets}
    unavailable = [e for e, c in cands.items() if not c]
    idx = {e: 0 for e in targets if cands[e]}

    def pick():
        chosen, reason = [], {}
        for e in targets:
            if e not in idx:
                continue
            a = cands[e][idx[e]]
            if a not in chosen:
                chosen.append(a)
            reason[e] = {"addition": a["name"], "id": a["id"],
                         "why": REASONS.get((base_el, e)) or a.get("note") or
                         f"{ELEMENTS.get(e, e)} supplied by {a['name']}."}
        return chosen, reason

    chosen, reason = pick()
    feasible, message = True, ""
    if base_payload is not None and chosen and not unavailable:
        for _ in range(20):
            try:
                res = calculate({**(extra or {}), "base": base_payload, "target": targets,
                                 "additions": [{**a, "mode": "calc"} for a in chosen]})
            except InputError as exc:
                feasible, message = False, str(exc)
                break
            if res.get("ok"):
                feasible = True
                break
            feasible, message = False, res.get("message", "")
            if res.get("error_type") != "too_dilute":
                break
            # upgrade the element whose current addition is most dilute relative to its target
            def next_richer(e):
                cur = _supply_pct(cands[e][idx[e]], e)
                for k in range(idx[e] + 1, len(cands[e])):
                    if _supply_pct(cands[e][k], e) > cur:
                        return k
                return None
            upgradable = {e: next_richer(e) for e in idx}
            upgradable = {e: k for e, k in upgradable.items() if k is not None}
            if not upgradable:
                break
            worst = max(upgradable, key=lambda e: targets[e] / _supply_pct(cands[e][idx[e]], e))
            idx[worst] = upgradable[worst]
            chosen, reason = pick()
    return {"ok": not unavailable and feasible, "selected": [a["id"] for a in chosen],
            "reasons": reason, "unavailable": unavailable, "message": message}
