import threading
from typing import Callable
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango
from game_vault.api.cover_loader import CoverLoader
from game_vault.api.rawg_client import RawgClient
from game_vault.db.store import GameRecord
from game_vault.i18n import tr
from game_vault.plugins.json_provider import JsonSourceProvider, ReleaseOption

class ReleaseDialog(Gtk.Dialog):
    def __init__(self, parent: Gtk.Window, game: GameRecord, rawg: RawgClient, loader: CoverLoader,
                 provider: JsonSourceProvider, lang: str, on_download: Callable) -> None:
        super().__init__(title=game.name, transient_for=parent, flags=Gtk.DialogFlags.MODAL)
        self.set_default_size(780, 560)
        self._game, self._rawg, self._loader, self._provider, self._lang, self._on_dl = game, rawg, loader, provider, lang, on_download
        area = self.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        cover_img = Gtk.Image.new_from_icon_name("applications-games", Gtk.IconSize.DIALOG)
        cover_img.set_size_request(140, 175)
        loader.load_async(game.cover_url, 140, 175, lambda p: cover_img.set_from_pixbuf(p) if p else None)
        top.pack_start(cover_img, False, False, 0)

        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        meta = f"{game.release_year or '—'} • ★ {game.rating:.0f} • {', '.join(game.genres)}"
        info_box.pack_start(Gtk.Label(label=meta, xalign=0.0), False, False, 0)
        self._desc_lbl = Gtk.Label(label=tr(lang, "loading"), xalign=0.0, yalign=0.0)
        self._desc_lbl.set_line_wrap(True)
        self._desc_lbl.set_max_width_chars(68)
        desc_sc = Gtk.ScrolledWindow()
        desc_sc.set_shadow_type(Gtk.ShadowType.NONE)
        desc_sc.set_overlay_scrolling(False)
        desc_sc.set_size_request(-1, 110)
        desc_sc.add(self._desc_lbl)
        info_box.pack_start(desc_sc, True, True, 0)
        top.pack_start(info_box, True, True, 0)
        area.pack_start(top, False, False, 0)

        shots_sc = Gtk.ScrolledWindow()
        shots_sc.set_shadow_type(Gtk.ShadowType.NONE)
        shots_sc.set_overlay_scrolling(False)
        shots_sc.set_size_request(-1, 115)
        self._shots_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        shots_sc.add(self._shots_box)
        area.pack_start(shots_sc, False, False, 0)
        self._rel_lbl = Gtk.Label(label=tr(lang, "searching_rel"), xalign=0.0)
        area.pack_start(self._rel_lbl, False, False, 0)
        rel_sc = Gtk.ScrolledWindow()
        rel_sc.set_shadow_type(Gtk.ShadowType.NONE)
        rel_sc.set_overlay_scrolling(False)
        self._rel_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        rel_sc.add(self._rel_list)
        area.pack_start(rel_sc, True, True, 0)
        self.add_button(tr(lang, "close"), Gtk.ResponseType.CLOSE)
        self.show_all()

        threading.Thread(target=lambda: GLib.idle_add(self._set_details, *self._rawg.fetch_game_details(game.game_id)), daemon=True).start()
        threading.Thread(target=lambda: GLib.idle_add(self._set_releases, self._provider.search_releases(game.name)), daemon=True).start()

    def _set_details(self, desc: str, shots: list[str]) -> bool:
        self._desc_lbl.set_text(desc[:900] + ("..." if len(desc) > 900 else "") if desc else "—")
        for url in shots:
            img = Gtk.Image()
            self._loader.load_async(url, 180, 102, lambda p, im=img: im.set_from_pixbuf(p) if p else None)
            self._shots_box.pack_start(img, False, False, 0)
        self._shots_box.show_all()
        return False

    def _set_releases(self, items: list[ReleaseOption]) -> bool:
        self._rel_lbl.set_text(f"{tr(self._lang, 'releases')}: {len(items)}" if items else tr(self._lang, "no_rel"))
        for opt in items[:30]:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.get_style_context().add_class("game-card")
            t = Gtk.Label(label=f"{opt.title} ({opt.size_bytes / (1024**3):.2f} GB • Seeds: {opt.seeders})", xalign=0.0)
            t.set_ellipsize(Pango.EllipsizeMode.END)
            btn = Gtk.Button(label=tr(self._lang, "download"))
            btn.get_style_context().add_class("accent-action")
            btn.connect("clicked", lambda b, o=opt: (b.set_sensitive(False), self._on_dl(self._game, o), self.response(Gtk.ResponseType.OK)))
            row.pack_start(t, True, True, 0)
            row.pack_end(btn, False, False, 0)
            self._rel_list.pack_start(row, False, False, 0)
        self._rel_list.show_all()
        return False
