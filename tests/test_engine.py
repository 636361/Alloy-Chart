"""
Tests for the calculation engine — each case is checked against an
independent hand calculation.   Run:  python -m unittest discover tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import calculate, suggest, InputError          # noqa: E402
from engine.library import ALL_ADDITIONS                   # noqa: E402

LIB = {a["id"]: a for a in ALL_ADDITIONS}


def add(id_, **kw):
    return {**LIB[id_], **kw}


def run(base, target, adds, **kw):
    return calculate({"base": base, "target": target, "additions": adds, **kw})


def row(res, name_part):
    return next(r for r in res["rows"] if name_part in r["name"])


def comp(res, el):
    return next(c for c in res["composition"] if c["element"] == el)


class HandCalculations(unittest.TestCase):

    def test_binary_al_cu_pure_base(self):
        # Al-4.5Cu from 99.99 % Al and Al-50Cu:  Al-50Cu = 45 / 0.5 = 90 g ; Al = 910 g
        r = run({"element": "Al", "purity": 99.99}, {"Cu": 4.5}, [add("al-50cu")])
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(row(r, "Al-50Cu")["per_kg"], 90.00, places=6)
        self.assertAlmostEqual(row(r, "base metal")["per_kg"], 910.00, places=6)
        self.assertAlmostEqual(comp(r, "Cu")["final_pct"], 4.5, places=6)

    def test_a356_with_pure_mg(self):
        # Si: 70 g / 0.50 = 140 g ; Mg: 3.5 / 0.999 = 3.5035 g ; base = 856.4965 g
        r = run({"element": "Al", "purity": 99.7}, {"Si": 7, "Mg": 0.35},
                [add("al-50si"), add("pure-Mg")], precision=0.001)
        self.assertAlmostEqual(row(r, "Al-50Si")["per_kg"], 140.000, places=6)
        self.assertAlmostEqual(row(r, "Pure Mg")["per_kg"], 3.504, places=6)   # 3.5035035 -> 3.504
        self.assertAlmostEqual(row(r, "base metal")["per_kg"], 856.496, places=6)
        self.assertAlmostEqual(r["totals"]["per_kg"], 1000.0, places=6)

    def test_scaling_to_casting_weight(self):
        r = run({"element": "Al", "purity": 99.99}, {"Cu": 4.5}, [add("al-50cu")], casting_weight_g=2500)
        self.assertAlmostEqual(row(r, "Al-50Cu")["actual"], 225.00, places=6)   # 90 x 2.5
        self.assertAlmostEqual(row(r, "base metal")["actual"], 2275.00, places=6)

    def test_allowance(self):
        r = run({"element": "Al", "purity": 99.99}, {"Cu": 4.5}, [add("al-50cu")],
                casting_weight_g=2000, allowance_pct=10)
        self.assertAlmostEqual(r["charge_weight_g"], 2200.0, places=9)
        self.assertAlmostEqual(row(r, "Al-50Cu")["actual"], 198.00, places=6)

    def test_base_impurity_is_subtracted(self):
        # base 99.7 % with Fe 0.15 %, target Fe 0.5 % using Al-10Fe:
        # 0.1 x + 0.0015 (1000 - x) = 5  ->  x = 3.5 / 0.0985 = 35.5330 g
        r = run({"element": "Al", "purity": 99.7, "impurities": {"Fe": 0.15}}, {"Fe": 0.5},
                [add("al-10fe")], precision=0.001)
        self.assertAlmostEqual(row(r, "Al-10Fe")["per_kg"], round(3.5 / 0.0985, 3), places=6)
        self.assertAlmostEqual(comp(r, "Fe")["final_pct"], 0.5, places=4)

    def test_multi_element_master_alloy_system(self):
        # Ti 0.15 and B 0.02 from Al-5Ti-1B + Al-10Ti:
        # B : 0.01 y = 0.2  -> y = 20 g ;  Ti: 0.05*20 + 0.10 x = 1.5 -> x = 5 g
        r = run({"element": "Al", "purity": 99.99}, {"Ti": 0.15, "B": 0.02},
                [add("al-5ti-1b"), add("al-10ti")])
        self.assertAlmostEqual(row(r, "Al-5Ti-1B")["per_kg"], 20.00, places=6)
        self.assertAlmostEqual(row(r, "Al-10Ti")["per_kg"], 5.00, places=6)

    def test_mg_alloy_al_from_almn(self):
        # AZ91: Al 9, Zn 0.7, Mn 0.2 ; base Mg 99.9 ; pure Al 99.7, pure Zn 99.99, Al-10Mn
        # Al-10Mn = 2 / 0.10 = 20 g  (brings 18 g Al)
        # pure Al = (90 - 18) / 0.997 = 72.2166 g ; pure Zn = 7 / 0.9999 = 7.0007 g
        r = run({"element": "Mg", "purity": 99.9}, {"Al": 9, "Zn": 0.7, "Mn": 0.2},
                [add("pure-Al"), add("pure-Zn"), add("al-10mn")], precision=0.001)
        self.assertAlmostEqual(row(r, "Al-10Mn")["per_kg"], 20.000, places=6)
        self.assertAlmostEqual(row(r, "Pure Al")["per_kg"], round(72 / 0.997, 3), places=6)
        self.assertAlmostEqual(row(r, "Pure Zn")["per_kg"], round(7 / 0.9999, 3), places=6)
        for el, t in (("Al", 9), ("Zn", 0.7), ("Mn", 0.2)):
            self.assertAlmostEqual(comp(r, el)["final_pct"], t, places=3)

    def test_fixed_grain_refiner(self):
        # A356 + Al-5Ti-1B fixed at 0.2 % (2 g) — Si & Mg unaffected (refiner has no Si/Mg)
        r = run({"element": "Al", "purity": 99.99}, {"Si": 7, "Mg": 0.35},
                [add("al-50si"), add("pure-Mg"), add("al-5ti-1b", mode="fixed", fixed_pct=0.2)], precision=0.001)
        self.assertAlmostEqual(row(r, "Al-5Ti-1B")["per_kg"], 2.000, places=6)
        self.assertAlmostEqual(row(r, "Al-50Si")["per_kg"], 140.000, places=6)
        ti = comp(r, "Ti")
        self.assertEqual(ti["kind"], "incidental")
        self.assertAlmostEqual(ti["final_pct"], 0.01, places=6)

    def test_recovery_compensation(self):
        # Mg recovery 90 %, pure Mg 100 % (custom), base Al 100 %:
        # 0.9 m = 0.01 W,  W = 1000 - 0.1 m  ->  m = 10 / 0.901 = 11.0988 g
        pure_mg = {"id": "mg100", "name": "Mg100", "balance": "Mg", "composition": {}}
        r = run({"element": "Al", "purity": 100}, {"Mg": 1.0}, [pure_mg],
                recovery={"Mg": 90}, precision=0.001)
        self.assertAlmostEqual(row(r, "Mg100")["per_kg"], round(10 / 0.901, 3), places=6)
        self.assertAlmostEqual(comp(r, "Mg")["final_pct"], 1.0, places=4)

    def test_too_dilute(self):
        # 15 % Mn cannot come from Al-10Mn
        r = run({"element": "Al", "purity": 99.7}, {"Mn": 15}, [add("al-10mn")])
        self.assertFalse(r["ok"])
        self.assertEqual(r["error_type"], "too_dilute")

    def test_missing_master_alloy(self):
        r = run({"element": "Al", "purity": 99.7}, {"Si": 7, "Mg": 0.35}, [add("al-50si")])
        self.assertFalse(r["ok"])
        self.assertEqual(r["missing"], ["Mg"])

    def test_impurity_above_target_flags(self):
        # base Fe 0.3 % but target Fe 0.1 % — can't be reduced by adding Al-10Fe
        r = run({"element": "Al", "purity": 99.5, "impurities": {"Fe": 0.3}}, {"Fe": 0.1}, [add("al-10fe")])
        self.assertTrue(r["ok"])
        self.assertEqual(comp(r, "Fe")["status"], "not_met")
        self.assertTrue(any("cannot be brought down" in w for w in r["warnings"]))

    def test_rounded_total_matches(self):
        r = run({"element": "Al", "purity": 99.7}, {"Si": 7.13, "Mg": 0.377, "Cu": 0.11},
                [add("al-50si"), add("pure-Mg"), add("al-50cu")], casting_weight_g=1234.5)
        self.assertAlmostEqual(r["totals"]["actual"], 1234.5, places=6)
        self.assertAlmostEqual(r["totals"]["per_kg"], 1000.0, places=6)

    def test_input_errors(self):
        with self.assertRaises(InputError):
            run({"element": "Al", "purity": 101}, {"Cu": 4}, [add("al-50cu")])
        with self.assertRaises(InputError):
            run({"element": "Al", "purity": 99.7}, {"Al": 4}, [add("al-50cu")])
        with self.assertRaises(InputError):
            run({"element": "Al", "purity": 99.7}, {"Cu": 60, "Si": 45}, [add("al-50cu")])


class Suggestions(unittest.TestCase):

    def test_suggest_a356(self):
        s = suggest("Al", {"Si": 7, "Mg": 0.35}, ALL_ADDITIONS, {"element": "Al", "purity": 99.7})
        self.assertTrue(s["ok"])
        self.assertEqual(set(s["selected"]), {"al-50si", "pure-Mg"})

    def test_suggest_mg_without_al_avoids_almn(self):
        s = suggest("Mg", {"Mn": 1.5}, ALL_ADDITIONS, {"element": "Mg", "purity": 99.9})
        self.assertNotIn("al-10mn", s["selected"])

    def test_suggest_upgrades_when_dilute(self):
        # 45 % Cu is impossible with Al-33Cu; must pick Al-50Cu or pure Cu
        s = suggest("Al", {"Cu": 45}, ALL_ADDITIONS, {"element": "Al", "purity": 99.7})
        self.assertTrue(s["ok"])

    def test_suggest_presets_all_feasible(self):
        from engine.library import PRESETS, BASE_METALS
        for p in PRESETS:
            bm = next(b for b in BASE_METALS if b["element"] == p["base"])
            s = suggest(p["base"], p["target"], ALL_ADDITIONS, {"element": p["base"], "purity": bm["default"]})
            self.assertTrue(s["ok"], f"{p['name']}: {s}")
            r = run({"element": p["base"], "purity": bm["default"]}, p["target"],
                    [add(i) for i in s["selected"]], precision=0.001)
            self.assertTrue(r["ok"], p["name"])
            for el, t in p["target"].items():
                self.assertAlmostEqual(comp(r, el)["final_pct"], t, delta=max(5e-4, t * 1e-3), msg=f"{p['name']} {el}")


if __name__ == "__main__":
    unittest.main()
