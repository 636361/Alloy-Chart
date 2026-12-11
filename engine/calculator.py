"""
Charge (burden) calculation for compositional control in melting & casting.

Mass balance
------------
Let M be the charge weight, x_b the base-metal weight and x_i the weight of
master alloy i.  Every material s has a composition vector c_s (mass
fractions, summing to 1 over all elements incl. the balance element and any
"Others" impurities).

    x_b + sum_i x_i + sum_k F_k = M                 (total charge)
    m_e = x_b c_be + sum_i x_i c_ie + sum_k F_k c_ke  (mass of element e)

F_k are master alloys added in a *fixed* amount (e.g. grain refiner at 0.2 %).

Melt losses: a recovery r_e (0 < r_e <= 1) means only r_e * m_e of element e
reaches the casting.  The casting weight is then W = sum_e r_e m_e and the
requirement for every target element j is

    r_j m_j = t_j W            (t_j = target mass fraction)

Substituting x_b = M - sum x_i - sum F_k gives a LINEAR system in x_i, which
is solved exactly (non-negative least squares; for the normal case of one
master alloy per element the system is square and the solution is exact).
With all recoveries = 100 % this reduces to the familiar m_j = t_j M.

Weights are then rounded to the chosen balance resolution and the resulting
composition is re-calculated *from the rounded weights* as an independent
check, so what you see in the verification table is what you will get.
"""

from decimal import Decimal, ROUND_HALF_UP

from .library import ELEMENTS, OTHERS
from .solver import nnls, rank

REF_MELT = 1000.0          # g — the "1 kg melt" reference basis
SOLVE_TOL = 1e-6           # wt% — residual above this means "cannot be met"


class InputError(ValueError):
    pass


# --------------------------------------------------------------------------
# input parsing / validation
# --------------------------------------------------------------------------

def _num(v, what):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise InputError(f"{what}: '{v}' is not a number.")
    if f != f or f in (float("inf"), float("-inf")):
        raise InputError(f"{what}: invalid number.")
    return f


def _check_symbol(sym, what):
    if not isinstance(sym, str) or not sym.strip():
        raise InputError(f"{what}: element symbol is empty.")
    sym = sym.strip()
    sym = sym[0].upper() + sym[1:].lower()
    if sym == OTHERS:
        return sym
    if sym not in ELEMENTS:
        raise InputError(f"{what}: '{sym}' is not a recognised element symbol.")
    return sym


def parse_base(base):
    if not isinstance(base, dict):
        raise InputError("Base metal is missing.")
    el = _check_symbol(base.get("element"), "Base metal")
    if el == OTHERS:
        raise InputError("Base metal must be an element.")
    purity = _num(base.get("purity"), "Base metal purity")
    if not (0 < purity <= 100):
        raise InputError("Base metal purity must be greater than 0 and at most 100 %.")
    imps = {}
    for sym, v in (base.get("impurities") or {}).items():
        s = _check_symbol(sym, "Base metal impurity")
        if s in (el, OTHERS):
            raise InputError(f"Base metal impurity '{s}' is not allowed (it is the base element or 'Others').")
        val = _num(v, f"Impurity {s} in base metal")
        if val < 0:
            raise InputError(f"Impurity {s} in base metal cannot be negative.")
        if val > 0:
            imps[s] = imps.get(s, 0.0) + val
    total_imp = sum(imps.values())
    allowed = 100.0 - purity
    if total_imp > allowed + 1e-9:
        raise InputError(
            f"Listed base-metal impurities add up to {total_imp:g} %, but a purity of {purity:g} % "
            f"leaves only {allowed:.6g} % for all impurities.")
    vec = {el: purity / 100.0}
    for s, v in imps.items():
        vec[s] = v / 100.0
    rest = (allowed - total_imp) / 100.0
    if rest > 1e-15:
        vec[OTHERS] = rest
    name = f"{ELEMENTS.get(el, el)} base metal ({purity:g}%)"
    return {"element": el, "purity": purity, "impurities": imps, "vector": vec, "name": name}


