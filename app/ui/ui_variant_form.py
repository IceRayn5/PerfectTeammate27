import customtkinter as ctk
from tkinter import messagebox

from app.backend.import_lookup import (
    load_import_data, get_card_name, get_card_value, normalize_card_id, search_card_choices,
)
from app.backend.variant_ratings import SUPPORTED_COLORS
from app.backend.variant_entries import (
    add_variant_entry, update_variant_entry, get_variant_for_card,
    normalize_variant_level,
)


class VariantFormWindow(ctk.CTkToplevel):
    """Select a card by name/ID and edit its persistent variant entry."""

    VARIANT_OPTIONS = ["None", *SUPPORTED_COLORS]

    def __init__(self, master, card_id=None, on_save_callback=None):
        super().__init__(master)
        self.title("Variant Entry")
        self.geometry("520x480")
        self.card_id = None
        self.on_save_callback = on_save_callback
        load_import_data(force_reload=True)
        self._choices = {}
        self._build_widgets()
        self.lift()
        self.focus_force()
        self.grab_set()
        self.after(10, self.lift)
        if card_id is not None:
            self._load_existing_card(normalize_card_id(card_id))

    def _build_widgets(self):
        padding = {"padx": 10, "pady": 5}
        ctk.CTkLabel(self, text="Search Player:", font=("Arial", 18)).pack(**padding)
        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(self, textvariable=self.search_var, width=440)
        self.search_entry.pack(**padding)
        self.search_entry.bind("<KeyRelease>", self._update_dropdown)
        self.dropdown = ctk.CTkComboBox(
            self, values=["Search for a card"], width=440,
            state="readonly", command=self._card_selected,
        )
        self.dropdown.pack(**padding)
        self.dropdown.set("Search for a card")
        ctk.CTkLabel(self, text="Variant:", font=("Arial", 18)).pack(pady=(20, 5))
        self.variant_dropdown = ctk.CTkComboBox(
            self, values=self.VARIANT_OPTIONS, width=200, state="readonly",
        )
        self.variant_dropdown.pack(**padding)
        self.variant_dropdown.set("None")
        self.save_btn = ctk.CTkButton(
            self, text="Save", width=180, command=self._save_clicked, state="disabled",
        )
        self.save_btn.pack(pady=20)

    def _display(self, cid):
        return f"{cid} – {get_card_name(cid)} – {get_card_value(cid)}"

    def _update_dropdown(self, event=None):
        term = self.search_var.get().strip().casefold()
        self._choices = search_card_choices(term)
        values = list(self._choices)
        if not values:
            self.card_id = None
            self.dropdown.configure(values=["No matches"])
            self.dropdown.set("No matches")
            self.variant_dropdown.set("None")
            self.save_btn.configure(state="disabled")
            return
        self.dropdown.configure(values=values)
        self.dropdown.set(values[0])
        self._card_selected(values[0])

    def _card_selected(self, display):
        self.card_id = self._choices.get(display)
        if self.card_id is None:
            self.variant_dropdown.set("None")
            self.save_btn.configure(state="disabled")
            return
        variant, level = get_variant_for_card(self.card_id)
        current = normalize_variant_level(variant)
        if current == "None":
            current = normalize_variant_level(level)
        # Unknown legacy values remain visible; do not silently overwrite them.
        self.variant_dropdown.set(current)
        if current not in self.VARIANT_OPTIONS:
            messagebox.showwarning(
                "Unsupported variant", f"{current} is a legacy variant color. "
                "Select the actual current color to correct it. "
                "Until corrected, it receives no rating boost but still counts toward variant limits.",
                parent=self,
            )
        self.save_btn.configure(state="normal")

    def _load_existing_card(self, cid):
        # An existing saved entry can still be edited even if the card
        # is absent from the latest import.
        formatted = self._display(cid)
        self.search_var.set(get_card_name(cid) or cid)
        self._choices = {formatted: cid}
        self.dropdown.configure(values=[formatted])
        self.dropdown.set(formatted)
        self._card_selected(formatted)

    def _save_clicked(self):
        if not self.card_id or self._choices.get(self.dropdown.get()) != self.card_id:
            messagebox.showerror("Error", "No card selected.", parent=self)
            return
        new_variant = self.variant_dropdown.get()
        if new_variant not in self.VARIANT_OPTIONS:
            messagebox.showerror("Error", "Select a supported variant color.", parent=self)
            return
        variant, level = get_variant_for_card(self.card_id)
        current = normalize_variant_level(variant)
        if current == "None":
            current = normalize_variant_level(level)
        exists = variant is not None or level is not None
        if exists and new_variant == current:
            messagebox.showinfo("No Change", "Variant unchanged.", parent=self)
            return
        if exists and not messagebox.askyesno(
            "Replace Variant?", "This card already has a variant entry.\nReplace it?", parent=self,
        ):
            return
        save = update_variant_entry if exists else add_variant_entry
        save(self.card_id, new_variant, name=get_card_name(self.card_id))
        if self.on_save_callback:
            self.on_save_callback()
        self.destroy()
