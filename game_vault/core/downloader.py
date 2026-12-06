from pathlib import Path
import re, shutil, subprocess, threading
from typing import Callable, Optional
from gi.repository import GLib
from game_vault.config import AppConfig
from game_vault.db.store import CatalogStore
from game_vault.i18n import tr

class Aria2DownloadManager:
    def __init__(self, config: AppConfig, store: CatalogStore, on_update: Callable[[], None]) -> None:
        self._config, self._store, self._on_update = config, store, on_update
        self._procs: dict[int, subprocess.Popen] = {}
        self._lock = threading.Lock()

    def is_available(self) -> bool:
        return shutil.which("aria2c") is not None

    def resume_pending(self) -> None:
        for d in self._store.list_downloads():
            dl_id = int(d["id"])
            if d["status"] in ("downloading", "stopped"):
                with self._lock:
                    if dl_id in self._procs and self._procs[dl_id].poll() is None:
                        continue
                Path(d["dest_path"]).mkdir(parents=True, exist_ok=True)
                self._spawn(dl_id, d["uri"], Path(d["dest_path"]), float(d["progress"]))

    def stop_download(self, dl_id: int) -> None:
        with self._lock:
            proc = self._procs.pop(dl_id, None)
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def stop_all(self) -> None:
        with self._lock:
            ids = list(self._procs.keys())
        for dl_id in ids:
            self.stop_download(dl_id)

    def start_download(self, game_id: Optional[int], title: str, cover_url: Optional[str], release_label: str, uri: str, size_bytes: int) -> int:
        safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", title).strip("_") or "game"
        dest_dir = self._config.downloads_dir / safe
        dest_dir.mkdir(parents=True, exist_ok=True)
        dl_id = self._store.add_download(game_id, title, cover_url, release_label, uri, size_bytes, str(dest_dir))
        self._store.update_download(dl_id, "downloading", 0.0, tr(self._config.lang, "connecting_peers"))
        GLib.idle_add(self._on_update)
        self._spawn(dl_id, uri, dest_dir, 0.0)
        return dl_id

    def _spawn(self, dl_id: int, uri: str, dest_dir: Path, init_pct: float) -> None:
        self.stop_download(dl_id)
        def worker() -> None:
            cmd = ["aria2c", "--enable-rpc=false", "--continue=true", "--seed-time=0", "--summary-interval=1", "--enable-dht=true", "--bt-enable-lpd=true", "--enable-peer-exchange=true", "--bt-tracker-timeout=10", "-d", str(dest_dir), uri]
            pct = init_pct
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
                with self._lock:
                    self._procs[dl_id] = proc
                assert proc.stdout is not None
                for line in proc.stdout:
                    lang = self._config.lang
                    m_pct = re.search(r"\((\d+)%\)", line)
                    m_dl = re.search(r"DL:([^\s\]]+)", line)
                    m_cn = re.search(r"CN:(\d+)", line)
                    m_sd = re.search(r"SD:(\d+)", line)
                    if m_pct:
                        pct = float(m_pct.group(1)) / 100.0
                    if m_dl or m_cn or m_sd:
                        dl_val = m_dl.group(1) if m_dl else "0B"
                        parts = [f"{dl_val}/s"]
                        if m_sd: parts.append(f"{tr(lang, 'seeds')}: {m_sd.group(1)}")
                        if m_cn: parts.append(f"{tr(lang, 'peers')}: {m_cn.group(1)}")
                        self._store.update_download(dl_id, "downloading", pct, " • ".join(parts))
                        GLib.idle_add(self._on_update)
                rc = proc.wait()
                with self._lock:
                    self._procs.pop(dl_id, None)
                lang = self._config.lang
                if rc == 0:
                    self._store.update_download(dl_id, "completed", 1.0, tr(lang, "completed"))
                else:
                    self._store.update_download(dl_id, "stopped", pct, tr(lang, "stopped", code=rc))
            except Exception as exc:
                with self._lock:
                    self._procs.pop(dl_id, None)
                self._store.update_download(dl_id, "error", pct, str(exc))
            GLib.idle_add(self._on_update)
        threading.Thread(target=worker, daemon=True).start()
