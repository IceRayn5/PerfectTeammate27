# app/ui/main_app.py

from pathlib import Path
import sys

import customtkinter as ctk

# --- UI Frames ---
from app.ui.dashboard_frame import DashboardFrame
from app.ui.ui_variant_entries import VariantEntriesFrame
from app.ui.ui_customize_modifiers import CustomizeModifiersFrame
from app.ui.ui_regular_roster import (
    RegularRosterBuilderFrame,
    RegularRosterResultsFrame,
)
from app.ui.ui_cap_roster import CapRosterBuilderFrame
from app.ui.ui_cap_roster_results import CapRosterResultsFrame
from app.ui.ui_slot_roster import SlotRosterBuilderFrame
from app.ui.ui_slot_roster_results import SlotRosterResultsFrame

# Cache loader
from app.backend.import_cache import load_import_cache

# DB setup
from app.backend.setup_db import main as setup_database


class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        # ------------------------------------------------------------
        # APP ICON
        # ------------------------------------------------------------
        try:
            if hasattr(sys, "_MEIPASS"):
                # Running from a PyInstaller build.
                icon_path = (
                    Path(sys._MEIPASS)
                    / "app"
                    / "ui"
                    / "assets"
                    / "perfect_teammate.ico"
                )
            else:
                # Running from source.
                icon_path = (
                    Path(__file__).resolve().parent
                    / "assets"
                    / "perfect_teammate.ico"
                )

            self.iconbitmap(str(icon_path))

        except Exception as exc:
            print("Icon load failed:", exc)

        # ------------------------------------------------------------
        # DB Ensure
        # ------------------------------------------------------------
        setup_database()

        # ------------------------------------------------------------
        # UI Settings
        # ------------------------------------------------------------
        self.title("Perfect Teammate")
        self.geometry("1400x1000")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.font_row = ("Segoe UI", 24)
        self.font_bold = ("Segoe UI", 24, "bold")
        self.font_header = ("Segoe UI", 26, "bold")

        # ------------------------------------------------------------
        # APP STATE
        # ------------------------------------------------------------
        self.scored_df = None
        self.active_profile_name = "Default"
        self.modifiers_dirty = False

        # ------------------------------------------------------------
        # MAIN CONTAINER
        # ------------------------------------------------------------
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.container = ctk.CTkFrame(self)
        self.container.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.container.grid_rowconfigure(
            0,
            weight=1,
        )
        self.container.grid_columnconfigure(
            0,
            weight=1,
        )

        # Maximize on launch.
        self.after(
            100,
            lambda: self.state("zoomed"),
        )

        # Frame registry.
        self.frames: dict[str, ctk.CTkFrame] = {}

        # Try loading cached data from SQLite.
        self.try_load_cached_import()

        # Build screens.
        self._create_frames()

        # Spinner overlay.
        self._create_spinner()

        # Show dashboard.
        self.show_dashboard()

    # =============================================================
    # Import Cache Loader
    # =============================================================

    def try_load_cached_import(self):
        try:
            cached = load_import_cache()

            if cached is not None and not cached.empty:
                self.scored_df = cached
            else:
                return

        except Exception as exc:
            print(
                "Warning: failed to load cached import:",
                exc,
            )
            return

        # Cached scores and their Level column are an inseparable snapshot.
        # The current profile and persistent variant DB are applied together
        # on scoring refresh, rather than merging stale project DB labels.
        self.modifiers_dirty = True

    # =============================================================
    # Frame Creation
    # =============================================================

    def _create_frames(self):
        dashboard = DashboardFrame(
            self.container,
            controller=self,
        )
        dashboard.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["DashboardFrame"] = dashboard

        variants = VariantEntriesFrame(
            self.container,
            on_return_to_main=self.show_dashboard,
            on_variants_changed=self._on_variants_changed,
        )
        variants.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["VariantEntriesFrame"] = variants

        modifiers = CustomizeModifiersFrame(
            self.container,
            controller=self,
        )
        modifiers.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["CustomizeModifiersFrame"] = modifiers

        regular_builder = RegularRosterBuilderFrame(
            self.container,
            controller=self,
        )
        regular_builder.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["RegularRosterBuilderFrame"] = regular_builder

        regular_results = RegularRosterResultsFrame(
            self.container,
            controller=self,
        )
        regular_results.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["RegularRosterResultsFrame"] = regular_results

        cap_builder = CapRosterBuilderFrame(
            self.container,
            controller=self,
        )
        cap_builder.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["CapRosterBuilderFrame"] = cap_builder

        cap_results = CapRosterResultsFrame(
            self.container,
            controller=self,
        )
        cap_results.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["CapRosterResultsFrame"] = cap_results

        slot_builder = SlotRosterBuilderFrame(
            self.container,
            controller=self,
        )
        slot_builder.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["SlotRosterBuilderFrame"] = slot_builder

        slot_results = SlotRosterResultsFrame(
            self.container,
            controller=self,
        )
        slot_results.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.frames["SlotRosterResultsFrame"] = slot_results

    # =============================================================
    # Spinner Overlay
    # =============================================================

    def _create_spinner(self):
        self.spinner_overlay = ctk.CTkFrame(
            self.container,
            fg_color="#000000",
        )
        self.spinner_overlay.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.spinner_overlay.grid_rowconfigure(
            0,
            weight=1,
        )
        self.spinner_overlay.grid_columnconfigure(
            0,
            weight=1,
        )
        self.spinner_overlay.lower()

        self.spinner_label = ctk.CTkLabel(
            self.spinner_overlay,
            text="Working...",
            font=("Segoe UI", 26, "bold"),
        )
        self.spinner_label.grid(
            row=0,
            column=0,
        )

    def show_spinner(
        self,
        text: str = "Working...",
    ):
        self.spinner_label.configure(text=text)
        self.spinner_overlay.lift()
        self.update_idletasks()

    def hide_spinner(self):
        self.spinner_overlay.lower()
        self.update_idletasks()

    # =============================================================
    # Navigation Helpers
    # =============================================================

    def show_frame(
        self,
        name: str,
    ):
        frame = self.frames.get(name)

        if frame:
            self._visible_frame = name
            if hasattr(frame, "refresh_builder_status"):
                frame.refresh_override_displays()
                frame.refresh_builder_status(force=True)
                if frame.builder_kind == "Regular":
                    frame._update_match_count()
            frame.tkraise()

    def get_frame(
        self,
        name: str,
    ):
        return self.frames.get(name)

    def show_dashboard(self):
        self.show_frame("DashboardFrame")
        dashboard = self.frames.get("DashboardFrame")
        if dashboard:
            dashboard.update_status_display()

    def show_variant_entries(self):
        frame = self.get_frame("VariantEntriesFrame")
        if frame:
            frame.refresh_table()
        self.show_frame("VariantEntriesFrame")

    def _on_variants_changed(self):
        # Refresh scores before the next card-list export or roster build.
        self.modifiers_dirty = True

    def show_customize_modifiers(self):
        self.show_frame("CustomizeModifiersFrame")

    def show_cap_roster_builder(self):
        self.show_frame("CapRosterBuilderFrame")

    def show_cap_roster_results(self):
        self.show_frame("CapRosterResultsFrame")

    def show_slot_roster_results(self):
        self.show_frame("SlotRosterResultsFrame")

    def get_active_profile_name(self) -> str:
        return self.active_profile_name

    def roster_builders(self):
        return [self.frames[name] for name in (
            "RegularRosterBuilderFrame", "CapRosterBuilderFrame", "SlotRosterBuilderFrame"
        ) if name in self.frames]

    def _choose_builder_switch(self, names, can_save):
        win = ctk.CTkToplevel(self)
        win.title("Unsaved roster settings")
        win.transient(self)
        win.geometry("480x215")
        win.grab_set()
        outgoing = self.active_profile_name if can_save else "Default (built-in)"
        detail = ("Save writes the changed setups to the outgoing profile only."
                  if can_save else "There is no named outgoing profile. Discard the working settings or cancel.")
        ctk.CTkLabel(win, text=f"{outgoing} has unsaved settings: {', '.join(names)}.\n\n{detail}",
                     wraplength=440, justify="left").pack(fill="both", expand=True, padx=20, pady=15)
        result = ["cancel"]
        def choose(value):
            result[0] = value
            win.destroy()
        row = ctk.CTkFrame(win)
        row.pack(pady=12)
        for name, value in (("Save", "save"), ("Discard", "discard"), ("Cancel", "cancel")):
            ctk.CTkButton(row, text=name, width=100, command=lambda v=value: choose(v),
                          state="disabled" if value == "save" and not can_save else "normal").pack(side="left", padx=4)
        win.protocol("WM_DELETE_WINDOW", lambda: choose("cancel"))
        win.wait_window()
        return result[0]

    def approve_profile_switch(self):
        """One explicit decision for every changed outgoing builder."""
        from tkinter import messagebox
        from app.backend import builder_settings
        dirty = [frame for frame in self.roster_builders() if frame.settings_dirty()]
        if not dirty:
            return True
        name = self.active_profile_name
        can_save = builder_settings.is_saved_profile(name)
        choice = self._choose_builder_switch([f.builder_kind for f in dirty], can_save)
        if choice == "discard":
            return True
        if choice != "save" or not can_save:
            return False
        try:
            if any(f._settings_load_error or f._settings_profile != name for f in dirty):
                raise ValueError("Cannot save one or more outgoing settings safely.")
            setups = {f.builder_kind: f.validated_builder_settings() for f in dirty}
            builder_settings.save_settings(name, setups)
            for frame in dirty:
                frame.mark_builder_saved(setups[frame.builder_kind])
            return True
        except Exception as exc:
            messagebox.showerror("Settings not saved", str(exc), parent=self)
            return False

    def activate_profile(self, name):
        self.active_profile_name = name
        self.modifiers_dirty = True
        for frame in self.roster_builders():
            frame.load_builder_profile(name)

    def rename_active_profile(self, name):
        self.active_profile_name = name
        self.modifiers_dirty = True
        for frame in self.roster_builders():
            frame._settings_profile = name
            frame.refresh_builder_status(force=True)

    # =============================================================
    # Import Handler
    # =============================================================

    def run_import(self):
        from tkinter import messagebox

        from app.backend.import_handler import handle_import

        scored_df, message = handle_import(
            self.active_profile_name
        )

        if scored_df is None:
            if message == "Import cancelled.":
                return False

            try:
                messagebox.showerror(
                    "Import failed",
                    message,
                )
            except Exception:
                print(
                    "IMPORT FAILED:",
                    message,
                )

            return False

        self.scored_df = scored_df
        self.modifiers_dirty = False

        # handle_import already saved data/import_raw.csv from the original
        # export. Never overwrite that base file with scored/boosted ratings.

        try:
            messagebox.showinfo(
                "Import Complete",
                message,
            )
        except Exception:
            print(
                "IMPORT SUCCESS:",
                message,
            )

        dashboard = self.frames.get("DashboardFrame")

        if dashboard:
            try:
                dashboard.update_status_display()
            except Exception:
                pass

        return True

    # =============================================================
    # Backend Hooks
    # =============================================================

    def count_matching_players(
        self,
        filter_cfg: dict,
    ) -> int:
        if self.scored_df is None:
            return 0

        from app.backend.regular_roster_backend import (
            apply_ui_filters,
        )

        return len(
            apply_ui_filters(
                self.scored_df,
                filter_cfg,
            )
        )

    def build_regular_roster(
        self,
        filter_cfg: dict,
        roster_cfg: dict,
    ):
        if self.scored_df is None:
            raise RuntimeError(
                "No scored data available."
            )

        from app.backend.regular_roster_backend import (
            build_and_format_regular_roster,
        )

        return build_and_format_regular_roster(
            self.scored_df,
            filter_cfg,
            roster_cfg,
        )

    def build_cap_roster(
        self,
        filter_cfg: dict,
        cap_cfg: dict,
    ):
        if self.scored_df is None:
            raise RuntimeError(
                "No scored data available."
            )

        from app.backend.regular_roster_backend import (
            apply_ui_filters,
        )
        from app.backend.roster_cap import (
            CapRosterConfig,
            build_cap_roster,
        )

        filtered = apply_ui_filters(
            self.scored_df,
            filter_cfg,
            force_include_card_ids=cap_cfg.get("force_include_card_ids", ()),
        )

        cfg = CapRosterConfig(
            cap=cap_cfg["salary_cap"],
            min_salary=cap_cfg["min_salary"],
            roster_size=26,
            num_pitchers=cap_cfg["num_pitchers"],
            num_starters=cap_cfg["min_sp"],
            use_dh=cap_cfg["dh"],
            pct_hitters=(
                cap_cfg["role_percentages"]["lineup"]
                / 100
            ),
            pct_sp=(
                cap_cfg["role_percentages"]["sp"]
                / 100
            ),
            pct_rp=(
                cap_cfg["role_percentages"]["rp"]
                / 100
            ),
            pct_bench=(
                cap_cfg["role_percentages"]["bench"]
                / 100
            ),
            strictness=cap_cfg["strictness"].lower(),
            min_control=cap_cfg["min_control"],
            variant_limit=cap_cfg.get(
                "variant_limit",
                26,
            ),
            force_include_card_ids=cap_cfg.get("force_include_card_ids", ()),
            force_exclude_card_ids=cap_cfg.get("force_exclude_card_ids", ()),
        )

        from app.backend.card_value_limits import validate_roster_card_values

        roster, summary = build_cap_roster(filtered, cfg)
        validate_roster_card_values(roster, filter_cfg)
        return roster, summary

    # =============================================================
    # Central Scoring Refresh
    # =============================================================

    def refresh_scoring(self):
        """
        Re-run scoring using the stored local import file.

        The current active profile is used so modifier and variant
        changes are included.
        """
        from app.backend.card_pool import prepare_pool, prepare_raw_pool
        from app.backend.collection_history import read_tracked_raw

        raw = read_tracked_raw()
        project_root = Path(__file__).resolve().parents[2]
        data_dir = project_root / "data"
        stored_import = (
            data_dir
            / "import_raw.csv"
        )

        if raw is None and not stored_import.exists():
            raise RuntimeError(
                "No stored import found.\n"
                "Import a card list first so Perfect "
                "Teammate can rescore it."
            )

        self.show_spinner(
            "Refreshing Scoring..."
        )

        try:
            if raw is not None:
                fresh_df = prepare_raw_pool(
                    raw, active_profile_name=self.active_profile_name, write_outputs=True,
                )
            else:
                fresh_df = prepare_pool(
                    stored_import, active_profile_name=self.active_profile_name, debug_output=False,
                )

            self.scored_df = fresh_df
            self.modifiers_dirty = False

        finally:
            self.hide_spinner()

    # =============================================================
    # Cached Pool Accessor
    # =============================================================

    def get_cached_prepared_pool(self):
        """
        Return the current scored DataFrame or reload it from cache.
        """
        if self.scored_df is not None:
            return self.scored_df

        try:
            cached = load_import_cache()

            if (
                cached is not None
                and not cached.empty
            ):
                self.scored_df = cached
                return cached

        except Exception as exc:
            print(
                "Warning: failed to reload import cache:",
                exc,
            )

        raise RuntimeError(
            "No scored card data available. "
            "Import a card list first."
        )

    # =============================================================
    # Regular Roster Excel Export
    # =============================================================

    def export_regular_roster(
        self,
        roster_df,
        alternates_df=None,
    ):
        """
        Export the current Regular roster to an Excel workbook.
        """
        from tkinter import (
            filedialog,
            messagebox,
        )

        from app.backend.roster_export import (
            export_roster_to_excel,
        )

        if (
            roster_df is None
            or roster_df.empty
        ):
            messagebox.showerror(
                "Export Error",
                "No Regular roster is available "
                "to export.",
            )
            return

        output_path = filedialog.asksaveasfilename(
            title="Export Regular Roster",
            defaultextension=".xlsx",
            filetypes=[
                (
                    "Excel Workbook",
                    "*.xlsx",
                ),
            ],
            initialfile=(
                "Perfect_Teammate_"
                "Regular_Roster.xlsx"
            ),
        )

        if not output_path:
            return

        try:
            saved_path = export_roster_to_excel(
                roster_df=roster_df,
                alternates_df=alternates_df,
                summary=None,
                roster_type="Regular",
                output_path=output_path,
            )

            messagebox.showinfo(
                "Roster Export Complete",
                "Regular roster exported successfully:\n"
                f"{saved_path}",
            )

        except Exception as exc:
            messagebox.showerror(
                "Export Error",
                "Could not export Regular roster:\n"
                f"{exc}",
            )

    # =============================================================
    # View Card List Excel Export
    # =============================================================

    def export_card_list(self):
        from tkinter import messagebox

        from app.backend.card_list_export import (
            export_card_list_to_excel,
        )

        if (
            self.modifiers_dirty
            or self.scored_df is None
        ):
            try:
                self.refresh_scoring()

            except Exception as exc:
                messagebox.showerror(
                    "Export Error",
                    str(exc),
                )
                return

        try:
            export_card_list_to_excel(
                self.scored_df
            )

        except Exception as exc:
            messagebox.showerror(
                "Export Error",
                "Could not export card list:\n"
                f"{exc}",
            )


if __name__ == "__main__":
    app = App()
    app.mainloop()