def parse_targets(target, base_el):
    if not isinstance(target, dict) or not target:
        raise InputError("Enter the target composition (at least one alloying element).")
    out = {}
    for sym, v in target.items():
        s = _check_symbol(sym, "Target composition")
        if s == OTHERS:
            raise InputError("'Others' cannot be a target element.")
        if s == base_el:
            raise InputError(f"{s} is the base metal: it is the balance and cannot be given a target %.")
        val = _num(v, f"Target {s}")
        if val < 0:
            raise InputError(f"Target {s} cannot be negative.")
        if s in out:
            raise InputError(f"Element {s} is entered twice in the target composition.")
        if val > 0:
            out[s] = val
    if not out:
        raise InputError("All target values are zero — enter at least one alloying element.")
    total = sum(out.values())
    if total >= 100:
        raise InputError(f"Alloying elements add up to {total:g} % — they must be below 100 % "
                         f"(the base metal is the balance).")
    return out


def parse_additions(adds):
    out = []
    for n, a in enumerate(adds or []):
        name = str(a.get("name") or f"Addition {n + 1}")
        bal = _check_symbol(a.get("balance"), f"{name} balance element")
        if bal == OTHERS:
            raise InputError(f"{name}: the balance element must be a real element.")
        comp = {}
        for sym, v in (a.get("composition") or {}).items():
            s = _check_symbol(sym, f"{name} composition")
            val = _num(v, f"{name}: {s} content")
            if val < 0:
                raise InputError(f"{name}: {s} content cannot be negative.")
            if val > 0:
                comp[s] = comp.get(s, 0.0) + val
        listed = sum(v for s, v in comp.items() if s != bal)
        if listed > 100 + 1e-9:
            raise InputError(f"{name}: listed elements add up to {listed:g} % (more than 100 %).")
        vec = {s: v / 100.0 for s, v in comp.items() if s != bal}
        bal_frac = (100.0 - listed) / 100.0
        if bal_frac > 1e-15:
            vec[bal] = bal_frac
        mode = a.get("mode", "calc")
        if mode not in ("calc", "fixed"):
            raise InputError(f"{name}: unknown mode '{mode}'.")
        fixed_pct = 0.0
        if mode == "fixed":
            fixed_pct = _num(a.get("fixed_pct"), f"{name}: fixed addition %")
            if not (0 <= fixed_pct < 100):
                raise InputError(f"{name}: fixed addition must be between 0 and 100 % of the charge.")
        out.append({"id": a.get("id") or f"add{n}", "name": name, "balance": bal,
                    "composition": comp, "vector": vec, "mode": mode, "fixed_pct": fixed_pct})
    if not out:
        raise InputError("Select at least one master alloy / addition.")
    return out


def parse_recovery(rec):
    out = {}
    for sym, v in (rec or {}).items():
        s = _check_symbol(sym, "Recovery")
        val = _num(v, f"Recovery of {s}")
        if not (0 < val <= 100):
            raise InputError(f"Recovery of {s} must be greater than 0 and at most 100 %.")
        out[s] = val / 100.0
    return out


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _round(value, step):
    q = Decimal(str(step))
    return float(Decimal(repr(value)).quantize(q, rounding=ROUND_HALF_UP))


def _composition(masses, vectors, rec):
    """masses: {source: grams}; returns (charge_pct, final_pct, charge_total, cast_total, element_mass)."""
    m = {}
    for s, g in masses.items():
        for e, f in vectors[s].items():
            m[e] = m.get(e, 0.0) + g * f
    total = sum(masses.values())
    after = {e: v * rec.get(e, 1.0) for e, v in m.items()}
    cast = sum(after.values())
    charge_pct = {e: (100.0 * v / total if total else 0.0) for e, v in m.items()}
    final_pct = {e: (100.0 * v / cast if cast else 0.0) for e, v in after.items()}
    return charge_pct, final_pct, total, cast, m


