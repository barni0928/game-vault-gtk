from pathlib import Path
import sys, gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk
from game_vault.api.cover_loader import CoverLoader
from game_vault.api.rawg_client import RawgClient
from game_vault.config import AppConfig
from game_vault.core.downloader import Aria2DownloadManager
from game_vault.db.store import CatalogStore
from game_vault.ui.window import GameVaultWindow

class GameVaultApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id="io.github.gamevault.gtk")
        self._cfg = AppConfig.load()
        base = Path(__file__).resolve().parent
        self._store = CatalogStore(self._cfg.db_path, base / "db" / "schema.sql")
        self._rawg, self._loader = RawgClient(self._cfg, self._store), CoverLoader(self._cfg)
        self._dl_mgr = Aria2DownloadManager(self._cfg, self._store, lambda: None)
        self._dl_mgr.resume_pending()

    def do_activate(self) -> None:
        css_p = Path(__file__).resolve().parent / "ui" / "styles" / "dark_bevel.css"
        if css_p.exists():
            prov = Gtk.CssProvider()
            prov.load_from_path(str(css_p))
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        GameVaultWindow(self, self._cfg, self._store, self._rawg, self._loader, self._dl_mgr).show_all()

    def do_shutdown(self) -> None:
        self._dl_mgr.stop_all()
        self._store.close()
        Gtk.Application.do_shutdown(self)

def main() -> int:
    return GameVaultApp().run(sys.argv)

if __name__ == "__main__":
    raise SystemExit(main())
