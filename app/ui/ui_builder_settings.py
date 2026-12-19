"""Shared roster settings UI. Only explicit Save actions write persistent data."""
from copy import deepcopy
from tkinter import messagebox
import customtkinter as ctk
import pandas as pd

from app.backend import builder_settings
from app.backend.card_value_limits import parse_card_value_limits
from app.backend.import_lookup import (
    load_import_data, normalize_card_id, get_card_search_display,
)
from app.backend.regular_roster_backend import apply_ui_filters, LEGACY_CARD_TYPE_LABELS
from app.backend.slot_distribution import derive_group_capacities, GROUPS, TIERS

# Explicit inventory of inputs, not derived scores, result rows or search text.
COMMON = (
    "owned_var", "start_year_var", "end_year_var", "num_pitchers_var",
    "min_sp_var", "min_control_var", "dh_var", "variant_limit_var",
    "max_listed_catchers_var", "max_listed_infielders_var",
    "max_listed_outfielders_var", "max_listed_dh_var", "two_way_value_var",
    "minimum_ls_hitters_var",
)
ALLOCATION = ("lineup_var", "sp_var", "rp_var", "bench_var", "strictness_var")
FIELDS = {
    "Regular": COMMON + ("minimum_left_pitchers_var",),
    "Cap": COMMON + ("minimum_left_pitchers_var", "salary_cap_var", "min_salary_var") + ALLOCATION,
    "Slot": COMMON + ("minimum_lhp_var", "roster_size_var", "perfect_slots_var",
                       "diamond_slots_var", "gold_slots_var", "silver_slots_var",
                       "bronze_slots_var", "iron_slots_var") + ALLOCATION,
}


def _whole(value, label, minimum=0, maximum=None):
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a whole number.") from None
    if n < minimum or (maximum is not None and n > maximum):
        limit = f"{minimum}–{maximum}" if maximum is not None else f"at least {minimum}"
        raise ValueError(f"{label} must be {limit}.")
    return n


def override_diagnostics(data, filter_cfg, include, exclude):
    """Return separate warnings and blocking Include errors from current data."""
    warnings, errors = [], []
    if not include and not exclude:
        return warnings, errors
    if data is None or "Card ID" not in data.columns:
        data = pd.DataFrame(columns=["Card ID"])
    keys = data["Card ID"].map(normalize_card_id)
    for mode, ids in (("Force Include", include), ("Force Exclude", exclude)):
        for cid in ids:
            rows = data.loc[keys == cid]
            label = f"{mode} Card ID {cid}"
            if rows.empty:
                issue = f"{label}: missing from current import."
            else:
                row = rows.iloc[0]
                name = " ".join(str(row.get(k, "")) for k in ("FirstName", "LastName")).strip()
                if name:
                    label += f" ({name})"
                owner_col = next((c for c in ("Owned", "owned") if c in rows.columns), None)
                unowned = owner_col and pd.to_numeric(rows[owner_col], errors="coerce").fillna(0).max() <= 0
                if unowned and filter_cfg.get("owned_only", True):
                    issue = f"{label}: no longer owned (Owned Only)."
                else:
                    try:
                        eligible = apply_ui_filters(rows, filter_cfg,
                            force_include_card_ids=[cid] if mode == "Force Include" else ())
                        issue = f"{label}: ineligible under current filters." if eligible.empty else ""
                    except ValueError as exc:
                        issue = f"{label}: {exc}"
                    if unowned and not issue:
                        warnings.append(f"{label}: not owned (All Cards allows it).")
            if issue:
                warnings.append(issue)
                if mode == "Force Include":
                    errors.append(issue)
    return warnings, errors


