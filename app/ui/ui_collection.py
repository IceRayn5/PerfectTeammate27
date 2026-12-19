"""Read-only collection lookup and retained import reports."""
from datetime import datetime
from pathlib import Path
from tkinter import ttk, messagebox
import customtkinter as ctk

from app.backend import collection_history as history
from app.backend.import_lookup import RAW_IMPORT_PATH


def display_time(value):
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%b %d, %Y · %I:%M %p").replace(" 0", " ")
    except (TypeError, ValueError):
        return str(value)


def _window(parent, title, width, height):
    win = ctk.CTkToplevel(parent)
    win.title(title)
    width = min(width, max(640, win.winfo_screenwidth() - 100))
    height = min(height, max(480, win.winfo_screenheight() - 100))
    win.geometry(f"{width}x{height}")
    win.transient(parent.winfo_toplevel())
    win.grid_columnconfigure(0, weight=1)
    win.grid_rowconfigure(2, weight=1)
    win.after(50, win.lift)
    return win


def _table(parent, headings, widths):
    container = ctk.CTkFrame(parent, fg_color="transparent")
    container.grid_columnconfigure(0, weight=1)
    container.grid_rowconfigure(0, weight=1)
    style = ttk.Style(container)
    style.configure("Collection.Treeview", background="#242424", foreground="#eeeeee",
                    fieldbackground="#242424", rowheight=30, font=("Segoe UI", 12))
    style.configure("Collection.Treeview.Heading", font=("Segoe UI", 12, "bold"))
    style.map("Collection.Treeview", background=[("selected", "#315b88")])
    keys = [str(i) for i in range(len(headings))]
    tree = ttk.Treeview(container, columns=keys, show="headings", style="Collection.Treeview")
    for key, heading, width in zip(keys, headings, widths):
        tree.heading(key, text=heading)
        tree.column(key, width=width, minwidth=65, anchor="w", stretch=True)
    tree.tag_configure("added", foreground="#8ad59c")
    tree.tag_configure("removed", foreground="#ff9e9e")
    tree.tag_configure("missing", foreground="#e9c47a")
    scroll = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
    hscroll = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=scroll.set, xscrollcommand=hscroll.set)
    tree.grid(row=0, column=0, sticky="nsew")
    scroll.grid(row=0, column=1, sticky="ns")
    hscroll.grid(row=1, column=0, sticky="ew")
    return container, tree


def _clear(tree):
    tree.delete(*tree.get_children())


def open_changes(parent):
    try:
        state = history.read_state()
    except Exception as exc:
        messagebox.showerror("Import Changes", str(exc), parent=parent)
        return
    if state is None:
        messagebox.showinfo("Import Changes", "No tracked import yet. Your first successful import establishes a baseline.", parent=parent)
        return
    win = _window(parent, "Collection Changes", 1150, 720)
    header = ctk.CTkFrame(win, fg_color="transparent")
    header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 4))
    header.grid_columnconfigure(0, weight=1)
    selected = ctk.StringVar(value="Latest Import")
    toggle = ctk.CTkSegmentedButton(header, values=["Latest Import", "Last Ownership Changes"], variable=selected)
    toggle.grid(row=0, column=0, pady=4)
    info = ctk.CTkLabel(header, text="", font=("Segoe UI", 15), justify="left", anchor="w", wraplength=970)
    info.grid(row=1, column=0, sticky="ew", pady=4)
    categories = ["All Changes", *history.CATEGORIES]
    filter_var = ctk.StringVar(value="All Changes")
    filters = ctk.CTkFrame(win, fg_color="transparent")
    filters.grid(row=1, column=0, sticky="ew", padx=16, pady=4)
    ctk.CTkLabel(filters, text="Show:").pack(side="left", padx=(0, 8))
    combo = ctk.CTkOptionMenu(filters, values=categories, variable=filter_var, width=270)
    combo.pack(side="left")
    row_count = ctk.CTkLabel(filters, text="")
    row_count.pack(side="left", padx=12)
    container, tree = _table(win, ["Player / Card", "Year", "Value", "Card ID", "Before", "After", "Change"],
                             [330, 70, 65, 90, 75, 75, 220])
    container.grid(row=2, column=0, sticky="nsew", padx=16, pady=8)
    notices_box = ctk.CTkFrame(win)
    notices_box.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 8))
    notices_box.grid_columnconfigure(0, weight=1)
    notices_label = ctk.CTkLabel(notices_box, text="", anchor="w", font=("Segoe UI", 14, "bold"))
    notices_label.grid(row=0, column=0, sticky="ew", padx=10)
    notices = ctk.CTkTextbox(notices_box, height=90, wrap="word", font=("Segoe UI", 13))
    notices.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 6))

    def render(*_):
        report = state["latest"] if selected.get() == "Latest Import" else state["meaningful"]
        _clear(tree)
        notices.configure(state="normal")
        notices.delete("1.0", "end")
        if report is None:
            info.configure(text="No import with owned-collection changes yet.")
            row_count.configure(text="0 changes")
            notices_label.configure(text="Saved override notices")
            notices.insert("end", "No retained comparison to display.")
            notices.configure(state="disabled")
            return
        lines = [f"Import: {display_time(report['timestamp'])} · {Path(report['source']).name}",
                 f"Source file modified: {display_time(report.get('source_modified'))} · Previous tracked import: {display_time(report['previous_timestamp'])}",
                 history.summary_text(report)]
        info.configure(text="\n".join(lines))
        rows = [r for r in report["changes"] if filter_var.get() in ("All Changes", r["category"])]
        for row in rows:
            tag = ("added" if row["category"] in ("Newly owned", "New catalog card (owned)")
                   else "removed" if row["category"] == "No longer owned"
                   else "missing" if row["category"] == "Missing from source" else "")
            tree.insert("", "end", values=(row["title"] or row["name"],
                        row["year"], row["value"], row["id"],
                        "Not in file" if row["before"] is None else row["before"],
                        "Not in file" if row["after"] is None else row["after"],
                        row["category"]), tags=(tag,))
        row_count.configure(text=f"{len(rows):,} changes")
        notices_label.configure(text=f"Saved override notices at time of import: {len(report['notices'])}")
        if not report["notices"]:
            notices.insert("end", "No missing or unowned saved override cards.")
        for item in report["notices"]:
            notices.insert("end", f"{item['profile']} → {item['builder']} → {item['mode']} | "
                           f"{item['name']} ({item['value']}, ID {item['id']}) — {item['reason']}\n")
        notices.configure(state="disabled")
    toggle.configure(command=lambda _value: (filter_var.set("All Changes"), render()))
    combo.configure(command=render)
    ctk.CTkButton(win, text="Close", command=win.destroy).grid(row=4, column=0, pady=(0, 12))
    render()
    return win


