# app/ui/ui_customize_modifiers.py

import csv
import re

import customtkinter as ctk
from tkinter import StringVar, filedialog
from app.backend import customization


# ------------------------------------------------------------
#  Custom Spinbox (0–5, step 0.25, no typing)
# ------------------------------------------------------------
class CTkModifierSpinbox(ctk.CTkFrame):
    def __init__(self, parent, initial=0.0, step=0.25, on_change=None, **kwargs):
        super().__init__(parent, **kwargs)

        self.step = step
        self.value = initial
        self.on_change = on_change   # callback to mark modifiers changed

        # Entry (display only)
        self.entry = ctk.CTkEntry(self, width=55, justify="center")
        self.entry.insert(0, f"{self.value:.2f}")
        self.entry.configure(state="readonly")
        self.entry.grid(row=0, column=0, rowspan=2, padx=(0, 2))

        # Up button
        self.btn_up = ctk.CTkButton(
            self, text="▲", width=26, height=18,
            command=self.increment
        )
        self.btn_up.grid(row=0, column=1)

        # Down button
        self.btn_down = ctk.CTkButton(
            self, text="▼", width=26, height=18,
            command=self.decrement
        )
        self.btn_down.grid(row=1, column=1)

    def increment(self):
        if self.value < 5:
            self.value = round(self.value + self.step, 2)
            self._update_display()

    def decrement(self):
        if self.value > 0:
            self.value = round(self.value - self.step, 2)
            self._update_display()

    def _update_display(self):
        self.entry.configure(state="normal")
        self.entry.delete(0, "end")
        self.entry.insert(0, f"{self.value:.2f}")
        self.entry.configure(state="readonly")

        # Notify parent screen that a modifier changed
        if self.on_change:
            self.on_change()

    def get(self):
        return float(self.value)

    def set(self, new_value):
        self.value = float(new_value)
        self._update_display()


