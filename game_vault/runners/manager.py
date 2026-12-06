from datetime import datetime
import getpass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from typing import Callable
import urllib.request
from gi.repository import GLib
from game_vault import __version__
from game_vault.config import AppConfig
from game_vault.i18n import tr


class RunnerManager:
    SOURCES = [
        ("GE-Proton", "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases?per_page=15"),
        ("Proton-CachyOS", "https://api.github.com/repos/CachyOS/proton-cachyos/releases?per_page=10"),
        ("Kron4ek Wine", "https://api.github.com/repos/Kron4ek/Wine-Builds/releases?per_page=12"),
    ]

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._active_procs: dict[int, subprocess.Popen] = {}
        self._lock = threading.Lock()
        self.last_fetch_error: str | None = None

    def diagnostics(self) -> dict[str, bool]:
        return {t: shutil.which(t) is not None for t in ("umu-run", "wine", "winetricks", "mangohud", "gamemoderun", "zstd")}

    def list_installed(self) -> list[dict]:
        items = []
        seen_paths: set[str] = set()
        for base in (self._config.runners_dir, Path.home() / ".steam/root/compatibilitytools.d"):
            if not base.exists():
                continue
            for d in sorted(base.iterdir(), reverse=True):
                if not d.is_dir():
                    continue
                resolved = str(d.resolve())
                if resolved in seen_paths:
                    continue
                if (d / "proton").exists():
                    seen_paths.add(resolved)
                    items.append({
                        "name": d.name,
                        "type": "proton",
                        "path": str(d),
                        "removable": base == self._config.runners_dir,
                    })
                elif (d / "bin/wine").exists() or (d / "bin/wine64").exists():
                    seen_paths.add(resolved)
                    wine_exe = d / "bin/wine" if (d / "bin/wine").exists() else d / "bin/wine64"
                    items.append({
                        "name": d.name,
                        "type": "wine",
                        "path": str(wine_exe),
                        "dir_path": str(d),
                        "removable": base == self._config.runners_dir,
                    })
        if shutil.which("wine"):
            items.append({
                "name": "System Wine (/usr/bin/wine)",
                "type": "wine",
                "path": shutil.which("wine") or "wine",
                "removable": False,
            })
        return items

    def _pick_archive_asset(self, assets: list[dict]) -> dict | None:
        archives = [
            a for a in assets
            if a.get("name", "").lower().endswith((".tar.gz", ".tar.xz", ".tar.zst", ".tgz"))
        ]
        if not archives:
            return None
        preferred = [
            a for a in archives
            if any(k in a.get("name", "").lower() for k in ("x86_64", "amd64", "proton-lg", "wine-lg", "ge-proton"))
            and not any(bad in a.get("name", "").lower() for bad in ("aarch64", "arm64", "wow64", "-x86.", ".sha512", ".sha256"))
        ]
        if preferred:
            return preferred[0]
        non_arm = [
            a for a in archives
            if not any(bad in a.get("name", "").lower() for bad in ("aarch64", "arm64", ".sha512", ".sha256"))
        ]
        return non_arm[0] if non_arm else None

    def fetch_ge_releases(self) -> list[dict]:
        out = []
        errors = []
        self.last_fetch_error = None
        headers = {
            "User-Agent": f"GameVaultGTK/{__version__}",
            "Accept": "application/vnd.github+json",
        }
        for label, api_url in self.SOURCES:
            try:
                req = urllib.request.Request(api_url, headers=headers)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    releases = json.loads(resp.read().decode("utf-8"))
            except Exception as exc:
                errors.append(f"{label}: {exc}")
                print(f"[game-vault] Runner fetch error ({label}): {exc}", file=sys.stderr)
                continue
            if not isinstance(releases, list):
                continue
            for rel in releases:
                chosen = self._pick_archive_asset(rel.get("assets", []))
                if chosen:
                    tag = rel.get("tag_name") or rel.get("name") or "release"
                    out.append({
                        "name": f"[{label}] {rel.get('name') or tag}",
                        "tag": str(tag),
                        "asset_name": chosen.get("name", ""),
                        "url": chosen["browser_download_url"],
                        "size": chosen.get("size", 0),
                    })
        if not out and errors:
            self.last_fetch_error = "; ".join(errors[:2])
        return out

    def install_ge_release(
        self,
        name: str,
        url: str,
        on_progress: Callable[[float, str], None],
        on_done: Callable[[bool, str], None],
    ) -> None:
        def worker() -> None:
            safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("_") or "runner"
            low_url = url.lower()
            ext = ".tar.xz" if ".tar.xz" in low_url else ".tar.zst" if ".tar.zst" in low_url else ".tar.gz"
            archive = self._config.cache_dir / f"{safe_name}_{threading.get_ident()}{ext}"
            self._config.runners_dir.mkdir(parents=True, exist_ok=True)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": f"GameVaultGTK/{__version__}"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    total = int(resp.headers.get("Content-Length", 0))
                    done = 0
                    with archive.open("wb") as f:
                        while chunk := resp.read(65536):
                            f.write(chunk)
                            done += len(chunk)
                            if total > 0:
                                GLib.idle_add(on_progress, done / total, f"{done // 1048576}/{total // 1048576} MB")
                            else:
                                GLib.idle_add(on_progress, 0.5, f"{done // 1048576} MB")
                GLib.idle_add(on_progress, 1.0, tr(self._config.lang, "unpacking"))
                if ext == ".tar.zst":
                    if shutil.which("zstd"):
                        subprocess.run(
                            ["tar", "--use-compress-program=zstd", "-xf", str(archive), "-C", str(self._config.runners_dir)],
                            check=True,
                        )
                    else:
                        raise RuntimeError("Пакет zstd не установлен (sudo pacman -S zstd)")
                else:
                    mode = "r:xz" if ext == ".tar.xz" else "r:gz"
                    with tarfile.open(archive, mode) as tf:
                        tf.extractall(self._config.runners_dir, filter="data")
                archive.unlink(missing_ok=True)
                GLib.idle_add(on_done, True, tr(self._config.lang, "installed_runner", name=name))
            except Exception as exc:
                archive.unlink(missing_ok=True)
                print(f"[game-vault] Runner install failed ({name}): {exc}", file=sys.stderr)
                GLib.idle_add(on_done, False, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def launch_game(self, game: dict, on_exit: Callable[[int, list[str]], None]) -> None:
        lib_id = int(game["id"])
        exe = Path(game.get("exe_path") or "")
        prefix = Path(game.get("prefix_path") or (self._config.prefixes_dir / f"game_{lib_id}"))
        if not exe.exists() or not exe.is_file():
            print(f"[game-vault] EXE not found: {exe}", file=sys.stderr)
            GLib.idle_add(on_exit, -1, [])
            return
        prefix.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["WINEPREFIX"] = str(prefix)
        extra_args: list[str] = []
        raw_opts = (game.get("launch_args") or "").strip()
        if raw_opts:
            try:
                tokens = shlex.split(raw_opts)
            except ValueError:
                tokens = raw_opts.split()
            for tok in tokens:
                if "=" in tok and not tok.startswith("-") and tok.split("=", 1)[0].replace("_", "").isalnum():
                    k, v = tok.split("=", 1)
                    env[k] = v
                else:
                    extra_args.append(tok)
        r_type = game.get("runner_type") or "proton"
        r_path = game.get("runner_path") or ""
        if not r_path and (inst := self.list_installed()):
            r_type, r_path = inst[0]["type"], inst[0]["path"]
        cmd = []
        if game.get("gamemode") and shutil.which("gamemoderun"):
            cmd.append("gamemoderun")
        if game.get("mangohud") and shutil.which("mangohud"):
            cmd.append("mangohud")
        if r_type == "proton" and r_path:
            proton_bin = Path(r_path) / "proton"
            if shutil.which("umu-run"):
                env["PROTONPATH"] = r_path
                env["GAMEID"] = str(game.get("game_id") or game.get("id") or "0")
                cmd.extend(["umu-run", str(exe), *extra_args])
            elif proton_bin.exists():
                env["STEAM_COMPAT_DATA_PATH"] = str(prefix)
                env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(Path.home() / ".steam/root")
                cmd.extend([str(proton_bin), "run", str(exe), *extra_args])
            else:
                cmd.extend([shutil.which("wine") or "wine", str(exe), *extra_args])
        else:
            wine_bin = r_path if (r_path and Path(r_path).exists()) else (shutil.which("wine") or "wine")
            cmd.extend([wine_bin, str(exe), *extra_args])
        is_installer, start_ts = any(k in exe.name.lower() for k in ("setup", "install")), time.time()

        def worker() -> None:
            elapsed = 0
            found = []
            try:
                proc = subprocess.Popen(cmd, cwd=str(exe.parent), env=env)
                with self._lock:
                    self._active_procs[lib_id] = proc
                proc.wait()
                with self._lock:
                    self._active_procs.pop(lib_id, None)
                elapsed = max(1, int(time.time() - start_ts))
                if is_installer and (prefix / "drive_c").exists():
                    for p in (prefix / "drive_c").rglob("*.exe"):
                        if (
                            not any(x in str(p).lower() for x in ("/windows/", "/programdata/", "unins", "dxsetup", "vcredist", "redist"))
                            and p.stat().st_mtime >= start_ts - 5
                        ):
                            found.append(str(p))
            except Exception as exc:
                with self._lock:
                    self._active_procs.pop(lib_id, None)
                print(f"[game-vault] Launch failed ({cmd}): {exc}", file=sys.stderr)
            finally:
                GLib.idle_add(on_exit, elapsed, found)

        threading.Thread(target=worker, daemon=True).start()

    def remove_runner(self, runner_path: str) -> bool:
        p = Path(runner_path).resolve()
        root = self._config.runners_dir.resolve()
        if root in p.parents and p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
            return not p.exists()
        return False

    def run_prefix_tool(self, game: dict, tool: str) -> bool:
        lib_id = int(game["id"])
        prefix = Path(game.get("prefix_path") or (self._config.prefixes_dir / f"game_{lib_id}"))
        prefix.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["WINEPREFIX"] = str(prefix)
        r_type = game.get("runner_type") or "proton"
        r_path = game.get("runner_path") or ""
        if not r_path and (inst := self.list_installed()):
            r_type, r_path = inst[0]["type"], inst[0]["path"]
        if tool == "winetricks":
            if not shutil.which("winetricks"):
                return False
            if r_type == "proton" and r_path:
                wine_cand = Path(r_path) / "files/bin/wine"
                if not wine_cand.exists():
                    wine_cand = Path(r_path) / "dist/bin/wine"
                if wine_cand.exists():
                    env["WINE"] = str(wine_cand)
            elif r_type == "wine" and r_path and Path(r_path).exists():
                env["WINE"] = r_path
            subprocess.Popen(["winetricks", "--gui"], env=env, start_new_session=True)
            return True
        if tool == "winecfg":
            if r_type == "proton" and r_path:
                if shutil.which("umu-run"):
                    env["PROTONPATH"] = r_path
                    env["GAMEID"] = str(game.get("game_id") or lib_id)
                    subprocess.Popen(["umu-run", "winecfg"], env=env, start_new_session=True)
                    return True
                proton_bin = Path(r_path) / "proton"
                if proton_bin.exists():
                    env["STEAM_COMPAT_DATA_PATH"] = str(prefix)
                    env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(Path.home() / ".steam/root")
                    subprocess.Popen([str(proton_bin), "run", "winecfg"], env=env, start_new_session=True)
                    return True
            wine_bin = r_path if (r_path and Path(r_path).exists()) else (shutil.which("wine") or "wine")
            subprocess.Popen([wine_bin, "winecfg"], env=env, start_new_session=True)
            return True
        return False

    def stop_game(self, lib_id: int) -> None:
        with self._lock:
            proc = self._active_procs.get(lib_id)
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def backup_saves(self, game: dict) -> Path | None:
        prefix = Path(game.get("prefix_path") or (self._config.prefixes_dir / f"game_{int(game.get('id') or 0)}"))
        title = game.get("title") or "game"
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", title).strip("_") or "game"
        dest_dir = self._config.backups_dir / slug
        dest_dir.mkdir(parents=True, exist_ok=True)
        out = dest_dir / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.tar.gz"
        targets = []
        for udir in (
            prefix / "drive_c/users/steamuser",
            prefix / "drive_c/users" / getpass.getuser(),
            prefix / "drive_c/users/Public",
        ):
            if udir.exists():
                for sub in ("Documents", "Saved Games", "AppData/LocalLow", "AppData/Roaming", "AppData/Local"):
                    p = udir / sub
                    if p.exists() and any(p.rglob("*")):
                        targets.append((p, f"{udir.name}/{sub}"))
        prog_data = prefix / "drive_c/ProgramData"
        if prog_data.exists():
            for p in prog_data.iterdir():
                if p.is_dir() and p.name.lower() not in ("microsoft", "package cache") and any(p.rglob("*")):
                    targets.append((p, f"ProgramData/{p.name}"))
        exe_path = game.get("exe_path")
        if exe_path:
            for name in ("saves", "save", "Saved", "SaveGames"):
                p = Path(exe_path).parent / name
                if p.exists() and p.is_dir() and any(p.rglob("*")):
                    targets.append((p, f"game_dir/{name}"))
        if not targets:
            print(f"[game-vault] No save files found for '{title}'", file=sys.stderr)
            return None
        try:
            with tarfile.open(out, "w:gz") as tf:
                for src, arcname in targets:
                    tf.add(src, arcname=arcname, recursive=True)
            print(f"[game-vault] Backup created: {out}", file=sys.stderr)
            return out
        except Exception as exc:
            print(f"[game-vault] Backup failed for '{title}': {exc}", file=sys.stderr)
            out.unlink(missing_ok=True)
            return None
