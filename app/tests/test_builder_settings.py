"""Group C tests. Real UI tests require a display (Windows or X server).
Run: python -m unittest app.tests.test_builder_settings -v
All database and card fixtures use a temporary directory.
"""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import tkinter as tk

import pandas as pd
from app.backend import customization, builder_settings
from app.ui.main_app import App
from app.ui.ui_builder_settings import override_diagnostics
from app.tests.test_card_value_limits import sample_pool


class PersistenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.db"
        self.patch = patch.multiple(customization, DB_PATH=self.db, OLD_DB_PATH=Path(self.tmp.name)/"absent.db")
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_storage_isolation_and_lifecycle(self):
        for name in ("A", "B"):
            customization.save_profile(name, {"Batting": {}})
        self.assertIsNone(builder_settings.load_settings("A", "Regular"))
        builder_settings.save_settings("A", {"Regular": {"x": 1}, "Cap": {"x": 2}, "Slot": {"x": 3}})
        builder_settings.save_settings("B", {"Cap": {"x": 4}})
        builder_settings.save_settings("A", {"Cap": {"x": 5}})
        self.assertEqual(builder_settings.load_settings("A", "Regular"), {"x": 1})
        self.assertEqual(builder_settings.load_settings("A", "Slot"), {"x": 3})
        self.assertEqual(builder_settings.load_settings("B", "Cap"), {"x": 4})
        customization.save_profile("A", {"Batting": {"new": 1}})
        self.assertEqual(builder_settings.load_settings("A", "Cap"), {"x": 5})
        customization.rename_profile("A", "Renamed")
        self.assertEqual(builder_settings.load_settings("Renamed", "Cap"), {"x": 5})
        self.assertEqual(customization.load_profile("Renamed"), {"Batting": {"new": 1}})
        self.assertIsNone(builder_settings.load_settings("A", "Cap"))
        customization.delete_profile("Renamed")
        customization.save_profile("Renamed", {"Batting": {}})
        self.assertIsNone(builder_settings.load_settings("Renamed", "Cap"))
        self.assertEqual(builder_settings.load_settings("B", "Cap"), {"x": 4})
        with self.assertRaises(ValueError):
            builder_settings.save_settings("Default", {"Cap": {}})
        with self.assertRaises(ValueError):
            builder_settings.save_settings("Unknown", {"Cap": {}})

    def test_diagnostics(self):
        pool = sample_pool().iloc[:3].copy()
        pool.loc[pool.index[1], "Owned"] = 0
        pool.loc[pool.index[2], "Card Value"] = 101
        warnings, errors = override_diagnostics(pool, {"max_card_value": "99"}, ["2", "3", "999"], ["888"])
        self.assertEqual(len(errors), 3)
        self.assertIn("no longer owned", errors[0])
        self.assertIn("above Maximum", errors[1])
        self.assertIn("missing", errors[2])
        self.assertEqual(len(warnings), 4)
        warnings, errors = override_diagnostics(pool, {"owned_only": False}, ["2"], [])
        self.assertFalse(errors)
        self.assertIn("not owned", warnings[0])


class BuilderUITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            r = tk.Tk()
            r.destroy()
        except tk.TclError:
            raise unittest.SkipTest("No Tk display available")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name)
        self.db = folder/"test.db"
        self.raw = folder/"raw.csv"
        self.pool = sample_pool()
        self.pool.to_csv(self.raw, index=False)
        for p in (
            patch.multiple(customization, DB_PATH=self.db, OLD_DB_PATH=folder/"absent.db"),
            patch("app.backend.import_lookup.RAW_IMPORT_PATH", self.raw),
            patch("app.backend.import_lookup.IMPORT_PATH", folder/"none.xlsx"),
            patch("app.ui.main_app.load_import_cache", return_value=None),
            patch("app.ui.main_app.setup_database"),
            patch("tkinter.messagebox.askokcancel", return_value=True),
            patch("tkinter.messagebox.showerror"),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.app = App()
        self.addCleanup(lambda: self.app.destroy() if self.app.winfo_exists() else None)
        self.editor = self.app.frames["CustomizeModifiersFrame"]
        self.editor._show_message = lambda *args: None
        self.reg, self.cap, self.slot = self.app.roster_builders()
        self.app.scored_df = self.pool
        for name in ("A", "B"):
            customization.save_profile(name, customization.load_default_profile())
        self.editor.refresh_profile_list()

    def select(self, name, choice="discard"):
        with patch.object(self.app, "_choose_builder_switch", return_value=choice):
            return self.editor.load_profile(name)

    def cap_config(self, cap="1300", pitchers="13"):
        self.cap.salary_cap_var.set(cap)
        self.cap.min_salary_var.set("40")
        self.cap.num_pitchers_var.set(pitchers)

    def slot_config(self):
        self.slot.perfect_slots_var.set("13")
        self.slot.diamond_slots_var.set("13")
        self.slot.min_sp_var.set("4")
        self.slot._apply_weights()

    def test_switch_save_restore_reset_separate(self):
        self.assertFalse(any(f.settings_dirty() for f in self.app.roster_builders()))
        self.select("A")
        self.cap_config()
        self.cap.card_value_limits.maximum.set("101")
        first = next(iter(self.cap.level_vars))
        self.cap.level_vars[first].set(False)
        self.cap.save_builder_settings()
        self.assertFalse(self.cap.settings_dirty())
        self.reg.num_pitchers_var.set("14")
        self.reg.save_builder_settings()
        self.slot_config()
        self.slot.save_builder_settings()
        saved_slot = self.slot.capture_settings()
        self.assertFalse(self.slot.settings_dirty())
        self.assertEqual(self.slot.build_button.cget("state"), "normal")
        cell = self.slot.distribution_vars["Lineup"]["Perfect"]
        old = cell.get()
        cell.set(str(int(old) + 1))
        self.assertTrue(self.slot.settings_dirty())
        cell.set(old)
        self.assertFalse(self.slot.settings_dirty())
        self.cap.salary_cap_var.set("1400")
        self.assertTrue(self.cap.settings_dirty())
        self.cap.salary_cap_var.set("1300")
        self.assertFalse(self.cap.settings_dirty())
        self.cap.reset_builder_settings()
        self.assertTrue(self.cap.settings_dirty())
        self.assertEqual(self.cap.salary_cap_var.get(), "")
        self.cap.restore_builder_settings()
        self.assertFalse(self.cap.settings_dirty())
        self.select("B")
        self.assertEqual(self.cap.salary_cap_var.get(), "")
        self.assertFalse(self.slot.distribution_vars)
        self.cap_config("1500", "12")
        self.cap.save_builder_settings()
        self.select("A")
        self.assertEqual(self.cap.salary_cap_var.get(), "1300")
        self.assertEqual(self.reg.num_pitchers_var.get(), "14")
        self.assertEqual(self.slot.capture_settings(), saved_slot)
        self.assertFalse(self.cap.level_vars[first].get())
        self.assertTrue(all(c.cget("state") == "disabled" for c in self.cap.card_value_limits._tier_controls))
        self.cap.card_value_limits.clear()
        self.assertFalse(self.cap.level_vars[first].get())
        self.assertTrue(all(c.cget("state") == "normal" for c in self.cap.card_value_limits._tier_controls))
        self.select("B")
        self.assertEqual(self.cap.salary_cap_var.get(), "1500")
        self.cap.reset_builder_settings()
        self.cap.save_builder_settings()
        self.assertIsNone(builder_settings.load_settings("B", "Cap"))
        self.assertFalse(self.cap.settings_dirty())
        self.assertIsNotNone(builder_settings.load_settings("A", "Slot"))

    def test_save_discard_cancel_and_validation(self):
        self.select("A")
        self.cap_config()
        self.cap.save_builder_settings()
        self.cap.salary_cap_var.set("1400")
        self.assertFalse(self.select("B", "cancel"))
        self.assertEqual(self.app.active_profile_name, "A")
        self.assertEqual(self.editor.profile_var.get(), "A")
        self.assertEqual(self.cap.salary_cap_var.get(), "1400")
        self.assertTrue(self.select("B", "save"))
        self.select("A")
        self.assertEqual(self.cap.salary_cap_var.get(), "1400")
        self.cap.salary_cap_var.set("1500")
        self.select("B", "discard")
        self.select("A")
        self.assertEqual(self.cap.salary_cap_var.get(), "1400")
        self.cap.salary_cap_var.set("bad")
        self.assertFalse(self.select("B", "save"))
        self.assertEqual(builder_settings.load_settings("A", "Cap")["variables"]["salary_cap_var"], "1400")
        self.select("Default")
        self.reg.num_pitchers_var.set("13")
        self.assertFalse(self.select("A", "save"))
        self.assertTrue(self.select("A", "discard"))

    def test_forced_cards_reimport_and_build_no_save(self):
        self.select("A")
        self.reg.force_include_ids[0] = "1"
        self.reg.force_exclude_ids[1] = "2"
        self.reg.save_builder_settings()
        saved = builder_settings.load_settings("A", "Regular")
        # Actually build a legal roster using changed working settings, not just a mocked failure.
        self.reg.min_sp_var.set("4")
        self.reg.min_control_var.set("0")
        self.reg.variant_limit_var.set("1")
        self.reg.force_exclude_ids[1] = "28"
        self.reg.card_value_limits.maximum.set("101")
        results = self.app.frames["RegularRosterResultsFrame"]
        with patch.object(results, "display_roster") as display, patch.object(self.reg, "_show_build_error") as error:
            self.reg._on_build_roster()
            error.assert_not_called()
            display.assert_called_once()
            self.assertEqual(len(display.call_args.args[0]), 26)
        self.assertEqual(builder_settings.load_settings("A", "Regular"), saved)
        self.select("B")
        self.select("A")
        self.assertEqual(self.reg.force_include_ids[0], "1")
        self.assertIn("Card1", self.reg.force_include_combos[0].get())
        self.pool.loc[self.pool["Card ID"] == 1, "LastName"] = "NewName"
        self.pool.to_csv(self.raw, index=False)
        self.reg.refresh_override_displays()
        self.assertIn("NewName", self.reg.force_include_combos[0].get())
        self.pool[self.pool["Card ID"] != 1].to_csv(self.raw, index=False)
        self.reg.refresh_override_displays()
        self.assertIn("Missing", self.reg.force_include_combos[0].get())
        self.assertIn("missing", self.reg._validate_override_selections())
        self.assertEqual(self.reg.force_include_ids[0], "1")
        self.assertEqual(builder_settings.load_settings("A", "Regular"), saved)

    def test_rename_duplicate_csv_and_weights(self):
        self.select("A")
        self.cap_config()
        self.cap.save_builder_settings()
        saved = builder_settings.load_settings("A", "Cap")
        sb = next(iter(next(iter(next(iter(self.editor.spinboxes.values())).values())).values()))
        before = sb.get()
        sb.increment() if before < 5 else sb.decrement()
        self.assertTrue(self.editor.weights_unsaved)
        self.cap.refresh_builder_status(force=True)
        self.assertIn("unsaved weights", self.cap.profile_label.cget("text"))
        sb.set(before)
        self.assertFalse(self.editor.weights_unsaved)
        with patch.object(self.editor, "_prompt_for_name", return_value="Renamed"):
            self.editor.rename_profile()
        self.assertEqual(self.app.active_profile_name, "Renamed")
        self.assertEqual(builder_settings.load_settings("Renamed", "Cap"), saved)
        with patch.object(self.editor, "_prompt_for_name", return_value="Copy"):
            self.editor.duplicate_profile()
        self.assertEqual(self.app.active_profile_name, "Copy")
        self.assertEqual(self.cap.salary_cap_var.get(), "")
        self.assertIsNone(builder_settings.load_settings("Copy", "Cap"))
        with patch.object(self.editor, "_prompt_for_name", return_value="Save As"):
            self.editor.save_as_profile()
        self.assertEqual(self.app.active_profile_name, "Save As")
        self.select("Renamed")
        path = Path(self.tmp.name)/"profiles.csv"
        with patch("app.ui.ui_customize_modifiers.filedialog.asksaveasfilename", return_value=str(path)):
            self.editor.export_profiles_to_csv()
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(len(rows[0]), 173)
        with patch("app.ui.ui_customize_modifiers.filedialog.askopenfilename", return_value=str(path)), patch.object(self.editor, "_confirm", return_value=True):
            self.editor.import_profiles_from_csv()
        self.assertEqual(builder_settings.load_settings("Renamed", "Cap"), saved)
        self.assertEqual(self.cap.capture_settings(), saved)
        with patch.object(self.editor, "_confirm", return_value=True):
            self.editor.delete_profile()
        self.assertIsNone(builder_settings.load_settings("Renamed", "Cap"))
        self.assertEqual(self.app.active_profile_name, "Default")

    def test_reopen_and_missing_fields(self):
        self.select("A")
        self.cap_config()
        self.cap.save_builder_settings()
        saved = builder_settings.load_settings("A", "Cap")
        del saved["variables"]["min_control_var"]
        builder_settings.save_settings("A", {"Cap": saved})
        self.app.destroy()
        # Prevent duplicate cleanup of old windows; create fresh application.
        self.app = App()
        self.assertEqual(self.app.active_profile_name, "Default")
        self.assertEqual(self.app.frames["CapRosterBuilderFrame"].salary_cap_var.get(), "")
        self.app.frames["CustomizeModifiersFrame"].load_profile("A")
        cap = self.app.frames["CapRosterBuilderFrame"]
        self.assertEqual(cap.salary_cap_var.get(), "1300")
        self.assertEqual(cap.min_control_var.get(), "55")
        self.assertFalse(cap.settings_dirty())


if __name__ == "__main__":
    unittest.main()