# ------------------------------------------------------------
#  Modifier UI Main Frame
# ------------------------------------------------------------
class CustomizeModifiersFrame(ctk.CTkFrame):

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        # Track whether the user changed any modifier
        self.modifiers_changed = False
        self.weights_unsaved = False
        self._loaded_weights = None

        # GLOBAL STAT DEFINITIONS
        self.stats = {
            "Batting": [
                "Contact", "Gap", "Power", "Eye", "Avoid Ks", "BABIP"
            ],
            "Defense - Infield": [
                "Infield Range", "Infield Error", "Infield Arm", "DP",
                "Pos Rating 1B", "Pos Rating 2B", "Pos Rating 3B", "Pos Rating SS"
            ],
            "Defense - Outfield": [
                "OF Range", "OF Error", "OF Arm",
                "Pos Rating LF", "Pos Rating CF", "Pos Rating RF"
            ],
            "Defense - Catcher": [
                "CatcherAbil", "CatcherFrame", "Catcher Arm", "Pos Rating C"
            ],
            "Speed": [
                "Speed", "Steal Rate", "Stealing", "Baserunning"
            ],
            "Pitching": [
                "Stuff", "Movement", "Control", "pHR", "pBABIP",
                "Stamina", "Hold", "Velocity Value", "Arsenal Score"
            ],
        }

        self.positions = {
            "Batting": ["1B", "2B", "3B", "SS", "LF", "CF", "RF", "C", "DH"],
            "Defense - Infield": ["1B", "2B", "3B", "SS"],
            "Defense - Outfield": ["LF", "CF", "RF"],
            "Defense - Catcher": ["C"],
            "Speed": ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH"],
            "Pitching": ["SP", "RP", "CL"],
        }

        self.spinboxes = {}

        # --------------------------------------------------------
        # TOP BAR WITH PROFILE CONTROLS
        # --------------------------------------------------------
        top_bar = ctk.CTkFrame(self)
        top_bar.pack(fill="x", pady=(10, 5), padx=20)

        right_group = ctk.CTkFrame(top_bar)
        right_group.pack(side="right")

        ctk.CTkLabel(
            right_group,
            text="Profile:",
            font=("Segoe UI", 16)
        ).pack(side="left", padx=(0, 5))

        self.profile_var = StringVar()
        self.profile_dropdown = ctk.CTkOptionMenu(
            right_group,
            variable=self.profile_var,
            values=[],
            command=self.on_profile_selected
        )
        self.profile_dropdown.pack(side="left", padx=(0, 10))

        # Buttons
        self.btn_save = ctk.CTkButton(
            right_group, text="Save", width=80, command=self.save_profile
        )
        self.btn_save.pack(side="left", padx=4)

        self.btn_save_as = ctk.CTkButton(
            right_group, text="Save As", width=80, command=self.save_as_profile
        )
        self.btn_save_as.pack(side="left", padx=4)

        self.btn_delete = ctk.CTkButton(
            right_group, text="Delete", width=80, command=self.delete_profile
        )
        self.btn_delete.pack(side="left", padx=4)

        self.btn_duplicate = ctk.CTkButton(
            right_group, text="Duplicate", width=100, command=self.duplicate_profile
        )
        self.btn_duplicate.pack(side="left", padx=4)
        self.btn_rename = ctk.CTkButton(right_group, text="Rename", width=80, command=self.rename_profile)
        self.btn_rename.pack(side="left", padx=4)

        # --------------------------------------------------------
        # TAB SYSTEM
        # --------------------------------------------------------
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=20, pady=10)

        for section in self.stats.keys():
            frame = self.tabs.add(section)
            self._build_section_table(section, frame)

        # --------------------------------------------------------
        # BOTTOM BUTTONS
        # --------------------------------------------------------
        bottom = ctk.CTkFrame(self)
        bottom.pack(fill="x", pady=10, padx=20)

        self.btn_reset = ctk.CTkButton(
            bottom,
            text="Reset to Defaults",
            command=self.reset_defaults,
            width=160
        )
        self.btn_reset.pack(side="left", padx=(0, 8))

        self.btn_export_csv = ctk.CTkButton(
            bottom,
            text="Export All Profiles to CSV",
            command=self.export_profiles_to_csv,
            width=190
        )
        self.btn_export_csv.pack(side="left", padx=4)

        self.btn_import_csv = ctk.CTkButton(
            bottom,
            text="Import Profiles from CSV",
            command=self.import_profiles_from_csv,
            width=190
        )
        self.btn_import_csv.pack(side="left", padx=4)

        self.btn_return = ctk.CTkButton(
            bottom,
            text="Return to Menu",
            command=self._on_return_to_menu,
            width=160
        )
        self.btn_return.pack(side="right")

        # Load Default profile at startup
        self.refresh_profile_list(selected_name="Default")
        self.load_profile("Default")

    # ------------------------------------------------------------
    # MARK MODIFIERS CHANGED
    # ------------------------------------------------------------
    def _mark_changed(self):
        self.modifiers_changed = True
        self.controller.modifiers_dirty = True
        if self._loaded_weights is not None:
            self.weights_unsaved = self._collect_profile_data() != self._loaded_weights

    # ------------------------------------------------------------
    #  BUILD TABLE FOR EACH SECTION
    # ------------------------------------------------------------
    def _build_section_table(self, section, parent):
        stats = self.stats[section]
        positions = self.positions[section]

        container = ctk.CTkFrame(parent)
        container.pack(pady=10, padx=10, fill="both", expand=True)

        ctk.CTkLabel(container, text="", width=150).grid(row=0, column=0, padx=5)
        for col, pos in enumerate(positions, start=1):
            ctk.CTkLabel(
                container,
                text=pos,
                font=("Segoe UI", 15, "bold")
            ).grid(row=0, column=col, padx=5, pady=5)

        self.spinboxes[section] = {}

        for r, stat in enumerate(stats, start=1):
            ctk.CTkLabel(
                container,
                text=stat,
                font=("Segoe UI", 15)
            ).grid(row=r, column=0, sticky="w", padx=5, pady=4)

            self.spinboxes[section][stat] = {}

            for c, pos in enumerate(positions, start=1):
                sb = CTkModifierSpinbox(
                    container,
                    on_change=self._mark_changed
                )
                sb.grid(row=r, column=c, padx=5, pady=4)
                self.spinboxes[section][stat][pos] = sb

    # ------------------------------------------------------------
    # PROFILE LIST + BUTTON STATE
    # ------------------------------------------------------------
    def refresh_profile_list(self, selected_name=None):
        names = customization.list_profiles() or []
        if "Default" not in names:
            names.insert(0, "Default")

        self.profile_dropdown.configure(values=names)

        current = selected_name or self.profile_var.get()
        if not current or current not in names:
            current = "Default"

        self.profile_var.set(current)
        self._update_profile_buttons()

    def _update_profile_buttons(self):
        name = self.profile_var.get()
        if name == "Default":
            self.btn_delete.configure(state="disabled")
            self.btn_rename.configure(state="disabled")
        else:
            self.btn_delete.configure(state="normal")
            self.btn_rename.configure(state="normal")

    # ------------------------------------------------------------
    # APPLY PROFILE TO UI
    # ------------------------------------------------------------
    def _apply_profile_data(self, data):
        for section, stat_dict in data.items():
            if section not in self.spinboxes:
                continue

            for stat, pos_dict in stat_dict.items():
                if stat not in self.spinboxes[section]:
                    continue

                for pos, val in pos_dict.items():
                    if pos in self.spinboxes[section][stat]:
                        self.spinboxes[section][stat][pos].set(val)

    # ------------------------------------------------------------
    #  LOAD / SAVE / RESET
    # ------------------------------------------------------------
    def on_profile_selected(self, profile_name):
        self.load_profile(profile_name)

    def load_profile(self, profile_name, *, approved=False, reload_builders=True):
        outgoing = self.controller.active_profile_name
        if not approved and reload_builders and not self.controller.approve_profile_switch():
            self.profile_var.set(outgoing)
            self._update_profile_buttons()
            return False
        data = customization.load_profile(profile_name)
        self._loaded_weights = None
        self._apply_profile_data(customization.load_default_profile())
        self._apply_profile_data(data)
        self._loaded_weights = self._collect_profile_data()
        self.weights_unsaved = False
        self.profile_var.set(profile_name)
        self._update_profile_buttons()
        if reload_builders:
            self.controller.activate_profile(profile_name)
        else:
            self.controller.modifiers_dirty = True
        return True

    def _collect_profile_data(self):
        profile = {}
        for section, stat_map in self.spinboxes.items():
            profile[section] = {
                stat: {pos: sb.get() for pos, sb in pos_map.items()}
                for stat, pos_map in stat_map.items()
            }
        return profile

    def save_profile(self):
        name = self.profile_var.get().strip()

        if not name:
            self._show_message("Error", "No profile selected.")
            return

        if name == "Default":
            self._show_message(
                "Blocked",
                "The Default profile cannot be overwritten.\nUse Save As instead."
            )
            return

        data = self._collect_profile_data()
        customization.save_profile(name, data)
        self.refresh_profile_list(selected_name=name)
        self._loaded_weights = self._collect_profile_data()
        self.weights_unsaved = False
        self._show_message("Saved", f"Modifier weights for '{name}' saved. Roster settings were not changed.")
        self._mark_changed()

    def _create_named_profile(self, title, default_text):
        new_name = self._prompt_for_name(title, default_text=default_text)
        if not new_name:
            return
        if new_name in customization.list_profiles():
            self._show_message("Error", f"Profile '{new_name}' already exists.")
            return
        data = self._collect_profile_data()
        if not self.controller.approve_profile_switch():
            return
        customization.save_profile(new_name, data)
        self.refresh_profile_list(selected_name=new_name)
        self.load_profile(new_name, approved=True)
        self._show_message("Saved", f"'{new_name}' created with modifier weights only.\nRoster builders start with standard defaults.")

    def save_as_profile(self):
        self._create_named_profile("Save Weights As (New Roster Defaults)", self.profile_var.get().strip())

    def duplicate_profile(self):
        self._create_named_profile("Duplicate Weights As (New Roster Defaults)", self.profile_var.get().strip() + " Copy")

    def rename_profile(self):
        name = self.profile_var.get().strip()
        if name == "Default":
            return
        new_name = self._prompt_for_name("Rename Profile", default_text=name)
        if not new_name or new_name == name:
            return
        try:
            customization.rename_profile(name, new_name)
        except Exception as exc:
            self._show_message("Rename Error", str(exc))
            return
        self.refresh_profile_list(selected_name=new_name)
        self.controller.rename_active_profile(new_name)
        self._show_message("Renamed", f"'{new_name}' retains its saved roster setups.")

    def delete_profile(self):
        name = self.profile_var.get().strip()
        if name == "Default":
            return
        if not self._confirm("Delete Profile", f"Delete '{name}' and all its saved roster settings?\nUnsaved working settings will also be discarded."):
            return
        customization.delete_profile(name)
        self.refresh_profile_list(selected_name="Default")
        self.load_profile("Default", approved=True)
        self._show_message("Deleted", f"Profile '{name}' deleted.")
        self._mark_changed()

    def reset_defaults(self):
        defaults = customization.load_default_profile()
        self._apply_profile_data(defaults)
        self._show_message(
            "Reset",
            "Defaults loaded into UI.\nClick Save or Save As to apply them to a profile."
        )
        self._mark_changed()

    # ------------------------------------------------------------
    # PROFILE CSV IMPORT / EXPORT
    # ------------------------------------------------------------
    CSV_SCHEMA_VERSION = "1"

    @staticmethod
    def _csv_clean_token(value):
        """
        Convert display labels into stable, machine-friendly CSV tokens.

        Examples:
            "Defense - Infield" -> "DefenseInfield"
            "Avoid Ks" -> "AvoidKs"
            "1B" -> "1B"
        """
        text = str(value).strip()
        return re.sub(r"[^A-Za-z0-9]+", "", text)

    def _modifier_csv_columns(self):
        """
        Return modifier column definitions in one fixed, deterministic order.

        Each tuple is:
            (column_header, section, stat, position)

        Header format:
            Section_Position_Stat

        Examples:
            Batting_1B_Contact
            Speed_CF_Baserunning
            Pitching_SP_Control
        """
        columns = []

        for section, stats in self.stats.items():
            section_token = self._csv_clean_token(section)

            for position in self.positions[section]:
                position_token = self._csv_clean_token(position)

                for stat in stats:
                    stat_token = self._csv_clean_token(stat)

                    header = (
                        f"{section_token}_"
                        f"{position_token}_"
                        f"{stat_token}"
                    )

                    columns.append(
                        (
                            header,
                            section,
                            stat,
                            position,
                        )
                    )

        return columns

    def _all_profile_names_for_export(self):
        names = customization.list_profiles() or []

        cleaned = []
        seen = set()

        if "Default" not in seen:
            cleaned.append("Default")
            seen.add("Default")

        for name in names:
            name = str(name).strip()

            if not name or name in seen:
                continue

            cleaned.append(name)
            seen.add(name)

        return cleaned

    @staticmethod
    def _format_modifier_csv_value(value):
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            numeric = 0.0

        return f"{numeric:.2f}"

    def export_profiles_to_csv(self):
        """
        Export every modifier profile to one CSV.

        One row = one complete profile.
        No profile is deleted or modified by export.
        """
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Export Modifier Profiles",
            defaultextension=".csv",
            filetypes=[
                ("CSV Files", "*.csv"),
                ("All Files", "*.*"),
            ],
            initialfile="Perfect_Teammate_Modifier_Profiles.csv",
        )

        if not path:
            return

        modifier_columns = self._modifier_csv_columns()

        fieldnames = [
            "SchemaVersion",
            "ProfileName",
        ] + [
            header
            for header, _section, _stat, _position
            in modifier_columns
        ]

        profile_names = self._all_profile_names_for_export()

        rows = []

        for profile_name in profile_names:
            profile_data = customization.load_profile(
                profile_name
            )

            row = {
                "SchemaVersion": self.CSV_SCHEMA_VERSION,
                "ProfileName": profile_name,
            }

            for (
                header,
                section,
                stat,
                position,
            ) in modifier_columns:
                try:
                    value = profile_data[
                        section
                    ][stat][position]
                except (
                    KeyError,
                    TypeError,
                ):
                    raise ValueError(
                        f"Profile '{profile_name}' is missing "
                        f"{section} / {position} / {stat}."
                    )

                row[header] = (
                    self._format_modifier_csv_value(
                        value
                    )
                )

            rows.append(row)

        try:
            with open(
                path,
                "w",
                newline="",
                encoding="utf-8-sig",
            ) as csv_file:
                writer = csv.DictWriter(
                    csv_file,
                    fieldnames=fieldnames,
                )

                writer.writeheader()
                writer.writerows(rows)

        except Exception as exc:
            self._show_message(
                "Export Error",
                str(exc),
            )
            return

        self._show_message(
            "Export Complete",
            (
                f"Exported {len(rows)} modifier "
                f"{'profile' if len(rows) == 1 else 'profiles'}."
            ),
        )

    @staticmethod
    def _parse_modifier_import_value(
        raw_value,
        *,
        profile_name,
        column_name,
    ):
        text = str(
            raw_value if raw_value is not None else ""
        ).strip()

        if text == "":
            raise ValueError(
                f"Profile '{profile_name}' has a blank value "
                f"in column '{column_name}'."
            )

        try:
            value = float(text)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Profile '{profile_name}' has a non-numeric value "
                f"in column '{column_name}': {text}"
            ) from exc

        if value < 0.0 or value > 5.0:
            raise ValueError(
                f"Profile '{profile_name}' has {value} in "
                f"'{column_name}'. Modifier values must be "
                "between 0.00 and 5.00."
            )

        scaled = value * 4.0

        if abs(
            scaled - round(scaled)
        ) > 1e-8:
            raise ValueError(
                f"Profile '{profile_name}' has {value} in "
                f"'{column_name}'. Modifier values must use "
                "0.25 increments."
            )

        return round(value, 2)

    def import_profiles_from_csv(self):
        """
        Import modifier profiles from a PT modifier CSV.

        Merge rules:
        • New profile name -> create it.
        • Existing profile name -> update it.
        • Existing PT profile missing from CSV -> leave it alone.
        • Default -> never overwrite.
        • Any validation error -> write nothing.
        """
        path = filedialog.askopenfilename(
            parent=self,
            title="Import Modifier Profiles",
            filetypes=[
                ("CSV Files", "*.csv"),
                ("All Files", "*.*"),
            ],
        )

        if not path:
            return

        modifier_columns = self._modifier_csv_columns()

        expected_headers = [
            "SchemaVersion",
            "ProfileName",
        ] + [
            header
            for header, _section, _stat, _position
            in modifier_columns
        ]

        try:
            with open(
                path,
                "r",
                newline="",
                encoding="utf-8-sig",
            ) as csv_file:
                reader = csv.DictReader(
                    csv_file
                )

                actual_headers = (
                    reader.fieldnames or []
                )

                missing_headers = [
                    header
                    for header in expected_headers
                    if header not in actual_headers
                ]

                if missing_headers:
                    preview = ", ".join(
                        missing_headers[:8]
                    )

                    if len(missing_headers) > 8:
                        preview += (
                            f", ... "
                            f"({len(missing_headers)} missing)"
                        )

                    raise ValueError(
                        "This CSV is missing required columns:\n"
                        + preview
                    )

                parsed_profiles = []
                profile_names_seen = set()

                for row_number, row in enumerate(
                    reader,
                    start=2,
                ):
                    if not any(
                        str(value or "").strip()
                        for value in row.values()
                    ):
                        continue

                    profile_name = str(
                        row.get(
                            "ProfileName",
                            ""
                        )
                    ).strip()

                    if not profile_name:
                        raise ValueError(
                            f"Row {row_number} has no ProfileName."
                        )

                    if profile_name in profile_names_seen:
                        raise ValueError(
                            f"Profile '{profile_name}' appears more "
                            "than once in the CSV."
                        )

                    profile_names_seen.add(
                        profile_name
                    )

                    schema_version = str(
                        row.get(
                            "SchemaVersion",
                            ""
                        )
                    ).strip()

                    if (
                        schema_version
                        != self.CSV_SCHEMA_VERSION
                    ):
                        raise ValueError(
                            f"Profile '{profile_name}' uses schema "
                            f"version '{schema_version}'. "
                            f"PT expects version "
                            f"{self.CSV_SCHEMA_VERSION}."
                        )

                    profile_data = {
                        section: {
                            stat: {}
                            for stat in self.stats[section]
                        }
                        for section in self.stats
                    }

                    for (
                        header,
                        section,
                        stat,
                        position,
                    ) in modifier_columns:
                        value = (
                            self._parse_modifier_import_value(
                                row.get(header),
                                profile_name=profile_name,
                                column_name=header,
                            )
                        )

                        profile_data[
                            section
                        ][stat][position] = value

                    parsed_profiles.append(
                        (
                            profile_name,
                            profile_data,
                        )
                    )

        except Exception as exc:
            self._show_message(
                "Import Error",
                (
                    "Nothing was imported.\n\n"
                    + str(exc)
                ),
            )
            return

        if not parsed_profiles:
            self._show_message(
                "Import Error",
                "The CSV contains no modifier profiles.",
            )
            return

        imported = 0
        created = 0
        updated = 0
        skipped_default = 0

        existing_profiles = set(
            customization.list_profiles()
            or []
        )

        if not self._confirm("Import Modifier Profiles",
                "Update existing modifier weights by matching profile name?\n"
                "Existing roster setups stay attached to those names. New names start with defaults."):
            return

        try:
            for (
                profile_name,
                profile_data,
            ) in parsed_profiles:
                if profile_name == "Default":
                    skipped_default += 1
                    continue

                was_existing = (
                    profile_name
                    in existing_profiles
                )

                customization.save_profile(
                    profile_name,
                    profile_data,
                )

                imported += 1

                if was_existing:
                    updated += 1
                else:
                    created += 1
                    existing_profiles.add(
                        profile_name
                    )

        except Exception as exc:
            self._show_message(
                "Import Error",
                (
                    "The CSV passed validation, but PT encountered "
                    "an error while saving profiles:\n\n"
                    + str(exc)
                ),
            )
            return

        current_profile = (
            self.profile_var.get().strip()
            or "Default"
        )

        self.refresh_profile_list(
            selected_name=current_profile
        )

        if (
            current_profile != "Default"
            and current_profile
            in {
                name
                for name, _data
                in parsed_profiles
            }
        ):
            self.load_profile(
                current_profile, approved=True, reload_builders=False
            )

        if imported > 0:
            self._mark_changed()

        summary_lines = [
            f"Created: {created}",
            f"Updated: {updated}",
        ]

        if skipped_default:
            summary_lines.append(
                "Default skipped: "
                f"{skipped_default}"
            )

        summary_lines.append(
            "No existing profiles were deleted. Existing roster settings were retained by profile name; CSV contains modifier weights only."
        )

        self._show_message(
            "Import Complete",
            "\n".join(summary_lines),
        )

    # ------------------------------------------------------------
    # RETURN TO MENU WITH SCORING REFRESH
    # ------------------------------------------------------------
    def _on_return_to_menu(self):
        """Return to dashboard, refreshing scoring if modifiers/profile changed."""
        if self.modifiers_changed or self.controller.modifiers_dirty:
            try:
                self.controller.refresh_scoring()
            except Exception as exc:
                self._show_message("Error", str(exc))
                self.controller.show_dashboard()
                return

        self.modifiers_changed = False
        self.controller.modifiers_dirty = False
        self.controller.show_dashboard()

    # ------------------------------------------------------------
    # POPUP HELPERS
    # ------------------------------------------------------------
    def _show_message(self, title, text):
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.transient(self.controller)
        win.grab_set()
        win.geometry("460x220")
        win.update_idletasks()

        ctk.CTkLabel(win, text=text, font=("Segoe UI", 14),
                     padx=20, pady=20, wraplength=410).pack()
        ctk.CTkButton(
            win, text="OK", command=win.destroy, width=80
        ).pack(pady=(0, 15))

        win.focus_force()
        win.lift()

    def _prompt_for_name(self, title, default_text=""):
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.transient(self.controller)
        win.grab_set()
        win.geometry("460x220")
        win.update_idletasks()

        ctk.CTkLabel(
            win, text="Profile name:", font=("Segoe UI", 14),
            padx=20, pady=20
        ).pack()

        name_var = StringVar(value=default_text)
        entry = ctk.CTkEntry(win, textvariable=name_var, width=200)
        entry.pack(pady=(0, 15), padx=20)
        entry.focus_set()

        result = {"value": None}

        def on_ok():
            value = name_var.get().strip()
            result["value"] = value or None
            win.destroy()

        def on_cancel():
            win.destroy()

        row = ctk.CTkFrame(win)
        row.pack(pady=(0, 15))

        ctk.CTkButton(row, text="OK", width=80, command=on_ok).pack(side="left", padx=5)
        ctk.CTkButton(row, text="Cancel", width=80, command=on_cancel).pack(side="left", padx=5)

        win.wait_window()
        return result["value"]

    def _confirm(self, title, text):
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.transient(self.controller)
        win.grab_set()
        win.geometry("460x220")
        win.update_idletasks()

        ctk.CTkLabel(
            win, text=text, font=("Segoe UI", 14),
            padx=20, pady=20, wraplength=410
        ).pack()

        result = {"value": False}

        def yes():
            result["value"] = True
            win.destroy()

        def no():
            win.destroy()

        row = ctk.CTkFrame(win)
        row.pack(pady=(0, 15))

        ctk.CTkButton(row, text="Yes", width=80, command=yes).pack(side="left", padx=5)
        ctk.CTkButton(row, text="No", width=80, command=no).pack(side="left", padx=5)

        win.wait_window()
        return result["value"]