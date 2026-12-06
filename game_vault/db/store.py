from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Iterable, Optional


@dataclass
class GameRecord:
    game_id: int
    name: str
    slug: str
    summary: str
    release_year: Optional[int]
    rating: float
    rating_count: int
    cover_url: Optional[str]
    genres: list[str]
    platforms: list[str]


class CatalogStore:
    def __init__(self, db_path: Path, schema_path: Path) -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), timeout=15.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(schema_path.read_text(encoding="utf-8"))
            cols = {r[1] for r in self._conn.execute("PRAGMA table_info(library_games)").fetchall()}
            if "launch_args" not in cols:
                self._conn.execute("ALTER TABLE library_games ADD COLUMN launch_args TEXT NOT NULL DEFAULT ''")
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def upsert_games(self, games: Iterable[GameRecord]) -> None:
        now = int(time.time())
        with self._lock:
            cur = self._conn.cursor()
            for g in games:
                cur.execute(
                    "INSERT OR REPLACE INTO games VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        g.game_id, g.name, g.slug, g.summary, g.release_year,
                        g.rating, g.rating_count, g.cover_url,
                        json.dumps(g.genres), json.dumps(g.platforms), now,
                    ),
                )
            self._conn.commit()

    def query_local_games(
        self,
        search_text: str = "",
        genre: str = "All",
        platform: str = "All",
        year_from: int = 1970,
        year_to: int = 2030,
        sort_by: str = "popularity",
        limit: int = 24,
        offset: int = 0,
    ) -> list[GameRecord]:
        where, params = ["1=1"], []
        if search_text.strip():
            where.append("name LIKE ? COLLATE NOCASE")
            params.append(f"%{search_text.strip()}%")
        if year_from > year_to:
            year_from, year_to = year_to, year_from
        where.append("(release_year IS NULL OR (release_year >= ? AND release_year <= ?))")
        params.extend([year_from, year_to])

        order_sql = {
            "popularity": "rating_count DESC, name ASC",
            "rating": "rating DESC, rating_count DESC",
            "release_date": "release_year DESC NULLS LAST, rating_count DESC",
            "title": "name COLLATE NOCASE ASC",
        }.get(sort_by, "rating_count DESC, name ASC")

        sql = f"SELECT * FROM games WHERE {' AND '.join(where)} ORDER BY {order_sql}"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()

        g_filter = genre.strip().lower() if genre else "all"
        p_filter = platform.strip().lower() if platform else "all"

        result: list[GameRecord] = []
        for r in rows:
            genres = json.loads(r["genres_json"] or "[]")
            platforms = json.loads(r["platforms_json"] or "[]")
            if g_filter != "all" and not any(g_filter in str(x).lower() for x in genres):
                continue
            if p_filter != "all" and not any(p_filter in str(x).lower() for x in platforms):
                continue
            result.append(
                GameRecord(
                    r["game_id"], r["name"], r["slug"], r["summary"],
                    r["release_year"], r["rating"], r["rating_count"],
                    r["cover_url"], genres, platforms,
                )
            )
        return result[offset : offset + limit]

    def add_download(
        self,
        game_id: Optional[int],
        title: str,
        cover_url: Optional[str],
        release_label: str,
        uri: str,
        size_bytes: int,
        dest_path: str,
    ) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO downloads (game_id, game_title, cover_url, release_label, uri, size_bytes, status, progress, speed_text, dest_path, created_at) "
                "VALUES (?,?,?,?,?,?,'downloading',0.0,'',?,?)",
                (game_id, title, cover_url, release_label, uri, size_bytes, dest_path, int(time.time())),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def update_download(self, dl_id: int, status: str, progress: float, speed_text: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE downloads SET status=?, progress=?, speed_text=? WHERE id=?",
                (status, progress, speed_text, dl_id),
            )
            self._conn.commit()

    def list_downloads(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute("SELECT * FROM downloads ORDER BY id DESC").fetchall()]

    def delete_download(self, dl_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM downloads WHERE id=?", (dl_id,))
            self._conn.commit()

    def upsert_library_game(
        self,
        game_id: Optional[int],
        title: str,
        cover_url: Optional[str],
        exe_path: str,
        prefix_path: str,
        runner_type: str = "proton",
        runner_path: str = "",
    ) -> None:
        with self._lock:
            existing = None
            if game_id is not None:
                existing = self._conn.execute(
                    "SELECT id FROM library_games WHERE game_id=?", (game_id,)
                ).fetchone()
            if existing is None:
                existing = self._conn.execute(
                    "SELECT id FROM library_games WHERE title=? COLLATE NOCASE", (title,)
                ).fetchone()

            if existing:
                self._conn.execute(
                    "UPDATE library_games SET game_id=COALESCE(?, game_id), title=?, cover_url=COALESCE(?, cover_url), "
                    "exe_path=?, prefix_path=?, runner_type=?, runner_path=? WHERE id=?",
                    (game_id, title, cover_url, exe_path, prefix_path, runner_type, runner_path, existing["id"]),
                )
            else:
                self._conn.execute(
                    "INSERT INTO library_games (game_id, title, cover_url, exe_path, prefix_path, runner_type, runner_path, added_at) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (game_id, title, cover_url, exe_path, prefix_path, runner_type, runner_path, int(time.time())),
                )
            self._conn.commit()

    def list_library_games(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute("SELECT * FROM library_games ORDER BY id DESC").fetchall()]

    def update_library_game_settings(
        self, lib_id: int, exe_path: str, runner_type: str, runner_path: str, mangohud: bool, gamemode: bool, launch_args: str = ""
    ) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE library_games SET exe_path=?, runner_type=?, runner_path=?, mangohud=?, gamemode=?, launch_args=? WHERE id=?",
                (exe_path, runner_type, runner_path, int(bool(mangohud)), int(bool(gamemode)), launch_args, lib_id),
            )
            self._conn.commit()

    def add_playtime(self, lib_id: int, seconds: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE library_games SET playtime_seconds=playtime_seconds+? WHERE id=?",
                (max(0, int(seconds)), lib_id),
            )
            self._conn.commit()

    def delete_library_game(self, lib_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM library_games WHERE id=?", (lib_id,))
            self._conn.commit()
