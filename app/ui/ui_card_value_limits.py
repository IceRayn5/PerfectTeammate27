"""Consistent numeric eligibility controls for all roster builder screens."""

import customtkinter as ctk

from app.backend.card_value_limits import parse_card_value_limits


class CardValueLimits(ctk.CTkFrame):
    def __init__(self, parent, tier_scroll, tier_buttons, on_change=None):
        super().__init__(parent)
        self.grid_columnconfigure(0, weight=1)
        self.minimum = ctk.StringVar(value="")
        self.maximum = ctk.StringVar(value="")
        self._tier_controls = [
            *tier_scroll.winfo_children(), *tier_buttons.winfo_children()
        ]
        self._on_change = on_change

        ctk.CTkLabel(self, text="Maximum Card Value").grid(
            row=0, column=0, sticky="w", padx=6)
        ctk.CTkEntry(self, textvariable=self.maximum, width=72).grid(
            row=0, column=1, sticky="e", padx=6, pady=3)
        ctk.CTkLabel(self, text="Minimum Card Value").grid(
            row=1, column=0, sticky="w", padx=6)
        ctk.CTkEntry(self, textvariable=self.minimum, width=72).grid(
            row=1, column=1, sticky="e", padx=6, pady=3)
        ctk.CTkButton(self, text="Clear Limits", command=self.clear, height=28).grid(
            row=2, column=0, columnspan=2, sticky="ew", padx=6, pady=(3, 4))
        self.status = ctk.CTkLabel(
            self, text="Using tier selections.", wraplength=220,
            justify="left", anchor="w",
        )
        self.status.grid(row=3, column=0, columnspan=2, sticky="ew", padx=6, pady=(0, 4))

        for variable in (self.minimum, self.maximum):
            variable.trace_add("write", self._changed)

    def clear(self):
        """Clear only numeric limits; preserve previous tier selections."""
        self.maximum.set("")
        self.minimum.set("")

    def config(self):
        return {
            "min_card_value": self.minimum.get(),
            "max_card_value": self.maximum.get(),
        }

    def _changed(self, *_):
        raw = self.config()
        active = any(value.strip() for value in raw.values())
        for control in self._tier_controls:
            control.configure(state="disabled" if active else "normal")

        if active:
            status = "Using numeric card-value limits."
            try:
                parse_card_value_limits(raw)
            except ValueError as exc:
                status += "\n" + str(exc)
        else:
            status = "Using tier selections."
        self.status.configure(text=status)
        if self._on_change is not None:
            self._on_change()
