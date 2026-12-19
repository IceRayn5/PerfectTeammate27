import customtkinter as ctk
from app.ui.ui_card_value_limits import CardValueLimits
from app.ui.ui_builder_settings import BuilderSettingsMixin
from tkinter import messagebox
from typing import Dict, Any, List, Optional

from app.backend.import_lookup import (
    load_import_data,
    search_card_choices,
    get_card_search_display,
)

# Optional pandas import – not strictly required here, but kept for future use
try:
    import pandas as pd  # noqa: F401
except ImportError:  # pragma: no cover
    pd = None  # type: ignore


# ---------------------------------------------------------------------------
#  HELPER: CARD VALUE STYLING
# ---------------------------------------------------------------------------

def get_card_value_style(card_value: int) -> Dict[str, Any]:
    """
    Returns styling options (text_color, font tuple) based on the card value.
    Used to color the entire row in the results tables.
    """
    base_font = ("Segoe UI", 14)
    bold_font = ("Segoe UI", 14, "bold")
    bold_italic_font = ("Segoe UI", 14, "bold", "italic")

    if card_value >= 100:
        return {"text_color": "#b27bff", "font": bold_italic_font}
    elif 90 <= card_value <= 99:
        return {"text_color": "#389ECC", "font": base_font}
    elif 80 <= card_value <= 89:
        return {"text_color": "#BEBA28", "font": base_font}
    elif 70 <= card_value <= 79:
        return {"text_color": "#A6A6A6", "font": base_font}
    elif 60 <= card_value <= 69:
        return {"text_color": "#A8733E", "font": base_font}
    elif 40 <= card_value <= 59:
        return {"text_color": "#808080", "font": base_font}
    else:
        return {"text_color": None, "font": base_font}


# ---------------------------------------------------------------------------
#  REGULAR ROSTER BUILDER FRAME
# ---------------------------------------------------------------------------

