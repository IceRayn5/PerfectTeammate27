"""Regression checks for the card-type/year defaults and empty DH pool.
Run from project root: python -m unittest app.tests.test_open_pool_fixes -v
"""
import unittest
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from app.backend.regular_roster_backend import (
    apply_ui_filters, CARD_TYPE_MAP, CARD_LEVEL_RANGES,
    DEFAULT_START_YEAR, DEFAULT_END_YEAR,
)
from app.backend.roster_regular import build_regular_roster


class PoolFilterTests(unittest.TestCase):
    def test_type_ten_and_year_boundaries(self):
        pool = pd.DataFrame({
            "Card ID": [1, 2, 3, 4, 5, 6, 7],
            "Card Type": [10, 10, 3, 8, 10, 10, 10],
            "Card Value": [90, 101, 40, 82, 80, 80, 80],
            "Year": [2026, 1871, 1871, 1872, 1870, 2027, 2026],
            "owned": [1, 1, 1, 1, 1, 1, 0],
        })
        cfg = {"card_types": list(CARD_TYPE_MAP), "card_levels": list(CARD_LEVEL_RANGES)}
        self.assertEqual((DEFAULT_START_YEAR, DEFAULT_END_YEAR), (1871, 2026))
        self.assertEqual(apply_ui_filters(pool, cfg)["Card ID"].tolist(), [1, 2, 3, 4])
        self.assertEqual(apply_ui_filters(pool, {**cfg, "start_year": 1873})["Card ID"].tolist(), [1])
        for label in ("(J) Special Edition", "(J) Veteran Presence"):
            self.assertEqual(apply_ui_filters(pool, {**cfg, "card_types": [label]})["Card ID"].tolist(), [1, 2])
        self.assertEqual(apply_ui_filters(pool, {**cfg, "card_types": list(CARD_TYPE_MAP)[:-1]})["Card ID"].tolist(), [3, 4])


class BuilderTests(unittest.TestCase):
    def test_legacy_type_selection_restores_both_states(self):
        from app.ui.ui_builder_settings import BuilderSettingsMixin
        defaults = {"variables": {"start_year_var": "1871", "end_year_var": "2026"},
                    "types": {label: True for label in CARD_TYPE_MAP},
                    "levels": {}, "limits": {}, "include": [], "exclude": []}
        for kind in ("Regular", "Cap", "Slot"):
            frame = SimpleNamespace(_settings_defaults=deepcopy(defaults), builder_kind=kind)
            for selected in (True, False):
                saved = {"types": {"(J) Special Edition": selected},
                         "variables": {"start_year_var": "1873"}}
                restored = BuilderSettingsMixin._merged_settings(frame, saved)
                self.assertIs(restored["types"]["(J) Veteran Presence"], selected)
                self.assertEqual(restored["variables"]["start_year_var"], "1873")
                self.assertNotIn("(J) Special Edition", restored["types"])
                self.assertIn("(J) Special Edition", saved["types"])
            restored = BuilderSettingsMixin._merged_settings(frame, {"types": {
                "(J) Veteran Presence": False, "(J) Special Edition": True}})
            self.assertFalse(restored["types"]["(J) Veteran Presence"])
            self.assertEqual(BuilderSettingsMixin._merged_settings(frame, None)["variables"]["start_year_var"], "1871")

    def test_all_builders_dh_zero_and_no_dh(self):
        import pulp
        from app.tests.test_card_value_limits import sample_pool
        from app.backend.roster_cap import CapRosterConfig, build_cap_roster, validate_cap_roster
        from app.backend.roster_slot import SlotRosterConfig, build_slot_roster, validate_slot_roster

        pool = sample_pool().iloc[:26].copy()
        pool["Score_DH"] = 0
        pool["CanPlay_DH"] = 0
        reg = dict(total_pitchers=12, min_starters=4, min_control=0, variant_limit=26)
        cap = CapRosterConfig(cap=3000, min_salary=40, num_starters=4)
        def grid(dh):
            pairs = {"Lineup": (5, 4) if dh else (4, 4), "SP": (2, 2),
                     "RP": (4, 4), "Bench": (2, 3) if dh else (3, 3)}
            return {g: {"Perfect": p, "Diamond": d} for g, (p, d) in pairs.items()}
        slot = SlotRosterConfig(perfect_slots=13, diamond_slots=13,
                                num_starters=4, slot_distribution=grid(True))
        for strictness in ("very_strict", "loose"):
            with patch.object(pulp.LpProblem, "solve") as solve:
                with self.assertRaisesRegex(ValueError, "Designated Hitter.*no eligible"):
                    build_slot_roster(pool, replace(slot, strictness=strictness))
                solve.assert_not_called()
        with patch.object(pulp.LpProblem, "solve") as solve:
            with self.assertRaisesRegex(ValueError, "Designated Hitter.*no eligible"):
                build_cap_roster(pool, cap)
            solve.assert_not_called()
        with self.assertRaisesRegex(ValueError, "Designated Hitter.*no eligible"):
            build_regular_roster(pool, use_dh=True, **reg)
        solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=30)
        regular = build_regular_roster(pool, use_dh=False, **reg)
        self.assertEqual(len(regular), 26)
        self.assertEqual((regular["RosterGroup"] == "Pitcher").sum(), 12)
        no_dh_cap = replace(cap, use_dh=False)
        out, _ = build_cap_roster(pool, no_dh_cap, solver=solver)
        self.assertTrue(validate_cap_roster(out, no_dh_cap)["ok"])
        no_dh_slot = replace(slot, use_dh=False, slot_distribution=grid(False))
        out, _ = build_slot_roster(pool, no_dh_slot, solver=solver)
        self.assertTrue(validate_slot_roster(out, no_dh_slot)["ok"])
