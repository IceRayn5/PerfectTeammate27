# app/ui/ui_customize_modifiers.py

import customtkinter as ctk
from tkinter import StringVar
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
        self.btn_reset.pack(side="left")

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
        else:
            self.btn_delete.configure(state="normal")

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

    def load_profile(self, profile_name):
        data = customization.load_profile(profile_name)
        self._apply_profile_data(data)
        self.profile_var.set(profile_name)
        self._update_profile_buttons()

        # VERY IMPORTANT: tell controller which profile is active
        self.controller.active_profile_name = profile_name
        # Scoring should now use this profile on next refresh
        self.controller.modifiers_dirty = True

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
        self._show_message("Saved", f"Profile '{name}' saved.")
        self._mark_changed()

    def save_as_profile(self):
        current_name = self.profile_var.get().strip()
        new_name = self._prompt_for_name("Save Profile As", default_text=current_name)

        if not new_name:
            return

        existing = customization.list_profiles() or []
        if new_name in existing:
            self._show_message("Error", f"Profile '{new_name}' already exists.")
            return

        data = self._collect_profile_data()
        customization.save_profile(new_name, data)
        self.refresh_profile_list(selected_name=new_name)
        self._show_message("Saved", f"Profile '{new_name}' created.")

        # Switch active profile to the new one
        self.controller.active_profile_name = new_name
        self._mark_changed()

    def delete_profile(self):
        name = self.profile_var.get().strip()
        if name == "Default":
            return

        if not self._confirm("Delete Profile", f"Delete '{name}'?"):
            return

        customization.delete_profile(name)
        self.refresh_profile_list(selected_name="Default")
        self.load_profile("Default")
        self._show_message("Deleted", f"Profile '{name}' deleted.")
        self._mark_changed()

    def duplicate_profile(self):
        current_name = self.profile_var.get().strip()
        new_name = self._prompt_for_name(
            "Duplicate Profile As",
            default_text=f"{current_name} Copy"
        )

        if not new_name:
            return

        existing = customization.list_profiles() or []
        if new_name in existing:
            self._show_message("Error", f"Profile '{new_name}' already exists.")
            return

        data = self._collect_profile_data()
        customization.save_profile(new_name, data)
        self.refresh_profile_list(selected_name=new_name)
        self._show_message("Saved", f"Profile '{new_name}' created.")

        # Switch active profile to the duplicated one
        self.controller.active_profile_name = new_name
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
    # RETURN TO MENU WITH SCORING REFRESH
    # ------------------------------------------------------------
    def _on_return_to_menu(self):
        """Return to dashboard, refreshing scoring if modifiers/profile changed."""
        if self.modifiers_changed or self.controller.modifiers_dirty:
            try:
                self.controller.refresh_scoring()
            except Exception as exc:
                self._show_message("Error", str(exc))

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
        win.geometry("320x180")
        win.update_idletasks()

        ctk.CTkLabel(win, text=text, font=("Segoe UI", 14),
                     padx=20, pady=20).pack()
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
        win.geometry("320x180")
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
        win.geometry("320x180")
        win.update_idletasks()

        ctk.CTkLabel(
            win, text=text, font=("Segoe UI", 14),
            padx=20, pady=20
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
