# app/ui/main_app.py

from pathlib import Path
import sqlite3
import sys

import customtkinter as ctk
import pandas as pd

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

        # Refresh Level from variant_entries in the database on startup.
        try:
            project_root = Path(__file__).resolve().parents[2]
            db_path = (
                project_root
                / "data"
                / "perfect_teammate.db"
            )

            with sqlite3.connect(db_path) as conn:
                variant_entries = pd.read_sql_query(
                    "SELECT * FROM variant_entries",
                    conn,
                )

        except Exception:
            variant_entries = pd.DataFrame()

        if (
            self.scored_df is not None
            and not self.scored_df.empty
        ):
            df = self.scored_df.copy()

            if not variant_entries.empty:
                if (
                    "Card ID" not in variant_entries.columns
                    and "card_id" in variant_entries.columns
                ):
                    variant_entries["Card ID"] = (
                        variant_entries["card_id"]
                    )

                if (
                    "Level" not in variant_entries.columns
                    and "level" in variant_entries.columns
                ):
                    variant_entries["Level"] = (
                        variant_entries["level"]
                    )

                if (
                    {"Card ID", "Level"}.issubset(
                        variant_entries.columns
                    )
                    and "Card ID" in df.columns
                ):
                    df["Card ID"] = df["Card ID"].astype(str)

                    variant_entries["Card ID"] = (
                        variant_entries["Card ID"]
                        .astype(str)
                    )

                    # Drop stale Level values and merge current DB values.
                    df = df.drop(
                        columns=["Level"],
                        errors="ignore",
                    )

                    df = df.merge(
                        variant_entries[["Card ID", "Level"]],
                        on="Card ID",
                        how="left",
                    )

                    df["Level"] = (
                        df["Level"]
                        .fillna("None")
                        .astype(str)
                    )

                    # Sync Variant to Level for legacy rows when needed.
                    if "Variant" in df.columns:
                        df["Variant"] = (
                            df["Variant"]
                            .fillna("")
                            .astype(str)
                        )

                        legacy_mask = (
                            (df["Variant"] != "")
                            & (df["Level"] == "None")
                        )

                        if legacy_mask.any():
                            df.loc[
                                legacy_mask,
                                "Level",
                            ] = df.loc[
                                legacy_mask,
                                "Variant",
                            ]

            self.scored_df = df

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
            frame.tkraise()

    def get_frame(
        self,
        name: str,
    ):
        return self.frames.get(name)

    def show_dashboard(self):
        self.show_frame("DashboardFrame")

    def show_variant_entries(self):
        self.show_frame("VariantEntriesFrame")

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

        # Save a scored copy for refresh_scoring().
        try:
            project_root = Path(__file__).resolve().parents[2]
            data_dir = project_root / "data"
            data_dir.mkdir(parents=True, exist_ok=True)

            stored_import = (
                data_dir
                / "import_raw.csv"
            )

            self.scored_df.to_csv(
                stored_import,
                index=False,
                encoding="utf-8",
            )

        except Exception as exc:
            print(
                "WARNING: could not save import_raw.csv:",
                exc,
            )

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
        )

        return build_cap_roster(
            filtered,
            cfg,
        )

    # =============================================================
    # Central Scoring Refresh
    # =============================================================

    def refresh_scoring(self):
        """
        Re-run scoring using the stored local import file.

        The current active profile is used so modifier and variant
        changes are included.
        """
        from app.backend.card_pool import prepare_pool

        project_root = Path(__file__).resolve().parents[2]
        data_dir = project_root / "data"
        stored_import = (
            data_dir
            / "import_raw.csv"
        )

        if not stored_import.exists():
            raise RuntimeError(
                "No stored import found.\n"
                "Import a card list first so Perfect "
                "Teammate can rescore it."
            )

        self.show_spinner(
            "Refreshing Scoring..."
        )

        try:
            fresh_df = prepare_pool(
                stored_import,
                active_profile_name=(
                    self.active_profile_name
                ),
                debug_output=False,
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