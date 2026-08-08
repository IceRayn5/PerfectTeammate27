# app/ui/ui_slot_roster.py

import customtkinter as ctk
from tkinter import StringVar


class SlotRosterBuilderFrame(ctk.CTkFrame):
    """
    Input screen for the Slot Roster Builder.

    This screen is modeled after the Cap Roster Builder but uses
    exact card-tier slot counts instead of a salary cap.
    """

    def __init__(self, parent, controller):
        super().__init__(parent)

        self.controller = controller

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
            value="25"
        )
        self.rp_var = StringVar(
            value="25"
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
        # SLOT TOTAL STATUS
        # ============================================================
        status_frame = ctk.CTkFrame(
            slot_frame
        )
        status_frame.grid(
            row=5,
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
                "Add 26 more slots to enable "
                "the builder."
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
        slot_variables = [
            self.roster_size_var,
            self.perfect_slots_var,
            self.diamond_slots_var,
            self.gold_slots_var,
            self.silver_slots_var,
            self.bronze_slots_var,
            self.iron_slots_var,
        ]

        for variable in slot_variables:
            variable.trace_add(
                "write",
                lambda *_args: self._validate(),
            )

        self._validate()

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
    # SLOT INPUT VALIDATION
    # ================================================================
    def _validate(self):
        try:
            roster_size = int(
                self.roster_size_var.get()
            )
        except (TypeError, ValueError):
            roster_size = 0

        if not 15 <= roster_size <= 26:
            self.build_button.configure(
                state="disabled"
            )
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
                self.build_button.configure(
                    state="disabled"
                )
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
                self.build_button.configure(
                    state="disabled"
                )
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
                self.build_button.configure(
                    state="disabled"
                )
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
            self.build_button.configure(
                state="disabled"
            )
            self.slot_status_label.configure(
                text=(
                    f"Add {difference} more "
                    f"{'slot' if difference == 1 else 'slots'} "
                    "to enable the builder."
                )
            )
            return

        if difference < 0:
            overage = abs(difference)

            self.build_button.configure(
                state="disabled"
            )
            self.slot_status_label.configure(
                text=(
                    f"Remove {overage} "
                    f"{'slot' if overage == 1 else 'slots'} "
                    "to enable the builder."
                )
            )
            return

        self.build_button.configure(
            state="normal"
        )
        self.slot_status_label.configure(
            text=(
                "Slot requirements match the roster size. "
                "The roster can be built."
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

        filter_config = self.get_filter_config()
        slot_config = self.get_slot_config()

        try:
            self.controller.show_spinner(
                "Building Slot Roster..."
            )

            filtered_pool = apply_ui_filters(
                self.controller.scored_df,
                filter_config,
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
                pct_hitters=(
                    slot_config["role_percentages"]["lineup"]
                    / 100
                ),
                pct_sp=(
                    slot_config["role_percentages"]["sp"]
                    / 100
                ),
                pct_rp=(
                    slot_config["role_percentages"]["rp"]
                    / 100
                ),
                pct_bench=(
                    slot_config["role_percentages"]["bench"]
                    / 100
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
            )

            roster_df, summary = build_slot_roster(
                filtered_pool,
                config,
            )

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