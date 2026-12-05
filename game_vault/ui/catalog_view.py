from typing import Callable
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango
from game_vault.api.cover_loader import CoverLoader
from game_vault.db.store import GameRecord


class GameCard(Gtk.Button):
    def __init__(self, game: GameRecord, loader: CoverLoader, on_click: Callable[[GameRecord], None]) -> None:
        super().__init__()
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.get_style_context().add_class("card-wrapper-btn")
        self.connect("clicked", lambda *_: on_click(game))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.get_style_context().add_class("game-card")
        box.set_size_request(220, 215)

        frame = Gtk.Box()
        frame.get_style_context().add_class("game-cover-frame")
        frame.set_size_request(204, 118)
        img = Gtk.Image.new_from_icon_name("applications-games", Gtk.IconSize.DIALOG)
        img.set_halign(Gtk.Align.CENTER)
        img.set_valign(Gtk.Align.CENTER)
        frame.pack_start(img, True, True, 0)
        box.pack_start(frame, False, False, 0)
        loader.load_async(game.cover_url, 204, 118, lambda pix: img.set_from_pixbuf(pix) if pix else None)

        title = Gtk.Label(label=game.name, xalign=0.0, yalign=0.0)
        title.get_style_context().add_class("game-title")
        title.set_line_wrap(True)
        title.set_lines(2)
        title.set_ellipsize(Pango.EllipsizeMode.END)
        title.set_max_width_chars(22)
        box.pack_start(title, True, True, 0)

        meta = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        yr = Gtk.Label(label=str(game.release_year or "—"), xalign=0.0)
        yr.get_style_context().add_class("game-meta")
        rt = Gtk.Label(label=f"★ {game.rating:.0f}%" if game.rating > 0 else "", xalign=1.0)
        rt.get_style_context().add_class("game-rating")
        meta.pack_start(yr, True, True, 0)
        meta.pack_end(rt, False, False, 0)
        box.pack_end(meta, False, False, 0)
        self.add(box)


class CatalogGridView(Gtk.Box):
    def __init__(self, loader: CoverLoader, on_select: Callable[[GameRecord], None], on_more: Callable[[], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._loader, self._on_select = loader, on_select
        self._status = Gtk.Label(label="", xalign=0.0)
        self._status.get_style_context().add_class("game-meta")
        self._status.set_margin_start(12)
        self._status.set_margin_top(6)
        self.pack_start(self._status, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_shadow_type(Gtk.ShadowType.NONE)
        scroll.set_overlay_scrolling(False)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._flow = Gtk.FlowBox()
        self._flow.set_valign(Gtk.Align.START)
        self._flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._flow.set_min_children_per_line(2)
        self._flow.set_max_children_per_line(6)
        self._flow.set_column_spacing(10)
        self._flow.set_row_spacing(10)
        scroll.add(self._flow)
        for w in (scroll, scroll.get_child(), self._flow):
            if w:
                w.connect("draw", lambda _w, cr: (cr.set_source_rgb(0.961, 0.949, 0.922), cr.paint(), False)[-1])
        vp = scroll.get_child() if "scroll" in locals() else sc.get_child()
        if vp:
            if hasattr(vp, "set_shadow_type"):
                vp.set_shadow_type(Gtk.ShadowType.NONE)
            vp.connect("draw", lambda w, cr: (cr.set_source_rgb(0.961, 0.949, 0.922), cr.paint(), False)[-1])
        self.pack_start(scroll, True, True, 0)

        self._more = Gtk.Button(label="Загрузить ещё")
        self._more.get_style_context().add_class("bevel-btn")
        self._more.connect("clicked", lambda *_: on_more())
        self._more.set_halign(Gtk.Align.CENTER)
        self._more.set_margin_bottom(8)
        self.pack_start(self._more, False, False, 0)

    def set_status(self, text: str) -> None:
        self._status.set_text(text)

    def render_games(self, games: list[GameRecord], append: bool = False) -> None:
        if not append:
            for c in self._flow.get_children():
                self._flow.remove(c)
        for g in games:
            self._flow.add(GameCard(g, self._loader, self._on_select))
        self._flow.show_all()