class RegularRosterBuilderFrame(BuilderSettingsMixin, ctk.CTkFrame):
    """
    Screen where the user sets filters and roster configuration
    before building a regular roster.
    """

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        # ---------------------------------------------------------------
        # ROSTER OVERRIDE STATE
        # ---------------------------------------------------------------

        self.force_include_ids: List[Optional[object]] = [None, None, None]
        self.force_exclude_ids: List[Optional[object]] = [None, None, None]

        self.force_include_search_vars: List[ctk.StringVar] = []
        self.force_exclude_search_vars: List[ctk.StringVar] = []

        self.force_include_combos: List[ctk.CTkComboBox] = []
        self.force_exclude_combos: List[ctk.CTkComboBox] = []

        # ------ GRID LAYOUT ------
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)
        self.grid_columnconfigure(0, weight=1)

        # ------ HEADER ------
        header_frame = ctk.CTkFrame(self)
        header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 10))
        header_frame.grid_columnconfigure(0, weight=1)
        header_frame.grid_columnconfigure(1, weight=0)

        title_label = ctk.CTkLabel(
            header_frame,
            text="Regular Roster Builder",
            font=("Segoe UI", 24, "bold"),
        )
        title_label.grid(row=0, column=0, sticky="w")

        profile_name = "Unknown"
        if hasattr(self.controller, "get_active_profile_name"):
            try:
                profile_name = self.controller.get_active_profile_name() or "Unknown"
            except Exception:
                profile_name = "Unknown"

        self.profile_label = ctk.CTkLabel(
            header_frame,
            text=f"Profile: {profile_name}",
            font=("Segoe UI", 14),
        )
        self.profile_label.grid(row=1, column=0, sticky="w", pady=(5, 0))

        main_menu_btn = ctk.CTkButton(
            header_frame,
            text="Return to Main Menu",
            width=150,
            command=self._on_return_to_main_menu,
        )
        main_menu_btn.grid(
            row=0,
            column=1,
            rowspan=2,
            sticky="e",
            padx=(10, 0),
        )

        # ------ FILTER + CONFIG AREA ------
        body_frame = ctk.CTkScrollableFrame(self, orientation="vertical")
        body_frame.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=20,
            pady=(10, 10),
        )

        body_frame.grid_columnconfigure(0, weight=1)
        body_frame.grid_columnconfigure(1, weight=1)
        body_frame.grid_columnconfigure(2, weight=1)
        body_frame.grid_columnconfigure(3, weight=1)
        body_frame.grid_rowconfigure(0, weight=1)

        # --- Column 1: Owned + Roster Overrides ---
        owned_frame = ctk.CTkFrame(body_frame)
        owned_frame.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=(10, 10),
            pady=10,
        )
        owned_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            owned_frame,
            text="Owned",
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(5, 5))

        self.owned_var = ctk.StringVar(value="owned_only")

        owned_only_rb = ctk.CTkRadioButton(
            owned_frame,
            text="Owned Only",
            variable=self.owned_var,
            value="owned_only",
            command=self._on_filter_changed,
        )
        owned_only_rb.grid(row=1, column=0, sticky="w", pady=2)

        all_cards_rb = ctk.CTkRadioButton(
            owned_frame,
            text="All Cards",
            variable=self.owned_var,
            value="all_cards",
            command=self._on_filter_changed,
        )
        all_cards_rb.grid(row=2, column=0, sticky="w", pady=2)

        # ---------------------------------------------------------------
        # ROSTER OVERRIDES
        # ---------------------------------------------------------------
        overrides_frame = ctk.CTkFrame(owned_frame)
        overrides_frame.grid(
            row=3,
            column=0,
            sticky="ew",
            pady=(18, 5),
        )
        overrides_frame.grid_columnconfigure(0, weight=1)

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
        include_container.grid_columnconfigure(0, weight=1)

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
        exclude_container.grid_columnconfigure(0, weight=1)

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

        # --- Column 2: Card Level ---
        levels_frame = ctk.CTkFrame(body_frame)
        levels_frame.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=(10, 10),
            pady=10,
        )
        levels_frame.grid_rowconfigure(1, weight=1)
        levels_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            levels_frame,
            text="Card Level",
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(5, 5))

        self.levels_scroll = ctk.CTkScrollableFrame(
            levels_frame,
            height=350,
        )
        self.levels_scroll.grid(row=1, column=0, sticky="nsew")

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

        self.level_vars: Dict[str, ctk.BooleanVar] = {}

        for i, label in enumerate(self.card_level_options):
            var = ctk.BooleanVar(value=True)
            cb = ctk.CTkCheckBox(
                self.levels_scroll,
                text=label,
                variable=var,
                command=self._on_filter_changed,
            )
            cb.grid(row=i, column=0, sticky="w", pady=2, padx=2)
            self.level_vars[label] = var

        levels_btn_frame = ctk.CTkFrame(levels_frame)
        levels_btn_frame.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=(5, 5),
        )
        levels_btn_frame.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            levels_btn_frame,
            text="Select All Levels",
            command=self._select_all_levels,
            height=28,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))

        ctk.CTkButton(
            levels_btn_frame,
            text="Clear All Levels",
            command=self._clear_all_levels,
            height=28,
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        self.card_value_limits = CardValueLimits(
            levels_frame, self.levels_scroll, levels_btn_frame, on_change=self._on_filter_changed,
        )
        self.card_value_limits.grid(row=3, column=0, sticky="ew", pady=(4, 5))

        # --- Column 3: Card Type ---
        types_frame = ctk.CTkFrame(body_frame)
        types_frame.grid(
            row=0,
            column=2,
            sticky="nsew",
            padx=(10, 10),
            pady=10,
        )
        types_frame.grid_rowconfigure(1, weight=1)
        types_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            types_frame,
            text="Card Type",
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(5, 5))

        self.types_scroll = ctk.CTkScrollableFrame(
            types_frame,
            height=350,
        )
        self.types_scroll.grid(row=1, column=0, sticky="nsew")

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
            "(J) Veteran Presence",
        ]

        self.type_vars: Dict[str, ctk.BooleanVar] = {}

        for i, label in enumerate(self.card_type_options):
            var = ctk.BooleanVar(value=True)
            cb = ctk.CTkCheckBox(
                self.types_scroll,
                text=label,
                variable=var,
                command=self._on_filter_changed,
            )
            cb.grid(row=i, column=0, sticky="w", pady=2, padx=2)
            self.type_vars[label] = var

        types_btn_frame = ctk.CTkFrame(types_frame)
        types_btn_frame.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=(5, 5),
        )
        types_btn_frame.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            types_btn_frame,
            text="Select All Types",
            command=self._select_all_types,
            height=28,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))

        ctk.CTkButton(
            types_btn_frame,
            text="Clear All Types",
            command=self._clear_all_types,
            height=28,
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        # --- Column 4: Year Range & Config ---
        right_frame = ctk.CTkFrame(body_frame)
        right_frame.grid(
            row=0,
            column=3,
            sticky="nsew",
            padx=(10, 10),
            pady=10,
        )
        right_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            right_frame,
            text="Year Range",
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(5, 5))

        yr_frame = ctk.CTkFrame(right_frame)
        yr_frame.grid(row=1, column=0, sticky="ew")
        yr_frame.grid_columnconfigure((0, 1), weight=1)

        self.start_year_var = ctk.StringVar(value="1873")
        self.end_year_var = ctk.StringVar(value="2026")

        ctk.CTkLabel(
            yr_frame,
            text="Start Year:",
        ).grid(row=0, column=0, sticky="w")

        start_entry = ctk.CTkEntry(
            yr_frame,
            textvariable=self.start_year_var,
            width=80,
        )
        start_entry.grid(row=0, column=1, sticky="w", pady=2)
        start_entry.bind(
            "<FocusOut>",
            lambda e: self._on_filter_changed(),
        )
        start_entry.bind(
            "<Return>",
            lambda e: self._on_filter_changed(),
        )

        ctk.CTkLabel(
            yr_frame,
            text="End Year:",
        ).grid(row=1, column=0, sticky="w")

        end_entry = ctk.CTkEntry(
            yr_frame,
            textvariable=self.end_year_var,
            width=80,
        )
        end_entry.grid(row=1, column=1, sticky="w", pady=2)
        end_entry.bind(
            "<FocusOut>",
            lambda e: self._on_filter_changed(),
        )
        end_entry.bind(
            "<Return>",
            lambda e: self._on_filter_changed(),
        )

        ctk.CTkLabel(
            right_frame,
            text="Valid years: 1873 through 2026.",
            font=("Segoe UI", 11),
        ).grid(row=2, column=0, sticky="w", pady=(2, 8))

        ctk.CTkButton(
            right_frame,
            text="Reset Years",
            height=28,
            command=self._reset_years,
        ).grid(row=3, column=0, sticky="w", pady=(0, 10))

        cfg_frame = ctk.CTkFrame(right_frame)
        cfg_frame.grid(
            row=4,
            column=0,
            sticky="nsew",
            pady=(10, 5),
        )
        cfg_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            cfg_frame,
            text="Roster Settings",
            font=("Segoe UI", 16, "bold"),
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(5, 10),
        )

        ctk.CTkLabel(
            cfg_frame,
            text="# of Pitchers:",
        ).grid(row=1, column=0, sticky="w")

        self.num_pitchers_var = ctk.StringVar(value="12")

        ctk.CTkEntry(
            cfg_frame,
            textvariable=self.num_pitchers_var,
            width=60,
        ).grid(row=1, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Min SP:",
        ).grid(row=2, column=0, sticky="w")

        self.min_sp_var = ctk.StringVar(value="5")

        ctk.CTkEntry(
            cfg_frame,
            textvariable=self.min_sp_var,
            width=60,
        ).grid(row=2, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Min Pitcher Control:",
        ).grid(row=3, column=0, sticky="w")

        self.min_control_var = ctk.StringVar(value="55")

        ctk.CTkEntry(
            cfg_frame,
            textvariable=self.min_control_var,
            width=60,
        ).grid(row=3, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Designated Hitter:",
        ).grid(row=4, column=0, sticky="w", pady=(8, 2))

        self.dh_var = ctk.StringVar(value="yes")

        dh_frame = ctk.CTkFrame(cfg_frame)
        dh_frame.grid(row=4, column=1, sticky="w")

        ctk.CTkRadioButton(
            dh_frame,
            text="Yes",
            variable=self.dh_var,
            value="yes",
        ).grid(row=0, column=0, padx=(0, 8))

        ctk.CTkRadioButton(
            dh_frame,
            text="No",
            variable=self.dh_var,
            value="no",
        ).grid(row=0, column=1)

        ctk.CTkLabel(
            cfg_frame,
            text="Variant Limit:",
        ).grid(row=5, column=0, sticky="w", pady=(8, 2))

        self.variant_limit_var = ctk.StringVar(value="26")

        ctk.CTkEntry(
            cfg_frame,
            textvariable=self.variant_limit_var,
            width=60,
        ).grid(row=5, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Listed Position Maximums",
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=6,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(12, 2),
        )

        ctk.CTkLabel(
            cfg_frame,
            text=(
                "Maximums only; the builder may take fewer.\n"
                "Counts are based on primary/listed position."
            ),
            font=("Segoe UI", 11),
            wraplength=260,
            justify="left",
        ).grid(
            row=7,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(0, 6),
        )

        self.max_listed_catchers_var = ctk.StringVar(value="2")
        self.max_listed_infielders_var = ctk.StringVar(value="7")
        self.max_listed_outfielders_var = ctk.StringVar(value="5")
        self.max_listed_dh_var = ctk.StringVar(value="1")
        self.two_way_value_var = ctk.StringVar(value="0%")
        self.minimum_ls_hitters_var = ctk.StringVar(value="Doesn't Matter")
        self.minimum_left_pitchers_var = ctk.StringVar(value="Doesn't Matter")

        ctk.CTkLabel(
            cfg_frame,
            text="Max Listed C:",
        ).grid(row=8, column=0, sticky="w")

        ctk.CTkOptionMenu(
            cfg_frame,
            variable=self.max_listed_catchers_var,
            values=["2", "3", "4", "5"],
            width=80,
        ).grid(row=8, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Max Listed IF:",
        ).grid(row=9, column=0, sticky="w")

        ctk.CTkOptionMenu(
            cfg_frame,
            variable=self.max_listed_infielders_var,
            values=["4", "5", "6", "7", "8", "9"],
            width=80,
        ).grid(row=9, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Max Listed OF:",
        ).grid(row=10, column=0, sticky="w")

        ctk.CTkOptionMenu(
            cfg_frame,
            variable=self.max_listed_outfielders_var,
            values=["3", "4", "5", "6", "7"],
            width=80,
        ).grid(row=10, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Max Listed DH:",
        ).grid(row=11, column=0, sticky="w")

        ctk.CTkOptionMenu(
            cfg_frame,
            variable=self.max_listed_dh_var,
            values=["0", "1", "2", "3"],
            width=80,
        ).grid(row=11, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Two-Way Value",
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=12,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(14, 2),
        )

        ctk.CTkLabel(
            cfg_frame,
            text="How much should two-way value matter?",
            font=("Segoe UI", 11),
            wraplength=260,
            justify="left",
        ).grid(
            row=13,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(0, 6),
        )

        ctk.CTkLabel(
            cfg_frame,
            text="Two-Way Value:",
        ).grid(row=14, column=0, sticky="w")

        ctk.CTkOptionMenu(
            cfg_frame,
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
        ).grid(row=14, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Handedness",
            font=("Segoe UI", 14, "bold"),
        ).grid(
            row=15,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(14, 2),
        )

        ctk.CTkLabel(
            cfg_frame,
            text=(
                "Minimum number of left-handed or switch hitters.\n"
                "Doesn't Matter keeps the best available roster."
            ),
            font=("Segoe UI", 11),
            wraplength=260,
            justify="left",
        ).grid(
            row=16,
            column=0,
            columnspan=2,
            sticky="w",
            pady=(0, 6),
        )

        ctk.CTkLabel(
            cfg_frame,
            text="Minimum L/S Hitters:",
        ).grid(row=17, column=0, sticky="w")

        ctk.CTkOptionMenu(
            cfg_frame,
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
            width=130,
        ).grid(row=17, column=1, sticky="w", pady=2)

        ctk.CTkLabel(
            cfg_frame,
            text="Minimum Left-Handed Pitchers:",
        ).grid(row=18, column=0, sticky="w")

        ctk.CTkOptionMenu(
            cfg_frame,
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
            width=130,
        ).grid(row=18, column=1, sticky="w", pady=2)

        # ------ FOOTER ------
        footer_frame = ctk.CTkFrame(self)
        footer_frame.grid(
            row=2,
            column=0,
            sticky="ew",
            padx=20,
            pady=(5, 20),
        )
        footer_frame.grid_columnconfigure(0, weight=1)
        footer_frame.grid_columnconfigure(1, weight=0)

        self.match_label = ctk.CTkLabel(
            footer_frame,
            text="Matching Players: unknown",
            font=("Segoe UI", 13),
        )
        self.match_label.grid(row=0, column=0, sticky="w")

        self.build_button = ctk.CTkButton(
            footer_frame,
            text="Build Roster",
            width=180,
            height=40,
            font=("Segoe UI", 16, "bold"),
            command=self._on_build_roster,
        )
        self.build_button.grid(row=0, column=1, sticky="e")

        self.bind("<Return>", self._on_enter_key)
        self.bind("<Escape>", self._on_escape_key)

        self._update_match_count()
        self._init_builder_settings(header_frame, "Regular")

    # ------------------------------------------------------------------
    #  OVERRIDE UI BUILDING
    # ------------------------------------------------------------------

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
        slot_frame.grid_columnconfigure(0, weight=1)

        search_var = ctk.StringVar()

        if mode == "include":
            self.force_include_search_vars.append(search_var)
        else:
            self.force_exclude_search_vars.append(search_var)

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
            command=lambda display, slot_index=index, slot_mode=mode:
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
            command=lambda slot_index=index, slot_mode=mode:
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
            self.force_include_combos.append(combo)
        else:
            self.force_exclude_combos.append(combo)

        search_entry.bind(
            "<KeyRelease>",
            lambda event, slot_index=index, slot_mode=mode:
            self._update_override_dropdown(
                slot_mode,
                slot_index,
            ),
        )

    # ------------------------------------------------------------------
    #  OVERRIDE SEARCH / SELECTION
    # ------------------------------------------------------------------

    def _get_override_search_var(
        self,
        mode: str,
        index: int,
    ) -> ctk.StringVar:
        if mode == "include":
            return self.force_include_search_vars[index]
        return self.force_exclude_search_vars[index]

    def _get_override_combo(
        self,
        mode: str,
        index: int,
    ) -> ctk.CTkComboBox:
        if mode == "include":
            return self.force_include_combos[index]
        return self.force_exclude_combos[index]

    def _update_override_dropdown(
        self,
        mode: str,
        index: int,
    ):
        search_var = self._get_override_search_var(mode, index)
        combo = self._get_override_combo(mode, index)

        term = search_var.get().strip().casefold()

        if mode == "include":
            self.force_include_ids[index] = None
        else:
            self.force_exclude_ids[index] = None

        if not term:
            combo.configure(values=[""])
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

        combo.configure(values=results)
        combo.set(results[0])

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
        card_id = self._extract_card_id(display)

        if not card_id:
            return

        if mode == "include":
            self.force_include_ids[index] = card_id
        else:
            self.force_exclude_ids[index] = card_id

    def _clear_override_slot(
        self,
        mode: str,
        index: int,
    ):
        search_var = self._get_override_search_var(mode, index)
        combo = self._get_override_combo(mode, index)

        search_var.set("")
        combo.configure(values=[""])
        combo.set("")

        if mode == "include":
            self.force_include_ids[index] = None
        else:
            self.force_exclude_ids[index] = None

    def _clear_all_overrides(self):
        for index in range(3):
            self._clear_override_slot("include", index)
            self._clear_override_slot("exclude", index)

    def _get_force_include_ids(self) -> List[str]:
        return [
            str(card_id)
            for card_id in self.force_include_ids
            if card_id is not None
        ]

    def _get_force_exclude_ids(self) -> List[str]:
        return [
            str(card_id)
            for card_id in self.force_exclude_ids
            if card_id is not None
        ]

    def _validate_override_selections(self) -> Optional[str]:
        include_ids = self._get_force_include_ids()
        exclude_ids = self._get_force_exclude_ids()

        if len(include_ids) != len(set(include_ids)):
            return (
                "The same card is selected more than once "
                "under Force Include."
            )

        if len(exclude_ids) != len(set(exclude_ids)):
            return (
                "The same card is selected more than once "
                "under Force Exclude."
            )

        overlap = set(include_ids) & set(exclude_ids)

        if overlap:
            return (
                "A card cannot be both Force Include "
                "and Force Exclude."
            )

        return self.unresolved_include_error()

    # ------------------------------------------------------------------
    #  EVENT HANDLERS
    # ------------------------------------------------------------------

    def _on_return_to_main_menu(self):
        if hasattr(self.controller, "show_frame"):
            self.controller.show_frame("DashboardFrame")

    def _on_enter_key(self, event):
        self._on_build_roster()

    def _on_escape_key(self, event):
        pass

    def _select_all_levels(self):
        for var in self.level_vars.values():
            var.set(True)
        self._on_filter_changed()

    def _clear_all_levels(self):
        for var in self.level_vars.values():
            var.set(False)
        self._on_filter_changed()

    def _select_all_types(self):
        for var in self.type_vars.values():
            var.set(True)
        self._on_filter_changed()

    def _clear_all_types(self):
        for var in self.type_vars.values():
            var.set(False)
        self._on_filter_changed()

    def _reset_years(self):
        self.start_year_var.set("1873")
        self.end_year_var.set("2026")
        self._on_filter_changed()

    def _on_filter_changed(self):
        if not getattr(self, "_restoring_builder_settings", False):
            self._update_match_count()

    # ------------------------------------------------------------------
    #  CONFIG BUILDERS
    # ------------------------------------------------------------------

    def get_filter_config(self) -> Dict[str, Any]:
        owned_only = self.owned_var.get() == "owned_only"

        selected_levels = [
            label
            for label, var in self.level_vars.items()
            if var.get()
        ]

        selected_types = [
            label
            for label, var in self.type_vars.items()
            if var.get()
        ]

        try:
            start_year = int(self.start_year_var.get())
        except ValueError:
            start_year = 1873

        try:
            end_year = int(self.end_year_var.get())
        except ValueError:
            end_year = 2026

        return {
            "owned_only": owned_only,
            "card_levels": selected_levels,
            **self.card_value_limits.config(),
            "card_types": selected_types,
            "start_year": start_year,
            "end_year": end_year,
        }

    def get_roster_config(self) -> Dict[str, Any]:
        def to_int(value: str, default: int) -> int:
            try:
                return int(value)
            except ValueError:
                return default

        two_way_value_text = (
            self.two_way_value_var.get()
            .replace("%", "")
            .strip()
        )

        minimum_ls_text = self.minimum_ls_hitters_var.get().strip()
        minimum_left_pitchers_text = (
            self.minimum_left_pitchers_var.get().strip()
        )

        if minimum_ls_text == "Doesn't Matter":
            minimum_ls_hitters = 0
        else:
            minimum_ls_hitters = to_int(minimum_ls_text, 0)

        if minimum_left_pitchers_text == "Doesn't Matter":
            minimum_left_pitchers = 0
        else:
            minimum_left_pitchers = to_int(
                minimum_left_pitchers_text,
                0,
            )

        return {
            "num_pitchers": to_int(
                self.num_pitchers_var.get(),
                12,
            ),
            "min_starting_pitchers": to_int(
                self.min_sp_var.get(),
                5,
            ),
            "min_pitcher_control": to_int(
                self.min_control_var.get(),
                55,
            ),
            "dh": self.dh_var.get() == "yes",
            "variant_limit": to_int(
                self.variant_limit_var.get(),
                26,
            ),
            "max_listed_catchers": to_int(
                self.max_listed_catchers_var.get(),
                2,
            ),
            "max_listed_infielders": to_int(
                self.max_listed_infielders_var.get(),
                7,
            ),
            "max_listed_outfielders": to_int(
                self.max_listed_outfielders_var.get(),
                5,
            ),
            "max_listed_dh": to_int(
                self.max_listed_dh_var.get(),
                1,
            ),
            "two_way_value_percent": to_int(
                two_way_value_text,
                0,
            ),
            "minimum_ls_hitters": minimum_ls_hitters,
            "minimum_left_pitchers": minimum_left_pitchers,
            "force_include_card_ids": self._get_force_include_ids(),
            "force_exclude_card_ids": self._get_force_exclude_ids(),
        }

    def _show_build_error(self, message: str):
        win = ctk.CTkToplevel(self)
        win.title("Roster Build Failed")
        win.transient(self.controller)
        win.grab_set()
        win.geometry("420x220")
        win.update_idletasks()

        ctk.CTkLabel(
            win,
            text=(
                "No roster could be created with the current settings.\n\n"
                f"{message}"
            ),
            font=("Segoe UI", 14),
            wraplength=360,
            justify="left",
            padx=20,
            pady=20,
        ).pack(fill="both", expand=True)

        ctk.CTkButton(
            win,
            text="OK",
            width=90,
            command=win.destroy,
        ).pack(pady=(0, 18))

        win.focus_force()
        win.lift()

    # ------------------------------------------------------------------
    #  MATCH COUNT / BUILD ROSTER
    # ------------------------------------------------------------------

    def _update_match_count(self):
        cfg = self.get_filter_config()

        if hasattr(self.controller, "count_matching_players"):
            try:
                count = self.controller.count_matching_players(cfg)
                self.match_label.configure(
                    text=f"Matching Players: {count}"
                )
                return
            except ValueError as exc:
                self.match_label.configure(text=f"Matching Players: {exc}")
                return
            except Exception:
                pass

        self.match_label.configure(
            text="Matching Players: (controller not wired)"
        )

    def _on_build_roster(self):
        override_error = self._validate_override_selections()

        if override_error:
            self._show_build_error(override_error)
            return

        filter_cfg = self.get_filter_config()
        roster_cfg = self.get_roster_config()

        if not hasattr(self.controller, "build_regular_roster"):
            self._show_build_error(
                "The regular roster builder is not connected "
                "to the controller."
            )
            return

        try:
            roster_df, alternates_df = (
                self.controller.build_regular_roster(
                    filter_cfg,
                    roster_cfg,
                )
            )
        except Exception as e:
            self._show_build_error(str(e))
            return

        if roster_df is None or roster_df.empty:
            self._show_build_error(
                "The builder returned no roster. Try loosening filters, "
                "lowering minimum pitcher control, changing card types, "
                "or increasing the available card pool."
            )
            return

        if hasattr(self.controller, "get_frame"):
            results_frame: Optional["RegularRosterResultsFrame"] = (
                self.controller.get_frame(
                    "RegularRosterResultsFrame"
                )
            )
        else:
            results_frame = None

        if results_frame is None:
            self._show_build_error(
                "The regular roster results screen could not be found."
            )
            return

        results_frame.display_roster(
            roster_df,
            alternates_df,
        )

        if hasattr(self.controller, "show_frame"):
            self.controller.show_frame(
                "RegularRosterResultsFrame"
            )
        else:
            self._show_build_error(
                "The app could not navigate to the regular "
                "roster results screen."
            )


