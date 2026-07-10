import customtkinter as ctk
from typing import Any, Dict, List

from app.ui.ui_regular_roster import get_card_value_style


# ------------------------------------------------------------------
# SORTING HELPERS
# ------------------------------------------------------------------

POSITION_SORT_ORDER = {
    "SP": 0,
    "RP": 1,
    "P": 2,
    "C": 10,
    "1B": 11,
    "2B": 12,
    "3B": 13,
    "SS": 14,
    "LF": 15,
    "CF": 16,
    "RF": 17,
    "DH": 18,
}

SLOT_TIER_SORT_ORDER = {
    "Perfect": 0,
    "Diamond": 1,
    "Gold": 2,
    "Silver": 3,
    "Bronze": 4,
    "Iron": 5,
}


def _normalize_text(value: Any) -> str:
    """
    Convert None, NaN-like text, and blank values to a clean string.
    """
    if value is None:
        return ""

    text = str(value).strip()

    if text.lower() in {
        "",
        "none",
        "nan",
        "null",
    }:
        return ""

    return text


def _position_sort_key(label: Any) -> int:
    """
    Return a stable display order for pitcher and hitter positions.
    """
    text = _normalize_text(label)

    if not text:
        return 999

    upper_text = text.upper()

    if upper_text in POSITION_SORT_ORDER:
        return POSITION_SORT_ORDER[upper_text]

    if (
        upper_text.startswith("(")
        and ")" in upper_text
        and len(upper_text) >= 3
    ):
        prefix = upper_text[1]

        if prefix.isalpha():
            return 100 + ord(prefix) - ord("A")

    if ")" in upper_text:
        trailing_text = (
            upper_text
            .split(")", 1)[1]
            .strip()
        )

        if trailing_text in POSITION_SORT_ORDER:
            return POSITION_SORT_ORDER[
                trailing_text
            ]

    return 900


def _slot_tier_sort_key(value: Any) -> int:
    """
    Return display order for Slot Roster card tiers.
    """
    text = _normalize_text(value)

    return SLOT_TIER_SORT_ORDER.get(
        text,
        999,
    )


def _safe_float(
    value: Any,
    default: float = 0.0,
) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(
    value: Any,
    default: int = 0,
) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


