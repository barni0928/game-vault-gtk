import hashlib
from pathlib import Path
import re
import subprocess
import threading
from typing import Callable, Optional
import gi
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, GLib, Gtk, Pango
from game_vault.api.cover_loader import CoverLoader
from game_vault.config import AppConfig
from game_vault.core.downloader import Aria2DownloadManager
from game_vault.db.store import CatalogStore
from game_vault.i18n import tr
from game_vault.runners.manager import RunnerManager


class DownloadsTab(Gtk.Box):
    def __init__(self, store: CatalogStore, dl_mgr: Aria2DownloadManager, lang: str, on_install: Callable[[dict], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._store, self._dl_mgr, self._lang, self._on_install = store, dl_mgr, lang, on_install
        self.set_border_width(12)
        sc = Gtk.ScrolledWindow()
        sc.set_shadow_type(Gtk.ShadowType.NONE)
        sc.set_overlay_scrolling(False)
        self._list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sc.add(self._list)
        vp = scroll.get_child() if "scroll" in locals() else sc.get_child()
        if vp:
            if hasattr(vp, "set_shadow_type"):
                vp.set_shadow_type(Gtk.ShadowType.NONE)
            vp.connect("draw", lambda w, cr: (cr.set_source_rgb(0.961, 0.949, 0.922), cr.paint(), False)[-1])
        self.pack_start(sc, True, True, 0)
        self.refresh()

    def refresh(self) -> None:
        for c in self._list.get_children():
            self._list.remove(c)
        items = self._store.list_downloads()
        if not items:
            self._list.pack_start(Gtk.Label(label=tr(self._lang, "no_dl")), False, False, 20)
        for d in items:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.get_style_context().add_class("game-card")
            t = Gtk.Label(label=f"{d['game_title']} — {d['release_label']}", xalign=0.0)
            t.set_ellipsize(Pango.EllipsizeMode.END)
            pbar = Gtk.ProgressBar()
            pbar.set_fraction(max(0.0, min(1.0, float(d["progress"]))))
            pbar.set_show_text(True)
            pbar.set_text(f"{int(float(d['progress']) * 100)}% • {d['speed_text']}")
            btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            ob = Gtk.Button(label=tr(self._lang, "folder"))
            ob.connect("clicked", lambda *_, p=d["dest_path"]: subprocess.Popen(["xdg-open", p], start_new_session=True))
            btns.pack_start(ob, False, False, 0)
            if d["status"] == "completed":
                ib = Gtk.Button(label=tr(self._lang, "to_lib"))
                ib.get_style_context().add_class("play-action")
                ib.connect("clicked", lambda b, it=d: (self._on_install(it), b.set_label(tr(self._lang, "added_to_lib"))))
                btns.pack_start(ib, False, False, 0)
            db = Gtk.Button(label=tr(self._lang, "delete"))
            db.get_style_context().add_class("danger-action")
            db.connect("clicked", lambda *_, did=d["id"]: (self._dl_mgr.stop_download(did), self._store.delete_download(did), self.refresh()))
            btns.pack_end(db, False, False, 0)
            for w in (t, pbar, btns):
                card.pack_start(w, False, False, 0)
            self._list.pack_start(card, False, False, 0)
        self._list.show_all()


class RunnersTab(Gtk.Box):
    def __init__(self, runners: RunnerManager, lang: str, on_changed: Optional[Callable[[], None]] = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._runners, self._lang, self._on_changed = runners, lang, on_changed
        self._avail_rels: list[dict] = []
        self.set_border_width(12)

        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        diag = "   |   ".join(f"{k}: {'✓' if v else '✗'}" for k, v in runners.diagnostics().items())
        diag_lbl = Gtk.Label(label=diag, xalign=0.0)
        diag_lbl.get_style_context().add_class("diag-bar")
        top_bar.pack_start(diag_lbl, True, True, 0)

        self._refresh_btn = Gtk.Button(label=tr(lang, "refresh_runners"))
        self._refresh_btn.get_style_context().add_class("accent-action")
        self._refresh_btn.connect("clicked", lambda *_: self.reload_available())
        top_bar.pack_end(self._refresh_btn, False, False, 0)
        self.pack_start(top_bar, False, False, 0)

        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        self._inst, self._avail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for ttl, b in ((tr(lang, "installed"), self._inst), (tr(lang, "available"), self._avail)):
            col_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            hdr = Gtk.Label(label=ttl, xalign=0.0)
            hdr.get_style_context().add_class("column-header")
            col_box.pack_start(hdr, False, False, 0)
            sc = Gtk.ScrolledWindow()
            sc.set_shadow_type(Gtk.ShadowType.NONE)
            sc.set_overlay_scrolling(False)
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.add(b)
            col_box.pack_start(sc, True, True, 0)
            cols.pack_start(col_box, True, True, 0)
        self.pack_start(cols, True, True, 0)
        self.refresh_installed()
        self.reload_available()

    def reload_available(self) -> None:
        self._refresh_btn.set_sensitive(False)
        for c in self._avail.get_children():
            self._avail.remove(c)
        lbl = Gtk.Label(label=tr(self._lang, "fetching_runners"), xalign=0.0)
        lbl.get_style_context().add_class("game-meta")
        self._avail.pack_start(lbl, False, False, 8)
        self._avail.show_all()
        threading.Thread(target=lambda: GLib.idle_add(self._render_avail, self._safe_fetch()), daemon=True).start()

    def _safe_fetch(self) -> list[dict]:
        try:
            return self._runners.fetch_ge_releases()
        except Exception as exc:
            self._runners.last_fetch_error = str(exc)
            return []

    def refresh_installed(self) -> None:
        for c in self._inst.get_children():
            self._inst.remove(c)
        for r in self._runners.list_installed():
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.get_style_context().add_class("game-card")
            lbl = Gtk.Label(label=r["name"], xalign=0.0)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            row.pack_start(lbl, True, True, 0)
            if r.get("removable"):
                del_btn = Gtk.Button(label=tr(self._lang, "delete"))
                del_btn.get_style_context().add_class("danger-action")
                del_btn.connect("clicked", self._on_remove_runner, r)
                row.pack_end(del_btn, False, False, 0)
            self._inst.pack_start(row, False, False, 0)
        self._inst.show_all()
        if self._avail_rels:
            self._render_avail(self._avail_rels)

    def _on_remove_runner(self, _b: Gtk.Button, r: dict) -> None:
        win = self.get_toplevel()
        dlg = Gtk.MessageDialog(
            transient_for=win if isinstance(win, Gtk.Window) else None,
            flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=tr(self._lang, "confirm_del_runner", name=r["name"]),
        )
        resp = dlg.run()
        dlg.destroy()
        if resp == Gtk.ResponseType.YES:
            target_dir = r.get("dir_path") or r["path"]
            self._runners.remove_runner(target_dir)
            self.refresh_installed()
            if self._on_changed:
                self._on_changed()

    def _render_avail(self, rels: list[dict]) -> bool:
        self._refresh_btn.set_sensitive(True)
        self._avail_rels = rels
        for c in self._avail.get_children():
            self._avail.remove(c)
        if not rels:
            msg = self._runners.last_fetch_error or tr(self._lang, "no_runners_found")
            err_lbl = Gtk.Label(label=msg, xalign=0.0)
            err_lbl.set_line_wrap(True)
            err_lbl.get_style_context().add_class("game-meta")
            self._avail.pack_start(err_lbl, False, False, 8)
            self._avail.show_all()
            return False
        inst_names = [x["name"].lower() for x in self._runners.list_installed()]
        for r in rels:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.get_style_context().add_class("game-card")
            lbl = Gtk.Label(label=r["name"], xalign=0.0)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            row.pack_start(lbl, True, True, 0)
            clean_tag = re.sub(r"^\[[^\]]+\]\s*", "", r["name"]).lower().strip()
            tag_val = (r.get("tag") or "").lower().strip()
            already = any(
                (clean_tag and (clean_tag in iname or iname in clean_tag))
                or (tag_val and len(tag_val) >= 4 and tag_val in iname)
                for iname in inst_names
            )
            btn = Gtk.Button(label=tr(self._lang, "already_inst") if already else tr(self._lang, "install"))
            if not already:
                btn.get_style_context().add_class("accent-action")
            btn.set_sensitive(not already)

            def on_install_click(b: Gtk.Button, rel=r) -> None:
                b.set_sensitive(False)
                def on_done(ok: bool, info: str) -> None:
                    b.set_label(tr(self._lang, "done") if ok else tr(self._lang, "retry"))
                    b.set_tooltip_text(info)
                    b.set_sensitive(not ok)
                    self.refresh_installed()
                    if ok and self._on_changed:
                        self._on_changed()
                    elif not ok:
                        win = self.get_toplevel()
                        dlg = Gtk.MessageDialog(
                            transient_for=win if isinstance(win, Gtk.Window) else None,
                            flags=0,
                            message_type=Gtk.MessageType.ERROR,
                            buttons=Gtk.ButtonsType.OK,
                            text=info,
                        )
                        dlg.run()
                        dlg.destroy()

                self._runners.install_ge_release(
                    rel["name"],
                    rel["url"],
                    lambda _f, t: b.set_label(t),
                    on_done,
                )

            btn.connect("clicked", on_install_click)
            row.pack_end(btn, False, False, 0)
            self._avail.pack_start(row, False, False, 0)
        self._avail.show_all()
        return False


class LibraryTab(Gtk.Box):
    def __init__(self, parent: Gtk.Window, config: AppConfig, store: CatalogStore, runners: RunnerManager, lang: str, loader: Optional[CoverLoader] = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._parent, self._config, self._store, self._runners, self._lang, self._loader = parent, config, store, runners, lang, loader
        self._running_ids: set[int] = set()
        self.set_border_width(12)
        add_btn = Gtk.Button(label=tr(lang, "add_exe"))
        add_btn.get_style_context().add_class("accent-action")
        add_btn.connect("clicked", self._on_add)
        self.pack_start(add_btn, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_shadow_type(Gtk.ShadowType.NONE)
        sc.set_overlay_scrolling(False)
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._flow = Gtk.FlowBox()
        self._flow.set_valign(Gtk.Align.START)
        self._flow.set_max_children_per_line(4)
        self._flow.set_min_children_per_line(1)
        self._flow.set_column_spacing(12)
        self._flow.set_row_spacing(12)
        self._flow.set_selection_mode(Gtk.SelectionMode.NONE)
        sc.add(self._flow)
        for w in (sc, sc.get_child(), self._flow):
            if w:
                w.connect("draw", lambda _w, cr: (cr.set_source_rgb(0.961, 0.949, 0.922), cr.paint(), False)[-1])
        vp = scroll.get_child() if "scroll" in locals() else sc.get_child()
        if vp:
            if hasattr(vp, "set_shadow_type"):
                vp.set_shadow_type(Gtk.ShadowType.NONE)
            vp.connect("draw", lambda w, cr: (cr.set_source_rgb(0.961, 0.949, 0.922), cr.paint(), False)[-1])
        self.pack_start(sc, True, True, 0)
        self.refresh()

    def _find_cached_cover(self, g: dict) -> GdkPixbuf.Pixbuf | None:
        self._config.covers_dir.mkdir(parents=True, exist_ok=True)
        candidates = []
        if g.get("cover_url"):
            key = hashlib.sha256(g["cover_url"].encode("utf-8")).hexdigest()
            candidates.append(self._config.covers_dir / f"{key}.jpg")
        if g.get("game_id"):
            candidates.append(self._config.covers_dir / f"{g['game_id']}.jpg")
        candidates.append(self._config.covers_dir / f"lib_{g['id']}.jpg")
        for p in candidates:
            if p.exists() and p.stat().st_size > 0:
                try:
                    return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(p), 244, 136, True)
                except Exception:
                    pass
        return None

    def _alert(self, msg: str, mtype: Gtk.MessageType = Gtk.MessageType.WARNING) -> None:
        dlg = Gtk.MessageDialog(transient_for=self._parent, flags=0, message_type=mtype, buttons=Gtk.ButtonsType.OK, text=msg)
        dlg.run()
        dlg.destroy()

    def refresh(self) -> None:
        for child in self._flow.get_children():
            self._flow.remove(child)
        games = self._store.list_library_games()
        installed = self._runners.list_installed()
        if not games:
            empty_lbl = Gtk.Label(label=tr(self._lang, "empty_lib"))
            self._flow.add(empty_lbl)
            self._flow.show_all()
            return

        for g in games:
            lib_id = int(g["id"])
            is_running = lib_id in self._running_ids
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.set_size_request(260, -1)
            card.get_style_context().add_class("game-card")
            card.set_border_width(8)

            cover_frame = Gtk.Box()
            cover_frame.get_style_context().add_class("game-cover-frame")
            cover_frame.set_size_request(244, 136)
            pb = self._find_cached_cover(g)
            if pb is not None:
                img = Gtk.Image.new_from_pixbuf(pb)
            else:
                img = Gtk.Image.new_from_icon_name("applications-games", Gtk.IconSize.DIALOG)
                if self._loader and g.get("cover_url"):
                    self._loader.load_async(g["cover_url"], 244, 136, lambda p, im=img: im.set_from_pixbuf(p) if p else None)
            cover_frame.pack_start(img, True, True, 0)
            card.pack_start(cover_frame, False, False, 0)

            hrs = round(int(g.get("playtime_seconds") or 0) / 3600.0, 1)
            title_lbl = Gtk.Label(label=g["title"], xalign=0.0)
            title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            title_lbl.get_style_context().add_class("game-title")

            meta_lbl = Gtk.Label(
                label=f"{Path(g.get('exe_path') or '').name} • {tr(self._lang, 'hours', h=hrs)}",
                xalign=0.0,
            )
            meta_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            meta_lbl.get_style_context().add_class("game-meta")

            combo = Gtk.ComboBoxText()
            combo.append("", f"{tr(self._lang, 'runner')}: Auto")
            for r in installed:
                combo.append(f"{r['type']}|{r['path']}", r["name"])
            cur_id = f"{g['runner_type']}|{g['runner_path']}" if g.get("runner_path") else ""
            if not combo.set_active_id(cur_id):
                combo.set_active(0)

            toggles = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            mh = Gtk.CheckButton(label="MangoHud", active=bool(g.get("mangohud")))
            gm = Gtk.CheckButton(label="GameMode", active=bool(g.get("gamemode")))
            toggles.pack_start(mh, False, False, 0)
            toggles.pack_start(gm, False, False, 0)

            opts_entry = Gtk.Entry()
            opts_entry.set_placeholder_text(tr(self._lang, "launch_opts"))
            opts_entry.set_text(g.get("launch_args") or "")

            save_fn = lambda *_, game=g, cb=combo, c_mh=mh, c_gm=gm, ent=opts_entry: self._save_opts(game, cb, c_mh, c_gm, ent)
            combo.connect("changed", save_fn)
            mh.connect("toggled", save_fn)
            gm.connect("toggled", save_fn)
            opts_entry.connect("focus-out-event", lambda *_: (save_fn(), False)[-1])
            opts_entry.connect("activate", save_fn)

            row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            if is_running:
                stop_btn = Gtk.Button(label=tr(self._lang, "stop"))
                stop_btn.get_style_context().add_class("danger-action")
                stop_btn.connect("clicked", lambda *_, lid=lib_id: self._runners.stop_game(lid))
                row1.pack_start(stop_btn, True, True, 0)
            else:
                pb_btn = Gtk.Button(label=tr(self._lang, "play"))
                pb_btn.get_style_context().add_class("play-action")
                pb_btn.connect("clicked", self._on_play, g, pb_btn)
                row1.pack_start(pb_btn, True, True, 0)
            inst_btn = Gtk.Button(label=tr(self._lang, "install_exe"))
            inst_btn.connect("clicked", self._on_install_exe, g, inst_btn)
            row1.pack_start(inst_btn, True, True, 0)

            row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            wc_btn = Gtk.Button(label="winecfg")
            wc_btn.connect("clicked", lambda *_, game=g: self._runners.run_prefix_tool(game, "winecfg"))
            wt_btn = Gtk.Button(label="winetricks")
            wt_btn.connect("clicked", lambda *_, game=g: self._runners.run_prefix_tool(game, "winetricks"))
            eb = Gtk.Button(label=".exe")
            eb.connect("clicked", self._on_exe, g)
            for b in (wc_btn, wt_btn, eb):
                row2.pack_start(b, True, True, 0)

            row3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            bb = Gtk.Button(label=tr(self._lang, "backup"))
            bb.connect("clicked", self._on_backup, g)
            db = Gtk.Button(label=tr(self._lang, "delete"))
            db.get_style_context().add_class("danger-action")
            db.connect("clicked", self._on_delete, g)
            for b in (bb, db):
                row3.pack_start(b, True, True, 0)

            for w in (title_lbl, meta_lbl, combo, toggles, opts_entry, row1, row2, row3):
                card.pack_start(w, False, False, 0)
            self._flow.add(card)

        self._flow.show_all()

    def _on_install_exe(self, _b, g: dict, btn: Gtk.Button) -> None:
        picked = self._pick(str(self._config.downloads_dir))
        if not picked:
            return
        installer_game = dict(g)
        installer_game["exe_path"] = picked
        btn.set_sensitive(False)
        btn.set_label(tr(self._lang, "installing"))

        def done(sec: int, found: list[str]) -> None:
            if sec > 0:
                self._store.add_playtime(int(g["id"]), sec)
            btn.set_sensitive(True)
            btn.set_label(tr(self._lang, "install_exe"))
            chosen_exe = found[0] if found else None
            if not chosen_exe:
                prefix_dir = Path(g.get("prefix_path") or "") / "drive_c"
                if prefix_dir.exists():
                    exes = [
                        p
                        for p in prefix_dir.rglob("*.exe")
                        if not any(x in str(p).lower() for x in ("/windows/", "/programdata/", "unins", "dxsetup", "vcredist", "redist"))
                    ]
                    if exes:
                        exes.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                        chosen_exe = str(exes[0])
            if chosen_exe:
                g["exe_path"] = chosen_exe
                self._store.update_library_game_settings(
                    int(g["id"]), chosen_exe, g["runner_type"], g["runner_path"], bool(g["mangohud"]), bool(g["gamemode"]), g.get("launch_args", "")
                )
            self.refresh()

        self._runners.launch_game(installer_game, done)

    def _on_delete(self, _b, g: dict) -> None:
        dlg = Gtk.MessageDialog(
            transient_for=self._parent,
            flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=tr(self._lang, "confirm_del_game", title=g["title"]),
        )
        resp = dlg.run()
        dlg.destroy()
        if resp == Gtk.ResponseType.YES:
            self._runners.stop_game(int(g["id"]))
            self._store.delete_library_game(int(g["id"]))
            self.refresh()

    def _on_backup(self, _b, g: dict) -> None:
        res = self._runners.backup_saves(g)
        msg = tr(self._lang, "backup_ok", path=res) if res else tr(self._lang, "backup_fail")
        self._alert(msg, Gtk.MessageType.INFO if res else Gtk.MessageType.WARNING)

    def _save_opts(self, g: dict, cb: Gtk.ComboBoxText, mh: Gtk.CheckButton, gm: Gtk.CheckButton, ent: Gtk.Entry) -> None:
        val = cb.get_active_id() or ""
        r_type, r_path = val.split("|", 1) if "|" in val else ("proton", "")
        args_str = ent.get_text()
        g["runner_type"], g["runner_path"], g["mangohud"], g["gamemode"], g["launch_args"] = r_type, r_path, int(mh.get_active()), int(gm.get_active()), args_str
        self._store.update_library_game_settings(int(g["id"]), g["exe_path"], r_type, r_path, bool(mh.get_active()), bool(gm.get_active()), args_str)

    def _pick(self, folder: str) -> str | None:
        dlg = Gtk.FileChooserDialog(title=tr(self._lang, "select_exe"), parent=self._parent, action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt_exe = Gtk.FileFilter()
        flt_exe.set_name(tr(self._lang, "exe_files"))
        flt_exe.add_pattern("*.exe")
        flt_exe.add_pattern("*.EXE")
        flt_exe.add_pattern("*.msi")
        dlg.add_filter(flt_exe)
        flt_all = Gtk.FileFilter()
        flt_all.set_name(tr(self._lang, "all_files"))
        flt_all.add_pattern("*")
        dlg.add_filter(flt_all)
        if Path(folder).exists():
            dlg.set_current_folder(folder)
        res = dlg.get_filename() if dlg.run() == Gtk.ResponseType.OK else None
        dlg.destroy()
        return res

    def _on_add(self, _b) -> None:
        if exe := self._pick(str(self._config.downloads_dir)):
            t = Path(exe).parent.name or Path(exe).stem
            self._store.upsert_library_game(
                None, t, None, exe, str(self._config.prefixes_dir / re.sub(r"[^a-zA-Z0-9._-]+", "_", t))
            )
            self.refresh()

    def _on_exe(self, _b, g: dict) -> None:
        base_dir = Path(g["prefix_path"]) / "drive_c" if g.get("prefix_path") else self._config.prefixes_dir
        if exe := self._pick(str(base_dir)):
            self._store.update_library_game_settings(int(g["id"]), exe, g["runner_type"], g["runner_path"], bool(g["mangohud"]), bool(g["gamemode"]), g.get("launch_args", ""))
            self.refresh()

    def _on_play(self, _b, g: dict, _btn: Gtk.Button) -> None:
        lib_id = int(g["id"])
        self._running_ids.add(lib_id)
        self.refresh()

        def done(sec: int, found: list[str]) -> None:
            self._running_ids.discard(lib_id)
            if sec < 0:
                self._alert(tr(self._lang, "exe_not_found"))
                self.refresh()
                return
            self._store.add_playtime(lib_id, sec)
            if found:
                self._store.update_library_game_settings(
                    lib_id, found[0], g["runner_type"], g["runner_path"], bool(g["mangohud"]), bool(g["gamemode"]), g.get("launch_args", "")
                )
            self.refresh()

        self._runners.launch_game(g, done)
