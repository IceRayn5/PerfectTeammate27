# app/ui/ui_slot_roster.py

import customtkinter as ctk
from app.ui.ui_card_value_limits import CardValueLimits
from app.ui.ui_builder_settings import BuilderSettingsMixin
from app.backend.card_value_limits import validate_roster_card_values
from tkinter import StringVar
from typing import List, Optional

from app.backend.import_lookup import (
    load_import_data,
    search_card_choices,
    get_card_search_display,
)

from app.backend.slot_distribution import (
    DEFAULT_WEIGHTS,
    GROUPS,
    TIERS,
    DistributionError,
    derive_group_capacities,
    generate_distribution,
    make_grid_legal,
    validate_distribution,
)


class SlotRosterBuilderFrame(BuilderSettingsMixin, ctk.CTkFrame):
    """
    Input screen for the Slot Roster Builder.

    This screen is modeled after the Cap Roster Builder but uses
    exact card-tier slot counts instead of a salary cap.
    """

    def __init__(self, parent, controller):
        super().__init__(parent)

        self.controller = controller

        # ============================================================
        # ROSTER OVERRIDE STATE
        # ============================================================

        self.force_include_ids: List[Optional[object]] = [
            None,
            None,
            None,
        ]

        self.force_exclude_ids: List[Optional[object]] = [
            None,
            None,
            None,
        ]

        self.force_include_search_vars: List[ctk.StringVar] = []
        self.force_exclude_search_vars: List[ctk.StringVar] = []

        self.force_include_combos: List[ctk.CTkComboBox] = []
        self.force_exclude_combos: List[ctk.CTkComboBox] = []

        # ============================================================
        # PAGE LAYOUT
        # ============================================================
        self.grid_rowconfigure(1, weight=1)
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
            pady=(20, 10),
        )
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="Slot Roster Builder",
            font=("Segoe UI", 24, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )

        ctk.CTkButton(
            header,
            text="Return to Main Menu",
            width=150,
            command=lambda: controller.show_frame(
                "DashboardFrame"
            ),
        ).grid(
            row=0,
            column=1,
            sticky="e",
        )

        # ============================================================
        # MAIN BODY
        # ============================================================
        body = ctk.CTkScrollableFrame(self)
        body.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=20,
            pady=(10, 10),
        )

        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_columnconfigure(2, weight=1)
        body.grid_columnconfigure(3, weight=1)

        # ============================================================
        # OWNED FILTER
        # ============================================================
        owned_frame = ctk.CTkFrame(body)
        owned_frame.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=10,
            pady=10,
        )
        owned_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            owned_frame,
            text="Owned",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
            pady=(5, 5),
        )

        self.owned_var = ctk.StringVar(
            value="owned_only"
        )

        ctk.CTkRadioButton(
            owned_frame,
            text="Owned Only",
            variable=self.owned_var,
            value="owned_only",
        ).grid(
            row=1,
            column=0,
            sticky="w",
        )

        ctk.CTkRadioButton(
            owned_frame,
            text="All Cards",
            variable=self.owned_var,
            value="all_cards",
        ).grid(
            row=2,
            column=0,
            sticky="w",
        )

        # ------------------------------------------------------------
        # ROSTER OVERRIDES
        # ------------------------------------------------------------
        overrides_frame = ctk.CTkFrame(
            owned_frame
        )
        overrides_frame.grid(
            row=3,
            column=0,
            sticky="ew",
            pady=(18, 5),
        )
        overrides_frame.grid_columnconfigure(
            0,
            weight=1,
        )

        ctk.CTkLabel(
            overrides_frame,
            text="Roster Overrides",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
            padx=8,
            pady=(8, 2),
        )

        ctk.CTkLabel(
            overrides_frame,
            text=(
                "Force up to 3 specific cards onto or off the roster.\n"
                "Forced-in cards remain subject to roster legality."
            ),
            font=("Segoe UI", 11),
            wraplength=300,
            justify="left",
        ).grid(
            row=1,
            column=0,
            sticky="w",
            padx=8,
            pady=(0, 8),
        )

        ctk.CTkLabel(
            overrides_frame,
            text="Force Include",
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=2,
            column=0,
            sticky="w",
            padx=8,
            pady=(4, 4),
        )

        include_container = ctk.CTkFrame(
            overrides_frame,
            fg_color="transparent",
        )
        include_container.grid(
            row=3,
            column=0,
            sticky="ew",
            padx=8,
        )
        include_container.grid_columnconfigure(
            0,
            weight=1,
        )

        for index in range(3):
            self._build_override_slot(
                parent=include_container,
                row=index,
                index=index,
                mode="include",
            )

        ctk.CTkLabel(
            overrides_frame,
            text="Force Exclude",
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=4,
            column=0,
            sticky="w",
            padx=8,
            pady=(12, 4),
        )

        exclude_container = ctk.CTkFrame(
            overrides_frame,
            fg_color="transparent",
        )
        exclude_container.grid(
            row=5,
            column=0,
            sticky="ew",
            padx=8,
        )
        exclude_container.grid_columnconfigure(
            0,
            weight=1,
        )

        for index in range(3):
            self._build_override_slot(
                parent=exclude_container,
                row=index,
                index=index,
                mode="exclude",
            )

        ctk.CTkButton(
            overrides_frame,
            text="Clear Overrides",
            width=130,
            height=28,
            command=self._clear_all_overrides,
        ).grid(
            row=6,
            column=0,
            sticky="w",
            padx=8,
            pady=(12, 8),
        )

        # ============================================================
        # CARD LEVEL FILTER
        # ============================================================
        levels_frame = ctk.CTkFrame(body)
        levels_frame.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=10,
            pady=10,
        )
        levels_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            levels_frame,
            text="Card Level",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )

        self.level_vars = {}

        self.card_level_options = [
            "(A) Super Card",
            "(B) Perfect",
            "(C) High Diamond",
            "(D) Low Diamond",
            "(E) High Gold",
            "(F) Low Gold",
            "(G) High Silver",
            "(H) Low Silver",
            "(I) High Bronze",
            "(J) Low Bronze",
            "(K) High Iron",
            "(L) Low Iron",
        ]

        level_scroll = ctk.CTkScrollableFrame(
            levels_frame,
            height=350,
        )
        level_scroll.grid(
            row=1,
            column=0,
            sticky="nsew",
        )

        for row_index, label in enumerate(
            self.card_level_options
        ):
            variable = ctk.BooleanVar(value=True)

            ctk.CTkCheckBox(
                level_scroll,
                text=label,
                variable=variable,
            ).grid(
                row=row_index,
                column=0,
                sticky="w",
            )

            self.level_vars[label] = variable

        level_buttons = ctk.CTkFrame(
            levels_frame
        )
        level_buttons.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=5,
        )
        level_buttons.grid_columnconfigure(
            (0, 1),
            weight=1,
        )

        ctk.CTkButton(
            level_buttons,
            text="Select All Levels",
            command=lambda: self._set_all(
                self.level_vars,
                True,
            ),
        ).grid(
            row=0,
            column=0,
            sticky="ew",
            padx=2,
        )

        ctk.CTkButton(
            level_buttons,
            text="Clear All Levels",
            command=lambda: self._set_all(
                self.level_vars,
                False,
            ),
        ).grid(
            row=0,
            column=1,
            sticky="ew",
            padx=2,
        )

        self.card_value_limits = CardValueLimits(
            levels_frame, level_scroll, level_buttons,
        )
        self.card_value_limits.grid(row=3, column=0, sticky="ew", pady=(4, 5))

        # ============================================================
        # CARD TYPE FILTER
        # ============================================================
        types_frame = ctk.CTkFrame(body)
        types_frame.grid(
            row=0,
            column=2,
            sticky="nsew",
            padx=10,
            pady=10,
        )
        types_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            types_frame,
            text="Card Type",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )

        self.type_vars = {}

        self.card_type_options = [
            "(A) MLB Live Card",
            "(B) Negro League Star",
            "(C) Rookie Sensation",
            "(D) All-Time Legend",
            "(E) Historical All-Star",
            "(F) Future Legend",
            "(G) Snapshot",
            "(H) Unsung Heroes",
            "(I) Hardware Heroes",
            "(J) Special Edition",
        ]

        type_scroll = ctk.CTkScrollableFrame(
            types_frame,
            height=350,
        )
        type_scroll.grid(
            row=1,
            column=0,
            sticky="nsew",
        )

        for row_index, label in enumerate(
            self.card_type_options
        ):
            variable = ctk.BooleanVar(value=True)

            ctk.CTkCheckBox(
                type_scroll,
                text=label,
                variable=variable,
            ).grid(
                row=row_index,
                column=0,
                sticky="w",
            )

            self.type_vars[label] = variable

        type_buttons = ctk.CTkFrame(
            types_frame
        )
        type_buttons.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=5,
        )
        type_buttons.grid_columnconfigure(
            (0, 1),
            weight=1,
        )

        ctk.CTkButton(
            type_buttons,
            text="Select All Types",
            command=lambda: self._set_all(
                self.type_vars,
                True,
            ),
        ).grid(
            row=0,
            column=0,
            sticky="ew",
            padx=2,
        )

        ctk.CTkButton(
            type_buttons,
            text="Clear All Types",
            command=lambda: self._set_all(
                self.type_vars,
                False,
            ),
        ).grid(
            row=0,
            column=1,
            sticky="ew",
            padx=2,
        )

        # ============================================================
        # YEAR RANGE AND BASIC ROSTER SETTINGS
        # ============================================================
        right_frame = ctk.CTkFrame(body)
        right_frame.grid(
            row=0,
            column=3,
            sticky="nsew",
            padx=10,
            pady=10,
        )

        ctk.CTkLabel(
            right_frame,
            text="Year Range",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
            pady=(5, 2),
        )

        self.start_year_var = StringVar(
            value="1873"
        )
        self.end_year_var = StringVar(
            value="2026"
        )

        year_frame = ctk.CTkFrame(
            right_frame
        )
        year_frame.grid(
            row=1,
            column=0,
            sticky="ew",
        )
        year_frame.grid_columnconfigure(
            (0, 1),
            weight=1,
        )

        ctk.CTkLabel(
            year_frame,
            text="Start:",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            year_frame,
            textvariable=self.start_year_var,
            width=80,
        ).grid(
            row=0,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            year_frame,
            text="End:",
        ).grid(
            row=1,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            year_frame,
            textvariable=self.end_year_var,
            width=80,
        ).grid(
            row=1,
            column=1,
            sticky="w",
        )

        ctk.CTkButton(
            right_frame,
            text="Reset Years",
            width=100,
            command=self._reset_years,
        ).grid(
            row=2,
            column=0,
            sticky="w",
            pady=5,
        )

        roster_settings_frame = ctk.CTkFrame(
            right_frame
        )
        roster_settings_frame.grid(
            row=3,
            column=0,
            sticky="nsew",
            pady=(10, 5),
        )
        roster_settings_frame.grid_columnconfigure(
            1,
            weight=1,
        )

        ctk.CTkLabel(
            roster_settings_frame,
            text="Roster Settings",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
        )

        self.num_pitchers_var = StringVar(
            value="12"
        )
        self.min_sp_var = StringVar(
            value="5"
        )
        self.min_control_var = StringVar(
            value="55"
        )
        self.dh_var = StringVar(
            value="yes"
        )
        self.variant_limit_var = StringVar(
            value="26"
        )

        ctk.CTkLabel(
            roster_settings_frame,
            text="# Pitchers:",
        ).grid(
            row=1,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            roster_settings_frame,
            textvariable=self.num_pitchers_var,
            width=60,
        ).grid(
            row=1,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            roster_settings_frame,
            text="Min SP:",
        ).grid(
            row=2,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            roster_settings_frame,
            textvariable=self.min_sp_var,
            width=60,
        ).grid(
            row=2,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            roster_settings_frame,
            text="Control ≥",
        ).grid(
            row=3,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            roster_settings_frame,
            textvariable=self.min_control_var,
            width=60,
        ).grid(
            row=3,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            roster_settings_frame,
            text="DH Rule:",
        ).grid(
            row=4,
            column=0,
            sticky="w",
            pady=(8, 0),
        )

        dh_frame = ctk.CTkFrame(
            roster_settings_frame
        )
        dh_frame.grid(
            row=4,
            column=1,
            sticky="w",
        )

        ctk.CTkRadioButton(
            dh_frame,
            text="Yes",
            variable=self.dh_var,
            value="yes",
        ).grid(
            row=0,
            column=0,
        )

        ctk.CTkRadioButton(
            dh_frame,
            text="No",
            variable=self.dh_var,
            value="no",
        ).grid(
            row=0,
            column=1,
        )

        ctk.CTkLabel(
            roster_settings_frame,
            text="Variant Limit:",
        ).grid(
            row=5,
            column=0,
            sticky="w",
            pady=(5, 0),
        )

        ctk.CTkEntry(
            roster_settings_frame,
            textvariable=self.variant_limit_var,
            width=60,
        ).grid(
            row=5,
            column=1,
            sticky="w",
        )

        # ============================================================
        # ROSTER COMPOSITION SETTINGS
        # ============================================================
        composition_frame = ctk.CTkFrame(
            body
        )
        composition_frame.grid(
            row=1,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=10,
            pady=(10, 10),
        )
        composition_frame.grid_columnconfigure(
            0,
            weight=1,
        )
        composition_frame.grid_columnconfigure(
            1,
            weight=1,
        )

        ctk.CTkLabel(
            composition_frame,
            text="Roster Composition Settings",
            font=("Segoe UI", 20, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=12,
            pady=(10, 8),
        )

        # ============================================================
        # LISTED POSITION MAXIMUMS
        # ============================================================
        listed_frame = ctk.CTkFrame(
            composition_frame
        )
        listed_frame.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=(12, 6),
            pady=(0, 12),
        )
        listed_frame.grid_columnconfigure(
            1,
            weight=1,
        )

        ctk.CTkLabel(
            listed_frame,
            text="Listed Position Maximums",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(8, 3),
        )

        ctk.CTkLabel(
            listed_frame,
            text=(
                "These are maximum values, not necessarily how many "
                "you receive, and are based on each card's "
                "primary/listed position."
            ),
            font=("Segoe UI", 12),
            justify="left",
            wraplength=520,
        ).grid(
            row=1,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(0, 8),
        )

        self.max_listed_catchers_var = StringVar(
            value="2"
        )
        self.max_listed_infielders_var = StringVar(
            value="7"
        )
        self.max_listed_outfielders_var = StringVar(
            value="5"
        )
        self.max_listed_dh_var = StringVar(
            value="1"
        )

        ctk.CTkLabel(
            listed_frame,
            text="Max Listed C:",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            padx=10,
            pady=2,
        )

        ctk.CTkOptionMenu(
            listed_frame,
            variable=self.max_listed_catchers_var,
            values=["2", "3", "4", "5"],
            width=80,
        ).grid(
            row=2,
            column=1,
            sticky="w",
            padx=10,
            pady=2,
        )

        ctk.CTkLabel(
            listed_frame,
            text="Max Listed IF:",
        ).grid(
            row=3,
            column=0,
            sticky="w",
            padx=10,
            pady=2,
        )

        ctk.CTkOptionMenu(
            listed_frame,
            variable=self.max_listed_infielders_var,
            values=[
                "4",
                "5",
                "6",
                "7",
                "8",
                "9",
            ],
            width=80,
        ).grid(
            row=3,
            column=1,
            sticky="w",
            padx=10,
            pady=2,
        )

        ctk.CTkLabel(
            listed_frame,
            text="Max Listed OF:",
        ).grid(
            row=4,
            column=0,
            sticky="w",
            padx=10,
            pady=2,
        )

        ctk.CTkOptionMenu(
            listed_frame,
            variable=self.max_listed_outfielders_var,
            values=[
                "3",
                "4",
                "5",
                "6",
                "7",
            ],
            width=80,
        ).grid(
            row=4,
            column=1,
            sticky="w",
            padx=10,
            pady=2,
        )

        ctk.CTkLabel(
            listed_frame,
            text="Max Listed DH:",
        ).grid(
            row=5,
            column=0,
            sticky="w",
            padx=10,
            pady=(2, 8),
        )

        ctk.CTkOptionMenu(
            listed_frame,
            variable=self.max_listed_dh_var,
            values=[
                "0",
                "1",
                "2",
                "3",
            ],
            width=80,
        ).grid(
            row=5,
            column=1,
            sticky="w",
            padx=10,
            pady=(2, 8),
        )

        # ============================================================
        # TWO-WAY VALUE AND HANDEDNESS
        # ============================================================
        right_composition_frame = ctk.CTkFrame(
            composition_frame
        )
        right_composition_frame.grid(
            row=1,
            column=1,
            sticky="nsew",
            padx=(6, 12),
            pady=(0, 12),
        )
        right_composition_frame.grid_columnconfigure(
            1,
            weight=1,
        )

        ctk.CTkLabel(
            right_composition_frame,
            text="Two-Way Value",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(8, 3),
        )

        ctk.CTkLabel(
            right_composition_frame,
            text="How much should two-way value matter?",
            font=("Segoe UI", 12),
            justify="left",
            wraplength=420,
        ).grid(
            row=1,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(0, 8),
        )

        self.two_way_value_var = StringVar(
            value="0%"
        )

        ctk.CTkLabel(
            right_composition_frame,
            text="Two-Way Value:",
        ).grid(
            row=2,
            column=0,
            sticky="w",
            padx=10,
            pady=2,
        )

        ctk.CTkOptionMenu(
            right_composition_frame,
            variable=self.two_way_value_var,
            values=[
                "0%",
                "10%",
                "20%",
                "30%",
                "40%",
                "50%",
                "60%",
                "70%",
                "80%",
                "90%",
                "100%",
            ],
            width=90,
        ).grid(
            row=2,
            column=1,
            sticky="w",
            padx=10,
            pady=2,
        )

        ctk.CTkLabel(
            right_composition_frame,
            text="Handedness",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=3,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(18, 3),
        )

        ctk.CTkLabel(
            right_composition_frame,
            text=(
                "Minimum number of left-handed or switch hitters.\n"
                "Doesn't Matter keeps the best available roster."
            ),
            font=("Segoe UI", 12),
            justify="left",
            wraplength=420,
        ).grid(
            row=4,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(0, 8),
        )

        self.minimum_ls_hitters_var = StringVar(
            value="Doesn't Matter"
        )
        self.minimum_lhp_var = StringVar(
            value="Doesn't Matter"
        )

        ctk.CTkLabel(
            right_composition_frame,
            text="Minimum L/S Hitters:",
        ).grid(
            row=5,
            column=0,
            sticky="w",
            padx=10,
            pady=(2, 8),
        )

        ctk.CTkOptionMenu(
            right_composition_frame,
            variable=self.minimum_ls_hitters_var,
            values=[
                "Doesn't Matter",
                "1",
                "2",
                "3",
                "4",
                "5",
                "6",
            ],
            width=140,
        ).grid(
            row=5,
            column=1,
            sticky="w",
            padx=10,
            pady=(2, 8),
        )

        ctk.CTkLabel(
            right_composition_frame,
            text="Minimum Left-Handed Pitchers:",
        ).grid(
            row=6,
            column=0,
            sticky="w",
            padx=10,
            pady=(2, 8),
        )

        ctk.CTkOptionMenu(
            right_composition_frame,
            variable=self.minimum_lhp_var,
            values=[
                "Doesn't Matter",
                "1",
                "2",
                "3",
                "4",
                "5",
                "6",
            ],
            width=140,
        ).grid(
            row=6,
            column=1,
            sticky="w",
            padx=10,
            pady=(2, 8),
        )

        # ============================================================
        # SLOT ROSTER SETTINGS
        # ============================================================
        slot_frame = ctk.CTkFrame(body)
        slot_frame.grid(
            row=2,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=10,
            pady=(10, 10),
        )

        slot_frame.grid_columnconfigure(
            0,
            weight=1,
        )
        slot_frame.grid_columnconfigure(
            1,
            weight=1,
        )
        slot_frame.grid_columnconfigure(
            2,
            weight=1,
        )
        slot_frame.grid_columnconfigure(
            3,
            weight=1,
        )

        ctk.CTkLabel(
            slot_frame,
            text="Slot Roster Settings",
            font=("Segoe UI", 20, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=4,
            sticky="w",
            padx=12,
            pady=(10, 4),
        )

        ctk.CTkLabel(
            slot_frame,
            text=(
                "Choose the total roster size, then enter the exact "
                "number of cards required from each card tier. "
                "The slot total must equal the roster size."
            ),
            font=("Segoe UI", 12),
            justify="left",
            wraplength=1000,
        ).grid(
            row=1,
            column=0,
            columnspan=4,
            sticky="w",
            padx=12,
            pady=(0, 10),
        )

        self.roster_size_var = StringVar(
            value="26"
        )

        self.perfect_slots_var = StringVar(
            value="0"
        )
        self.diamond_slots_var = StringVar(
            value="0"
        )
        self.gold_slots_var = StringVar(
            value="0"
        )
        self.silver_slots_var = StringVar(
            value="0"
        )
        self.bronze_slots_var = StringVar(
            value="0"
        )
        self.iron_slots_var = StringVar(
            value="0"
        )

        roster_size_frame = ctk.CTkFrame(
            slot_frame
        )
        roster_size_frame.grid(
            row=2,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=12,
            pady=(0, 10),
        )
        roster_size_frame.grid_columnconfigure(
            1,
            weight=1,
        )

        ctk.CTkLabel(
            roster_size_frame,
            text="Total Players:",
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
            padx=(10, 8),
            pady=10,
        )

        ctk.CTkOptionMenu(
            roster_size_frame,
            variable=self.roster_size_var,
            values=[
                str(value)
                for value in range(15, 27)
            ],
            width=90,
            command=lambda _value: self._validate(),
        ).grid(
            row=0,
            column=1,
            sticky="w",
            padx=8,
            pady=10,
        )

        ctk.CTkLabel(
            roster_size_frame,
            text="Allowed roster size: 15–26 players",
            font=("Segoe UI", 12),
        ).grid(
            row=0,
            column=2,
            sticky="w",
            padx=8,
            pady=10,
        )

        # ============================================================
        # SLOT INPUTS
        # ============================================================
        slots_left = ctk.CTkFrame(
            slot_frame
        )
        slots_left.grid(
            row=3,
            column=0,
            columnspan=2,
            sticky="nsew",
            padx=(12, 6),
            pady=(0, 12),
        )
        slots_left.grid_columnconfigure(
            1,
            weight=1,
        )

        slots_right = ctk.CTkFrame(
            slot_frame
        )
        slots_right.grid(
            row=3,
            column=2,
            columnspan=2,
            sticky="nsew",
            padx=(6, 12),
            pady=(0, 12),
        )
        slots_right.grid_columnconfigure(
            1,
            weight=1,
        )

        ctk.CTkLabel(
            slots_left,
            text="Higher Card Tiers",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(8, 6),
        )

        self._slot_row(
            slots_left,
            "Perfect:",
            self.perfect_slots_var,
            1,
        )

        self._slot_row(
            slots_left,
            "Diamond:",
            self.diamond_slots_var,
            2,
        )

        self._slot_row(
            slots_left,
            "Gold:",
            self.gold_slots_var,
            3,
        )

        ctk.CTkLabel(
            slots_right,
            text="Lower Card Tiers",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(8, 6),
        )

        self._slot_row(
            slots_right,
            "Silver:",
            self.silver_slots_var,
            1,
        )

        self._slot_row(
            slots_right,
            "Bronze:",
            self.bronze_slots_var,
            2,
        )

        self._slot_row(
            slots_right,
            "Iron:",
            self.iron_slots_var,
            3,
        )

        # ============================================================
        # TIER ALLOCATION PREFERENCES
        # ============================================================
        allocation_frame = ctk.CTkFrame(
            slot_frame
        )
        allocation_frame.grid(
            row=4,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=12,
            pady=(0, 12),
        )
        allocation_frame.grid_columnconfigure(
            0,
            weight=1,
        )
        allocation_frame.grid_columnconfigure(
            1,
            weight=1,
        )

        ctk.CTkLabel(
            allocation_frame,
            text="Tier Allocation Preferences",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(8, 3),
        )

        ctk.CTkLabel(
            allocation_frame,
            text=(
                "Controls how premium tier value is distributed across roster roles. "
                "Lower-percentage groups receive lower available tiers whenever possible."
            ),
            font=("Segoe UI", 12),
            justify="left",
            wraplength=900,
        ).grid(
            row=1,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(0, 8),
        )

        ctk.CTkLabel(
            allocation_frame,
            text=(
                "Role Percentages "
                "(will be normalized to 100%)"
            ),
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=2,
            column=0,
            columnspan=2,
            sticky="w",
            padx=10,
            pady=(5, 5),
        )

        self.lineup_var = StringVar(
            value="50"
        )
        self.sp_var = StringVar(
            value="30"
        )
        self.rp_var = StringVar(
            value="20"
        )
        self.bench_var = StringVar(
            value="0"
        )

        self._role_row(
            allocation_frame,
            "Lineup %",
            self.lineup_var,
            3,
        )
        self._role_row(
            allocation_frame,
            "SP %",
            self.sp_var,
            4,
        )
        self._role_row(
            allocation_frame,
            "RP %",
            self.rp_var,
            5,
        )
        self._role_row(
            allocation_frame,
            "Bench %",
            self.bench_var,
            6,
        )

        ctk.CTkLabel(
            allocation_frame,
            text="Strictness:",
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=7,
            column=0,
            sticky="w",
            padx=10,
            pady=(10, 5),
        )

        self.strictness_var = StringVar(
            value="Balanced"
        )

        ctk.CTkOptionMenu(
            allocation_frame,
            variable=self.strictness_var,
            values=[
                "Very Loose",
                "Loose",
                "Balanced",
                "Strict",
                "Very Strict",
            ],
            width=140,
        ).grid(
            row=7,
            column=1,
            sticky="w",
            padx=10,
            pady=(10, 5),
        )

        # ============================================================
        # DISTRIBUTION CONTROLS
        # ============================================================
        distribution_frame = ctk.CTkFrame(
            slot_frame
        )
        distribution_frame.grid(
            row=5,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=12,
            pady=(0, 12),
        )
        distribution_frame.grid_columnconfigure(
            0,
            weight=1,
        )

        ctk.CTkLabel(
            distribution_frame,
            text="Slot Tier Distribution",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
            padx=10,
            pady=(8, 3),
        )

        ctk.CTkLabel(
            distribution_frame,
            text=(
                "The grid assigns tier-or-lower slot entitlements to "
                "Lineup, SP, RP, and Bench. Use the arrows to adjust cells "
                "one slot at a time, or type directly if you prefer. Manual "
                "entries are minimums when using Finish Distribution."
            ),
            font=("Segoe UI", 12),
            justify="left",
            wraplength=900,
        ).grid(
            row=1,
            column=0,
            sticky="w",
            padx=10,
            pady=(0, 8),
        )

        controls_frame = ctk.CTkFrame(
            distribution_frame
        )
        controls_frame.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=10,
            pady=(0, 8),
        )
        controls_frame.grid_columnconfigure(
            (0, 1, 2, 3),
            weight=1,
        )

        self.apply_weights_button = ctk.CTkButton(
            controls_frame,
            text="Apply Weights",
            command=self._apply_weights,
        )
        self.apply_weights_button.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=(0, 4),
        )

        self.finish_distribution_button = ctk.CTkButton(
            controls_frame,
            text="Make Grid Legal",
            command=self._make_grid_legal,
        )
        self.finish_distribution_button.grid(
            row=0,
            column=1,
            sticky="ew",
            padx=4,
        )

        self.reset_distribution_button = ctk.CTkButton(
            controls_frame,
            text="Reset to Recommended",
            command=self._reset_distribution,
        )
        self.reset_distribution_button.grid(
            row=0,
            column=2,
            sticky="ew",
            padx=4,
        )

        self.clear_distribution_button = ctk.CTkButton(
            controls_frame,
            text="Clear Grid to Zero",
            command=self._clear_distribution_to_zero,
        )
        self.clear_distribution_button.grid(
            row=0,
            column=3,
            sticky="ew",
            padx=(4, 0),
        )

        self.distribution_grid_frame = ctk.CTkFrame(
            distribution_frame
        )
        self.distribution_grid_frame.grid(
            row=3,
            column=0,
            sticky="ew",
            padx=10,
            pady=(0, 8),
        )

        self.distribution_vars = {}
        self.distribution_entries = {}
        self.distribution_row_total_labels = {}
        self.distribution_column_total_labels = {}
        self.distribution_active_tiers = ()
        self._distribution_programmatic_update = False
        self._distribution_edited_cells = set()

        self.effective_allocation_label = ctk.CTkLabel(
            distribution_frame,
            text=(
                "Effective Allocation: "
                "Lineup — | SP — | RP — | Bench —"
            ),
            font=("Segoe UI", 12, "bold"),
            justify="left",
        )
        self.effective_allocation_label.grid(
            row=4,
            column=0,
            sticky="w",
            padx=10,
            pady=(0, 4),
        )

        self.distribution_status_label = ctk.CTkLabel(
            distribution_frame,
            text=(
                "Enter valid Slot Tier Limits, then click Apply Weights "
                "or Make Grid Legal."
            ),
            font=("Segoe UI", 12),
            justify="left",
            wraplength=900,
        )
        self.distribution_status_label.grid(
            row=5,
            column=0,
            sticky="w",
            padx=10,
            pady=(0, 8),
        )

        # ============================================================
        # SLOT TOTAL STATUS
        # ============================================================
        status_frame = ctk.CTkFrame(
            slot_frame
        )
        status_frame.grid(
            row=6,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=12,
            pady=(0, 12),
        )
        status_frame.grid_columnconfigure(
            0,
            weight=1,
        )

        self.slot_total_label = ctk.CTkLabel(
            status_frame,
            text="Slot Total: 0 / 26",
            font=("Segoe UI", 16, "bold"),
        )
        self.slot_total_label.grid(
            row=0,
            column=0,
            sticky="w",
            padx=10,
            pady=(8, 2),
        )

        self.slot_status_label = ctk.CTkLabel(
            status_frame,
            text=(
                "Add 26 more slots to continue."
            ),
            font=("Segoe UI", 12),
            justify="left",
        )
        self.slot_status_label.grid(
            row=1,
            column=0,
            sticky="w",
            padx=10,
            pady=(0, 8),
        )

        # ============================================================
        # FOOTER
        # ============================================================
        footer = ctk.CTkFrame(self)
        footer.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=20,
            pady=(10, 20),
        )
        footer.grid_columnconfigure(
            0,
            weight=1,
        )

        self.build_button = ctk.CTkButton(
            footer,
            text="Build Slot Roster",
            font=("Segoe UI", 16, "bold"),
            height=40,
            state="disabled",
            command=self._on_build_slot_pressed,
        )
        self.build_button.grid(
            row=0,
            column=0,
            sticky="ew",
        )

        # ============================================================
        # SLOT VALIDATION CALLBACKS
        # ============================================================
        validation_variables = [
            self.roster_size_var,
            self.perfect_slots_var,
            self.diamond_slots_var,
            self.gold_slots_var,
            self.silver_slots_var,
            self.bronze_slots_var,
            self.iron_slots_var,
            self.num_pitchers_var,
            self.min_sp_var,
            self.dh_var,
        ]

        for variable in validation_variables:
            variable.trace_add(
                "write",
                lambda *_args: self._validate(),
            )

        self._validate()
        self._init_builder_settings(header, "Slot")

    # ================================================================
    # ROSTER OVERRIDE HELPERS
    # ================================================================
    def _build_override_slot(
        self,
        parent,
        row: int,
        index: int,
        mode: str,
    ):
        slot_frame = ctk.CTkFrame(
            parent,
            fg_color="transparent",
        )
        slot_frame.grid(
            row=row,
            column=0,
            sticky="ew",
            pady=3,
        )
        slot_frame.grid_columnconfigure(
            0,
            weight=1,
        )

        search_var = ctk.StringVar()

        if mode == "include":
            self.force_include_search_vars.append(
                search_var
            )
        else:
            self.force_exclude_search_vars.append(
                search_var
            )

        search_entry = ctk.CTkEntry(
            slot_frame,
            textvariable=search_var,
            placeholder_text=f"Search player {index + 1}",
            width=290,
        )
        search_entry.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=(0, 4),
        )

        combo = ctk.CTkComboBox(
            slot_frame,
            values=[""],
            width=290,
            command=lambda display,
            slot_index=index,
            slot_mode=mode:
            self._override_card_selected(
                display,
                slot_mode,
                slot_index,
            ),
        )
        combo.grid(
            row=1,
            column=0,
            sticky="ew",
            pady=(3, 0),
            padx=(0, 4),
        )

        clear_button = ctk.CTkButton(
            slot_frame,
            text="Clear",
            width=55,
            height=26,
            command=lambda
            slot_index=index,
            slot_mode=mode:
            self._clear_override_slot(
                slot_mode,
                slot_index,
            ),
        )
        clear_button.grid(
            row=0,
            column=1,
            rowspan=2,
            sticky="ns",
        )

        if mode == "include":
            self.force_include_combos.append(
                combo
            )
        else:
            self.force_exclude_combos.append(
                combo
            )

        search_entry.bind(
            "<KeyRelease>",
            lambda event,
            slot_index=index,
            slot_mode=mode:
            self._update_override_dropdown(
                slot_mode,
                slot_index,
            ),
        )

    def _get_override_search_var(
        self,
        mode: str,
        index: int,
    ) -> ctk.StringVar:
        if mode == "include":
            return self.force_include_search_vars[
                index
            ]

        return self.force_exclude_search_vars[
            index
        ]

    def _get_override_combo(
        self,
        mode: str,
        index: int,
    ) -> ctk.CTkComboBox:
        if mode == "include":
            return self.force_include_combos[
                index
            ]

        return self.force_exclude_combos[
            index
        ]

    def _update_override_dropdown(
        self,
        mode: str,
        index: int,
    ):
        search_var = self._get_override_search_var(
            mode,
            index,
        )

        combo = self._get_override_combo(
            mode,
            index,
        )

        term = search_var.get().strip().casefold()

        if mode == "include":
            self.force_include_ids[index] = None
        else:
            self.force_exclude_ids[index] = None

        if not term:
            combo.configure(
                values=[""],
            )
            combo.set("")
            return

        # Read the current import at search time, not a snapshot from
        # when the builder was first created. Match names in either
        # order and Card IDs, just like Variant Entry.
        if load_import_data().empty:
            combo.configure(values=["No imported cards"])
            combo.set("No imported cards")
            return

        choices = search_card_choices(term)
        results = [
            get_card_search_display(card_id)
            for card_id in list(choices.values())[:100]
        ]

        if not results:
            results = ["No matches"]

        combo.configure(
            values=results,
        )
        combo.set(
            results[0]
        )

    @staticmethod
    def _extract_card_id(
        display: str,
    ) -> Optional[str]:
        if not display:
            return None

        if "–" not in display:
            return None

        card_id = display.split(
            "–",
            1,
        )[0].strip()

        if not card_id:
            return None

        return card_id

    def _override_card_selected(
        self,
        display: str,
        mode: str,
        index: int,
    ):
        card_id = self._extract_card_id(
            display
        )

        if not card_id:
            return

        if mode == "include":
            self.force_include_ids[index] = (
                card_id
            )
        else:
            self.force_exclude_ids[index] = (
                card_id
            )

    def _clear_override_slot(
        self,
        mode: str,
        index: int,
    ):
        search_var = self._get_override_search_var(
            mode,
            index,
        )

        combo = self._get_override_combo(
            mode,
            index,
        )

        search_var.set("")
        combo.configure(
            values=[""],
        )
        combo.set("")

        if mode == "include":
            self.force_include_ids[index] = None
        else:
            self.force_exclude_ids[index] = None

    def _clear_all_overrides(self):
        for index in range(3):
            self._clear_override_slot(
                "include",
                index,
            )

            self._clear_override_slot(
                "exclude",
                index,
            )

    def _get_force_include_ids(
        self,
    ) -> List[str]:
        return [
            str(card_id)
            for card_id in self.force_include_ids
            if card_id is not None
        ]

    def _get_force_exclude_ids(
        self,
    ) -> List[str]:
        return [
            str(card_id)
            for card_id in self.force_exclude_ids
            if card_id is not None
        ]

    def _validate_override_selections(
        self,
    ) -> Optional[str]:
        include_ids = self._get_force_include_ids()
        exclude_ids = self._get_force_exclude_ids()

        if len(include_ids) != len(
            set(include_ids)
        ):
            return (
                "The same card is selected more than once "
                "under Force Include."
            )

        if len(exclude_ids) != len(
            set(exclude_ids)
        ):
            return (
                "The same card is selected more than once "
                "under Force Exclude."
            )

        overlap = (
            set(include_ids)
            & set(exclude_ids)
        )

        if overlap:
            return (
                "A card cannot be both Force Include "
                "and Force Exclude."
            )

        return self.unresolved_include_error()

    # ================================================================
    # UI HELPERS
    # ================================================================
    def _slot_row(
        self,
        parent,
        label,
        variable,
        row_index,
    ):
        ctk.CTkLabel(
            parent,
            text=label,
        ).grid(
            row=row_index,
            column=0,
            sticky="w",
            padx=10,
            pady=4,
        )

        ctk.CTkEntry(
            parent,
            textvariable=variable,
            width=80,
        ).grid(
            row=row_index,
            column=1,
            sticky="w",
            padx=10,
            pady=4,
        )

    def _role_row(
        self,
        parent,
        label,
        variable,
        row_index,
    ):
        ctk.CTkLabel(
            parent,
            text=label,
        ).grid(
            row=row_index,
            column=0,
            sticky="w",
            padx=10,
        )

        ctk.CTkEntry(
            parent,
            textvariable=variable,
            width=80,
        ).grid(
            row=row_index,
            column=1,
            sticky="w",
            padx=10,
            pady=3,
        )

    def _set_all(
        self,
        variable_dictionary,
        value,
    ):
        for variable in variable_dictionary.values():
            variable.set(value)

    def _reset_years(self):
        self.start_year_var.set("1873")
        self.end_year_var.set("2026")

    @staticmethod
    def _safe_int(
        value,
        default=0,
    ):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _parse_minimum_setting(
        value,
    ):
        text = str(value).strip()

        if text == "Doesn't Matter":
            return 0

        try:
            return int(text)
        except (TypeError, ValueError):
            return 0

    # ================================================================
    # DISTRIBUTION HELPERS
    # ================================================================
    def _current_tier_limits(self):
        return {
            "Perfect": self._safe_int(
                self.perfect_slots_var.get(), 0
            ),
            "Diamond": self._safe_int(
                self.diamond_slots_var.get(), 0
            ),
            "Gold": self._safe_int(
                self.gold_slots_var.get(), 0
            ),
            "Silver": self._safe_int(
                self.silver_slots_var.get(), 0
            ),
            "Bronze": self._safe_int(
                self.bronze_slots_var.get(), 0
            ),
            "Iron": self._safe_int(
                self.iron_slots_var.get(), 0
            ),
        }

    def _current_weights(self):
        return {
            "Lineup": self._safe_int(
                self.lineup_var.get(), 0
            ),
            "SP": self._safe_int(
                self.sp_var.get(), 0
            ),
            "RP": self._safe_int(
                self.rp_var.get(), 0
            ),
            "Bench": self._safe_int(
                self.bench_var.get(), 0
            ),
        }

    def _current_capacities(self):
        return derive_group_capacities(
            roster_size=self._safe_int(
                self.roster_size_var.get(), 26
            ),
            num_pitchers=self._safe_int(
                self.num_pitchers_var.get(), 12
            ),
            min_sp=self._safe_int(
                self.min_sp_var.get(), 5
            ),
            use_dh=(
                self.dh_var.get() == "yes"
            ),
        )

    def _tier_limits_are_ready(self):
        try:
            roster_size = int(
                self.roster_size_var.get()
            )
        except (TypeError, ValueError):
            return False

        if not 15 <= roster_size <= 26:
            return False

        raw_vars = [
            self.perfect_slots_var,
            self.diamond_slots_var,
            self.gold_slots_var,
            self.silver_slots_var,
            self.bronze_slots_var,
            self.iron_slots_var,
        ]

        values = []

        for variable in raw_vars:
            try:
                value = int(
                    variable.get().strip()
                )
            except (TypeError, ValueError):
                return False

            if value < 0:
                return False

            values.append(value)

        return sum(values) == roster_size

    def _active_tiers_from_limits(self):
        limits = self._current_tier_limits()

        return tuple(
            tier
            for tier in TIERS
            if limits.get(tier, 0) > 0
        )

    def _clear_distribution_grid(self):
        for widget in (
            self.distribution_grid_frame
            .winfo_children()
        ):
            widget.destroy()

        self.distribution_vars = {}
        self.distribution_entries = {}
        self.distribution_row_total_labels = {}
        self.distribution_column_total_labels = {}
        self.distribution_active_tiers = ()

    def _build_distribution_grid(
        self,
        active_tiers,
    ):
        self._clear_distribution_grid()

        self.distribution_active_tiers = tuple(
            active_tiers
        )

        headers = (
            ("Group",)
            + tuple(active_tiers)
            + ("Total",)
        )

        for column, header in enumerate(headers):
            ctk.CTkLabel(
                self.distribution_grid_frame,
                text=header,
                font=("Segoe UI", 12, "bold"),
            ).grid(
                row=0,
                column=column,
                padx=4,
                pady=4,
                sticky="nsew",
            )

            self.distribution_grid_frame.grid_columnconfigure(
                column,
                weight=1,
            )

        for row_index, group in enumerate(
            GROUPS,
            start=1,
        ):
            ctk.CTkLabel(
                self.distribution_grid_frame,
                text=group,
                font=("Segoe UI", 12, "bold"),
            ).grid(
                row=row_index,
                column=0,
                padx=4,
                pady=4,
                sticky="w",
            )

            self.distribution_vars[group] = {}
            self.distribution_entries[group] = {}

            for column_index, tier in enumerate(
                active_tiers,
                start=1,
            ):
                variable = StringVar(
                    value=""
                )

                cell_frame = ctk.CTkFrame(
                    self.distribution_grid_frame,
                    fg_color="transparent",
                )
                cell_frame.grid(
                    row=row_index,
                    column=column_index,
                    padx=2,
                    pady=4,
                    sticky="ew",
                )
                cell_frame.grid_columnconfigure(
                    1,
                    weight=1,
                )

                ctk.CTkButton(
                    cell_frame,
                    text="▼",
                    width=28,
                    height=28,
                    command=lambda g=group, t=tier: (
                        self._adjust_distribution_cell(
                            g,
                            t,
                            -1,
                        )
                    ),
                ).grid(
                    row=0,
                    column=0,
                    padx=(0, 2),
                )

                entry = ctk.CTkEntry(
                    cell_frame,
                    textvariable=variable,
                    width=52,
                    justify="center",
                )
                entry.grid(
                    row=0,
                    column=1,
                    sticky="ew",
                )

                ctk.CTkButton(
                    cell_frame,
                    text="▲",
                    width=28,
                    height=28,
                    command=lambda g=group, t=tier: (
                        self._adjust_distribution_cell(
                            g,
                            t,
                            1,
                        )
                    ),
                ).grid(
                    row=0,
                    column=2,
                    padx=(2, 0),
                )

                entry.bind(
                    "<FocusIn>",
                    self._select_distribution_entry,
                )
                entry.bind(
                    "<Button-1>",
                    self._select_distribution_entry_after_click,
                )
                entry.bind(
                    "<FocusOut>",
                    self._on_distribution_focus_out,
                )
                entry.bind(
                    "<Return>",
                    self._on_distribution_return,
                )

                variable.trace_add("write", lambda *_args, g=group, t=tier:
                    self._record_distribution_edit(g, t))
                self.distribution_vars[group][
                    tier
                ] = variable
                self.distribution_entries[group][
                    tier
                ] = entry

            total_label = ctk.CTkLabel(
                self.distribution_grid_frame,
                text="0",
                font=("Segoe UI", 12, "bold"),
            )
            total_label.grid(
                row=row_index,
                column=len(active_tiers) + 1,
                padx=4,
                pady=4,
            )

            self.distribution_row_total_labels[
                group
            ] = total_label

        total_row = len(GROUPS) + 1

        ctk.CTkLabel(
            self.distribution_grid_frame,
            text="Total",
            font=("Segoe UI", 12, "bold"),
        ).grid(
            row=total_row,
            column=0,
            padx=4,
            pady=4,
            sticky="w",
        )

        for column_index, tier in enumerate(
            active_tiers,
            start=1,
        ):
            label = ctk.CTkLabel(
                self.distribution_grid_frame,
                text="0",
                font=("Segoe UI", 12, "bold"),
            )
            label.grid(
                row=total_row,
                column=column_index,
                padx=4,
                pady=4,
            )

            self.distribution_column_total_labels[
                tier
            ] = label

        ctk.CTkLabel(
            self.distribution_grid_frame,
            text=str(
                self._safe_int(
                    self.roster_size_var.get(),
                    26,
                )
            ),
            font=("Segoe UI", 12, "bold"),
        ).grid(
            row=total_row,
            column=len(active_tiers) + 1,
            padx=4,
            pady=4,
        )

    def _ensure_distribution_grid(self):
        active_tiers = (
            self._active_tiers_from_limits()
        )

        if (
            tuple(active_tiers)
            != tuple(
                self.distribution_active_tiers
            )
        ):
            self._build_distribution_grid(
                active_tiers
            )

    def _read_distribution_grid(
        self,
        *,
        blanks_as_zero=True,
    ):
        grid = {}

        for group in GROUPS:
            grid[group] = {}

            for tier in self.distribution_active_tiers:
                raw = (
                    self.distribution_vars[group][tier]
                    .get()
                    .strip()
                )

                if raw == "" and blanks_as_zero:
                    value = 0
                elif raw == "":
                    value = None
                else:
                    value = int(raw)

                grid[group][tier] = value

        return grid

    def _write_distribution_grid(
        self,
        grid,
    ):
        self._distribution_programmatic_update = True

        try:
            for group in GROUPS:
                for tier in (
                    self.distribution_active_tiers
                ):
                    value = int(
                        grid[group].get(
                            tier,
                            0,
                        )
                    )

                    self.distribution_vars[
                        group
                    ][tier].set(
                        str(value)
                    )
        finally:
            self._distribution_programmatic_update = False

        self._validate()

    def _manual_minimums_from_grid(self):
        minimums = {}

        for group in GROUPS:
            group_minimums = {}

            for tier in self.distribution_active_tiers:
                raw = (
                    self.distribution_vars[group][tier]
                    .get()
                    .strip()
                )

                if raw == "":
                    continue

                try:
                    value = int(raw)
                except (TypeError, ValueError) as exc:
                    raise DistributionError(
                        f"{group} / {tier} must be "
                        "a whole number."
                    ) from exc

                if value < 0:
                    raise DistributionError(
                        f"{group} / {tier} cannot "
                        "be negative."
                    )

                group_minimums[tier] = value

            minimums[group] = group_minimums

        return minimums

    def _adjust_distribution_cell(
        self,
        group,
        tier,
        delta,
    ):
        variable = self.distribution_vars[group][tier]
        raw = variable.get().strip()

        try:
            current = int(raw) if raw else 0
        except (TypeError, ValueError):
            current = 0

        new_value = max(current + int(delta), 0)

        self._distribution_programmatic_update = True
        try:
            variable.set(str(new_value))
        finally:
            self._distribution_programmatic_update = False

        self._record_distribution_edit(group, tier)
        self._validate()

    def _clear_distribution_to_zero(self):
        if not self.distribution_active_tiers:
            return

        self._distribution_edited_cells.clear()

        self._distribution_programmatic_update = True
        try:
            for group in GROUPS:
                for tier in self.distribution_active_tiers:
                    self.distribution_vars[group][tier].set("0")
        finally:
            self._distribution_programmatic_update = False

        self._validate()

    def _record_distribution_edit(self, group, tier):
        if self._distribution_programmatic_update:
            return
        baseline = getattr(self, "_settings_baseline", {})
        saved = baseline.get("grid", {}).get(group, {}).get(tier)
        value = self.distribution_vars[group][tier].get().strip()
        originally_pinned = [group, tier] in baseline.get("edited_cells", [])
        if value == saved and not originally_pinned:
            self._distribution_edited_cells.discard((group, tier))
        else:
            self._distribution_edited_cells.add((group, tier))

    def _select_distribution_entry(
        self,
        event,
    ):
        """
        Select the entire value when the user tabs into a distribution cell.
        Typing a number then replaces the existing value immediately.
        """
        widget = event.widget

        try:
            widget.select_range(
                0,
                "end",
            )
            widget.icursor("end")
        except Exception:
            pass

    def _select_distribution_entry_after_click(
        self,
        event,
    ):
        """
        After a mouse click gives the cell focus, select its full value.
        """
        widget = event.widget

        def select_all():
            try:
                widget.select_range(
                    0,
                    "end",
                )
                widget.icursor("end")
            except Exception:
                pass

        try:
            widget.after(
                1,
                select_all,
            )
        except Exception:
            pass

    def _on_distribution_focus_out(
        self,
        _event=None,
    ):
        """
        Validate only after the user leaves a cell.

        Deliberately avoids live per-keystroke validation.
        """
        if self._distribution_programmatic_update:
            return

        self._validate()

    def _on_distribution_return(
        self,
        event,
    ):
        """
        Enter means the user is finished editing the current cell.
        """
        if self._distribution_programmatic_update:
            return "break"

        self._validate()

        try:
            event.widget.select_range(
                0,
                "end",
            )
        except Exception:
            pass

        return "break"

    def _apply_weights(self):
        if not self._tier_limits_are_ready():
            self.distribution_status_label.configure(
                text=(
                    "Slot Tier Limits must total the "
                    "roster size before weights can be applied."
                )
            )
            self._validate()
            return

        try:
            active_tiers = (
                self._active_tiers_from_limits()
            )

            if len(active_tiers) == 1:
                raise DistributionError(
                    "A single-tier tournament does not "
                    "need Slot Roster allocation. Use the "
                    "Regular Roster Builder instead."
                )

            self._ensure_distribution_grid()

            result = generate_distribution(
                tier_limits=(
                    self._current_tier_limits()
                ),
                capacities=(
                    self._current_capacities()
                ),
                weights=(
                    self._current_weights()
                ),
            )

            self._distribution_edited_cells.clear()

            self._write_distribution_grid(
                result.grid
            )

        except DistributionError as exc:
            self.distribution_status_label.configure(
                text=str(exc)
            )
            self._validate()

    def _make_grid_legal(self):
        if not self._tier_limits_are_ready():
            self.distribution_status_label.configure(
                text=(
                    "Slot Tier Limits must total the "
                    "roster size before the grid can be repaired."
                )
            )
            self._validate()
            return

        try:
            active_tiers = (
                self._active_tiers_from_limits()
            )

            if len(active_tiers) == 1:
                raise DistributionError(
                    "A single-tier tournament does not "
                    "need Slot Roster allocation. Use the "
                    "Regular Roster Builder instead."
                )

            self._ensure_distribution_grid()

            grid = self._read_distribution_grid(
                blanks_as_zero=True
            )

            result = make_grid_legal(
                grid=grid,
                tier_limits=(
                    self._current_tier_limits()
                ),
                capacities=(
                    self._current_capacities()
                ),
                weights=(
                    self._current_weights()
                ),
                edited_cells=set(
                    self._distribution_edited_cells
                ),
            )

            self._distribution_edited_cells.clear()

            self._write_distribution_grid(
                result.grid
            )

            self.distribution_status_label.configure(
                text=(
                    "Grid repaired successfully. "
                    "Your edited cells were preserved and "
                    "the remaining cells were rebalanced."
                )
            )

        except (
            DistributionError,
            TypeError,
            ValueError,
        ) as exc:
            self.distribution_status_label.configure(
                text=str(exc)
            )
            self._validate()

    def _reset_distribution(self):
        self.lineup_var.set(
            str(DEFAULT_WEIGHTS["Lineup"])
        )
        self.sp_var.set(
            str(DEFAULT_WEIGHTS["SP"])
        )
        self.rp_var.set(
            str(DEFAULT_WEIGHTS["RP"])
        )
        self.bench_var.set(
            str(DEFAULT_WEIGHTS["Bench"])
        )

        self._apply_weights()

    def _set_distribution_colors(
        self,
        *,
        row_totals,
        column_totals,
        capacities,
        limits,
    ):
        good_color = "#2e8b57"
        bad_color = "#b22222"

        for group, label in (
            self.distribution_row_total_labels.items()
        ):
            actual = row_totals.get(
                group,
                0,
            )
            expected = capacities.get(
                group,
                0,
            )

            label.configure(
                text=f"{actual}/{expected}",
                text_color=(
                    good_color
                    if actual == expected
                    else bad_color
                ),
            )

        for tier, label in (
            self.distribution_column_total_labels.items()
        ):
            actual = column_totals.get(
                tier,
                0,
            )
            expected = limits.get(
                tier,
                0,
            )

            label.configure(
                text=f"{actual}/{expected}",
                text_color=(
                    good_color
                    if actual == expected
                    else bad_color
                ),
            )

    def _validate_distribution_grid(self):
        self.build_button.configure(
            state="disabled"
        )

        if not self._tier_limits_are_ready():
            self.effective_allocation_label.configure(
                text=(
                    "Effective Allocation: "
                    "Lineup — | SP — | RP — | Bench —"
                )
            )
            return False

        active_tiers = (
            self._active_tiers_from_limits()
        )

        if len(active_tiers) == 1:
            self.effective_allocation_label.configure(
                text=(
                    "Effective Allocation: "
                    "not applicable for a single-tier tournament"
                )
            )
            self.distribution_status_label.configure(
                text=(
                    "Single-tier tournaments should be built "
                    "with the Regular Roster Builder."
                )
            )
            return False

        if (
            tuple(active_tiers)
            != tuple(
                self.distribution_active_tiers
            )
        ):
            self.effective_allocation_label.configure(
                text=(
                    "Effective Allocation: "
                    "Lineup — | SP — | RP — | Bench —"
                )
            )
            self.distribution_status_label.configure(
                text=(
                    "Tier limits changed. Click Apply Weights "
                    "or Make Grid Legal to create a new grid."
                )
            )
            return False

        try:
            capacities = (
                self._current_capacities()
            )
        except DistributionError as exc:
            self.distribution_status_label.configure(
                text=str(exc)
            )
            return False

        try:
            grid = (
                self._read_distribution_grid(
                    blanks_as_zero=True
                )
            )
        except (
            TypeError,
            ValueError,
        ):
            self.distribution_status_label.configure(
                text=(
                    "Every distribution entry must be "
                    "a whole number."
                )
            )
            return False

        limits = self._current_tier_limits()

        ok, errors = validate_distribution(
            grid=grid,
            tier_limits=limits,
            capacities=capacities,
        )

        row_totals = {
            group: sum(
                grid[group].get(
                    tier,
                    0,
                )
                for tier in active_tiers
            )
            for group in GROUPS
        }

        column_totals = {
            tier: sum(
                grid[group].get(
                    tier,
                    0,
                )
                for group in GROUPS
            )
            for tier in active_tiers
        }

        self._set_distribution_colors(
            row_totals=row_totals,
            column_totals=column_totals,
            capacities=capacities,
            limits=limits,
        )

        if not ok:
            self.effective_allocation_label.configure(
                text=(
                    "Effective Allocation: "
                    "Lineup — | SP — | RP — | Bench —"
                )
            )

            self.distribution_status_label.configure(
                text=(
                    "Invalid distribution: "
                    + errors[0]
                )
            )
            return False

        baseline = active_tiers[-1]
        better_tiers = tuple(
            tier
            for tier in active_tiers
            if tier != baseline
        )

        better_total = sum(
            grid[group][tier]
            for group in GROUPS
            for tier in better_tiers
        )

        effective = {}

        for group in GROUPS:
            group_better = sum(
                grid[group][tier]
                for tier in better_tiers
            )

            effective[group] = (
                (
                    group_better
                    / better_total
                    * 100.0
                )
                if better_total > 0
                else 0.0
            )

        self.effective_allocation_label.configure(
            text=(
                "Effective Allocation: "
                f"Lineup {effective['Lineup']:.1f}% | "
                f"SP {effective['SP']:.1f}% | "
                f"RP {effective['RP']:.1f}% | "
                f"Bench {effective['Bench']:.1f}%"
            )
        )

        self.distribution_status_label.configure(
            text=(
                "Distribution is valid. "
                f"{baseline} is the baseline tier; "
                "higher-tier cells represent tier-or-lower "
                "entitlements."
            )
        )

        return True

    # ================================================================
    # SLOT INPUT VALIDATION
    # ================================================================
    def _validate(self):
        if getattr(self, "_restoring_builder_settings", False):
            return
        self.build_button.configure(
            state="disabled"
        )

        try:
            roster_size = int(
                self.roster_size_var.get()
            )
        except (TypeError, ValueError):
            roster_size = 0

        if not 15 <= roster_size <= 26:
            self.slot_total_label.configure(
                text="Slot Total: Invalid roster size"
            )
            self.slot_status_label.configure(
                text=(
                    "Total Players must be between "
                    "15 and 26."
                )
            )
            return

        slot_variables = [
            self.perfect_slots_var,
            self.diamond_slots_var,
            self.gold_slots_var,
            self.silver_slots_var,
            self.bronze_slots_var,
            self.iron_slots_var,
        ]

        slot_values = []

        for variable in slot_variables:
            raw_value = variable.get().strip()

            try:
                value = int(raw_value)
            except (TypeError, ValueError):
                self.slot_total_label.configure(
                    text="Slot Total: Invalid entry"
                )
                self.slot_status_label.configure(
                    text=(
                        "Every slot value must be "
                        "a whole number."
                    )
                )
                return

            if value < 0:
                self.slot_total_label.configure(
                    text="Slot Total: Invalid entry"
                )
                self.slot_status_label.configure(
                    text=(
                        "Slot values cannot be negative."
                    )
                )
                return

            if value > roster_size:
                self.slot_total_label.configure(
                    text="Slot Total: Invalid entry"
                )
                self.slot_status_label.configure(
                    text=(
                        "A single card tier cannot exceed "
                        "the total roster size."
                    )
                )
                return

            slot_values.append(value)

        slot_total = sum(slot_values)

        self.slot_total_label.configure(
            text=(
                f"Slot Total: {slot_total} / "
                f"{roster_size}"
            )
        )

        difference = roster_size - slot_total

        if difference > 0:
            self.slot_status_label.configure(
                text=(
                    f"Add {difference} more "
                    f"{'slot' if difference == 1 else 'slots'} "
                    "before creating the distribution."
                )
            )
            return

        if difference < 0:
            overage = abs(difference)

            self.slot_status_label.configure(
                text=(
                    f"Remove {overage} "
                    f"{'slot' if overage == 1 else 'slots'} "
                    "before creating the distribution."
                )
            )
            return

        try:
            capacities = (
                self._current_capacities()
            )
        except DistributionError as exc:
            self.slot_status_label.configure(
                text=str(exc)
            )
            return

        active_tiers = (
            self._active_tiers_from_limits()
        )

        if len(active_tiers) == 1:
            self.slot_status_label.configure(
                text=(
                    "This is a single-tier tournament. "
                    "Use the Regular Roster Builder instead."
                )
            )
            self.distribution_status_label.configure(
                text=(
                    "Single-tier Slot Roster allocation "
                    "is not applicable."
                )
            )
            return

        if (
            tuple(active_tiers)
            != tuple(
                self.distribution_active_tiers
            )
        ):
            self.slot_status_label.configure(
                text=(
                    "Slot requirements are valid. "
                    "Create or finish the distribution grid."
                )
            )
            self.distribution_status_label.configure(
                text=(
                    "Click Apply Weights for a recommended "
                    "distribution, or Make Grid Legal "
                    "after entering manual minimums."
                )
            )
            return

        distribution_ok = (
            self._validate_distribution_grid()
        )

        if distribution_ok:
            self.build_button.configure(
                state="normal"
            )
            self.slot_status_label.configure(
                text=(
                    "Slot requirements and distribution "
                    "are valid. The roster can be built."
                )
            )
        else:
            self.slot_status_label.configure(
                text=(
                    "Slot requirements match the roster size, "
                    "but the distribution grid is not yet valid."
                )
            )

    # ================================================================
    # FILTER CONFIGURATION
    # ================================================================
    def get_filter_config(self):
        owned_only = (
            self.owned_var.get()
            == "owned_only"
        )

        selected_levels = [
            label
            for label, variable
            in self.level_vars.items()
            if variable.get()
        ]

        selected_types = [
            label
            for label, variable
            in self.type_vars.items()
            if variable.get()
        ]

        try:
            start_year = int(
                self.start_year_var.get()
            )
        except (TypeError, ValueError):
            start_year = 1873

        try:
            end_year = int(
                self.end_year_var.get()
            )
        except (TypeError, ValueError):
            end_year = 2026

        return {
            "owned_only": owned_only,
            "card_levels": selected_levels,
            **self.card_value_limits.config(),
            "card_types": selected_types,
            "start_year": start_year,
            "end_year": end_year,
        }

    # ================================================================
    # SLOT ROSTER CONFIGURATION
    # ================================================================
    def get_slot_config(self):
        two_way_value_text = (
            self.two_way_value_var
            .get()
            .replace("%", "")
            .strip()
        )

        minimum_ls_hitters = (
            self._parse_minimum_setting(
                self.minimum_ls_hitters_var.get()
            )
        )

        minimum_lhp = (
            self._parse_minimum_setting(
                self.minimum_lhp_var.get()
            )
        )

        return {
            "roster_size": self._safe_int(
                self.roster_size_var.get(),
                26,
            ),
            "slots": {
                "perfect": self._safe_int(
                    self.perfect_slots_var.get(),
                    0,
                ),
                "diamond": self._safe_int(
                    self.diamond_slots_var.get(),
                    0,
                ),
                "gold": self._safe_int(
                    self.gold_slots_var.get(),
                    0,
                ),
                "silver": self._safe_int(
                    self.silver_slots_var.get(),
                    0,
                ),
                "bronze": self._safe_int(
                    self.bronze_slots_var.get(),
                    0,
                ),
                "iron": self._safe_int(
                    self.iron_slots_var.get(),
                    0,
                ),
            },
            "num_pitchers": self._safe_int(
                self.num_pitchers_var.get(),
                12,
            ),
            "min_sp": self._safe_int(
                self.min_sp_var.get(),
                5,
            ),
            "min_control": self._safe_int(
                self.min_control_var.get(),
                55,
            ),
            "dh": (
                self.dh_var.get()
                == "yes"
            ),
            "role_percentages": {
                "lineup": self._safe_int(
                    self.lineup_var.get(),
                    0,
                ),
                "sp": self._safe_int(
                    self.sp_var.get(),
                    0,
                ),
                "rp": self._safe_int(
                    self.rp_var.get(),
                    0,
                ),
                "bench": self._safe_int(
                    self.bench_var.get(),
                    0,
                ),
            },
            "strictness": self.strictness_var.get(),
            "slot_distribution": (
                self._read_distribution_grid(
                    blanks_as_zero=True
                )
                if self.distribution_active_tiers
                else {}
            ),
            "variant_limit": self._safe_int(
                self.variant_limit_var.get(),
                26,
            ),
            "max_listed_catchers": self._safe_int(
                self.max_listed_catchers_var.get(),
                2,
            ),
            "max_listed_infielders": self._safe_int(
                self.max_listed_infielders_var.get(),
                7,
            ),
            "max_listed_outfielders": self._safe_int(
                self.max_listed_outfielders_var.get(),
                5,
            ),
            "max_listed_dh": self._safe_int(
                self.max_listed_dh_var.get(),
                1,
            ),
            "two_way_value_percent": self._safe_int(
                two_way_value_text,
                0,
            ),
            "minimum_ls_hitters": minimum_ls_hitters,
            "minimum_lhp": minimum_lhp,
            "force_include_card_ids": (
                self._get_force_include_ids()
            ),
            "force_exclude_card_ids": (
                self._get_force_exclude_ids()
            ),
        }

    # ================================================================
    # BUILD BUTTON CALLBACK
    # ================================================================
    def _on_build_slot_pressed(self):
        """
        Filter the scored card pool, build the Slot Roster, format it
        for display, and send it to the Slot Roster results screen.
        """
        from tkinter import messagebox

        from app.backend.regular_roster_backend import (
            apply_ui_filters,
        )
        from app.backend.roster_slot import (
            SlotRosterConfig,
            build_slot_roster,
        )
        from app.backend.slot_roster_formatter import (
            format_slot_roster_for_ui,
        )

        if self.controller.scored_df is None:
            messagebox.showerror(
                "Slot Roster Error",
                "No scored card data is available. Import a card list first.",
            )
            return

        override_error = (
            self._validate_override_selections()
        )

        if override_error:
            messagebox.showerror(
                "Slot Roster Error",
                override_error,
            )
            return

        filter_config = self.get_filter_config()
        slot_config = self.get_slot_config()

        try:
            self.controller.show_spinner(
                "Building Slot Roster..."
            )

            filtered_pool = apply_ui_filters(
                self.controller.scored_df,
                filter_config,
                force_include_card_ids=slot_config["force_include_card_ids"],
            )

            config = SlotRosterConfig(
                roster_size=slot_config["roster_size"],
                perfect_slots=slot_config["slots"]["perfect"],
                diamond_slots=slot_config["slots"]["diamond"],
                gold_slots=slot_config["slots"]["gold"],
                silver_slots=slot_config["slots"]["silver"],
                bronze_slots=slot_config["slots"]["bronze"],
                iron_slots=slot_config["slots"]["iron"],
                num_pitchers=slot_config["num_pitchers"],
                num_starters=slot_config["min_sp"],
                use_dh=slot_config["dh"],
                min_control=slot_config["min_control"],
                slot_distribution=(
                    slot_config["slot_distribution"]
                ),
                strictness=(
                    slot_config["strictness"].lower()
                ),
                variant_limit=slot_config["variant_limit"],
                max_listed_catchers=slot_config[
                    "max_listed_catchers"
                ],
                max_listed_infielders=slot_config[
                    "max_listed_infielders"
                ],
                max_listed_outfielders=slot_config[
                    "max_listed_outfielders"
                ],
                max_listed_dh=slot_config[
                    "max_listed_dh"
                ],
                two_way_value_percent=slot_config[
                    "two_way_value_percent"
                ],
                minimum_ls_hitters=slot_config[
                    "minimum_ls_hitters"
                ],
                minimum_left_pitchers=slot_config[
                    "minimum_lhp"
                ],
                force_include_card_ids=slot_config[
                    "force_include_card_ids"
                ],
                force_exclude_card_ids=slot_config[
                    "force_exclude_card_ids"
                ],
            )

            roster_df, summary = build_slot_roster(
                filtered_pool,
                config,
            )

            validate_roster_card_values(roster_df, filter_config)

            formatted_df = format_slot_roster_for_ui(
                roster_df
            )

            results_frame = self.controller.get_frame(
                "SlotRosterResultsFrame"
            )

            if results_frame is None:
                raise RuntimeError(
                    "SlotRosterResultsFrame is not registered in main_app.py."
                )

            results_frame.display_results(
                formatted_df,
                summary,
            )

            self.controller.show_frame(
                "SlotRosterResultsFrame"
            )

        except Exception as exc:
            messagebox.showerror(
                "Slot Roster Error",
                str(exc),
            )

        finally:
            self.controller.hide_spinner()