class BuilderSettingsMixin:
    def _init_builder_settings(self, header, kind):
        self.builder_kind = kind
        self._settings_defaults = self.capture_settings()
        self._settings_baseline = deepcopy(self._settings_defaults)
        self._settings_has_saved = False
        self._settings_profile = None
        self._settings_load_error = None
        self._settings_last_display = None
        bar = ctk.CTkFrame(header)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        if hasattr(self, "profile_label"):
            self.profile_label.destroy()
        self.profile_label = ctk.CTkLabel(bar, text="", font=("Segoe UI", 16, "bold"))
        self.profile_label.grid(row=0, column=0, columnspan=3, sticky="w", padx=8)
        self.settings_save_button = ctk.CTkButton(bar, text="Save Settings to Profile",
            command=self.save_builder_settings, width=170)
        self.settings_save_button.grid(row=1, column=0, sticky="w", padx=4, pady=3)
        ctk.CTkButton(bar, text="Restore Saved Settings", command=self.restore_builder_settings,
                      width=155).grid(row=1, column=1, sticky="w", padx=4, pady=3)
        ctk.CTkButton(bar, text="Reset to Defaults", command=self.reset_builder_settings,
                      width=120).grid(row=1, column=2, sticky="w", padx=4, pady=3)
        self.settings_status_label = ctk.CTkLabel(header, text="", anchor="w", justify="left")
        self.settings_status_label.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8)
        self.override_status_label = ctk.CTkLabel(header, text="", anchor="w",
            justify="left", wraplength=950, text_color=("#9c4000", "#ffb76e"))
        self.override_status_label.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8)
        self.load_builder_profile(self.controller.active_profile_name)
        self.after(350, self._poll_builder_settings)

    def capture_settings(self):
        data = {
            "variables": {name: str(getattr(self, name).get()).strip() for name in FIELDS[self.builder_kind]},
            "levels": {key: bool(var.get()) for key, var in self.level_vars.items()},
            "types": {key: bool(var.get()) for key, var in self.type_vars.items()},
            "limits": {key: str(value).strip() for key, value in self.card_value_limits.config().items()},
            "include": [normalize_card_id(x) if x is not None else None for x in self.force_include_ids],
            "exclude": [normalize_card_id(x) if x is not None else None for x in self.force_exclude_ids],
        }
        if self.builder_kind == "Slot":
            data["grid"] = {group: {tier: var.get().strip() for tier, var in cells.items()}
                            for group, cells in self.distribution_vars.items()}
            data["edited_cells"] = [list(pair) for pair in sorted(self._distribution_edited_cells)
                                    if pair[0] in self.distribution_vars
                                    and pair[1] in self.distribution_vars[pair[0]]]
        return data

    def _merged_settings(self, saved):
        result = deepcopy(self._settings_defaults)
        if saved is None:
            return result
        for key in ("variables", "levels", "types", "limits"):
            source = saved.get(key, {})
            if isinstance(source, dict):
                if key == "types":
                    # Preserve both checked and unchecked legacy selections.
                    # A canonical value, when present, takes precedence.
                    source = dict(source)
                    for old_label, canonical_label in LEGACY_CARD_TYPE_LABELS.items():
                        if old_label in source:
                            source.setdefault(canonical_label, source[old_label])
                for field in result[key]:
                    value = source.get(field)
                    if type(value) is type(result[key][field]):
                        result[key][field] = value
        for key in ("include", "exclude"):
            ids = saved.get(key)
            if isinstance(ids, list) and all(x is None or isinstance(x, str) for x in ids):
                result[key] = (ids + [None] * len(result[key]))[:len(result[key])]
        if self.builder_kind == "Slot":
            grid = saved.get("grid")
            if isinstance(grid, dict) and all(isinstance(cells, dict) for cells in grid.values()):
                result["grid"] = grid
            if isinstance(saved.get("edited_cells"), list):
                result["edited_cells"] = saved["edited_cells"]
        return result

    def _apply_builder_settings(self, state):
        self._restoring_builder_settings = True
        try:
            for field, value in state["variables"].items():
                getattr(self, field).set(value)
            for key, variables in (("levels", self.level_vars), ("types", self.type_vars)):
                for label, var in variables.items():
                    var.set(state[key][label])
            self.card_value_limits.minimum.set(state["limits"]["min_card_value"])
            self.card_value_limits.maximum.set(state["limits"]["max_card_value"])
            self._clear_all_overrides()
            self.force_include_ids[:] = state["include"]
            self.force_exclude_ids[:] = state["exclude"]
            if self.builder_kind == "Slot":
                self._distribution_programmatic_update = True
                try:
                    self._clear_distribution_grid()
                    self._distribution_edited_cells.clear()
                    grid = state.get("grid", {})
                    if grid:
                        self._build_distribution_grid(self._active_tiers_from_limits())
                        for group, cells in self.distribution_vars.items():
                            for tier, var in cells.items():
                                var.set(grid.get(group, {}).get(tier, "0"))
                        self._distribution_edited_cells = {
                            tuple(pair) for pair in state.get("edited_cells", [])
                            if isinstance(pair, (list, tuple)) and len(pair) == 2
                            and pair[0] in self.distribution_vars
                            and pair[1] in self.distribution_vars[pair[0]]
                        }
                    else:
                        self.distribution_status_label.configure(
                            text="Click Apply Weights to create a distribution.")
                        self.effective_allocation_label.configure(
                            text="Effective Allocation: Lineup — | SP — | RP — | Bench —")
                finally:
                    self._distribution_programmatic_update = False
            self.refresh_override_displays()
        finally:
            self._restoring_builder_settings = False
        if self.builder_kind == "Regular":
            self._update_match_count()
        else:
            self._validate()

    def load_builder_profile(self, name):
        self._settings_profile = name if name != "Default" else None
        self._settings_load_error = None
        try:
            saved = builder_settings.load_settings(name, self.builder_kind)
        except Exception as exc:
            saved = None
            self._settings_load_error = str(exc)
        self._settings_has_saved = saved is not None
        self._apply_builder_settings(self._merged_settings(saved))
        self._settings_baseline = self.capture_settings()
        self.refresh_builder_status(force=True)

    def settings_dirty(self):
        return self.capture_settings() != self._settings_baseline

    def reset_builder_settings(self):
        if self.settings_dirty() and not messagebox.askokcancel("Reset working settings",
                "Replace the current working settings with standard defaults? Saved settings will not change.",
                parent=self):
            return
        self._apply_builder_settings(deepcopy(self._settings_defaults))
        self.refresh_builder_status(force=True)

    def restore_builder_settings(self):
        if self.settings_dirty() and not messagebox.askokcancel("Restore settings",
                "Discard unsaved working settings and restore the saved setup (or defaults if none)?",
                parent=self):
            return
        self.load_builder_profile(self.controller.active_profile_name)

    def validated_builder_settings(self):
        state = self.capture_settings()
        for mode in ("include", "exclude"):
            for index, cid in enumerate(state[mode]):
                if cid is None and self._get_override_search_var(mode, index).get().strip():
                    raise ValueError(f"Select or clear the pending Force {mode.title()} search in row {index + 1}.")
        # Cap and Slot's actual factory defaults are intentionally incomplete.
        # Explicitly saving exactly those defaults removes the old setup rather
        # than persisting an incomplete configuration as a valid setup.
        if state == self._settings_defaults:
            return None
        v = state["variables"]
        parse_card_value_limits(state["limits"])
        start = _whole(v["start_year_var"], "Start year", 1)
        _whole(v["end_year_var"], "End year", start)
        size = _whole(v.get("roster_size_var", "26"), "Roster size", 15, 26)
        pitchers = _whole(v["num_pitchers_var"], "Pitcher count", 0, size)
        starters = _whole(v["min_sp_var"], "Starting pitcher count", 0, pitchers)
        derive_group_capacities(roster_size=size, num_pitchers=pitchers, min_sp=starters,
                                use_dh=v["dh_var"] == "yes")
        _whole(v["min_control_var"], "Minimum control")
        _whole(v["variant_limit_var"], "Variant limit", 0)
        for field in ("max_listed_catchers_var", "max_listed_infielders_var",
                      "max_listed_outfielders_var", "max_listed_dh_var"):
            _whole(v[field], field.removesuffix("_var").replace("_", " ").title(), 0, 26)
        _whole(v["two_way_value_var"].rstrip("%"), "Two-way value", 0, 100)
        for field in ("minimum_ls_hitters_var", "minimum_left_pitchers_var", "minimum_lhp_var"):
            if field in v and v[field] != "Doesn't Matter":
                _whole(v[field], field.replace("_", " "), 0, size)
        if self.builder_kind != "Regular":
            weights = [_whole(v[field], field.replace("_var", " percentage"), 0, 100)
                       for field in ALLOCATION[:-1]]
            if not sum(weights):
                raise ValueError("At least one allocation percentage must be positive.")
        if self.builder_kind == "Cap":
            _whole(v["salary_cap_var"], "Salary cap", 1040, 2750)
            _whole(v["min_salary_var"], "Minimum salary", 40, 104)
        if self.builder_kind == "Slot":
            for tier in TIERS:
                _whole(v[tier.lower() + "_slots_var"], tier + " slots", 0, size)
            for cells in state["grid"].values():
                for value in cells.values():
                    _whole(value, "Distribution cell", 0, size)
            from app.backend.slot_distribution import validate_distribution
            if not self._tier_limits_are_ready() or tuple(self.distribution_active_tiers) != self._active_tiers_from_limits():
                raise ValueError("Complete a legal Slot distribution before saving settings.")
            ok, errors = validate_distribution(grid=self._read_distribution_grid(blanks_as_zero=False),
                tier_limits=self._current_tier_limits(), capacities=self._current_capacities())
            if not ok:
                raise ValueError("Invalid Slot distribution: " + errors[0])
        include = [x for x in state["include"] if x is not None]
        exclude = [x for x in state["exclude"] if x is not None]
        if len(set(include)) != len(include) or len(set(exclude)) != len(exclude) or set(include) & set(exclude):
            raise ValueError("Force Include/Exclude selections contain duplicate or conflicting Card IDs.")
        return state

    def mark_builder_saved(self, state):
        self._settings_baseline = deepcopy(self._settings_defaults if state is None else state)
        self._settings_has_saved = state is not None
        self.refresh_builder_status(force=True)

    def save_builder_settings(self):
        name = self.controller.active_profile_name
        try:
            if self._settings_profile != name or not builder_settings.is_saved_profile(name):
                raise ValueError("Create a named modifier profile using Save As in Customize Modifiers, then save roster settings here.")
            if self._settings_load_error:
                raise ValueError("Existing settings could not be read. Resolve that error before overwriting them.")
            state = self.validated_builder_settings()
            builder_settings.save_settings(name, {self.builder_kind: state})
            self.mark_builder_saved(state)
        except Exception as exc:
            messagebox.showerror("Settings not saved", str(exc), parent=self)

    def _current_override_data(self):
        data = load_import_data()
        if data.empty and self.controller.scored_df is not None:
            return self.controller.scored_df
        return data

    def refresh_override_displays(self):
        try:
            if not self._get_force_include_ids() and not self._get_force_exclude_ids():
                return
            raw = self._current_override_data()
            keys = set(raw["Card ID"].map(normalize_card_id)) if "Card ID" in raw.columns else set()
            for mode in ("include", "exclude"):
                for index, cid in enumerate(getattr(self, f"force_{mode}_ids")):
                    if cid is None:
                        continue
                    if cid in keys:
                        row = raw.loc[raw["Card ID"].map(normalize_card_id) == cid].iloc[0]
                        display = f"{cid} – {row.get('LastName', '')}, {row.get('FirstName', '')} – {row.get('Card Value', '')}"
                        # Use the standard selection label whenever the raw lookup is available.
                        if cid in load_import_data().index:
                            display = get_card_search_display(cid)
                    else:
                        display = f"{cid} – Missing from import"
                    combo = self._get_override_combo(mode, index)
                    combo.configure(values=[display])
                    combo.set(display)
        except Exception as exc:
            self.override_status_label.configure(text=f"Unable to refresh card labels: {exc}")

    def override_issues(self):
        include, exclude = self._get_force_include_ids(), self._get_force_exclude_ids()
        if not include and not exclude:
            return [], []
        return override_diagnostics(self._current_override_data(), self.get_filter_config(), include, exclude)

    def unresolved_include_error(self):
        try:
            _, errors = self.override_issues()
            for index, cid in enumerate(self.force_include_ids):
                if cid is None and self._get_override_search_var("include", index).get().strip():
                    errors.append(f"Force Include row {index + 1}: select a card from the search results or clear the search.")
            # Also require inclusion in the current scored pool; no stale/absent substitute.
            pool = self.controller.scored_df
            ids = self._get_force_include_ids()
            if ids and pool is not None and "Card ID" in pool.columns:
                available = set(pool["Card ID"].map(normalize_card_id))
                errors += [f"Force Include Card ID {cid}: unavailable in the current scored pool."
                           for cid in ids if cid not in available]
            return "\n".join(errors) or None
        except Exception as exc:
            return str(exc)

    def refresh_builder_status(self, force=False):
        state = self.capture_settings()
        editor = self.controller.frames.get("CustomizeModifiersFrame")
        weights_dirty = getattr(editor, "weights_unsaved", False)
        name = self.controller.active_profile_name
        signature = (state, name, weights_dirty, self._settings_has_saved,
                     self._settings_baseline, self._settings_load_error, id(self.controller.scored_df))
        if not force and signature == self._settings_last_display:
            return
        self._settings_last_display = deepcopy(signature)
        dirty = state != self._settings_baseline
        named = name != "Default" and self._settings_profile == name
        profile_text = name if named else "Default (built-in)"
        if weights_dirty:
            profile_text += " • editor has unsaved weights (not applied)"
        self.profile_label.configure(text=f"Profile: {profile_text}")
        status = "Unsaved roster changes" if dirty else ("Saved setup" if self._settings_has_saved else "Standard defaults")
        if dirty and state == self._settings_defaults:
            status += " — saving now clears this builder's saved setup only."
        if not named:
            status += " — Save As a named modifier profile before saving roster settings."
        if self._settings_load_error:
            status += f" — Load error: {self._settings_load_error}"
        self.settings_status_label.configure(text=status)
        self.settings_save_button.configure(state="normal" if named and not self._settings_load_error else "disabled")
        try:
            warnings, _ = self.override_issues()
            self.override_status_label.configure(text="\n".join(warnings))
        except Exception as exc:
            self.override_status_label.configure(text=f"Override check: {exc}")

    def _poll_builder_settings(self):
        if getattr(self.controller, "_visible_frame", None) == type(self).__name__:
            self.refresh_builder_status()
        self.after(350, self._poll_builder_settings)
