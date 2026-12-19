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


class CapRosterBuilderFrame(BuilderSettingsMixin, ctk.CTkFrame):
    """
    Full UI for the Cap Roster Builder page.
    Mirrors the Regular Roster Builder layout,
    with full-width roster-composition and cap sections under the filters.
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
        self.grid_columnconfigure(1, weight=0)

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

        title = ctk.CTkLabel(
            header,
            text="Cap Roster Builder",
            font=("Segoe UI", 24, "bold"),
        )
        title.grid(row=0, column=0, sticky="w")

        btn_main = ctk.CTkButton(
            header,
            text="Return to Main Menu",
            width=150,
            command=lambda: controller.show_frame("DashboardFrame"),
        )
        btn_main.grid(row=0, column=1, sticky="e")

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
        body.grid_rowconfigure(0, weight=0)
        body.grid_rowconfigure(1, weight=0)
        body.grid_rowconfigure(2, weight=0)

        # ------------------------------------------------------------
        # COLUMN 1 - OWNED
        # ------------------------------------------------------------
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

        # ------------------------------------------------------------
        # COLUMN 2 - CARD LEVELS
        # ------------------------------------------------------------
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

        lvl_scroll = ctk.CTkScrollableFrame(
            levels_frame,
            height=350,
        )
        lvl_scroll.grid(
            row=1,
            column=0,
            sticky="nsew",
        )

        for i, label in enumerate(
            self.card_level_options
        ):
            var = ctk.BooleanVar(value=True)

            ctk.CTkCheckBox(
                lvl_scroll,
                text=label,
                variable=var,
            ).grid(
                row=i,
                column=0,
                sticky="w",
            )

            self.level_vars[label] = var

        lvl_btns = ctk.CTkFrame(levels_frame)
        lvl_btns.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=5,
        )
        lvl_btns.grid_columnconfigure(
            (0, 1),
            weight=1,
        )

        ctk.CTkButton(
            lvl_btns,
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
            lvl_btns,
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
            levels_frame, lvl_scroll, lvl_btns,
        )
        self.card_value_limits.grid(row=3, column=0, sticky="ew", pady=(4, 5))

        # ------------------------------------------------------------
        # COLUMN 3 - CARD TYPES
        # ------------------------------------------------------------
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

        for i, label in enumerate(
            self.card_type_options
        ):
            var = ctk.BooleanVar(value=True)

            ctk.CTkCheckBox(
                type_scroll,
                text=label,
                variable=var,
            ).grid(
                row=i,
                column=0,
                sticky="w",
            )

            self.type_vars[label] = var

        type_btns = ctk.CTkFrame(types_frame)
        type_btns.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=5,
        )
        type_btns.grid_columnconfigure(
            (0, 1),
            weight=1,
        )

        ctk.CTkButton(
            type_btns,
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
            type_btns,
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

        # ------------------------------------------------------------
        # COLUMN 4 - YEAR RANGE + ROSTER SETTINGS
        # ------------------------------------------------------------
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

        yr = ctk.CTkFrame(right_frame)
        yr.grid(
            row=1,
            column=0,
            sticky="ew",
        )
        yr.grid_columnconfigure(
            (0, 1),
            weight=1,
        )

        ctk.CTkLabel(
            yr,
            text="Start:",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            yr,
            textvariable=self.start_year_var,
            width=80,
        ).grid(
            row=0,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            yr,
            text="End:",
        ).grid(
            row=1,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            yr,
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

        cfg = ctk.CTkFrame(right_frame)
        cfg.grid(
            row=3,
            column=0,
            sticky="nsew",
            pady=(10, 5),
        )
        cfg.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            cfg,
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
            cfg,
            text="# Pitchers:",
        ).grid(
            row=1,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            cfg,
            textvariable=self.num_pitchers_var,
            width=60,
        ).grid(
            row=1,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            cfg,
            text="Min SP:",
        ).grid(
            row=2,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            cfg,
            textvariable=self.min_sp_var,
            width=60,
        ).grid(
            row=2,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            cfg,
            text="Control ≥",
        ).grid(
            row=3,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            cfg,
            textvariable=self.min_control_var,
            width=60,
        ).grid(
            row=3,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            cfg,
            text="DH Rule:",
        ).grid(
            row=4,
            column=0,
            sticky="w",
            pady=(8, 0),
        )

        dhf = ctk.CTkFrame(cfg)
        dhf.grid(
            row=4,
            column=1,
            sticky="w",
        )

        ctk.CTkRadioButton(
            dhf,
            text="Yes",
            variable=self.dh_var,
            value="yes",
        ).grid(
            row=0,
            column=0,
        )

        ctk.CTkRadioButton(
            dhf,
            text="No",
            variable=self.dh_var,
            value="no",
        ).grid(
            row=0,
            column=1,
        )

        ctk.CTkLabel(
            cfg,
            text="Variant Limit:",
        ).grid(
            row=5,
            column=0,
            sticky="w",
            pady=(5, 0),
        )

        ctk.CTkEntry(
            cfg,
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
        composition_frame = ctk.CTkFrame(body)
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

        # ------------------------------------------------------------
        # LISTED POSITION MAXIMUMS
        # ------------------------------------------------------------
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
                "These are maximum values, not necessarily how many you receive, "
                "and are based on each card's primary/listed position."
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

        # ------------------------------------------------------------
        # TWO-WAY VALUE + HANDEDNESS
        # ------------------------------------------------------------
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

        # ------------------------------------------------------------
        # HANDEDNESS
        # ------------------------------------------------------------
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
        self.minimum_left_pitchers_var = StringVar(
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
            variable=self.minimum_left_pitchers_var,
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
        # CAP SETTINGS
        # ============================================================
        cap_frame = ctk.CTkFrame(body)
        cap_frame.grid(
            row=2,
            column=0,
            columnspan=4,
            sticky="ew",
            padx=10,
            pady=(10, 10),
        )
        cap_frame.grid_columnconfigure(
            0,
            weight=1,
        )
        cap_frame.grid_columnconfigure(
            1,
            weight=1,
        )

        ctk.CTkLabel(
            cap_frame,
            text="Cap Roster Settings",
            font=("Segoe UI", 20, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(10, 10),
        )

        self.salary_cap_var = StringVar()

        ctk.CTkLabel(
            cap_frame,
            text="Salary Cap:",
        ).grid(
            row=1,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            cap_frame,
            textvariable=self.salary_cap_var,
            width=120,
        ).grid(
            row=1,
            column=1,
            sticky="w",
        )

        self.min_salary_var = StringVar()

        ctk.CTkLabel(
            cap_frame,
            text="Minimum Salary:",
        ).grid(
            row=2,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            cap_frame,
            textvariable=self.min_salary_var,
            width=120,
        ).grid(
            row=2,
            column=1,
            sticky="w",
        )

        ctk.CTkLabel(
            cap_frame,
            text=(
                "Role Percentages "
                "(will be normalized to 100%)"
            ),
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=3,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(15, 5),
        )

        self.lineup_var = StringVar(
            value="45"
        )
        self.sp_var = StringVar(
            value="25"
        )
        self.rp_var = StringVar(
            value="20"
        )
        self.bench_var = StringVar(
            value="10"
        )

        self._role_row(
            cap_frame,
            "Lineup %",
            self.lineup_var,
            4,
        )
        self._role_row(
            cap_frame,
            "SP %",
            self.sp_var,
            5,
        )
        self._role_row(
            cap_frame,
            "RP %",
            self.rp_var,
            6,
        )
        self._role_row(
            cap_frame,
            "Bench %",
            self.bench_var,
            7,
        )

        ctk.CTkLabel(
            cap_frame,
            text="Strictness:",
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=8,
            column=0,
            sticky="w",
            pady=(10, 5),
        )

        self.strictness_var = StringVar(
            value="Balanced"
        )

        ctk.CTkOptionMenu(
            cap_frame,
            variable=self.strictness_var,
            values=[
                "Very Loose",
                "Loose",
                "Balanced",
                "Strict",
                "Very Strict",
            ],
        ).grid(
            row=8,
            column=1,
            sticky="w",
        )

        # ============================================================
        # FOOTER - BUILD BUTTON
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
            text="Build Cap Roster",
            font=("Segoe UI", 16, "bold"),
            height=40,
            state="disabled",
            command=self._on_build_cap_pressed,
        )
        self.build_button.grid(
            row=0,
            column=0,
            sticky="ew",
        )

        # ============================================================
        # RESULTS PLACEHOLDER
        # ============================================================
        self.results_frame = ctk.CTkFrame(
            self,
            corner_radius=10,
        )
        self.results_frame.grid(
            row=0,
            column=1,
            rowspan=3,
            sticky="nsew",
            padx=20,
            pady=20,
        )

        # ============================================================
        # VALIDATION CALLBACKS
        # ============================================================
        self.salary_cap_var.trace_add(
            "write",
            lambda *args: self._validate(),
        )

        self.min_salary_var.trace_add(
            "write",
            lambda *args: self._validate(),
        )

        self._init_builder_settings(header, "Cap")

    # =================================================================
    # ROSTER OVERRIDE HELPERS
    # =================================================================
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

        clear_btn = ctk.CTkButton(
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
        clear_btn.grid(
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

    # =================================================================
    # UI HELPERS
    # =================================================================
    def _role_row(
        self,
        parent,
        label,
        var,
        row_idx,
    ):
        ctk.CTkLabel(
            parent,
            text=label,
        ).grid(
            row=row_idx,
            column=0,
            sticky="w",
        )

        ctk.CTkEntry(
            parent,
            textvariable=var,
            width=80,
        ).grid(
            row=row_idx,
            column=1,
            sticky="w",
            pady=3,
        )

    def _set_all(
        self,
        var_dict,
        value,
    ):
        for var in var_dict.values():
            var.set(value)

    def _reset_years(self):
        self.start_year_var.set("1873")
        self.end_year_var.set("2026")

    def _safe_int(
        self,
        value,
        default=0,
    ):
        try:
            return int(value)
        except (
            TypeError,
            ValueError,
        ):
            return default

    # =================================================================
    # VALIDATE INPUTS
    # =================================================================
    def _validate(self):
        if getattr(self, "_restoring_builder_settings", False):
            return
        try:
            cap = int(
                self.salary_cap_var.get()
            )

            if not 1040 <= cap <= 2750:
                self.build_button.configure(
                    state="disabled"
                )
                return

        except (
            TypeError,
            ValueError,
        ):
            self.build_button.configure(
                state="disabled"
            )
            return

        try:
            min_salary = int(
                self.min_salary_var.get()
            )

            if not 40 <= min_salary <= 104:
                self.build_button.configure(
                    state="disabled"
                )
                return

        except (
            TypeError,
            ValueError,
        ):
            self.build_button.configure(
                state="disabled"
            )
            return

        self.build_button.configure(
            state="normal"
        )

    # =================================================================
    # FILTER CONFIG
    # =================================================================
    def get_filter_config(self):
        owned_only = (
            self.owned_var.get()
            == "owned_only"
        )

        selected_levels = [
            label
            for label, var
            in self.level_vars.items()
            if var.get()
        ]

        selected_types = [
            label
            for label, var
            in self.type_vars.items()
            if var.get()
        ]

        try:
            start_year = int(
                self.start_year_var.get()
            )
        except (
            TypeError,
            ValueError,
        ):
            start_year = 1873

        try:
            end_year = int(
                self.end_year_var.get()
            )
        except (
            TypeError,
            ValueError,
        ):
            end_year = 2026

        return {
            "owned_only": owned_only,
            "card_levels": selected_levels,
            **self.card_value_limits.config(),
            "card_types": selected_types,
            "start_year": start_year,
            "end_year": end_year,
        }

    # =================================================================
    # CAP CONFIG
    # =================================================================
    def get_cap_config(self):
        two_way_value_text = (
            self.two_way_value_var
            .get()
            .replace("%", "")
            .strip()
        )

        minimum_ls_text = (
            self.minimum_ls_hitters_var
            .get()
            .strip()
        )

        if minimum_ls_text == "Doesn't Matter":
            minimum_ls_hitters = 0
        else:
            minimum_ls_hitters = self._safe_int(
                minimum_ls_text,
                0,
            )

        minimum_left_text = (
            self.minimum_left_pitchers_var
            .get()
            .strip()
        )

        if minimum_left_text == "Doesn't Matter":
            minimum_left_pitchers = 0
        else:
            minimum_left_pitchers = self._safe_int(
                minimum_left_text,
                0,
            )

        return {
            "salary_cap": self._safe_int(
                self.salary_cap_var.get(),
                1500,
            ),
            "min_salary": self._safe_int(
                self.min_salary_var.get(),
                40,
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
            "strictness": (
                self.strictness_var.get()
            ),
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
            "variant_limit": self._safe_int(
                self.variant_limit_var.get(),
                26,
            ),
            "max_listed_catchers": (
                self._safe_int(
                    self.max_listed_catchers_var.get(),
                    2,
                )
            ),
            "max_listed_infielders": (
                self._safe_int(
                    self.max_listed_infielders_var.get(),
                    7,
                )
            ),
            "max_listed_outfielders": (
                self._safe_int(
                    self.max_listed_outfielders_var.get(),
                    5,
                )
            ),
            "max_listed_dh": self._safe_int(
                self.max_listed_dh_var.get(),
                1,
            ),
            "two_way_value_percent": (
                self._safe_int(
                    two_way_value_text,
                    0,
                )
            ),
            "minimum_ls_hitters": (
                minimum_ls_hitters
            ),
            "minimum_left_pitchers": (
                minimum_left_pitchers
            ),
            "force_include_card_ids": (
                self._get_force_include_ids()
            ),
            "force_exclude_card_ids": (
                self._get_force_exclude_ids()
            ),
        }

    # =================================================================
    # BUILD BUTTON CALLBACK
    # =================================================================
    def _on_build_cap_pressed(self):
        override_error = (
            self._validate_override_selections()
        )

        if override_error:
            from tkinter import messagebox
            messagebox.showerror("Cap Roster Error", override_error, parent=self)
            return

        filter_cfg = self.get_filter_config()
        cap_cfg = self.get_cap_config()

        from app.backend.roster_cap import (
            CapRosterConfig,
            build_cap_roster,
        )

        from app.backend.cap_roster_formatter import (
            format_cap_roster_for_ui,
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
            strictness=(
                cap_cfg["strictness"].lower()
            ),
            min_control=cap_cfg["min_control"],
            variant_limit=cap_cfg["variant_limit"],
            max_listed_catchers=cap_cfg[
                "max_listed_catchers"
            ],
            max_listed_infielders=cap_cfg[
                "max_listed_infielders"
            ],
            max_listed_outfielders=cap_cfg[
                "max_listed_outfielders"
            ],
            max_listed_dh=cap_cfg[
                "max_listed_dh"
            ],
            two_way_value_percent=cap_cfg[
                "two_way_value_percent"
            ],
            minimum_ls_hitters=cap_cfg[
                "minimum_ls_hitters"
            ],
            minimum_left_pitchers=cap_cfg[
                "minimum_left_pitchers"
            ],
            force_include_card_ids=cap_cfg[
                "force_include_card_ids"
            ],
            force_exclude_card_ids=cap_cfg[
                "force_exclude_card_ids"
            ],
        )

        pool = self.controller.scored_df

        if pool is None:
            print(
                "ERROR: No scored_df loaded."
            )
            return

        from app.backend.regular_roster_backend import (
            apply_ui_filters,
        )

        try:
            filtered = apply_ui_filters(
                pool,
                filter_cfg,
                force_include_card_ids=cfg.force_include_card_ids,
            )
            roster_df, summary = (
                build_cap_roster(
                    filtered,
                    cfg,
                )
            )
            validate_roster_card_values(roster_df, filter_cfg)

        except Exception as exc:
            from tkinter import messagebox
            messagebox.showerror("Cap Roster Error", str(exc))
            return

        ui_df = format_cap_roster_for_ui(
            roster_df
        )

        results_frame = (
            self.controller.get_frame(
                "CapRosterResultsFrame"
            )
        )

        results_frame.display_results(
            ui_df,
            summary,
        )

        self.controller.show_cap_roster_results()