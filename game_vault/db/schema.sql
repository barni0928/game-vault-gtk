PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    release_year INTEGER,
    rating REAL NOT NULL DEFAULT 0.0,
    rating_count INTEGER NOT NULL DEFAULT 0,
    cover_url TEXT,
    genres_json TEXT NOT NULL DEFAULT '[]',
    platforms_json TEXT NOT NULL DEFAULT '[]',
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS library_games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER UNIQUE,
    title TEXT NOT NULL,
    cover_url TEXT,
    exe_path TEXT,
    prefix_path TEXT,
    runner_type TEXT NOT NULL DEFAULT 'proton',
    runner_path TEXT DEFAULT '',
    mangohud INTEGER NOT NULL DEFAULT 0,
    gamemode INTEGER NOT NULL DEFAULT 0,
    playtime_seconds INTEGER NOT NULL DEFAULT 0,
    launch_args TEXT NOT NULL DEFAULT '',
    added_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS downloads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER,
    game_title TEXT NOT NULL,
    cover_url TEXT,
    release_label TEXT NOT NULL,
    uri TEXT NOT NULL,
    size_bytes INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'downloading',
    progress REAL NOT NULL DEFAULT 0.0,
    speed_text TEXT NOT NULL DEFAULT '',
    dest_path TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
