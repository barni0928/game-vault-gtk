from dataclasses import dataclass
from typing import Callable
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
from game_vault.i18n import tr

GENRES = [
    ("All", "genre_all"),
    ("Action", "genre_action"),
    ("Adventure", "genre_adventure"),
    ("RPG", "genre_rpg"),
    ("Shooter", "genre_shooter"),
    ("Strategy", "genre_strategy"),
    ("Indie", "genre_indie"),
    ("Simulation", "genre_simulation"),
    ("Racing", "genre_racing"),
    ("Sports", "genre_sports"),
]
PLATFORMS = [
    ("All", "plat_all"),
    ("PC", None),
    ("PlayStation 5", None),
    ("Xbox Series S/X", None),
    ("Nintendo Switch", None),
]
SORTS = ["popularity", "rating", "release_date", "title"]

@dataclass(frozen=True)
class FilterState:
    genre: str = "All"
    platform: str = "All"
    year_from: int = 1995
    year_to: int = 2026
    sort_by: str = "popularity"

class FilterSidebar(Gtk.Box):
    def __init__(self, lang: str, on_apply: Callable[[FilterState], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._on_apply = on_apply
        self.set_size_request(220, -1)
        self.get_style_context().add_class("sidebar-panel")
        self.set_border_width(12)

        self._genre, self._plat, self._sort = Gtk.ComboBoxText(), Gtk.ComboBoxText(), Gtk.ComboBoxText()
        for val, key in GENRES:
            self._genre.append(val, tr(lang, key))
        self._genre.set_active_id("All")
        for val, key in PLATFORMS:
            self._plat.append(val, tr(lang, key) if key else val)
        self._plat.set_active_id("All")
        for k in SORTS:
            self._sort.append(k, tr(lang, f"sort_{k}"))
        self._sort.set_active_id("popularity")

        self._y_from, self._y_to = Gtk.SpinButton.new_with_range(1975, 2030, 1), Gtk.SpinButton.new_with_range(1975, 2030, 1)
        self._y_from.set_value(1995)
        self._y_to.set_value(2026)

        for key, w in (("genre", self._genre), ("platform", self._plat), ("year_from", self._y_from), ("year_to", self._y_to), ("sort", self._sort)):
            lbl = Gtk.Label(label=tr(lang, key), xalign=0.0)
            lbl.get_style_context().add_class("filter-section-title")
            self.pack_start(lbl, False, False, 0)
            self.pack_start(w, False, False, 0)

        btn = Gtk.Button(label=tr(lang, "apply"))
        btn.get_style_context().add_class("accent-action")
        btn.connect("clicked", lambda *_: self._on_apply(self.get_state()))
        self.pack_start(btn, False, False, 6)

    def get_state(self) -> FilterState:
        return FilterState(self._genre.get_active_id() or "All", self._plat.get_active_id() or "All",
                           int(self._y_from.get_value()), int(self._y_to.get_value()), self._sort.get_active_id() or "popularity")