# ---------------------------------------------------------------------------
#  REGULAR ROSTER RESULTS FRAME
# ---------------------------------------------------------------------------

class RegularRosterResultsFrame(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent)

        self.controller = controller
        self._current_roster_df = None
        self._current_alternates_df = None

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self)
        header.grid(
            row=0,
            column=0,
            sticky="ew",
            padx=20,
            pady=(20, 5),
        )
        header.grid_columnconfigure(0, weight=1)
        header.grid_columnconfigure(1, weight=0)

        title = ctk.CTkLabel(
            header,
            text="Regular Roster Results",
            font=("Segoe UI", 28, "bold"),
        )
        title.grid(row=0, column=0, sticky="w")

        btn_main = ctk.CTkButton(
            header,
            text="Return to Main Menu",
            command=self._on_return_to_main_menu,
        )
        btn_main.grid(row=0, column=1, sticky="e")

        summary_frame = ctk.CTkFrame(self)
        summary_frame.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=20,
            pady=(0, 5),
        )
        summary_frame.grid_columnconfigure(0, weight=1)

        self.summary_label = ctk.CTkLabel(
            summary_frame,
            text="Roster size: 0 | Alternates: 0",
            font=("Segoe UI", 13),
        )
        self.summary_label.grid(row=0, column=0, sticky="w")

        tab_container = ctk.CTkFrame(self)
        tab_container.grid(
            row=2,
            column=0,
            sticky="nsew",
            padx=20,
            pady=(5, 10),
        )
        tab_container.grid_rowconfigure(0, weight=1)
        tab_container.grid_columnconfigure(0, weight=1)

        self.tabview = ctk.CTkTabview(tab_container)
        self.tabview.grid(row=0, column=0, sticky="nsew")

        self.tab_roster = self.tabview.add("26-Man Roster")
        self.tab_alts = self.tabview.add("Alternates")

        for tab in (self.tab_roster, self.tab_alts):
            tab.grid_rowconfigure(0, weight=1)
            tab.grid_columnconfigure(0, weight=1)

        self.roster_scroll = ctk.CTkScrollableFrame(
            self.tab_roster
        )
        self.roster_scroll.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=0,
            pady=0,
        )

        self.alternates_scroll = ctk.CTkScrollableFrame(
            self.tab_alts
        )
        self.alternates_scroll.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=0,
            pady=0,
        )

        footer = ctk.CTkFrame(self)
        footer.grid(
            row=3,
            column=0,
            sticky="ew",
            padx=20,
            pady=(5, 20),
        )
        footer.grid_columnconfigure(0, weight=1)
        footer.grid_columnconfigure(1, weight=0)
        footer.grid_columnconfigure(2, weight=0)

        self.team_score_label = ctk.CTkLabel(
            footer,
            text=(
                "Team Score: (not wired yet) | "
                "Positional Balance: (not wired yet)"
            ),
            font=("Segoe UI", 11),
        )
        self.team_score_label.grid(row=0, column=0, sticky="w")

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

        self.builder_button = ctk.CTkButton(
            footer,
            text="Return to Roster Builder",
            width=180,
            command=self._on_return_to_roster_builder,
        )
        self.builder_button.grid(
            row=0,
            column=2,
            sticky="e",
        )

    def display_roster(
        self,
        roster_df,
        alternates_df,
    ):
        self._current_roster_df = roster_df
        self._current_alternates_df = alternates_df

        for widget in self.roster_scroll.winfo_children():
            widget.destroy()

        for widget in self.alternates_scroll.winfo_children():
            widget.destroy()

        columns = [
            "Position",
            "Last Name",
            "First Name",
            "Card Value",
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

        self._build_table_header(
            self.alternates_scroll,
            [
                column
                for column in columns
                if column != "Starting Lineup"
            ],
        )

        self._populate_table(
            self.roster_scroll,
            roster_df,
            show_starting=True,
        )

        self._populate_table(
            self.alternates_scroll,
            alternates_df,
            show_starting=False,
        )

        roster_count = (
            len(roster_df)
            if roster_df is not None
            else 0
        )

        alt_count = (
            len(alternates_df)
            if alternates_df is not None
            else 0
        )

        self.summary_label.configure(
            text=(
                f"Roster size: {roster_count} | "
                f"Alternates: {alt_count}"
            )
        )

        self.export_button.configure(
            state="normal"
            if roster_count > 0
            else "disabled"
        )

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
            "Variant": 1,
            "Bats": 1,
            "Throws": 1,
            "Eligible Positions": 3,
            "Starting Lineup": 1,
        }

        center_cols = {
            "Card Value",
            "Variant",
            "Bats",
            "Throws",
            "Starting Lineup",
        }

        for col_index, col_name in enumerate(columns):
            parent.grid_columnconfigure(
                col_index,
                weight=col_weights.get(col_name, 1),
                uniform="data",
            )

            anchor = (
                "center"
                if col_name in center_cols
                else "w"
            )

            lbl = ctk.CTkLabel(
                parent,
                text=col_name,
                font=("Segoe UI", 14, "bold"),
                anchor=anchor,
            )
            lbl.grid(
                row=0,
                column=col_index,
                sticky="nsew",
                padx=6,
                pady=3,
            )

    @staticmethod
    def _get_variant_checkmark(row) -> str:
        level = row.get("Level", "None")

        if level is None:
            return ""

        level_text = str(level).strip()

        if level_text.casefold() in {
            "",
            "none",
            "nan",
        }:
            return ""

        return "✓"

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
            "Bats": "BatsDisplay",
            "Throws": "ThrowsDisplay",
            "Eligible Positions": "EligiblePositions",
            "Starting Lineup": "StartingLineup",
        }

        display_columns = [
            "Position",
            "Last Name",
            "First Name",
            "Card Value",
            "Variant",
            "Bats",
            "Throws",
            "Eligible Positions",
        ]

        if show_starting:
            display_columns.append("Starting Lineup")

        center_cols = {
            "Card Value",
            "Variant",
            "Bats",
            "Throws",
            "Starting Lineup",
        }

        for row_index, (_, row) in enumerate(
            df.iterrows(),
            start=1,
        ):
            try:
                card_val = int(
                    row.get("CardValue", 0)
                )
            except (TypeError, ValueError):
                card_val = 0

            row_style = get_card_value_style(card_val)

            for col_index, col_name in enumerate(
                display_columns
            ):
                if col_name == "Variant":
                    text = self._get_variant_checkmark(row)
                else:
                    df_col = col_map[col_name]
                    value = row.get(df_col, "")

                    if value is None:
                        value = ""

                    text = str(value)

                anchor = (
                    "center"
                    if col_name in center_cols
                    else "w"
                )

                lbl = ctk.CTkLabel(
                    parent,
                    text=text,
                    font=row_style.get(
                        "font",
                        ("Segoe UI", 14),
                    ),
                    text_color=row_style.get(
                        "text_color"
                    ),
                    anchor=anchor,
                )
                lbl.grid(
                    row=row_index,
                    column=col_index,
                    sticky="nsew",
                    padx=4,
                    pady=1,
                )

    def _on_return_to_main_menu(self):
        if hasattr(self.controller, "show_frame"):
            self.controller.show_frame(
                "DashboardFrame"
            )

    def _on_export(self):
        if hasattr(
            self.controller,
            "export_regular_roster",
        ):
            try:
                self.controller.export_regular_roster(
                    self._current_roster_df,
                    self._current_alternates_df,
                )
            except Exception as e:
                print("Error exporting roster:", e)
        else:
            print("Export not wired yet.")

    def _on_return_to_roster_builder(self):
        if hasattr(self.controller, "show_frame"):
            self.controller.show_frame(
                "RegularRosterBuilderFrame"
            )