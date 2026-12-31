"""Hangzhou cell numbers are test labels. Actual run IDs belong to facilities or temporary stops."""
import itertools
import json
import math
from pathlib import Path
import unittest

from inspection import grid_centers
from terrainav.planning.solver import solve

CASE = json.loads((Path(__file__).parents[1] / "contracts/hangzhou-budget.json").read_text("utf-8"))
CENTERS = grid_centers(CASE["bounds"], 3, 5)
STOPS = {i: CENTERS[i-1] for i in CASE["cells"]}


def trial(budget=58, must=(), strategy="smart", stops=None, **options):
    stops = STOPS if stops is None else stops
    params = dict(mode="timed", strategy=strategy, objective="coverage", required=list(must),
                  dwell={str(p): 60 for p in stops}, weights={str(p): 1 for p in stops})
    params.update(options)
    return solve(CENTERS[0], stops, 4, budget, params)


class BudgetPlanner(unittest.TestCase):
    def test_eight_reference_rows_and_next_thresholds(self):
        for row in CASE["cases"]:
            with self.subTest(row=row):
                plan = trial(row["budget"], row["must"], row["strategy"])
                best = plan["selected"]
                self.assertEqual(plan["status"], "ok")
                self.assertEqual(len(best["visits"]), row["count"])
                self.assertAlmostEqual(best["seconds"]/60, row["minutes"], places=2)
                self.assertEqual(set(best["visits"]) | set(best["deferred"]), set(STOPS))
                self.assertTrue(set(row["must"]) <= set(best["visits"]))
                self.assertEqual(best["legs"][-1]["to"], None)
                self.assertAlmostEqual(sum(x["travel"] + x["dwell"] for x in best["legs"]), best["seconds"])
        result = trial(must=[15])
        self.assertEqual([v["budget"] for v in result["steps"]], [59, 61, 63, 68])
        self.assertEqual([len(v["visits"]) for v in result["trials"]], [4, 5])
        self.assertEqual(set(result["unlocked"]["visits"]), {2, 3, 6, 7})
        self.assertEqual(result["choices"]["nearest"]["missing"], [15])

    def test_infeasible_or_unselectable_never_presents_a_route(self):
        low = trial(57.33, [15])
        self.assertEqual(low["status"], "infeasible")
        self.assertIsNone(low["selected"])
        self.assertGreater(low["minimum"], 57.33*60)
        self.assertIsNone(trial(58, [15], "nearest")["selected"])
        empty = trial(1)
        self.assertEqual(empty["status"], "empty")
        self.assertEqual(empty["steps"][0]["count"], 1)
        self.assertIsNone(empty["selected"])
        self.assertEqual(len(trial(1, mode="all")["selected"]["visits"]), 5)

    def test_at_start_service_return_value_and_variable_stays(self):
        same = {1: CENTERS[0], -1: CENTERS[0], 2: CENTERS[0]}
        settings = dict(stops=same, dwell={"1": 60, "-1": 120, "2": 60}, weights={"1": 1, "-1": 5, "2": 2})
        self.assertEqual(set(trial(2, **settings)["selected"]["visits"]), {1, 2})
        weighted = trial(2, objective="value", **settings)["selected"]
        self.assertEqual(weighted["visits"], [-1])
        self.assertEqual((weighted["seconds"], weighted["metres"]), (120, 0))
        self.assertEqual(trial(2, [1], objective="value", **settings)["selected"]["value"], 3)
        self.assertEqual(trial(1.99, [-1], **settings)["status"], "infeasible")

    def test_independent_enumeration_of_326_routes(self):
        def length(a, b):
            x, y = map(math.radians, a)
            u, v = map(math.radians, b)
            h = math.sin((x-u)/2)**2 + math.cos(x)*math.cos(u)*math.sin((y-v)/2)**2
            return 12742017.6 * math.asin(math.sqrt(h))

        costs = []
        for n in range(6):
            for order in itertools.permutations(STOPS, n):
                path = [CENTERS[0], *(STOPS[i] for i in order), CENTERS[0]]
                seconds = n*60 + sum(length(a, b) for a, b in zip(path, path[1:]))*0.9
                costs.append((n, seconds, order))
        self.assertEqual(len(costs), 326)
        for budget, must in [(58, []), (58, [15]), (59, [15]), (61, [15]), (63, [15]), (68, [15]), (45, [2, 6])]:
            n, seconds, _ = min((c for c in costs if c[1] <= budget*60 and set(must) <= set(c[2])),
                                key=lambda x: (-x[0], x[1]))
            actual = trial(budget, must)["selected"]
            self.assertEqual(len(actual["visits"]), n)
            self.assertAlmostEqual(actual["seconds"], seconds, places=6)

    def test_large_input_is_deterministic_and_never_claims_optimality(self):
        stops = dict(enumerate(CENTERS[1:], 1))
        found = trial(70, [2, 3], stops=stops)
        self.assertEqual(found, trial(70, [2, 3], stops=stops))
        self.assertFalse(found["exact"])
        self.assertLessEqual(found["selected"]["seconds"], 4200)
        self.assertTrue({2, 3} <= set(found["selected"]["visits"]))
        self.assertEqual(found["steps"], [])
        missed = trial(1, list(stops), stops=stops)
        self.assertIsNone(missed["selected"])
        self.assertEqual(missed["status"], "unknown")
        self.assertIsNone(missed["minimum"])

    def test_large_value_swap_can_improve_a_greedy_choice_but_never_removes_a_must(self):
        stops = {i: CENTERS[0] for i in range(1, 14)}
        dwell = {str(i): 120 for i in stops}
        dwell.update({"1": 40, "2": 60})
        weights = {str(i): 1 for i in stops}
        weights.update({"1": 6, "2": 8})
        options = dict(stops=stops, dwell=dwell, weights=weights, objective="value")
        self.assertEqual(trial(1, **options)["selected"]["visits"], [2])
        self.assertEqual(trial(1, must=[1], **options)["selected"]["visits"], [1])
