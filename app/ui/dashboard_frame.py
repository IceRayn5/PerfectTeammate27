import customtkinter as ctk
from pathlib import Path
import json
import threading
import urllib.error
import urllib.request
import webbrowser

try:
    from PIL import Image  # type: ignore
except ImportError:
    Image = None


APP_VERSION = "1.2.1"
GITHUB_OWNER = "IceRayn5"
GITHUB_REPO = "PerfectTeammate27"
LATEST_RELEASE_API = (
    f"https://api.github.com/repos/"
    f"{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
)


class DashboardFrame(ctk.CTkFrame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        self._logo_base_image = None
        self._logo_ctk = None
        self.logo_label = None
        self._rot_angle = 0.0
        self._rot_direction = 1
        self._rot_limit = 10.0
        self._rot_speed = 0.15
        self._logo_job = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)

        left_panel = ctk.CTkFrame(self, corner_radius=10)
        left_panel.grid(
            row=0,
            column=0,
            sticky="nsw",
            padx=20,
            pady=20,
        )

        ctk.CTkLabel(
            left_panel,
            text="Main Actions",
            font=("Segoe UI", 20, "bold"),
        ).pack(pady=(10, 20))

        self.import_button = ctk.CTkButton(
            left_panel,
            text="Import Card List",
            width=220,
            height=45,
            command=self._run_import_with_refresh,
        )
        self.import_button.pack(pady=10)

        self.path_button = ctk.CTkButton(
            left_panel,
            text="Change Import Path",
            width=220,
            height=45,
            command=self._change_import_path,
        )
        self.path_button.pack(pady=10)

        self.variant_button = ctk.CTkButton(
            left_panel,
            text="Add / Edit Variants",
            width=220,
            height=45,
            command=controller.show_variant_entries,
        )
        self.variant_button.pack(pady=10)

        self.mod_button = ctk.CTkButton(
            left_panel,
            text="Edit / Load Modifiers",
            width=220,
            height=45,
            command=controller.show_customize_modifiers,
        )
        self.mod_button.pack(pady=10)

        self.regular_button = ctk.CTkButton(
            left_panel,
            text="Build Regular Roster",
            width=220,
            height=45,
            command=self._open_regular_roster,
        )
        self.regular_button.pack(pady=10)

        self.cap_roster_button = ctk.CTkButton(
            left_panel,
            text="Cap Roster Builder",
            width=220,
            height=45,
            command=self._open_cap_roster,
        )
        self.cap_roster_button.pack(pady=10)

        self.slot_roster_button = ctk.CTkButton(
            left_panel,
            text="Slot Roster Builder",
            width=220,
            height=45,
            command=self._open_slot_roster,
        )
        self.slot_roster_button.pack(pady=10)

        self.view_button = ctk.CTkButton(
            left_panel,
            text="View Card List",
            width=220,
            height=45,
            command=self.controller.export_card_list,
        )
        self.view_button.pack(pady=10)

        self.instructions_button = ctk.CTkButton(
            left_panel,
            text="Instructions",
            width=220,
            height=45,
            command=self._show_instructions,
        )
        self.instructions_button.pack(pady=10)

        self.update_button = ctk.CTkButton(
            left_panel,
            text="Check for Updates",
            width=220,
            height=45,
            command=self._start_update_check,
        )
        self.update_button.pack(pady=10)

        # Keep the original 750 x 750 logo and animation intact. Compact
        # side-by-side status panels sit above it; scroll on shorter displays.
        right_stack = ctk.CTkScrollableFrame(self, corner_radius=10)
        right_stack.grid(row=0, column=1, sticky="nsew", padx=(0, 20), pady=20)
        right_stack.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(right_stack, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(0, weight=3)
        top.grid_columnconfigure(1, weight=2)
        status_box = ctk.CTkFrame(top, corner_radius=10)
        status_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        activity_box = ctk.CTkFrame(top, corner_radius=10)
        activity_box.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        ctk.CTkLabel(status_box, text="System Status",
                     font=("Segoe UI", 20, "bold")).pack(pady=(5, 2))
        ctk.CTkLabel(
            status_box,
            text=f"Perfect Teammate 27  |  v{APP_VERSION}",
            font=("Segoe UI", 12),
            text_color=("gray40", "gray70"),
            height=18,
        ).pack(pady=(0, 3))
        self.last_import_lbl = ctk.CTkLabel(status_box, text="No tracked import yet",
                                            font=("Segoe UI", 15), wraplength=420)
        self.last_import_lbl.pack()
        self.total_cards_lbl = ctk.CTkLabel(status_box, text="Owned: —",
                                            font=("Segoe UI", 15))
        self.total_cards_lbl.pack()
        self.last_changes_lbl = ctk.CTkLabel(status_box, text="", font=("Segoe UI", 14), wraplength=420)
        self.last_changes_lbl.pack()
        self.path_lbl = ctk.CTkLabel(status_box, text="Current Import Path: (not set)",
                                     font=("Segoe UI", 12), wraplength=425)
        self.path_lbl.pack(padx=8)
        self.import_changes_button = ctk.CTkButton(status_box, text="View Import Changes",
                                                   command=self._open_import_changes)
        self.import_changes_button.pack(pady=(3, 6))

        ctk.CTkLabel(activity_box, text="Recent Import Activity",
                     font=("Segoe UI", 18, "bold")).pack(pady=(5, 2))
        self.recent_labels = []
        for _ in range(5):
            label = ctk.CTkLabel(activity_box, text="", font=("Segoe UI", 13), anchor="w", height=21)
            label.pack(anchor="w", padx=10)
            self.recent_labels.append(label)
        ctk.CTkButton(activity_box, text="Quick Card Lookup",
                      command=self._open_quick_lookup).pack(pady=(3, 6))

        self._init_logo(right_stack)
        self.update_status_display()
        self._status_job = self.after(60000, self._refresh_activity_day)

    def _open_import_changes(self):
        from app.ui.ui_collection import open_changes
        open_changes(self)

    def _open_quick_lookup(self):
        from app.ui.ui_collection import open_lookup
        open_lookup(self)

    def _refresh_activity_day(self):
        self.update_status_display()
        self._status_job = self.after(60000, self._refresh_activity_day)

    def _run_import_with_refresh(self):
        self.controller.show_spinner("Importing card list...")
        try:
            # run_import already scores the new collection. Re-scoring it
            # here would unnecessarily repeat the work.
            if self.controller.run_import():
                self.update_status_display()
        finally:
            self.controller.hide_spinner()

    def _open_regular_roster(self):
        self.controller.show_spinner("Refreshing Scoring...")
        self.controller.refresh_scoring()
        self.controller.show_frame("RegularRosterBuilderFrame")

    def _open_cap_roster(self):
        self.controller.show_spinner("Refreshing Scoring...")
        self.controller.refresh_scoring()
        self.controller.show_frame("CapRosterBuilderFrame")

    def _open_slot_roster(self):
        self.controller.show_spinner("Refreshing Scoring...")
        self.controller.refresh_scoring()
        self.controller.show_frame("SlotRosterBuilderFrame")

    def _find_logo_path(self) -> Path:
        current_file = Path(__file__).resolve()

        candidates = [
            current_file.parent
            / "assets"
            / "Pictures"
            / "perfect_logo.png",

            current_file.parents[1]
            / "ui"
            / "assets"
            / "Pictures"
            / "perfect_logo.png",

            current_file.parents[2]
            / "app"
            / "ui"
            / "assets"
            / "Pictures"
            / "perfect_logo.png",
        ]

        for candidate in candidates:
            if candidate.exists():
                return candidate

        searched = "\n".join(str(path) for path in candidates)

        raise FileNotFoundError(
            "Perfect Teammate dashboard logo was not found.\n"
            f"Searched:\n{searched}"
        )

    def _init_logo(self, parent):
        if Image is None:
            print(
                "Dashboard logo could not load because "
                "Pillow is not installed."
            )
            return

        try:
            img_path = self._find_logo_path()
            base_size = 750

            with Image.open(img_path) as image:
                self._logo_base_image = image.convert("RGBA").resize(
                    (base_size, base_size),
                    Image.Resampling.LANCZOS,
                )

            self._logo_ctk = ctk.CTkImage(
                light_image=self._logo_base_image,
                dark_image=self._logo_base_image,
                size=(base_size, base_size),
            )

            self.logo_label = ctk.CTkLabel(
                parent,
                image=self._logo_ctk,
                text="",
            )
            self.logo_label.grid(
                row=1,
                column=0,
                pady=(25, 10),
            )

            print(
                "Dashboard logo loaded successfully from: "
                f"{img_path}"
            )

            self._logo_job = self.after(
                30,
                self._rotate_logo,
            )

        except Exception as exc:
            print(
                "Dashboard logo load failed:",
                repr(exc),
            )

    def _rotate_logo(self):
        if (
            self._logo_base_image is None
            or self.logo_label is None
        ):
            return

        try:
            self._rot_angle += (
                self._rot_direction
                * self._rot_speed
            )

            if self._rot_angle >= self._rot_limit:
                self._rot_direction = -1
            elif self._rot_angle <= -self._rot_limit:
                self._rot_direction = 1

            rotated = self._logo_base_image.rotate(
                self._rot_angle,
                resample=Image.Resampling.BICUBIC,
                expand=False,
            )

            self._logo_ctk = ctk.CTkImage(
                light_image=rotated,
                dark_image=rotated,
                size=rotated.size,
            )

            self.logo_label.configure(
                image=self._logo_ctk
            )

        except Exception as exc:
            print(
                "Dashboard logo rotation failed:",
                repr(exc),
            )
            return

        self._logo_job = self.after(
            30,
            self._rotate_logo,
        )

    @staticmethod
    def _version_tuple(version_text):
        """
        Convert tags such as v1.0.3 or 1.0.3 into a comparable tuple.
        Non-numeric suffixes are ignored.
        """
        cleaned = str(version_text).strip().lower()

        if cleaned.startswith("v"):
            cleaned = cleaned[1:]

        parts = []

        for piece in cleaned.split("."):
            digits = "".join(
                character
                for character in piece
                if character.isdigit()
            )

            if not digits:
                break

            parts.append(int(digits))

        while len(parts) < 3:
            parts.append(0)

        return tuple(parts[:3])

    def _show_instructions(self):
        """
        Show basic Perfect Teammate usage instructions in a scrollable window.
        """
        win = ctk.CTkToplevel(self)
        win.title("Perfect Teammate 27 Instructions")
        win.transient(self.winfo_toplevel())
        win.geometry("760x720")
        win.minsize(620, 540)
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(0, weight=1)

        content = ctk.CTkScrollableFrame(win)
        content.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=15,
            pady=(15, 8),
        )
        content.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            content,
            text="Perfect Teammate 27 Instructions",
            font=("Segoe UI", 24, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="w",
            padx=15,
            pady=(15, 5),
        )

        ctk.CTkLabel(
            content,
            text=(
                "Perfect Teammate is a roster-building and optimization tool "
                "for OOTP Baseball 27 Perfect Team."
            ),
            font=("Segoe UI", 14),
            justify="left",
            wraplength=680,
        ).grid(
            row=1,
            column=0,
            sticky="w",
            padx=15,
            pady=(0, 18),
        )

        sections = [
            (
                "1. Export Your Cards from OOTP",
                (
                    "Open OOTP Perfect Team and go to the Card Shop. "
                    "In the upper-right corner, click Export Cards to CSV "
                    "and save the file somewhere you can easily find it."
                ),
            ),
            (
                "2. Import Your Card List",
                (
                    "From the Perfect Teammate main screen, click Import Card List "
                    "and select the CSV file exported from OOTP. Perfect Teammate "
                    "will save the imported card data so you do not need to import "
                    "again every time the program opens."
                ),
            ),
            (
                "3. Change Import Path",
                (
                    "Use Change Import Path if you want Perfect Teammate to point "
                    "to a different OOTP export file. This is useful if you save "
                    "new exports to another location."
                ),
            ),
            (
                "4. Modifiers",
                (
                    "Modifiers control how strongly each individual statistic "
                    "affects a card's final score. Higher modifiers give that "
                    "statistic more influence. You can edit modifiers and save "
                    "different modifier profiles for later use."
                ),
            ),
            (
                "5. Variants",
                (
                    "Use Add / Edit Variants to identify upgraded versions of cards. "
                    "Variant limits can then be applied when building rosters."
                ),
            ),
            (
                "6. Regular Roster Builder",
                (
                    "Builds a standard roster from the eligible card pool using "
                    "your current filters, roster settings, modifiers, position "
                    "requirements, handedness settings, and other roster rules."
                ),
            ),
            (
                "7. Cap Roster Builder",
                (
                    "Builds the best roster possible under a selected salary cap. "
                    "The Lineup, SP, RP, and Bench percentages control how available "
                    "cap spending is distributed among those roster groups. "
                    "Strictness controls how strongly the optimizer follows that "
                    "allocation."
                ),
            ),
            (
                "8. Slot Roster Builder",
                (
                    "The Slot Roster Builder is designed for tournaments that "
                    "limit how many roster spots may come from each card tier. "
                    "The builder first defines the tournament's Slot Tier Limits, "
                    "then distributes those tier-or-lower entitlements among the "
                    "Lineup, SP, RP, and Bench before optimizing the final roster."
                ),
            ),
            (
                "8A. Slot Tier Limits",
                (
                    "Enter the number of Perfect, Diamond, Gold, Silver, Bronze, "
                    "and Iron slots allowed by the tournament. These limits must "
                    "add up exactly to the selected roster size before a roster "
                    "can be built. A tier slot means that tier OR LOWER. For "
                    "example, a Diamond slot may be filled by a Diamond, Gold, "
                    "Silver, Bronze, or Iron card. A Perfect slot may be filled "
                    "by any card tier. The tournament Slot Tier Limits are always "
                    "the hard rule and cannot be exceeded."
                ),
            ),
            (
                "8B. Allocation Weights",
                (
                    "The Lineup, SP, RP, and Bench Allocation Weights determine "
                    "how Perfect Teammate creates its recommended Slot Tier "
                    "Distribution. The default is Lineup 50, SP 30, RP 20, "
                    "Bench 0. These numbers are relative weights and do not need "
                    "to total 100. They are not permanent values assigned to card "
                    "tiers. After changing the weights, click Apply Weights to "
                    "generate a new recommended distribution."
                ),
            ),
            (
                "8C. Slot Tier Distribution Grid",
                (
                    "The distribution grid shows which roster group owns each "
                    "tournament tier entitlement. Only tiers actually used by the "
                    "tournament are displayed. Row totals must match the legal "
                    "roster structure, while column totals must match the Slot "
                    "Tier Limits. Green totals indicate a valid row or column; "
                    "red totals indicate an over-allocation or under-allocation. "
                    "Build Slot Roster remains disabled until the entire grid is "
                    "legal."
                ),
            ),
            (
                "8D. Editing the Distribution",
                (
                    "Use the up and down arrows beside any grid cell to adjust it "
                    "one slot at a time. You may also type directly into a cell. "
                    "Clear Grid to Zero resets the distribution grid without "
                    "changing the tournament Slot Tier Limits or Allocation "
                    "Weights. Effective Allocation shows the resulting share of "
                    "better-than-baseline tier opportunities represented by the "
                    "current valid grid."
                ),
            ),
            (
                "8E. Make Grid Legal",
                (
                    "After manually changing one or more grid cells, click "
                    "Make Grid Legal. Perfect Teammate will preserve the values "
                    "you deliberately changed and rebalance the remaining cells "
                    "with the smallest practical set of changes needed to make "
                    "every row and column legal again. If the edited choices "
                    "cannot be completed legally, the program will leave them "
                    "unchanged, explain the conflict, and keep Build Slot Roster "
                    "disabled."
                ),
            ),
            (
                "8F. Strictness",
                (
                    "Strictness controls how willing the optimizer is to move "
                    "tier entitlements BETWEEN Lineup, SP, RP, and Bench when a "
                    "better overall roster can be created. Available settings are "
                    "Very Strict, Strict, Balanced, Loose, and Very Loose. "
                    "Very Strict follows the distribution as closely as possible "
                    "and only moves entitlements when necessary. Looser settings "
                    "allow progressively more movement when player quality "
                    "justifies it."
                ),
            ),
            (
                "8G. Downward Substitution",
                (
                    "Downward substitution is separate from Strictness. A card "
                    "may legally fill a higher-tier entitlement with a lower-tier "
                    "card when that player creates a better or more workable "
                    "roster. Perfect Teammate uses escalating tolerances so a "
                    "one-tier drop may occur when justified, while two-tier or "
                    "larger drops require increasingly stronger reasons. This "
                    "allows exceptional lower-tier cards to win jobs without "
                    "allowing premium tournament slots to drift casually into "
                    "much lower tiers."
                ),
            ),
            (
                "8H. Roster Structure and Single-Tier Tournaments",
                (
                    "The distribution grid automatically respects the selected "
                    "roster size, number of pitchers, Min SP setting, and DH rule. "
                    "Min SP identifies how many pitcher spots are selected using "
                    "the starting-pitcher scoring role; additional starter-capable "
                    "pitchers may still be selected in the remaining pitcher "
                    "spots. If every tournament slot is the same card tier, use "
                    "the Regular Roster Builder instead. Perfect Teammate will "
                    "reject a single-tier setup in the Slot Roster Builder."
                ),
            ),
            (
                "9. View Card List",
                (
                    "Exports the currently scored card list to Excel so you can "
                    "review card scores, ratings, variants, and other information "
                    "outside the app."
                ),
            ),
            (
                "10. Check for Updates",
                (
                    "Use Check for Updates to compare your installed version of "
                    "Perfect Teammate with the latest public release on GitHub."
                ),
            ),
        ]

        row = 2

        for heading, body in sections:
            ctk.CTkLabel(
                content,
                text=heading,
                font=("Segoe UI", 16, "bold"),
            ).grid(
                row=row,
                column=0,
                sticky="w",
                padx=15,
                pady=(8, 3),
            )
            row += 1

            ctk.CTkLabel(
                content,
                text=body,
                font=("Segoe UI", 13),
                justify="left",
                wraplength=680,
            ).grid(
                row=row,
                column=0,
                sticky="w",
                padx=15,
                pady=(0, 8),
            )
            row += 1

        ctk.CTkLabel(
            content,
            text=(
                "Tip: After exporting a fresh card list from OOTP, import it again "
                "so Perfect Teammate is working with your current collection."
            ),
            font=("Segoe UI", 13, "bold"),
            justify="left",
            wraplength=680,
        ).grid(
            row=row,
            column=0,
            sticky="w",
            padx=15,
            pady=(15, 20),
        )

        close_frame = ctk.CTkFrame(
            win,
            fg_color="transparent",
        )
        close_frame.grid(
            row=1,
            column=0,
            sticky="ew",
            padx=15,
            pady=(0, 15),
        )
        close_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkButton(
            close_frame,
            text="Close",
            width=120,
            command=win.destroy,
        ).grid(
            row=0,
            column=0,
        )

        win.update_idletasks()
        win.lift()
        win.focus_force()

    def _start_update_check(self):
        """
        Run the GitHub request outside the UI thread so the dashboard
        does not freeze while waiting for the network.
        """
        self.update_button.configure(
            state="disabled",
            text="Checking...",
        )

        worker = threading.Thread(
            target=self._check_for_updates,
            daemon=True,
        )
        worker.start()

    def _check_for_updates(self):
        request = urllib.request.Request(
            LATEST_RELEASE_API,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": (
                    f"Perfect-Teammate-{APP_VERSION}"
                ),
            },
        )

        try:
            with urllib.request.urlopen(
                request,
                timeout=10,
            ) as response:
                payload = json.loads(
                    response.read().decode("utf-8")
                )

            latest_tag = str(
                payload.get("tag_name", "")
            ).strip()

            release_url = str(
                payload.get("html_url", "")
            ).strip()

            release_name = str(
                payload.get("name", "")
            ).strip()

            if not latest_tag:
                raise ValueError(
                    "GitHub did not return a release version."
                )

            current_version = self._version_tuple(
                APP_VERSION
            )
            latest_version = self._version_tuple(
                latest_tag
            )

            if latest_version > current_version:
                title = "Update Available"
                message = (
                    f"Perfect Teammate {latest_tag} is available.\n\n"
                    f"You are currently using v{APP_VERSION}."
                )
                allow_download = bool(release_url)
            elif latest_version == current_version:
                title = "Perfect Teammate Is Up to Date"
                message = (
                    f"You are using the latest version: "
                    f"v{APP_VERSION}."
                )
                allow_download = False
            else:
                title = "Development Version Detected"
                message = (
                    f"You are using v{APP_VERSION}, which is newer "
                    f"than the latest public release ({latest_tag})."
                )
                allow_download = False

            if release_name and release_name != latest_tag:
                message += f"\n\nLatest release: {release_name}"

            self.after(
                0,
                lambda: self._show_update_result(
                    title=title,
                    message=message,
                    release_url=release_url,
                    allow_download=allow_download,
                ),
            )

        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                detail = (
                    "No published GitHub release could be found."
                )
            else:
                detail = (
                    f"GitHub returned error {exc.code}."
                )

            self.after(
                0,
                lambda: self._show_update_error(detail),
            )

        except urllib.error.URLError:
            self.after(
                0,
                lambda: self._show_update_error(
                    "Perfect Teammate could not reach GitHub. "
                    "Check the internet connection and try again."
                ),
            )

        except Exception as exc:
            self.after(
                0,
                lambda error=str(exc): self._show_update_error(
                    "The update information could not be read.\n\n"
                    f"Details: {error}"
                ),
            )

    def _reset_update_button(self):
        self.update_button.configure(
            state="normal",
            text="Check for Updates",
        )

    def _show_update_result(
        self,
        title,
        message,
        release_url,
        allow_download,
    ):
        self._reset_update_button()

        win = ctk.CTkToplevel(self)
        win.title(title)
        win.transient(self.winfo_toplevel())
        win.grab_set()
        win.resizable(False, False)
        win.geometry("480x250")
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(0, weight=1)

        content = ctk.CTkFrame(win)
        content.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=15,
            pady=15,
        )
        content.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            content,
            text=title,
            font=("Segoe UI", 20, "bold"),
        ).grid(
            row=0,
            column=0,
            sticky="ew",
            padx=15,
            pady=(15, 10),
        )

        ctk.CTkLabel(
            content,
            text=message,
            font=("Segoe UI", 14),
            wraplength=410,
            justify="left",
        ).grid(
            row=1,
            column=0,
            sticky="ew",
            padx=15,
            pady=(0, 20),
        )

        button_frame = ctk.CTkFrame(
            content,
            fg_color="transparent",
        )
        button_frame.grid(
            row=2,
            column=0,
            pady=(0, 15),
        )

        if allow_download:
            ctk.CTkButton(
                button_frame,
                text="Open Download Page",
                width=170,
                command=lambda: webbrowser.open(
                    release_url,
                    new=2,
                ),
            ).pack(
                side="left",
                padx=(0, 8),
            )

        ctk.CTkButton(
            button_frame,
            text="Close",
            width=100,
            command=win.destroy,
        ).pack(side="left")

        win.update_idletasks()
        win.lift()
        win.focus_force()

    def _show_update_error(self, message):
        self._reset_update_button()

        win = ctk.CTkToplevel(self)
        win.title("Update Check Failed")
        win.transient(self.winfo_toplevel())
        win.grab_set()
        win.resizable(False, False)
        win.geometry("460x220")

        ctk.CTkLabel(
            win,
            text="Update Check Failed",
            font=("Segoe UI", 20, "bold"),
        ).pack(pady=(20, 10))

        ctk.CTkLabel(
            win,
            text=message,
            font=("Segoe UI", 14),
            wraplength=400,
            justify="left",
        ).pack(
            padx=20,
            pady=(0, 20),
            fill="x",
        )

        ctk.CTkButton(
            win,
            text="Close",
            width=100,
            command=win.destroy,
        ).pack(pady=(0, 20))

        win.update_idletasks()
        win.lift()
        win.focus_force()

    def _change_import_path(self):
        from tkinter import filedialog
        from app.util.settings import Settings

        selected = filedialog.askopenfilename(
            title="Select new OOTP card file",
            filetypes=[
                (
                    "CSV or Excel",
                    "*.csv *.xlsx *.xlsm",
                )
            ],
        )

        if selected:
            settings = Settings()
            settings.import_path = selected
            settings.save()

        self.update_status_display()

    def update_status_display(self):
        from pathlib import Path
        from app.util.settings import Settings
        from app.backend.collection_history import read_state, recent_days, summary_text
        from app.ui.ui_collection import display_time

        settings = Settings()
        try:
            state = read_state()
        except Exception as exc:
            self.last_import_lbl.configure(text="Import tracking unavailable")
            self.total_cards_lbl.configure(text="Owned: —")
            self.last_changes_lbl.configure(text=str(exc))
            self.path_lbl.configure(text=f"Current Import Path: {settings.import_path}")
            self.import_changes_button.configure(state="disabled")
            for label in self.recent_labels:
                label.configure(text="—")
            return

        if state:
            latest = state["latest"]
            filename = Path(latest["source"]).name
            self.last_import_lbl.configure(
                text=f"Last Import: {display_time(latest['timestamp'])} · {filename}")
            self.total_cards_lbl.configure(
                text=f"Owned: {state['owned_count']:,} out of {state['catalog_count']:,}  ·  Copies: {state['total_copies']:,}")
            text = summary_text(latest)
            if latest["notices"]:
                text += f" · {len(latest['notices'])} override notices"
            self.last_changes_lbl.configure(text=text)
            self.import_changes_button.configure(state="normal")
        else:
            self.last_import_lbl.configure(text="No tracked import yet")
            self.total_cards_lbl.configure(text="Owned: —")
            self.last_changes_lbl.configure(text="First successful import establishes the baseline.")
            self.import_changes_button.configure(state="disabled")
        self.path_lbl.configure(text=f"Current Import Path: {settings.import_path}")
        for label, (day, summary) in zip(self.recent_labels, recent_days(state)):
            label.configure(text=f"{day.strftime('%a, %b %d')}   {summary}")
