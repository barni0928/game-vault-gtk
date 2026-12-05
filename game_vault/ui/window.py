import json, re, threading
from pathlib import Path
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk
from game_vault.api.cover_loader import CoverLoader
from game_vault.api.rawg_client import RawgClient
from game_vault.config import AppConfig
from game_vault.core.downloader import Aria2DownloadManager
from game_vault.db.store import CatalogStore, GameRecord
from game_vault.i18n import tr
from game_vault.plugins.json_provider import JsonSourceProvider
from game_vault.runners.manager import RunnerManager
from game_vault.ui.catalog_view import CatalogGridView
from game_vault.ui.release_dialog import ReleaseDialog
from game_vault.ui.sidebar import FilterSidebar, FilterState
from game_vault.ui.tabs import DownloadsTab, LibraryTab, RunnersTab

class GameVaultWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, config: AppConfig, store: CatalogStore, rawg: RawgClient, loader: CoverLoader, dl_mgr: Aria2DownloadManager) -> None:
        super().__init__(application=app, title="Game Vault")
        self.set_default_size(1260, 820)
        self._config, self._store, self._rawg, self._loader, self._dl_mgr = config, store, rawg, loader, dl_mgr
        self._lang = config.lang if config.lang in ("ru", "en") else "ru"
        self._provider, self._runners = JsonSourceProvider(config), RunnerManager(config)
        self._dl_mgr._on_update = lambda: self._dl_tab.refresh()
        self._offset, self._filters, self._load_gen = 0, FilterState(), 0

        hb = Gtk.HeaderBar(show_close_button=True)
        self.set_titlebar(hb)
        self._stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        hb.set_custom_title(Gtk.StackSwitcher(stack=self._stack))

        lang_btn = Gtk.Button(label="RU / EN")
        lang_btn.connect("clicked", self._toggle_lang)
        hb.pack_end(lang_btn)

        self._search = Gtk.SearchEntry(placeholder_text=tr(self._lang, "search"))
        self._search.connect("activate", lambda *_: self._reload(True))
        hb.pack_end(self._search)
        cat_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self._side = FilterSidebar(self._lang, lambda f: (setattr(self, "_filters", f), self._reload(True)))
        self._grid = CatalogGridView(loader, self._open_releases, lambda: self._reload(False))
        self._grid._more.set_label(tr(self._lang, "load_more"))
        cat_box.pack_start(self._side, False, False, 0)
        cat_box.pack_start(self._grid, True, True, 0)

        self._lib_tab = LibraryTab(self, config, store, self._runners, self._lang, loader)
        self._dl_tab = DownloadsTab(store, self._dl_mgr, self._lang, self._install_from_dl)
        self._run_tab = RunnersTab(self._runners, self._lang, lambda: self._lib_tab.refresh())
        for child, name, key in ((cat_box, "catalog", "catalog"), (self._lib_tab, "library", "library"), (self._dl_tab, "downloads", "downloads"), (self._run_tab, "runners", "runners")):
            self._stack.add_titled(child, name, tr(self._lang, key))
        self.add(self._stack)
        self._reload(True)

    def _toggle_lang(self, _b: Gtk.Button) -> None:
        self._config.lang = "en" if self._lang == "ru" else "ru"
        cfg_file = self._config.config_dir / "config.json"
        data = {}
        if cfg_file.exists():
            try:
                data = json.loads(cfg_file.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data["lang"] = self._config.lang
        cfg_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        app = self.get_application()
        new_win = GameVaultWindow(app, self._config, self._store, self._rawg, self._loader, self._dl_mgr)
        new_win.show_all()
        self.destroy()

    def _reload(self, reset: bool) -> None:
        if reset: self._offset = 0
        self._load_gen += 1
        gen = self._load_gen
        self._filters = self._side.get_state()
        q, f, off = self._search.get_text(), self._filters, self._offset
        self._grid.set_status(tr(self._lang, "loading"))
        threading.Thread(target=lambda: GLib.idle_add(self._on_loaded, gen, self._rawg.fetch_games(q, f.genre, f.platform, f.year_from, f.year_to, f.sort_by, 24, off), not reset), daemon=True).start()

    def _on_loaded(self, gen: int, games: list[GameRecord], append: bool) -> bool:
        if gen != self._load_gen:
            return False
        self._offset += 24 if self._config.rawg_api_key else len(games)
        self._grid.render_games(games, append)
        self._grid.set_status(self._rawg.last_error or tr(self._lang, "shown", n=self._offset))
        return False

    def _open_releases(self, game: GameRecord) -> None:
        dlg = ReleaseDialog(self, game, self._rawg, self._loader, self._provider, self._lang,
                            lambda g, o: (self._dl_mgr.start_download(g.game_id, g.name, g.cover_url, o.title, o.uri, o.size_bytes), self._stack.set_visible_child_name("downloads")))
        dlg.run()
        dlg.destroy()

    def _install_from_dl(self, dl: dict) -> None:
        all_exes = sorted(Path(dl["dest_path"]).rglob("*.exe"))
        if not all_exes:
            dlg = Gtk.MessageDialog(transient_for=self, flags=0, message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.OK, text=tr(self._lang, "no_exe_in_dl"))
            dlg.run()
            dlg.destroy()
            return
        filtered = [p for p in all_exes if not any(x in str(p).lower() for x in ("unins", "dxsetup", "vcredist", "redist"))]
        chosen = filtered[0] if filtered else all_exes[0]
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", dl["game_title"]).strip("_") or "game"
        self._store.upsert_library_game(dl["game_id"], dl["game_title"], dl["cover_url"], str(chosen), str(self._config.prefixes_dir / slug))
        self._lib_tab.refresh()
        self._stack.set_visible_child_name("library")
