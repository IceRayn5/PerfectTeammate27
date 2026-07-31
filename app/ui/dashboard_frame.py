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


APP_VERSION = "1.0.3"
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

        self.update_button = ctk.CTkButton(
            left_panel,
            text="Check for Updates",
            width=220,
            height=45,
            command=self._start_update_check,
        )
        self.update_button.pack(pady=10)

        right_stack = ctk.CTkFrame(self, corner_radius=10)
        right_stack.grid(
            row=0,
            column=1,
            sticky="n",
            padx=20,
            pady=20,
        )
        right_stack.grid_columnconfigure(0, weight=1)

        status_box = ctk.CTkFrame(right_stack, corner_radius=10)
        status_box.grid(row=0, column=0, sticky="ew")
        status_box.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            status_box,
            text="System Status",
            font=("Segoe UI", 20, "bold"),
        ).pack(pady=(10, 10))

        self.last_import_lbl = ctk.CTkLabel(
            status_box,
            text="Last import: (none)",
            font=("Segoe UI", 16),
        )
        self.last_import_lbl.pack(pady=5)

        self.total_cards_lbl = ctk.CTkLabel(
            status_box,
            text="Total cards: 0",
            font=("Segoe UI", 16),
        )
        self.total_cards_lbl.pack(pady=5)

        self.path_lbl = ctk.CTkLabel(
            status_box,
            text="Current Import Path: (not set)",
            font=("Segoe UI", 16),
        )
        self.path_lbl.pack(pady=5)

        self._init_logo(right_stack)
        self.update_status_display()

    def _run_import_with_refresh(self):
        self.controller.show_spinner("Importing card list...")
        self.controller.run_import()
        self.controller.refresh_scoring()
        self.update_status_display()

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
        from app.util.settings import Settings

        settings = Settings()

        self.last_import_lbl.configure(
            text=(
                "Last import: "
                f"{settings.last_import_timestamp or '(none)'}"
            )
        )

        self.total_cards_lbl.configure(
            text=(
                "Total cards: "
                f"{settings.total_cards_last_import}"
            )
        )

        self.path_lbl.configure(
            text=(
                "Current Import Path: "
                f"{settings.import_path}"
            )
        )