def open_lookup(parent):
    try:
        state = history.read_state()
        if state:
            cards = state["cards"]
            subtitle = f"Collection recorded {display_time(state['latest']['timestamp'])}"
        elif RAW_IMPORT_PATH.is_file():
            _, cards = history.read_source(RAW_IMPORT_PATH)
            subtitle = "Existing imported collection — no tracked import date yet."
        else:
            messagebox.showinfo("Quick Card Lookup", "Import your card list first.", parent=parent)
            return
    except Exception as exc:
        messagebox.showerror("Quick Card Lookup", str(exc), parent=parent)
        return
    win = _window(parent, "Quick Card Lookup", 1050, 600)
    ctk.CTkLabel(win, text=subtitle, font=("Segoe UI", 15)).grid(row=0, column=0, pady=(12, 4))
    bar = ctk.CTkFrame(win, fg_color="transparent")
    bar.grid(row=1, column=0, sticky="ew", padx=16, pady=6)
    bar.grid_columnconfigure(0, weight=1)
    query = ctk.StringVar()
    entry = ctk.CTkEntry(bar, textvariable=query, placeholder_text="Search player name, Card ID, year or card title")
    entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
    status = ctk.CTkLabel(bar, text="Enter a player name or Card ID")
    status.grid(row=0, column=1)
    wrapper, tree = _table(win, ["Player", "Year", "Value", "Card ID", "Card Title", "Owned"],
                           [180, 65, 65, 95, 420, 95])
    wrapper.grid(row=2, column=0, sticky="nsew", padx=16, pady=8)
    pending = [None]
    def render():
        pending[0] = None
        _clear(tree)
        if not query.get().strip():
            status.configure(text="Enter a player name or Card ID")
            return
        results = history.search_cards(cards, query.get())
        for row in results[:500]:
            tree.insert("", "end", values=(row["name"], row["year"], row["value"], row["id"],
                        row["title"], f"Yes ({row['qty']})" if row["qty"] else "No (0)"),
                        tags=("added" if row["qty"] else "removed",))
        status.configure(text=(f"{len(results):,} matches" if len(results) <= 500 else
                               f"{len(results):,} matches; showing 500. Refine search.") if results else
                              "No matching card in this import")
    def schedule(*_):
        if pending[0] is not None:
            win.after_cancel(pending[0])
        pending[0] = win.after(120, render)
    def close():
        if pending[0] is not None:
            win.after_cancel(pending[0])
        win.destroy()
    query.trace_add("write", schedule)
    ctk.CTkButton(win, text="Close", command=close).grid(row=3, column=0, pady=(0, 12))
    win.protocol("WM_DELETE_WINDOW", close)
    win.after(100, entry.focus_set)
    return win