class SlotRosterResultsFrame(ctk.CTkFrame):
    """
    Results screen for the Slot Roster Builder.
    """

    def __init__(self, parent, controller):
        super().__init__(parent)

        self.controller = controller
        self._current_roster_df = None
        self._summary: Dict[str, Any] | None = None

        # Layout: header | summary | table | footer
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ============================================================
        # HEADER
        # ============================================================
        header = ctk.CTkFrame(self)
        header.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=20,
            pady=(20, 5),
        )
        header.grid_columnconfigure(
            0,
            weight=1,
        )

        title = ctk.CTkLabel(
            header,
            text="Slot Roster Results",
            font=("Segoe UI", 28, "bold"),
        )
        title.grid(
            row=0,
            column=0,
            sticky="w",
        )

        btn_main = ctk.CTkButton(
            header,
            text="Return to Main Menu",
            command=self._on_return_to_main_menu,
        )
        btn_main.grid(
            row=0,
            column=1,
            sticky="e",
        )

        # ============================================================
        # SUMMARY
        # ============================================================
        summary_frame = ctk.CTkFrame(self)
        summary_frame.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=20,
            pady=(0, 5),
        )
        summary_frame.grid_columnconfigure(
            0,
            weight=1,
        )

        self.summary_label = ctk.CTkLabel(
            summary_frame,
            text="",
            font=("Segoe UI", 14),
            anchor="w",
            justify="left",
        )
        self.summary_label.grid(
            row=0,
            column=0,
            sticky="w",
            padx=8,
            pady=(6, 2),
        )

        self.slot_summary_label = ctk.CTkLabel(
            summary_frame,
            text="",
            font=("Segoe UI", 14),
            anchor="w",
            justify="left",
        )
        self.slot_summary_label.grid(
            row=1,
            column=0,
            sticky="w",
            padx=8,
            pady=(2, 6),
        )

        # ============================================================
        # TABLE CONTAINER
        # ============================================================
        table_container = ctk.CTkFrame(self)
        table_container.grid(
            row=2,
            column=0,
            sticky="nsew",
            padx=20,
            pady=(5, 10),
        )
        table_container.grid_rowconfigure(
            0,
            weight=1,
        )
        table_container.grid_columnconfigure(
            0,
            weight=1,
        )

        self.roster_scroll = ctk.CTkScrollableFrame(
            table_container
        )
        self.roster_scroll.grid(
            row=0,
            column=0,
            sticky="nsew",
        )

        # ============================================================
        # FOOTER
        # ============================================================
        footer = ctk.CTkFrame(self)
        footer.grid(
            row=3,
            column=0,
            sticky="ew",
            padx=20,
            pady=(5, 20),
        )
        footer.grid_columnconfigure(
            0,
            weight=1,
        )
        footer.grid_columnconfigure(
            1,
            weight=0,
        )
        footer.grid_columnconfigure(
            2,
            weight=0,
        )

        self.team_score_label = ctk.CTkLabel(
            footer,
            text="Team Score: N/A",
            font=("Segoe UI", 12),
        )
        self.team_score_label.grid(
            row=0,
            column=0,
            sticky="w",
        )

        self.export_button = ctk.CTkButton(
            footer,
            text="Export Roster",
            width=140,
            command=self._on_export,
            state="disabled",
        )
        self.export_button.grid(
            row=0,
            column=1,
            sticky="e",
            padx=(10, 5),
        )

        self.back_button = ctk.CTkButton(
            footer,
            text="Back to Slot Builder",
            width=170,
            command=self._on_back_to_builder,
        )
        self.back_button.grid(
            row=0,
            column=2,
            sticky="e",
        )

    # ------------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------------

    def display_results(
        self,
        roster_df,
        summary: Dict[str, Any],
    ):
        """
        Populate the results table and summary.
        """
        if roster_df is None:
            return

        df = roster_df.copy()

        if not df.empty:
            df["_PositionSort"] = (
                df["PositionLabel"]
                .apply(_position_sort_key)
            )

            if "SlotTier" in df.columns:
                df["_SlotTierSort"] = (
                    df["SlotTier"]
                    .apply(_slot_tier_sort_key)
                )
            else:
                df["_SlotTierSort"] = 999

            df["_CardValueSort"] = (
                df["CardValue"]
                .apply(_safe_int)
            )

            df["_LastNameSort"] = (
                df["LastName"]
                .fillna("")
                .astype(str)
                .str.lower()
            )

            df = (
                df.sort_values(
                    by=[
                        "_PositionSort",
                        "_SlotTierSort",
                        "_CardValueSort",
                        "_LastNameSort",
                    ],
                    ascending=[
                        True,
                        True,
                        False,
                        True,
                    ],
                )
                .drop(
                    columns=[
                        "_PositionSort",
                        "_SlotTierSort",
                        "_CardValueSort",
                        "_LastNameSort",
                    ]
                )
                .reset_index(drop=True)
            )

        self._current_roster_df = df
        self._summary = summary or {}

        for widget in (
            self.roster_scroll.winfo_children()
        ):
            widget.destroy()

        columns = [
            "Position",
            "Last Name",
            "First Name",
            "Card Value",
            "Slot Tier",
            "Variant",
            "Bats",
            "Throws",
            "Eligible Positions",
            "Starting Lineup",
        ]

        self._build_table_header(
            self.roster_scroll,
            columns,
        )

        self._populate_table(
            self.roster_scroll,
            df,
            show_starting=True,
        )

        summary = summary or {}

        roster_size = summary.get(
            "num_players",
            summary.get(
                "roster_size",
                "?",
            ),
        )

        pitcher_count = summary.get(
            "num_pitchers",
            "?",
        )

        if (
            isinstance(roster_size, int)
            and isinstance(pitcher_count, int)
        ):
            hitter_count = (
                roster_size
                - pitcher_count
            )
        else:
            hitter_count = "?"

        total_score = _safe_float(
            summary.get(
                "total_score",
                0.0,
            )
        )

        total_value_raw = summary.get(
            "total_value",
            0,
        )

        total_value = (
            int(total_value_raw)
            if isinstance(
                total_value_raw,
                (int, float),
            )
            and float(total_value_raw).is_integer()
            else round(
                _safe_float(total_value_raw),
                2,
            )
        )

        num_variants = summary.get(
            "num_variants",
            0,
        )

        num_ls_hitters = summary.get(
            "num_ls_hitters",
            0,
        )

        minimum_ls_hitters = summary.get(
            "minimum_ls_hitters",
            0,
        )

        num_left_pitchers = summary.get(
            "num_left_pitchers",
            0,
        )

        minimum_left_pitchers = summary.get(
            "minimum_left_pitchers",
            0,
        )

        summary_text = (
            f"Roster Size: {roster_size} | "
            f"Pitchers: {pitcher_count} | "
            f"Hitters: {hitter_count} | "
            f"Variants: {num_variants} | "
            f"Team Score: {total_score:.2f} | "
            f"Total Card Value: {total_value} | "
            f"L/S Hitters: {num_ls_hitters}"
        )

        if _safe_int(
            minimum_ls_hitters,
            0,
        ) > 0:
            summary_text += (
                f" / Min {minimum_ls_hitters}"
            )

        summary_text += (
            f" | LHP: {num_left_pitchers}"
        )

        if _safe_int(
            minimum_left_pitchers,
            0,
        ) > 0:
            summary_text += (
                f" / Min {minimum_left_pitchers}"
            )

        self.summary_label.configure(
            text=summary_text
        )

        slot_counts = summary.get(
            "slot_counts",
            {},
        )

        slot_limits = summary.get(
            "slot_limits",
            {},
        )

        slot_parts = []

        for tier in [
            "Perfect",
            "Diamond",
            "Gold",
            "Silver",
            "Bronze",
            "Iron",
        ]:
            selected = slot_counts.get(
                tier,
                0,
            )

            required = slot_limits.get(
                tier,
                selected,
            )

            slot_parts.append(
                f"{tier}: {selected}/{required}"
            )

        self.slot_summary_label.configure(
            text=(
                "Slot Usage | "
                + " | ".join(slot_parts)
            )
        )

        self.team_score_label.configure(
            text=(
                f"Team Score: "
                f"{total_score:.2f}"
            )
        )

        self.export_button.configure(
            state=(
                "normal"
                if df is not None and not df.empty
                else "disabled"
            )
        )

    # ------------------------------------------------------------------
    # TABLE HEADER
    # ------------------------------------------------------------------

    def _build_table_header(
        self,
        parent,
        columns: List[str],
    ):
        col_weights = {
            "Position": 2,
            "Last Name": 2,
            "First Name": 2,
            "Card Value": 1,
            "Slot Tier": 1,
            "Variant": 1,
            "Bats": 1,
            "Throws": 1,
            "Eligible Positions": 3,
            "Starting Lineup": 1,
        }

        center_cols = {
            "Card Value",
            "Slot Tier",
            "Variant",
            "Bats",
            "Throws",
            "Starting Lineup",
        }

        for col_index, col_name in enumerate(
            columns
        ):
            parent.grid_columnconfigure(
                col_index,
                weight=col_weights.get(
                    col_name,
                    1,
                ),
                uniform="slotdata",
            )

            anchor = (
                "center"
                if col_name in center_cols
                else "w"
            )

            label = ctk.CTkLabel(
                parent,
                text=col_name,
                font=(
                    "Segoe UI",
                    14,
                    "bold",
                ),
                anchor=anchor,
            )

            label.grid(
                row=0,
                column=col_index,
                sticky="nsew",
                padx=6,
                pady=3,
            )

    # ------------------------------------------------------------------
    # VARIANT HELPER
    # ------------------------------------------------------------------

    @staticmethod
    def _get_variant_checkmark(row) -> str:
        level = row.get(
            "Level",
            "None",
        )

        if level is None:
            return ""

        level_text = str(level).strip()

        if level_text.casefold() in {
            "",
            "none",
            "nan",
            "null",
        }:
            return ""

        return "✓"

    # ------------------------------------------------------------------
    # TABLE ROWS
    # ------------------------------------------------------------------

    def _populate_table(
        self,
        parent,
        df,
        show_starting: bool,
    ):
        if df is None or df.empty:
            return

        col_map = {
            "Position": "PositionLabel",
            "Last Name": "LastName",
            "First Name": "FirstName",
            "Card Value": "CardValue",
            "Slot Tier": "SlotTier",
            "Bats": "BatsDisplay",
            "Throws": "ThrowsDisplay",
            "Eligible Positions": (
                "EligiblePositions"
            ),
            "Starting Lineup": (
                "StartingLineup"
            ),
        }

        display_columns = [
            "Position",
            "Last Name",
            "First Name",
            "Card Value",
            "Slot Tier",
            "Variant",
            "Bats",
            "Throws",
            "Eligible Positions",
        ]

        if show_starting:
            display_columns.append(
                "Starting Lineup"
            )

        center_cols = {
            "Card Value",
            "Slot Tier",
            "Variant",
            "Bats",
            "Throws",
            "Starting Lineup",
        }

        for row_index, (_, row) in enumerate(
            df.iterrows(),
            start=1,
        ):
            card_value = _safe_int(
                row.get(
                    "CardValue",
                    0,
                )
            )

            style = get_card_value_style(
                card_value
            )

            for col_index, col_name in enumerate(
                display_columns
            ):
                if col_name == "Variant":
                    value = (
                        self._get_variant_checkmark(
                            row
                        )
                    )
                else:
                    dataframe_column = col_map[
                        col_name
                    ]

                    value = _normalize_text(
                        row.get(
                            dataframe_column,
                            "",
                        )
                    )

                anchor = (
                    "center"
                    if col_name in center_cols
                    else "w"
                )

                label = ctk.CTkLabel(
                    parent,
                    text=value,
                    font=style.get(
                        "font",
                        (
                            "Segoe UI",
                            14,
                        ),
                    ),
                    text_color=style.get(
                        "text_color"
                    ),
                    anchor=anchor,
                )

                label.grid(
                    row=row_index,
                    column=col_index,
                    sticky="nsew",
                    padx=4,
                    pady=1,
                )

    # ------------------------------------------------------------------
    # BUTTON HANDLERS
    # ------------------------------------------------------------------

    def _on_return_to_main_menu(self):
        self.controller.show_frame(
            "DashboardFrame"
        )

    def _on_export(self):
        from tkinter import (
            filedialog,
            messagebox,
        )
        from app.backend.roster_export import (
            export_roster_to_excel,
        )

        if (
            self._current_roster_df is None
            or self._current_roster_df.empty
        ):
            messagebox.showerror(
                "Export Error",
                "No Slot roster is available to export.",
            )
            return

        output_path = (
            filedialog.asksaveasfilename(
                title="Export Slot Roster",
                defaultextension=".xlsx",
                filetypes=[
                    (
                        "Excel Workbook",
                        "*.xlsx",
                    ),
                ],
                initialfile=(
                    "Perfect_Teammate_"
                    "Slot_Roster.xlsx"
                ),
            )
        )

        if not output_path:
            return

        try:
            saved_path = export_roster_to_excel(
                roster_df=self._current_roster_df,
                alternates_df=None,
                summary=self._summary,
                roster_type="Slot",
                output_path=output_path,
            )

            messagebox.showinfo(
                "Roster Export Complete",
                (
                    "Slot roster exported successfully:\n"
                    f"{saved_path}"
                ),
            )

        except Exception as exc:
            messagebox.showerror(
                "Export Error",
                (
                    "Could not export Slot roster:\n"
                    f"{exc}"
                ),
            )

    def _on_back_to_builder(self):
        self.controller.show_frame(
            "SlotRosterBuilderFrame"
        )