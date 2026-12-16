"""Small, manual-only distance diagnostic UI; all data comes from Controller."""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from prototypes.contact_distance_delta_002.minimap_control import MinimapControl
from prototypes.visual_position.selection_ui import enable_dpi, owner, pick


BACKGROUND = "#11151d"
PANEL = "#1b2230"
TEXT = "#e8edf5"
MUTED = "#a5b1c2"
ACCENT = "#77c6fa"
AMBER = "#f1c47b"
RED = "#ff9595"
MAX_ROWS = 100
POLL_MS = 250
STATE_LABELS = {
    "recent": "Points récents",
    "old": "Points anciens",
    "missing": "Position absente",
    "invalid": "Invalide",
}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _age(value: Any) -> str:
    seconds = _number(value)
    if seconds is None or seconds < 0:
        return "—"
    return f"{seconds:.1f} s"


def _plain(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def _distance(row: dict[str, Any]) -> str:
    value = _number(row.get("approximateMeters"))
    if row.get("state") not in ("recent", "old") or value is None or value < 0:
        return "—"
    return f"≈ {value:.1f} m"


class DistanceApp:
    """Tk widgets only; this class does not inspect the game or capture traffic."""

    def __init__(self, root: tk.Tk, controller: Any) -> None:
        self.root = root
        self.controller = controller
        self._closed = False
        self._after_id: str | None = None
        self._interfaces: list[dict[str, Any]] = []
        self._rows: dict[str, dict[str, Any]] = {}
        self._running = False
        self._ui_error = ""
        self._last_own = ""
        self._last_details = ""

        root.title("Test distance — A2 pigeon radar")
        root.attributes("-topmost", True)
        root.geometry("860x650")
        root.minsize(760, 570)
        root.configure(background=BACKGROUND)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._configure_style()
        self._build()
        self.refresh_interfaces()
        self.refresh()
        root.bind("<Map>", self._configure_titlebar, add="+")

    def _configure_titlebar(self, event: tk.Event) -> None:
        """Brand this window only; retain native resize and caption buttons."""
        if event.widget is not self.root:
            return
        try:
            self.root.iconbitmap(default=str(Path(__file__).parent / "assets/app_icon.ico"))
        except tk.TclError:
            pass
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            set_attribute = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
            set_attribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                      ctypes.c_void_p, wintypes.DWORD]
            set_attribute.restype = ctypes.c_long
            get_parent = ctypes.WinDLL("user32").GetParent
            get_parent.argtypes = [wintypes.HWND]
            get_parent.restype = wintypes.HWND
            handle = get_parent(self.root.winfo_id())
            # DWM: dark frame, caption #191928 (radar theme), white text.
            for attribute, value in ((20, 1), (35, 0x00281919), (36, 0x00FFFFFF)):
                color = wintypes.DWORD(value)
                set_attribute(handle, attribute, ctypes.byref(color), ctypes.sizeof(color))
        except (OSError, ValueError, tk.TclError):
            pass  # Older Windows keeps its native frame; diagnostic remains usable.

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Distance.TFrame", background=BACKGROUND)
        style.configure("Distance.TLabel", background=BACKGROUND, foreground=TEXT,
                        font=("Segoe UI", 10))
        style.configure("Muted.Distance.TLabel", foreground=MUTED)
        style.configure("Title.Distance.TLabel", font=("Segoe UI", 16, "bold"))
        style.configure("Hint.Distance.TLabel", foreground=AMBER, font=("Segoe UI", 9))
        style.configure("Distance.TButton", background=PANEL, foreground=TEXT,
                        borderwidth=0, padding=(12, 7), font=("Segoe UI", 10))
        style.map("Distance.TButton", background=[("active", "#303f54")],
                  foreground=[("disabled", "#687587")])
        style.configure("Distance.TCombobox", fieldbackground=PANEL, background=PANEL,
                        foreground=TEXT, arrowcolor=TEXT, padding=6)
        style.map("Distance.TCombobox", fieldbackground=[("readonly", PANEL)],
                  foreground=[("disabled", MUTED), ("readonly", TEXT)],
                  selectbackground=[("readonly", PANEL)],
                  selectforeground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", PANEL)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", "#304967")
        style.configure("Distance.Treeview", background=PANEL, fieldbackground=PANEL,
                        foreground=TEXT, borderwidth=0, rowheight=29,
                        font=("Segoe UI", 10))
        style.configure("Distance.Treeview.Heading", background="#263246",
                        foreground=TEXT, relief="flat", font=("Segoe UI", 9, "bold"))
        style.map("Distance.Treeview", background=[("selected", "#304967")],
                  foreground=[("selected", "#ffffff")])
        style.map("Distance.Treeview.Heading", background=[("active", "#30405a")])
        style.configure("Distance.Vertical.TScrollbar", background="#354258",
                        troughcolor=PANEL, borderwidth=0, arrowcolor=TEXT)

    def _build(self) -> None:
        outer = ttk.Frame(self.root, style="Distance.TFrame", padding=16)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(7, weight=1)

        ttk.Label(outer, text="Test distance", style="Title.Distance.TLabel").grid(
            row=0, column=0, sticky="w")
        ttk.Label(outer, text="Distances estimées · la position des contacts peut dater",
                  style="Muted.Distance.TLabel").grid(row=1, column=0, sticky="w", pady=(2, 12))

        controls = ttk.Frame(outer, style="Distance.TFrame")
        controls.grid(row=2, column=0, sticky="ew")
        controls.columnconfigure(0, weight=1)
        self.interface = ttk.Combobox(controls, state="readonly", style="Distance.TCombobox")
        self.interface.grid(row=0, column=0, sticky="ew", padx=(0, 7))
        self.interface.set("Choisir une interface…")
        self.interface.bind("<<ComboboxSelected>>", lambda _event: self._sync_controls())
        self.refresh_button = ttk.Button(controls, text="Actualiser", command=self.refresh_interfaces,
                                         style="Distance.TButton")
        self.refresh_button.grid(row=0, column=1, padx=(0, 7))
        self.start_button = ttk.Button(controls, text="Démarrer", command=self.start,
                                       style="Distance.TButton", state="disabled")
        self.start_button.grid(row=0, column=2, padx=(0, 7))
        self.stop_button = ttk.Button(controls, text="Arrêter", command=self.stop,
                                      style="Distance.TButton", state="disabled")
        self.stop_button.grid(row=0, column=3)
        if getattr(self.controller, "read_only", False):
            controls.grid_remove()
            visual = ttk.Frame(outer, style="Distance.TFrame")
            visual.grid(row=2, column=0, sticky="ew")
            visual.columnconfigure(2, weight=1)
            self.xy_channel = None
            self.xy_select = ttk.Button(visual, text="Minicarte…", command=self._select_xy,
                                        style="Distance.TButton", state="disabled")
            self.xy_select.grid(row=0, column=0)
            self.xy_stop = ttk.Button(visual, text="Arrêter XY", command=lambda: self._send_xy(self.xy_channel),
                                      style="Distance.TButton", state="disabled")
            self.xy_stop.grid(row=0, column=1, padx=6)
            self.xy_status = ttk.Label(visual, style="Muted.Distance.TLabel", wraplength=480)
            self.xy_status.grid(row=0, column=2, sticky="w")

        self.status = tk.StringVar(value="En attente · aucune capture démarrée")
        self.status_label = ttk.Label(outer, textvariable=self.status, wraplength=800,
                                      style="Muted.Distance.TLabel")
        self.status_label.grid(row=3, column=0, sticky="ew", pady=(8, 10))

        self.own_text = self._text(outer, height=3)
        self.own_text.grid(row=4, column=0, sticky="ew")

        ttk.Label(outer,
                  text=("≈ m = unités ÷ 100 · convention non calibrée localement"
                        if getattr(self.controller, "read_only", False) else
                        "≈ m = unités ÷ 100 · convention non calibrée localement · session limitée à 10 min"),
                  style="Hint.Distance.TLabel", wraplength=800).grid(
                      row=5, column=0, sticky="ew", pady=(10, 4))
        ttk.Label(outer,
                  text="Orange dès 2 s. En XY, l’âge de ta position correspond à l’image de la minicarte.",
                  style="Muted.Distance.TLabel", wraplength=800).grid(
                      row=6, column=0, sticky="ew", pady=(0, 8))

        table_frame = ttk.Frame(outer, style="Distance.TFrame")
        table_frame.grid(row=7, column=0, sticky="nsew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        columns = ("name", "faction", "distance", "own_age", "contact_age", "state")
        self.table = ttk.Treeview(table_frame, columns=columns, show="headings",
                                  selectmode="browse", height=7, style="Distance.Treeview")
        specs = (
            ("name", "Contact", 180, 110, "w"),
            ("faction", "Faction (code)", 95, 80, "center"),
            ("distance", "Dernière distance", 135, 120, "e"),
            ("own_age", "Âge soi", 90, 75, "e"),
            ("contact_age", "Âge contact", 95, 85, "e"),
            ("state", "État des points", 140, 120, "w"),
        )
        for key, title, width, minimum, anchor in specs:
            self.table.heading(key, text=title, anchor=anchor)
            self.table.column(key, width=width, minwidth=minimum, anchor=anchor,
                              stretch=key in ("name", "state"))
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview,
                               style="Distance.Vertical.TScrollbar")
        scroll.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        for tag, color in (("recent", ACCENT), ("old", AMBER),
                           ("missing", MUTED), ("invalid", RED)):
            self.table.tag_configure(tag, foreground=color)
        self.table.bind("<<TreeviewSelect>>", lambda _event: self._show_details())

        self.count = tk.StringVar(value="0 contact reçu")
        ttk.Label(outer, textvariable=self.count, style="Muted.Distance.TLabel").grid(
            row=8, column=0, sticky="ew", pady=(7, 5))
        self.details = self._text(outer, height=4)
        self.details.grid(row=9, column=0, sticky="ew")
        self.warning = tk.StringVar()
        ttk.Label(outer, textvariable=self.warning, style="Hint.Distance.TLabel",
                  wraplength=800).grid(row=10, column=0, sticky="ew", pady=(7, 0))
        self._set_text(self.details, "Sélectionner un contact pour consulter les unités brutes, la carte et les sources.")

    @staticmethod
    def _text(parent: tk.Misc, *, height: int) -> tk.Text:
        return tk.Text(parent, height=height, wrap="word", background=PANEL,
                       foreground=TEXT, insertbackground=TEXT, selectbackground="#304967",
                       relief="flat", borderwidth=0, padx=10, pady=8,
                       font=("Segoe UI", 9), state="disabled", cursor="arrow")

    @staticmethod
    def _set_text(widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def _select_xy(self):
        channel = self.xy_channel

        def finish(rect):
            try:
                if rect and 100 <= rect[2] == rect[3] <= 640:
                    window = owner(rect)
                    if window:
                        self._send_xy(channel, rect, window)
                    else:
                        self._ui_error = "Dégage la minicarte et recommence."
                elif rect:
                    self._ui_error = "Encadre la minicarte dans un carré de 100 à 640 px."
            finally:
                self.root.deiconify()

        pick(self.root, True, finish)

    def _send_xy(self, channel, rect=None, window=0):
        if not channel or channel != self.xy_channel:
            return
        try:
            control = MinimapControl(channel)
            try:
                control.send(rect, window)
                self._ui_error = ""
            finally:
                control.close()
        except (OSError, ValueError):
            self._ui_error = "Commande XY indisponible. Réessaie."

    def _sync_controls(self) -> None:
        if getattr(self.controller, "read_only", False):
            return
        selected = 0 <= self.interface.current() < len(self._interfaces)
        self.interface.configure(state="disabled" if self._running else "readonly")
        self.refresh_button.configure(state="disabled" if self._running else "normal")
        self.start_button.configure(state="normal" if selected and not self._running else "disabled")
        self.stop_button.configure(state="normal" if self._running else "disabled")

    def refresh_interfaces(self) -> None:
        if getattr(self.controller, "read_only", False):
            return
        if self._closed or self._running:
            return
        previous = self.interface.current()
        previous_id = self._interfaces[previous]["id"] if 0 <= previous < len(self._interfaces) else None
        try:
            self._interfaces = list(self.controller.interfaces())
            self._ui_error = ""
        except Exception as exc:
            self._interfaces = []
            self._ui_error = f"Interfaces indisponibles : {exc}"
        values = [f"{item.get('name') or item['id']}  [{item['id']}]" for item in self._interfaces]
        self.interface.configure(values=values)
        self.interface.set("Choisir une interface…" if values else "Aucune interface disponible")
        if previous_id is not None:
            for index, item in enumerate(self._interfaces):
                if item["id"] == previous_id:
                    self.interface.current(index)
                    break
        self._sync_controls()
        if self._ui_error:
            self.status.set(self._ui_error)
            self.status_label.configure(foreground=RED)

    def start(self) -> None:
        if self._closed or self._running:
            return
        selected = self.interface.current()
        if not 0 <= selected < len(self._interfaces):
            self._ui_error = "Choisir manuellement une interface avant de démarrer."
            self.status.set(self._ui_error)
            return
        try:
            self.controller.start(self._interfaces[selected]["id"])
            self._ui_error = ""
        except Exception as exc:
            self._ui_error = f"Démarrage impossible : {exc}"
        self._render_view()

    def stop(self) -> None:
        if self._closed:
            return
        try:
            self.controller.stop()
            self._ui_error = ""
        except Exception as exc:
            self._ui_error = f"Arrêt : {exc}"
        self._render_view()

    def refresh(self) -> None:
        if self._closed:
            return
        self._render_view()
        self._after_id = self.root.after(POLL_MS, self.refresh)

    def _render_view(self) -> None:
        try:
            view = self.controller.view()
        except Exception as exc:
            self.status.set(f"Vue indisponible : {exc}")
            self.status_label.configure(foreground=RED)
            self._render_rows([])
            self._set_text(self.own_text, "Dernier point propre : indisponible")
            self._last_own = ""
            self.count.set("Contacts indisponibles")
            return
        self._running = bool(view.get("running"))
        self._sync_controls()
        if getattr(self.controller, "read_only", False):
            visual = view.get("visual") or {}
            self.xy_channel = visual.get("channel")
            self.xy_select.configure(state="normal" if self.xy_channel else "disabled")
            self.xy_stop.configure(state="normal" if visual.get("active") else "disabled")
            self.xy_status.configure(text=visual.get("message") or (
                "Suivi XY indisponible · distance 3D" if self._running else
                "Démarre le radar pour sélectionner la minicarte."))
            if not self._running:
                self._ui_error = ""
        error = self._ui_error or view.get("error")
        default_status = "Capture en cours" if self._running else "En attente · aucune capture démarrée"
        status = view.get("status") or default_status
        if self._running and view.get("visual") and status.startswith("Lecture active"):
            status = "Lecture active · tu peux fermer cette fenêtre sans interrompre le suivi."
        self.status.set(str(error or status))
        self.status_label.configure(foreground=RED if error else ACCENT if self._running else MUTED)
        warning = view.get("warning")
        self.warning.set(_plain(warning) if warning else "")

        own_lines = []
        for own in view.get("own", []):
            coordinates = own.get("coordinates") or {}
            xyz = [_number(coordinates.get(axis)) for axis in ("x", "y", "z")]
            position = " · ".join(f"{axis.upper()} {value:.2f}" for axis, value in zip(("x", "y", "z"), xyz)) if all(value is not None for value in xyz) else "XYZ absents"
            own_lines.append(f"Soi : {own.get('name') or 'identité sans nom'} · carte {_plain(own.get('mapId'))}\n"
                             f"Dernier point : {position} · âge {_age(own.get('ageSeconds'))} · source {_plain(own.get('source'))}")
        own_text = "\n".join(own_lines) or "Soi : identité ou position non reçue\nDernier point : X — · Y — · Z — · âge —"
        if own_text != self._last_own:
            self._set_text(self.own_text, own_text)
            self._last_own = own_text

        contacts = view.get("contacts", [])
        self._render_rows(contacts[:MAX_ROWS])
        self.count.set(f"{len(contacts)} contact(s) reçu(s) · {min(len(contacts), MAX_ROWS)} affiché(s), apparitions les plus récentes")

    def _render_rows(self, contacts: list[dict[str, Any]]) -> None:
        rows = {str(row["key"]): row for row in contacts}
        for item in self.table.get_children():
            if item not in rows:
                self.table.delete(item)
        for index, (key, row) in enumerate(rows.items()):
            state = row.get("state", "missing")
            label = _distance(row)
            if label != "—" and getattr(self.controller, "read_only", False):
                label = ("XY " if row.get("ownSource") == "XY minicarte" else "3D ") + label
            values = (row.get("name") or "Sans nom", _plain(row.get("factionCode")),
                      label, _age(row.get("ownAgeSeconds")),
                      _age(row.get("contactAgeSeconds")), STATE_LABELS.get(state, "Inconnu"))
            if self.table.exists(key):
                self.table.item(key, values=values, tags=(state,))
                self.table.move(key, "", index)
            else:
                self.table.insert("", index, iid=key, values=values, tags=(state,))
        self._rows = rows
        self._show_details()

    def _show_details(self) -> None:
        selection = self.table.selection()
        row = self._rows.get(selection[0]) if selection else None
        if row is None:
            content = "Sélectionner un contact pour consulter les unités brutes, la carte et les sources."
        else:
            raw = _number(row.get("distanceGameUnits"))
            units = f"{raw:.2f}" if raw is not None and raw >= 0 and row.get("state") in ("recent", "old") else "—"
            content = (f"{row.get('name') or 'Sans nom'} · distance des derniers points : {units} unités · carte : {_plain(row.get('mapStatus'))}\n"
                       f"Source soi : {_plain(row.get('ownSource'))}\n"
                       f"Source contact : {_plain(row.get('contactSource'))}\n"
                       "Un flux commun ne confirme pas une carte commune. Les âges datent la réception des points.")
        if content != self._last_details:
            self._set_text(self.details, content)
            self._last_details = content

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self.controller.close() is False:
                self._ui_error = "Arrêt du lecteur en cours. Réessayer de fermer dans un instant."
                self._render_view()
                return
        except Exception as exc:
            self._ui_error = f"Fermeture : {exc}"
            self._render_view()
            return
        self._closed = True
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None
        self.root.destroy()


def create_app(root: tk.Tk, controller: Any = None) -> DistanceApp:
    """Create the window without starting a capture or entering Tk's main loop."""
    if controller is None:
        if __package__:
            from .runtime import Controller
        else:
            from runtime import Controller
        controller = Controller()
    return DistanceApp(root, controller)


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--shared', help='Read the autonomous POC snapshot without starting capture')
    args = parser.parse_args()
    controller = None
    if args.shared:
        if __package__:
            from .shared_view import SharedViewController
        else:
            from shared_view import SharedViewController
        controller = SharedViewController(args.shared)
        enable_dpi()
    root = tk.Tk()
    try:
        create_app(root, controller)
    except Exception:
        root.destroy()
        raise
    root.mainloop()


if __name__ == "__main__":
    main()
