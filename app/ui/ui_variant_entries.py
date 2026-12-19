import customtkinter as ctk
from tkinter import messagebox

from app.backend.variant_entries import (
    get_all_variant_entries,
    delete_variant_entry,
    normalize_variant_level,
)

from app.backend.import_lookup import (
    get_card_name,
    get_card_value,
)

from app.ui.ui_variant_form import VariantFormWindow
from app.backend.variant_ratings import SUPPORTED_COLORS


class VariantEntriesFrame(ctk.CTkFrame):
    """
    Main UI for viewing and managing variant entries.

    Features:
    - Alphabetical sorting by player name
    - Fixed header row
    - Scrollable entry rows
    - Consistent column alignment
    - Selectable rows
    """

    COLUMN_WIDTHS = {
        "card_id": 130,
        "name": 360,
        "card_value": 140,
        "variant": 180,
    }

    def __init__(self, master, on_return_to_main=None, on_variants_changed=None, **kwargs):
        super().__init__(master, **kwargs)

        self.selected_card_id = None
        self.selected_row_frame = None
        self.on_return_to_main = on_return_to_main or (lambda: None)
        self.on_variants_changed = on_variants_changed or (lambda: None)

        # ------------------------------------------------------
        # Title
        # ------------------------------------------------------
        ctk.CTkLabel(
            self,
            text="Variant Entries",
            font=("Segoe UI", 26, "bold"),
        ).pack(pady=(10, 5))

        # ------------------------------------------------------
        # Return button
        # ------------------------------------------------------
        ctk.CTkButton(
            self,
            text="Return to Main Menu",
            width=180,
            command=self.on_return_to_main,
        ).pack(pady=(0, 10))

        # ------------------------------------------------------
        # Main table container
        # ------------------------------------------------------
        self.table_container = ctk.CTkFrame(self)
        self.table_container.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10,
        )

        # ------------------------------------------------------
        # Fixed header
        # ------------------------------------------------------
        self.header_frame = ctk.CTkFrame(
            self.table_container,
            fg_color="transparent",
        )
        self.header_frame.pack(
            anchor="w",
            padx=(0, 16),
            pady=(0, 2),
        )

        self._configure_table_columns(self.header_frame)
        self._build_header()

        # ------------------------------------------------------
        # Scrollable table body
        # ------------------------------------------------------
        self.table = ctk.CTkScrollableFrame(
            self.table_container,
            width=900,
            height=520,
        )
        self.table.pack(
            fill="both",
            expand=True,
        )

        # ------------------------------------------------------
        # Action buttons
        # ------------------------------------------------------
        btns = ctk.CTkFrame(self)
        btns.pack(pady=(0, 10))

        ctk.CTkButton(
            btns,
            text="Add Entry",
            width=130,
            command=self._add_entry,
        ).grid(row=0, column=0, padx=8)

        ctk.CTkButton(
            btns,
            text="Edit Selected",
            width=130,
            command=self._edit_entry,
        ).grid(row=0, column=1, padx=8)

        ctk.CTkButton(
            btns,
            text="Delete Selected",
            width=130,
            command=self._delete_entry,
        ).grid(row=0, column=2, padx=8)

        # Load current variant entries
        self.refresh_table()

    # ==========================================================
    # COLUMN CONFIGURATION
    # ==========================================================
    def _configure_table_columns(self, frame):
        """
        Applies identical fixed column widths to both the
        header frame and each individual data row.
        """
        frame.grid_columnconfigure(
            0,
            minsize=self.COLUMN_WIDTHS["card_id"],
            weight=0,
        )

        frame.grid_columnconfigure(
            1,
            minsize=self.COLUMN_WIDTHS["name"],
            weight=0,
        )

        frame.grid_columnconfigure(
            2,
            minsize=self.COLUMN_WIDTHS["card_value"],
            weight=0,
        )

        frame.grid_columnconfigure(
            3,
            minsize=self.COLUMN_WIDTHS["variant"],
            weight=0,
        )

    # ==========================================================
    # HEADER
    # ==========================================================
    def _build_header(self):
        headers = [
            "Card ID",
            "Name",
            "Card Value",
            "Variant Level",
        ]

        for column, text in enumerate(headers):
            ctk.CTkLabel(
                self.header_frame,
                text=text,
                font=("Segoe UI", 18, "bold"),
                anchor="w",
            ).grid(
                row=0,
                column=column,
                padx=10,
                pady=8,
                sticky="w",
            )

    # ==========================================================
    # TABLE REFRESH
    # ==========================================================
    def refresh_table(self):
        """
        Reloads all variant entries and sorts them
        alphabetically by player name.
        """
        for widget in self.table.winfo_children():
            widget.destroy()

        self.selected_card_id = None
        self.selected_row_frame = None

        raw_entries = get_all_variant_entries()
        display_rows = []

        for entry in raw_entries:
            cid_text = entry["card_id"]
            variant = normalize_variant_level(entry.get("level"))
            if variant == "None":
                variant = normalize_variant_level(entry.get("variant"))
            if variant not in ("None", *SUPPORTED_COLORS):
                variant = f"{variant} (correct)"

            try:
                cid_lookup = int(cid_text)
            except (TypeError, ValueError):
                cid_lookup = cid_text

            name = get_card_name(cid_lookup) or entry.get("name") or ""
            value = get_card_value(cid_lookup)

            if value is None:
                value = ""

            display_rows.append(
                {
                    "card_id": cid_text,
                    "name": name,
                    "card_value": value,
                    "variant": variant,
                }
            )

        # Alphabetical by player name.
        # Blank names are placed at the bottom.
        display_rows.sort(
            key=lambda row: (
                not bool(row["name"]),
                row["name"].casefold(),
                str(row["card_id"]),
            )
        )

        for row_number, entry in enumerate(display_rows):
            self._build_row(row_number, entry)

    # ==========================================================
    # ROW BUILDING
    # ==========================================================
    def _build_row(self, row_number, entry):
        cid_text = entry["card_id"]

        row_frame = ctk.CTkFrame(
            self.table,
            fg_color="transparent",
        )
        row_frame.grid(
            row=row_number,
            column=0,
            sticky="w",
            pady=1,
        )

        self._configure_table_columns(row_frame)

        row_frame.bind(
            "<Button-1>",
            lambda event, cid=cid_text, frame=row_frame:
            self._select_row(cid, frame),
        )

        values = [
            entry["card_id"],
            entry["name"],
            entry["card_value"],
            entry["variant"],
        ]

        for column, value in enumerate(values):
            label = ctk.CTkLabel(
                row_frame,
                text=str(value),
                font=("Segoe UI", 16),
                anchor="w",
            )
            label.grid(
                row=0,
                column=column,
                padx=10,
                pady=4,
                sticky="w",
            )

            label.bind(
                "<Button-1>",
                lambda event, cid=cid_text, frame=row_frame:
                self._select_row(cid, frame),
            )

    # ==========================================================
    # ROW SELECTION
    # ==========================================================
    def _select_row(self, cid, row_frame):
        self.selected_card_id = cid

        if self.selected_row_frame is not None:
            try:
                self.selected_row_frame.configure(
                    fg_color="transparent"
                )
            except Exception:
                self.selected_row_frame = None

        row_frame.configure(fg_color="#3A3A3A")
        self.selected_row_frame = row_frame

    # ==========================================================
    # ADD / EDIT / DELETE
    # ==========================================================
    def _after_variant_change(self):
        self.on_variants_changed()
        self.refresh_table()

    def _add_entry(self):
        VariantFormWindow(
            master=self,
            card_id=None,
            on_save_callback=self._after_variant_change,
        )

    def _edit_entry(self):
        if not self.selected_card_id:
            messagebox.showinfo(
                "No Selection",
                "Select a variant entry to edit.",
            )
            return

        VariantFormWindow(
            master=self,
            card_id=self.selected_card_id,
            on_save_callback=self._after_variant_change,
        )

    def _delete_entry(self):
        if not self.selected_card_id:
            messagebox.showinfo(
                "No Selection",
                "Select a variant entry to delete.",
            )
            return

        confirmed = messagebox.askyesno(
            "Delete Variant?",
            "Are you sure you want to delete the selected variant entry?",
        )

        if not confirmed:
            return

        delete_variant_entry(self.selected_card_id)
        self._after_variant_change()