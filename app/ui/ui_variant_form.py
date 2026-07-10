import customtkinter as ctk
from tkinter import messagebox

from app.backend.import_lookup import (
    load_import_data,
    get_card_name,
    get_card_value,
)

from app.backend.variant_entries import (
    add_variant_entry,
    update_variant_entry,
    card_has_variant,
    get_variant_for_card,
)


class VariantFormWindow(ctk.CTkToplevel):
    """
    Popup window for adding or editing a variant entry.
    Fully rebuilt so values load correctly.
    """

    VARIANT_OPTIONS = ["None", "Red", "Orange", "Yellow", "Green", "Blue", "Purple"]

    def __init__(self, master, card_id=None, on_save_callback=None):
        super().__init__(master)

        # Keep on top
        self.lift()
        self.focus_force()
        self.grab_set()
        self.after(10, self.lift)

        self.title("Variant Entry")
        self.geometry("520x480")

        self.card_id = card_id
        self.on_save_callback = on_save_callback

        # Load import dataframe
        self.df = load_import_data()

        # UI build
        self._build_widgets()

        # Load existing if editing
        if self.card_id is not None:
            self._load_existing_card()

    # ------------------------------------------------------
    # BUILD UI
    # ------------------------------------------------------
    def _build_widgets(self):
        padding = {"padx": 10, "pady": 5}

        # Title
        ctk.CTkLabel(self, text="Search Player:", font=("Arial", 18)).pack(**padding)

        # Search box
        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(self, textvariable=self.search_var, width=320)
        self.search_entry.pack(**padding)
        self.search_entry.bind("<KeyRelease>", self._update_dropdown)

        # Dropdown
        self.dropdown = ctk.CTkComboBox(
            self, values=[""], width=320, command=self._card_selected
        )
        self.dropdown.pack(**padding)

        # Variant label
        ctk.CTkLabel(self, text="Variant:", font=("Arial", 18)).pack(pady=(20, 5))

        # Variant dropdown
        self.variant_dropdown = ctk.CTkComboBox(
            self, values=self.VARIANT_OPTIONS, width=200
        )
        self.variant_dropdown.pack(**padding)

        # Save button
        self.save_btn = ctk.CTkButton(self, text="Save", width=180, command=self._save_clicked)
        self.save_btn.pack(pady=20)

    # ------------------------------------------------------
    # SEARCH / DROPDOWN UPDATES
    # ------------------------------------------------------
    def _update_dropdown(self, event=None):
        """Live search filtering."""
        term = self.search_var.get().lower()
        results = []

        for cid in self.df.index:
            name = get_card_name(cid).lower()
            if term in name:
                value = get_card_value(cid)
                results.append(f"{cid} – {name.title()} – {value}")

        if not results:
            results = ["No matches"]

        self.dropdown.configure(values=results)
        self.dropdown.set(results[0])

    def _extract_card_id(self, display):
        """Extract cid from '12345 – Name – Value'."""
        if "–" not in display:
            return None
        return display.split("–")[0].strip()

    def _card_selected(self, display):
        cid = self._extract_card_id(display)
        if not cid:
            return

        self.card_id = cid

    # ------------------------------------------------------
    # EDIT MODE PREFILL
    # ------------------------------------------------------
    def _load_existing_card(self):
        """Loads correct name/value/variant into UI."""

        name = get_card_name(int(self.card_id))
        value = get_card_value(int(self.card_id))
        variant = get_variant_for_card(self.card_id) or "None"

        # Fill search entry
        self.search_entry.delete(0, "end")
        self.search_entry.insert(0, name)

        # Fill dropdown correctly
        formatted = f"{self.card_id} – {name} – {value}"
        self.dropdown.configure(values=[formatted])
        self.dropdown.set(formatted)

        # Set variant
        self.variant_dropdown.set(variant)

    # ------------------------------------------------------
    # SAVE LOGIC
    # ------------------------------------------------------
    def _save_clicked(self):
        if not self.card_id:
            messagebox.showerror("Error", "No card selected.")
            return

        new_variant = self.variant_dropdown.get()

        if card_has_variant(self.card_id):
            current = get_variant_for_card(self.card_id)
            if new_variant == current:
                messagebox.showinfo("No Change", "Variant unchanged.")
                return

            confirm = messagebox.askyesno(
                "Replace Variant?",
                "This card already has a variant entry.\nReplace it?"
            )
            if not confirm:
                return

            update_variant_entry(self.card_id, new_variant)

        else:
            add_variant_entry(self.card_id, new_variant)

        if self.on_save_callback:
            self.on_save_callback()

        self.destroy()
