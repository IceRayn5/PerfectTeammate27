"""Group B regression tests. Run from the project root:
python -m unittest app.tests.test_card_value_limits -v
No real user database or card export is required.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import pulp
from openpyxl import load_workbook

from app.backend.card_value_limits import (
    numeric_card_value_mask, parse_card_value_limits, validate_roster_card_values,
)
from app.backend.regular_roster_backend import (
    apply_ui_filters, build_and_format_regular_roster,
)
from app.backend.roster_regular import build_regular_roster
from app.backend.roster_cap import CapRosterConfig, build_cap_roster, validate_cap_roster
from app.backend.roster_slot import SlotRosterConfig, build_slot_roster, validate_slot_roster
from app.backend.variant_ratings import apply_variant_ratings
from app.backend.roster_export import export_roster_to_excel
from app.backend.cap_roster_formatter import format_cap_roster_for_ui
from app.backend.slot_roster_formatter import format_slot_roster_for_ui
from app.ui.ui_card_value_limits import CardValueLimits
from app.ui.ui_regular_roster import RegularRosterBuilderFrame
from app.ui.ui_cap_roster import CapRosterBuilderFrame
from app.ui.ui_slot_roster import SlotRosterBuilderFrame
from app.ui.main_app import App

POSITIONS = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH")
TIER = "(D) Low Diamond"


def sample_pool():
    """26 legal players plus competing variants and out-of-range cards."""
    rows = []
    roles = ["SP"] * 4 + ["RP"] * 8 + [
        "C", "C", "1B", "2B", "3B", "SS", "1B", "2B", "3B",
        "LF", "RF", "CF", "LF", "RF",
    ]
    for i, role in enumerate(roles):
        value = 101 if i % 2 == 0 else 90
        row = {
            "Card ID": i + 1, "Card Value": value, "Owned": 1, "Card Type": 1,
            "Year": 2020, "FirstName": "Player", "LastName": f"Card{i+1}",
            "Position": 1 if role in ("SP", "RP") else POSITIONS.index(role) + 2,
            "Pitcher Role": 11 if role == "SP" else 12 if role == "RP" else 0,
            "Bats": 2 if i % 2 == 0 else 1, "Throws": 2 if i % 2 == 0 else 1,
            "Level": "Purple" if i == 0 else "None", "Contact": 80,
            "Control": 100, "IsPitcher": int(role in ("SP", "RP")),
            "IsStarterEligible": int(role == "SP"),
            "Score_SP": 200+i if role == "SP" else 0,
            "Score_P": 200+i if role in ("SP", "RP") else 0,
            "TotalScore": 200+i,
        }
        for pos in POSITIONS:
            # Hitter backups cover every position; primary maxima still apply.
            row[f"Score_{pos}"] = 200+i if role not in ("SP", "RP") else 0
            row[f"CanPlay_{pos}"] = int(role not in ("SP", "RP"))
        row["Score_Best"] = row["Score_DH"]
        rows.append(row)
    # Clone one capped alternative, one lower-value alternative, and an
    # exceptionally strong illegal 102 card. These are distinct players.
    for original, value, variant, bonus in [(2, 100, "Blue", 1000),
                                            (3, 90, "None", 30),
                                            (4, 102, "None", 9000)]:
        row = rows[original].copy()
        row.update({"Card ID": len(rows)+1, "Card Value": value,
                    "LastName": f"Card{len(rows)+1}", "Level": variant})
        for col in row:
            if (col.startswith("Score_") or col == "TotalScore") and row[col] > 0:
                row[col] += bonus
        rows.append(row)
    return pd.DataFrame(rows)


class CardValueLimitsTests(unittest.TestCase):
    def test_shared_filter_modes_and_other_restrictions(self):
        values = [49, 59, 60, 64, 69, 70, 90, 100, 101, 102, 10000]
        pool = pd.DataFrame({"Card Value": values, "Owned": 1, "Card Type": 1, "Year": 2020})
        base = {"card_levels": ["(B) Perfect"], "card_types": ["(A) MLB Live Card"]}
        cases = [
            ({}, [100]), ({"min_card_value": " ", "max_card_value": "\t"}, [100]),
            ({"min_card_value": 101}, [101, 102, 10000]),
            ({"max_card_value": 101}, values[:-2]),
            ({"min_card_value": 60, "max_card_value": 69}, [60, 64, 69]),
            ({"min_card_value": 101, "max_card_value": 101}, [101]),
            ({"max_card_value": 10000}, values),
        ]
        for change, expected in cases:
            with self.subTest(change=change):
                cfg = {**base, **change}
                self.assertEqual(apply_ui_filters(pool, cfg)["Card Value"].tolist(), expected)
                self.assertEqual(cfg["card_levels"], ["(B) Perfect"])
        candidates = pd.concat([pool.iloc[[8]]] * 4, ignore_index=True)
        candidates.loc[1, "Owned"] = 0
        candidates.loc[2, "Card Type"] = 2
        candidates.loc[3, "Year"] = 1800
        self.assertEqual(len(apply_ui_filters(candidates, {**base, "max_card_value": 101})), 1)
        self.assertEqual(apply_ui_filters(pool.rename(columns={"Card Value": "CardValue"}),
                                         {"min_card_value": 101, "max_card_value": 101})["CardValue"].tolist(), [101])

    def test_invalid_bounds(self):
        for cfg in [{"min_card_value": "abc"}, {"max_card_value": "100.5"},
                    {"max_card_value": "101.0"}, {"min_card_value": "-1"},
                    {"min_card_value": 102, "max_card_value": 101}]:
            with self.subTest(cfg=cfg), self.assertRaisesRegex(ValueError, "whole number|cannot exceed"):
                apply_ui_filters(sample_pool(), cfg)

    def test_base_value_over_display_alias_and_bad_values(self):
        df = pd.DataFrame({"Card Value": [101, 102, None, "bad", float("inf")],
                           "CardValue": [999, 1, 1, 1, 1]})
        self.assertEqual(numeric_card_value_mask(df, None, 101).tolist(),
                         [True, False, False, False, False])

    def test_force_include_messages_and_final_guard(self):
        pool = sample_pool()
        for cfg, card_id, match in [
            ({"max_card_value": 101}, "29.0", r"Card29.*Card ID 29.*102.*above Maximum Card Value 101"),
            ({"min_card_value": 101}, "2", r"Card2.*Card ID 2.*90.*below Minimum Card Value 101"),
        ]:
            with self.subTest(cfg=cfg):
                with self.assertRaisesRegex(ValueError, match):
                    apply_ui_filters(pool, cfg, force_include_card_ids=[card_id])
                with self.assertRaisesRegex(ValueError, match):
                    build_and_format_regular_roster(pool, cfg, {"force_include_card_ids": [card_id]})
        with self.assertRaisesRegex(ValueError, "Final roster card.*above Maximum Card Value"):
            validate_roster_card_values(pool, {"max_card_value": 101})

    def test_ui_state_callback_without_display(self):
        # Exercise the real state-change callback with mocked CTk handles;
        # no physical display or Windows installation is required.
        widget = Mock()
        widget._tier_controls = [Mock(), Mock(), Mock()]
        widget._on_change = Mock()
        for raw, expected in [
            ({"min_card_value": "", "max_card_value": "101"}, "disabled"),
            ({"min_card_value": "60", "max_card_value": "69"}, "disabled"),
            ({"min_card_value": "bad", "max_card_value": ""}, "disabled"),
            ({"min_card_value": " ", "max_card_value": ""}, "normal"),
        ]:
            widget.config.return_value = raw
            CardValueLimits._changed(widget)
            for control in widget._tier_controls:
                control.configure.assert_called_with(state=expected)
            status = widget.status.configure.call_args.kwargs["text"]
            self.assertIn("Using numeric" if expected == "disabled" else "Using tier", status)
            if raw["min_card_value"] == "bad":
                self.assertIn("whole number", status)
        self.assertEqual(widget._on_change.call_count, 4)

    def test_builders_and_export(self):
        pool = sample_pool()
        boosted = apply_variant_ratings(pool)
        self.assertGreater(boosted.loc[0, "Contact"], pool.loc[0, "Contact"])
        pd.testing.assert_series_equal(boosted["Card Value"], pool["Card Value"])
        cfg = {"card_levels": ["(L) Low Iron"], "max_card_value": "101",
               "min_card_value": "90"}
        ids = ["1"]
        filtered = apply_ui_filters(boosted, cfg, force_include_card_ids=ids)
        self.assertEqual(set(filtered["Card Value"]), {90, 100, 101})
        self.assertNotIn(29, filtered["Card ID"].tolist())
        # In-range force card is a Purple listed SP, and Blue alternative
        # is tempting but must not exceed the one-variant limit.
        regular_opts = {"num_pitchers": 12, "min_starting_pitchers": 4,
                        "variant_limit": 1, "force_include_card_ids": ids,
                        "force_exclude_card_ids": ["28"]}
        raw = build_regular_roster(filtered, total_pitchers=12, min_starters=4,
                                   min_control=0, variant_limit=1, use_dh=True,
                                   force_include_card_ids=ids, force_exclude_card_ids=["28"])
        self.assertEqual(len(raw), 26)
        self.assertEqual((raw["RosterGroup"] == "Pitcher").sum(), 12)
        self.assertEqual((raw["Level"] != "None").sum(), 1)
        self.assertEqual(raw.loc[raw["Card ID"] == 1, "PitcherSelectionRole"].item(), "SP")
        validate_roster_card_values(raw, cfg)
        regular, alternates = build_and_format_regular_roster(boosted, cfg, regular_opts)
        self.assertEqual(len(regular), 26)
        self.assertTrue(regular["CardValue"].between(90, 101).all())
        self.assertTrue(alternates.empty or alternates["CardValue"].between(90, 101).all())
        solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=20)
        cap_cfg = CapRosterConfig(cap=2483, min_salary=40, num_starters=4,
                                  variant_limit=1, force_include_card_ids=tuple(ids),
                                  force_exclude_card_ids=("28",))
        cap, cap_summary = build_cap_roster(filtered, cap_cfg, solver=solver)
        validate_roster_card_values(cap, cfg)
        self.assertTrue(validate_cap_roster(cap, cap_cfg)["ok"])
        self.assertEqual(len(cap), 26)
        self.assertEqual(cap["Card Value"].sum(), 2483)
        self.assertEqual(cap["TeamRole"].isin(["SP", "RP"]).sum(), 12)
        self.assertEqual((cap["Level"] != "None").sum(), 1)
        self.assertEqual(cap.loc[cap["Card ID"].astype(str) == "1", "TeamRole"].item(), "SP")
        self.assertNotIn("28", cap["Card ID"].astype(str).tolist())
        slot_cfg = SlotRosterConfig(perfect_slots=13, diamond_slots=13,
                                    num_starters=4, variant_limit=1,
                                    slot_distribution={
                                        "SP": {"Perfect": 2, "Diamond": 2},
                                        "RP": {"Perfect": 4, "Diamond": 4},
                                        "Lineup": {"Perfect": 5, "Diamond": 4},
                                        "Bench": {"Perfect": 2, "Diamond": 3},
                                    }, force_include_card_ids=tuple(ids),
                                    force_exclude_card_ids=("28",))
        slot, slot_summary = build_slot_roster(filtered, slot_cfg, solver=solver)
        validate_roster_card_values(slot, cfg)
        self.assertTrue(validate_slot_roster(slot, slot_cfg)["ok"])
        self.assertEqual(len(slot), 26)
        self.assertEqual(slot["TeamRole"].isin(["SP", "RP"]).sum(), 12)
        self.assertEqual((slot["Level"] != "None").sum(), 1)
        self.assertEqual((slot["SlotTier"] == "Perfect").sum(), 13)
        self.assertTrue(slot.loc[slot["Card Value"] == 101, "SlotTier"].eq("Perfect").all())
        self.assertEqual(slot.loc[slot["Card ID"].astype(str) == "1", "TeamRole"].item(), "SP")
        self.assertNotIn("28", slot["Card ID"].astype(str).tolist())
        with tempfile.TemporaryDirectory() as directory:
            for kind, df, summary, alts in [
                ("Regular", regular, None, alternates),
                ("Cap", format_cap_roster_for_ui(cap), cap_summary, None),
                ("Slot", format_slot_roster_for_ui(slot), slot_summary, None),
            ]:
                path = Path(directory) / f"{kind}.xlsx"
                export_roster_to_excel(df, path, roster_type=kind,
                                       summary=summary, alternates_df=alts)
                workbook = load_workbook(path, read_only=True)
                self.assertTrue(workbook.sheetnames)
                workbook.close()

    def test_real_builder_callbacks_all_modes(self):
        # Invoke actual screen config collectors and build callbacks with
        # mocked widget variables, dialogs and results navigation only.
        shared = {
            "num_pitchers": 12, "min_sp": 4, "dh": True,
            "min_control": 0, "variant_limit": 1,
            "max_listed_catchers": 2, "max_listed_infielders": 7,
            "max_listed_outfielders": 5, "max_listed_dh": 1,
            "two_way_value_percent": 0, "minimum_ls_hitters": 0,
            "minimum_left_pitchers": 0, "minimum_lhp": 0,
            "force_include_card_ids": ["1"], "force_exclude_card_ids": ["28"],
            "strictness": "balanced",
        }
        cap_options = {**shared, "salary_cap": 2700, "min_salary": 40,
                       "role_percentages": {"lineup": 40, "sp": 20, "rp": 25, "bench": 15}}
        slot_options = {**shared, "roster_size": 26,
                        "slots": {"perfect": 13, "diamond": 13, "gold": 0,
                                  "silver": 0, "bronze": 0, "iron": 0},
                        "slot_distribution": {
                            "SP": {"Perfect": 2, "Diamond": 2},
                            "RP": {"Perfect": 4, "Diamond": 4},
                            "Lineup": {"Perfect": 5, "Diamond": 4},
                            "Bench": {"Perfect": 2, "Diamond": 3},
                        }}
        regular_options = {**shared, "min_starting_pitchers": 4}
        screens = [
            ("Regular", RegularRosterBuilderFrame, RegularRosterBuilderFrame._on_build_roster,
             "get_roster_config", regular_options, "display_roster"),
            ("Cap", CapRosterBuilderFrame, CapRosterBuilderFrame._on_build_cap_pressed,
             "get_cap_config", cap_options, "display_results"),
            ("Slot", SlotRosterBuilderFrame, SlotRosterBuilderFrame._on_build_slot_pressed,
             "get_slot_config", slot_options, "display_results"),
        ]
        cases = [
            ("blank", "", "", {90, 101, 102}),
            ("min", "90", "", {90, 100, 101, 102}),
            ("max", "", "101", {90, 100, 101}),
            ("range", "90", "101", {90, 100, 101}),
            ("equal", "101", "101", {101}),
            ("cleared", " ", "", {90, 101, 102}),
            ("invalid", "abc", "", None),
            ("fractional", "", "100.5", None),
            ("reversed", "102", "101", None),
            ("forced-out", "", "101", None),
        ]
        for name, cls, callback, get_options, options, display in screens:
            for case, low, high, eligible in cases:
                with self.subTest(builder=name, mode=case):
                    frame = Mock()
                    frame.controller.scored_df = sample_pool()
                    frame.controller.build_regular_roster.side_effect = (
                        lambda filters, roster: build_and_format_regular_roster(
                            frame.controller.scored_df, filters, roster))
                    frame._validate_override_selections.return_value = None
                    frame.owned_var.get.return_value = "owned_only"
                    frame.start_year_var.get.return_value = "1873"
                    frame.end_year_var.get.return_value = "2026"
                    frame.level_vars = {
                        "(A) Super Card": Mock(), "(B) Perfect": Mock(),
                        "(D) Low Diamond": Mock(),
                    }
                    # Preserve checked Super and Diamond, unchecked Perfect.
                    for label, var in frame.level_vars.items():
                        var.get.return_value = label != "(B) Perfect"
                    frame.type_vars = {}
                    frame.card_value_limits.config.return_value = {
                        "min_card_value": low, "max_card_value": high,
                    }
                    frame.get_filter_config.side_effect = lambda: cls.get_filter_config(frame)
                    opts = dict(options)
                    if case == "equal":
                        frame.controller.scored_df["Card Value"] = 101
                    if case == "forced-out":
                        opts["force_include_card_ids"] = ["29"]
                    getattr(frame, get_options).return_value = opts
                    with patch("tkinter.messagebox.showerror") as dialog:
                        callback(frame)
                    result = getattr(frame.controller.get_frame.return_value, display)
                    if eligible is None or (case == "equal" and name == "Slot"):
                        result.assert_not_called()
                        error = (frame._show_build_error.call_args.args[0] if name == "Regular"
                                 else dialog.call_args.args[1])
                        if case == "forced-out":
                            self.assertRegex(error, r"Card29.*102.*above Maximum Card Value 101")
                        elif case == "equal":
                            self.assertIn("Diamond-or-lower slots", error)
                        else:
                            self.assertRegex(error, "whole number|cannot exceed")
                    else:
                        self.assertFalse(dialog.called, dialog.call_args)
                        self.assertFalse(frame._show_build_error.called, frame._show_build_error.call_args)
                        result.assert_called_once()
                        roster = result.call_args.args[0]
                        self.assertEqual(len(roster), 26)
                        self.assertTrue(set(roster["CardValue"]).issubset(eligible))
                        # Verify restored tier choices are still in the config.
                        self.assertEqual(frame.get_filter_config()["card_levels"],
                                         ["(A) Super Card", "(D) Low Diamond"])

    def test_cap_controller_and_binding_budget(self):
        frame = Mock()
        frame.scored_df = sample_pool()
        cfg = {"salary_cap": 2483, "min_salary": 40, "num_pitchers": 12,
               "min_sp": 4, "dh": True, "min_control": 0,
               "strictness": "balanced", "variant_limit": 1,
               "role_percentages": {"lineup": 40, "sp": 20, "rp": 25, "bench": 15},
               "force_include_card_ids": ["1"], "force_exclude_card_ids": ["28"]}
        bounds = {"max_card_value": 101}
        roster, _ = App.build_cap_roster(frame, bounds, cfg)
        self.assertEqual(roster["Card Value"].sum(), 2483)
        with self.assertRaisesRegex((RuntimeError, ValueError), "cap|Cap|Infeasible"):
            App.build_cap_roster(frame, bounds, {**cfg, "salary_cap": 2482})
        with self.assertRaisesRegex(ValueError, "Card29.*above Maximum Card Value 101"):
            App.build_cap_roster(frame, bounds, {**cfg, "force_include_card_ids": ["29"]})

    def test_slot_quota_conflict(self):
        # Enough eligible cards overall but only Perfect-tier cards:
        # the Silver tier-or-lower requirement cannot be met.
        pool = sample_pool()
        pool["Card Value"] = 101
        filtered = apply_ui_filters(pool, {"min_card_value": 101, "max_card_value": 101})
        config = SlotRosterConfig(perfect_slots=13, silver_slots=13, num_starters=4,
                                  slot_distribution={
                                      "SP": {"Perfect": 2, "Silver": 2},
                                      "RP": {"Perfect": 4, "Silver": 4},
                                      "Lineup": {"Perfect": 5, "Silver": 4},
                                      "Bench": {"Perfect": 2, "Silver": 3},
                                  })
        with self.assertRaisesRegex(ValueError, "Silver-or-lower slots require 13"):
            build_slot_roster(filtered, config)


if __name__ == "__main__":
    unittest.main()