def _fmt_list(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


# --------------------------------------------------------------------------
# core solve (for a given charge weight M)
# --------------------------------------------------------------------------

def _solve(base, targets, adds, rec, M):
    t = {j: v / 100.0 for j, v in targets.items()}

    def r(e):
        return rec.get(e, 1.0)

    def surv(vec):          # fraction of the material's mass that survives
        return sum(r(e) * f for e, f in vec.items())

    def g(vec, j):          # contribution of 1 g of material to equation j
        return r(j) * vec.get(j, 0.0) - t[j] * surv(vec)

    calc = [a for a in adds if a["mode"] == "calc"]
    fixed = [a for a in adds if a["mode"] == "fixed"]
    bvec = base["vector"]

    eq_elems = [j for j in targets if any(a["vector"].get(j, 0) > 0 for a in calc)]
    F = {a["id"]: M * a["fixed_pct"] / 100.0 for a in fixed}

    x = {a["id"]: 0.0 for a in calc}
    rank_def = False
    if eq_elems and calc:
        A = [[g(a["vector"], j) - g(bvec, j) for a in calc] for j in eq_elems]
        b = [-M * g(bvec, j) - sum(F[k["id"]] * (g(k["vector"], j) - g(bvec, j)) for k in fixed)
             for j in eq_elems]
        sol = nnls(A, b)
        for a, v in zip(calc, sol):
            x[a["id"]] = v
        rank_def = rank(A) < len(calc)
    xb = M - sum(x.values()) - sum(F.values())
    return x, F, xb, eq_elems, rank_def


# --------------------------------------------------------------------------
# public API
# --------------------------------------------------------------------------

def calculate(payload):
    base = parse_base(payload.get("base"))
    targets = parse_targets(payload.get("target"), base["element"])
    adds = parse_additions(payload.get("additions"))
    rec = parse_recovery(payload.get("recovery"))

    W = _num(payload.get("casting_weight_g", REF_MELT), "Casting weight")
    if W <= 0:
        raise InputError("Casting weight must be greater than zero.")
    allowance = _num(payload.get("allowance_pct", 0), "Melt allowance")
    if not (0 <= allowance < 1000):
        raise InputError("Melt allowance must be between 0 and 1000 %.")
    precision = _num(payload.get("precision", 0.01), "Weighing resolution")
    if precision not in (1.0, 0.1, 0.01, 0.001):
        raise InputError("Weighing resolution must be 1, 0.1, 0.01 or 0.001 g.")
    M = W * (1.0 + allowance / 100.0)

    for a in adds:
        if a["balance"] == base["element"] and not a["composition"]:
            raise InputError(f"{a['name']} contains only the base metal — it is not an addition.")

    warnings, notes = [], []

    # ---- coverage check: every target element must come from somewhere ----
    calc = [a for a in adds if a["mode"] == "calc"]
    missing, uncontrolled = [], []
    for j in targets:
        by_calc = [a["name"] for a in calc if a["vector"].get(j, 0) > 0]
        if by_calc:
            continue
        others = [a["name"] for a in adds if a["mode"] == "fixed" and a["vector"].get(j, 0) > 0]
        if base["vector"].get(j, 0) > 0:
            others.insert(0, "the base metal")
        if others:
            uncontrolled.append((j, others))
        else:
            missing.append(j)
    if missing:
        return {
            "ok": False, "error_type": "missing", "missing": missing,
            "message": (f"No selected master alloy contains {_fmt_list(missing)}. "
                        f"Add a master alloy for {'this element' if len(missing) == 1 else 'these elements'} "
                        f"or use 'Suggest master alloys'."),
        }
    for j, src in uncontrolled:
        warnings.append(f"{j} is not supplied by any 'calculated' master alloy — it only comes from "
                        f"{_fmt_list(src)}, so its level cannot be adjusted. Check the result below.")

    # ---- solve on the 1 kg reference basis (linear, so it scales exactly) ----
    x, F, xb, eq_elems, rank_def = _solve(base, targets, adds, rec, REF_MELT)
    vectors = {"__base__": base["vector"]}
    for a in adds:
        vectors[a["id"]] = a["vector"]
    exact = {"__base__": xb, **x, **F}

    total_add = sum(x.values()) + sum(F.values())
    if xb < -1e-9 * REF_MELT:
        big = sorted(((v, next(a["name"] for a in adds if a["id"] == k)) for k, v in {**x, **F}.items()),
                     reverse=True)
        return {
            "ok": False, "error_type": "too_dilute",
            "message": (f"Impossible with these master alloys: they would need {total_add:.2f} g of additions "
                        f"in a 1000 g melt, leaving no room for base metal ({xb:.2f} g). "
                        f"The master alloys are too dilute for this composition — choose more concentrated "
                        f"ones (largest additions: "
                        + ", ".join(f"{n} {v:.1f} g" for v, n in big[:3]) + ")."),
        }

    # ---- exact (unrounded) check: are all targets actually met? ----
    _, final_exact, _, _, _ = _composition(exact, vectors, rec)
    unmet = []
    for j, tv in targets.items():
        got = final_exact.get(j, 0.0)
        if abs(got - tv) > SOLVE_TOL:
            unmet.append(j)
            if got > tv:
                srcs = []
                if base["vector"].get(j, 0) > 0:
                    srcs.append("the base metal")
                srcs += [a["name"] for a in adds if a["vector"].get(j, 0) > 0
                         and (a["mode"] == "fixed" or j not in a["composition"] or len(a["composition"]) > 1)]
                why = (f" Too much {j} already enters from {_fmt_list(srcs)}." if srcs else "")
                warnings.append(f"{j} cannot be brought down to {tv:g} % — best possible is {got:.4f} %.{why} "
                                f"Use a purer base metal, a smaller fixed addition, or a master alloy without {j}.")
            else:
                warnings.append(f"{j} cannot reach {tv:g} % with the selected master alloys (best possible "
                                f"{got:.4f} %). The additions conflict with other targets — try a more "
                                f"concentrated master alloy for {j}.")

    if rank_def:
        shared = {}
        for j in eq_elems:
            names = [a["name"] for a in calc if a["vector"].get(j, 0) > 0]
            if len(names) > 1:
                shared[j] = names
        detail = "; ".join(f"{j}: {', '.join(n)}" for j, n in shared.items())
        warnings.append("More than one 'calculated' master alloy supplies the same element"
                        + (f" ({detail})" if detail else "")
                        + ", so the split between them is not unique. One valid split is shown. To control it, "
                          "set one of them to 'Fixed addition'.")

    for a in calc:
        if x[a["id"]] <= 1e-9:
            notes.append(f"{a['name']} is not needed for this composition (0 g).")

    # ---- build both columns (1 kg reference and actual charge), rounded ----
    def column(Mcol):
        s = Mcol / REF_MELT
        Mr = _round(Mcol, precision)
        masses = {}
        for a in adds:
            masses[a["id"]] = _round(exact[a["id"]] * s, precision)
        masses["__base__"] = _round(Mr - sum(masses.values()), precision)
        return masses, Mr

    ref_m, ref_total = column(REF_MELT)
    act_m, act_total = column(M)
    if act_m["__base__"] < 0 or ref_m["__base__"] < 0:
        return {"ok": False, "error_type": "too_dilute",
                "message": "After rounding, no base metal is left — the master alloys are too dilute."}

    rows = [{
        "key": "__base__", "name": base["name"], "role": "Base metal", "mode": "balance",
        "per_kg": ref_m["__base__"], "actual": act_m["__base__"], "per_kg_exact": exact["__base__"],
        "pct_of_charge": 100.0 * exact["__base__"] / REF_MELT,
    }]
    for a in adds:
        is_pure = a["balance"] != base["element"] and set(a["composition"]) <= {OTHERS}
        if a["mode"] == "fixed":
            role = "Fixed addition"
        else:
            role = "Pure metal" if is_pure else "Master alloy"
        rows.append({
            "key": a["id"], "name": a["name"], "role": role, "mode": a["mode"],
            "fixed_pct": a["fixed_pct"],
            "per_kg": ref_m[a["id"]], "actual": act_m[a["id"]], "per_kg_exact": exact[a["id"]],
            "pct_of_charge": 100.0 * exact[a["id"]] / REF_MELT,
        })

    # ---- verification from the ROUNDED weights actually to be charged ----
    ch_pct, fin_pct, ch_total, cast_total, el_mass = _composition(act_m, vectors, rec)
    has_loss = any(v < 1.0 for v in rec.values())

    comp_rows = []
    order = list(targets) + sorted(e for e in fin_pct if e not in targets and e not in (base["element"], OTHERS))
    for e in order:
        tv = targets.get(e)
        got = fin_pct.get(e, 0.0)
        if tv is not None:
            dev = got - tv
            tol = max(5e-4, 1e-3 * tv)
            status = "not_met" if e in unmet else ("ok" if abs(dev) <= tol else "check")
            kind = "target"
        else:
            dev, status = None, "info"
            from_base = base["vector"].get(e, 0) > 0
            kind = "impurity" if from_base else "incidental"
        comp_rows.append({"element": e, "name": ELEMENTS.get(e, e), "target": tv,
                          "charge_pct": ch_pct.get(e, 0.0), "final_pct": got,
                          "deviation": dev, "status": status, "kind": kind})
    if fin_pct.get(OTHERS, 0) > 0:
        comp_rows.append({"element": OTHERS, "name": "Other impurities", "target": None,
                          "charge_pct": ch_pct.get(OTHERS, 0.0), "final_pct": fin_pct[OTHERS],
                          "deviation": None, "status": "info", "kind": "impurity"})
    comp_rows.append({"element": base["element"], "name": ELEMENTS.get(base["element"], base["element"]),
                      "target": 100.0 - sum(targets.values()),
                      "charge_pct": ch_pct.get(base["element"], 0.0),
                      "final_pct": fin_pct.get(base["element"], 0.0),
                      "deviation": None, "status": "info", "kind": "balance"})

    incid = [r_["element"] for r_ in comp_rows if r_["kind"] == "incidental" and r_["final_pct"] > 0]
    if incid:
        notes.append(f"{_fmt_list(incid)} {'is' if len(incid) == 1 else 'are'} not in your target but "
                     f"come{'s' if len(incid) == 1 else ''} in with the master alloys (shown as 'incidental').")
    if any(r_["status"] == "check" for r_ in comp_rows):
        warnings.append("Some elements deviate slightly after rounding the weights — use a finer weighing "
                        "resolution.")

    # ---- per-element mass breakdown (1 kg reference, EXACT weights before rounding) ----
    _, fin_ref, _, cast_ref, el_mass_ref = _composition(exact, vectors, rec)
    names = {"__base__": base["name"], **{a["id"]: a["name"] for a in adds}}
    breakdown = []
    for e in list(targets):
        parts = []
        for s, gr in exact.items():
            f = vectors[s].get(e, 0.0)
            if f > 0 and gr > 0:
                parts.append({"source": names[s], "grams_material": gr, "fraction_pct": 100 * f,
                              "grams_element": gr * f})
        breakdown.append({"element": e, "target_pct": targets[e], "recovery_pct": 100 * rec.get(e, 1.0),
                          "parts": parts, "charged_g": el_mass_ref.get(e, 0.0),
                          "retained_g": el_mass_ref.get(e, 0.0) * rec.get(e, 1.0),
                          "cast_weight_g": cast_ref, "final_pct": fin_ref.get(e, 0.0)})

    if has_loss:
        notes.append(f"With the melt losses entered, a {act_total:g} g charge is expected to give about "
                     f"{cast_total:.1f} g of metal of the target composition.")
    if allowance > 0:
        notes.append(f"Charge weight = casting weight {W:g} g + {allowance:g} % allowance = {M:.3f} g.")

    return {
        "ok": True,
        "base": {"element": base["element"], "purity": base["purity"], "impurities": base["impurities"],
                 "name": base["name"]},
        "targets": targets,
        "recovery": {e: 100 * v for e, v in rec.items()},
        "casting_weight_g": W, "allowance_pct": allowance, "charge_weight_g": M,
        "precision": precision,
        "ref_total_g": ref_total, "actual_total_g": act_total,
        "same_as_ref": abs(M - REF_MELT) < 1e-9,
        "rows": rows,
        "totals": {"per_kg": round(sum(ref_m.values()), 6), "actual": round(sum(act_m.values()), 6)},
        "composition": comp_rows,
        "expected_cast_g": cast_total,
        "has_loss": has_loss,
        "breakdown": breakdown,
        "warnings": warnings,
        "notes": notes,
    }
