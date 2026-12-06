import hashlib
from pathlib import Path
import threading
from typing import Callable, Optional
import urllib.request
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib
from game_vault import __version__
from game_vault.config import AppConfig

class CoverLoader:
    def __init__(self, config: AppConfig) -> None:
        self._config = config

    def load_async(self, cover_url: Optional[str], width: int, height: int, on_ready: Callable[[Optional[GdkPixbuf.Pixbuf]], None]) -> None:
        if not cover_url:
            GLib.idle_add(on_ready, None)
            return
        key = hashlib.sha256(cover_url.encode("utf-8")).hexdigest()
        dest = self._config.covers_dir / f"{key}.jpg"
        if dest.exists() and dest.stat().st_size > 0:
            self._dispatch(dest, width, height, on_ready)
            return

        def worker() -> None:
            tmp = dest.with_suffix(f".{threading.get_ident()}.part")
            try:
                req = urllib.request.Request(cover_url, headers={"User-Agent": f"GameVaultGTK/{__version__}"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    tmp.write_bytes(resp.read())
                    tmp.replace(dest)
                self._dispatch(dest, width, height, on_ready)
            except Exception:
                tmp.unlink(missing_ok=True)
                GLib.idle_add(on_ready, None)

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _dispatch(path: Path, width: int, height: int, on_ready: Callable[[Optional[GdkPixbuf.Pixbuf]], None]) -> None:
        def decode_and_send() -> None:
            try:
                pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), width, height, True)
            except Exception:
                pix = None
            GLib.idle_add(lambda: (on_ready(pix), False)[-1])
        threading.Thread(target=decode_and_send, daemon=True).start()
