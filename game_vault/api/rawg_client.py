import json, urllib.parse, urllib.request
from game_vault import __version__
from game_vault.config import AppConfig
from game_vault.db.store import CatalogStore, GameRecord

PLATFORM_IDS = {
    "pc": "4",
    "playstation 5": "187",
    "xbox series s/x": "186",
    "nintendo switch": "7",
}

class RawgClient:
    BASE_URL = "https://api." + "rawg.io/api/games"

    def __init__(self, config: AppConfig, store: CatalogStore) -> None:
        self._config, self._store, self.last_error = config, store, None

    def _get_json(self, url: str) -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": f"GameVaultGTK/{__version__}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def fetch_game_details(self, game_id: int) -> tuple[str, list[str]]:
        if not self._config.rawg_api_key: return "", []
        key = urllib.parse.quote(self._config.rawg_api_key)
        desc, shots = "", []
        try:
            info = self._get_json(f"{self.BASE_URL}/{game_id}?key={key}")
            desc = str(info.get("description_raw") or "")
        except Exception: pass
        try:
            sc = self._get_json(f"{self.BASE_URL}/{game_id}/screenshots?key={key}")
            shots = [s["image"] for s in sc.get("results", []) if isinstance(s, dict) and s.get("image")][:6]
        except Exception: pass
        return desc, shots

    def fetch_games(self, search_text: str = "", genre: str = "All", platform: str = "All",
                    year_from: int = 1970, year_to: int = 2030, sort_by: str = "popularity",
                    limit: int = 24, offset: int = 0) -> list[GameRecord]:
        self.last_error = None
        if not self._config.rawg_api_key:
            return self._store.query_local_games(search_text, genre, platform, year_from, year_to, sort_by, limit, offset)
        order_map = {"popularity": "-added", "rating": "-rating", "release_date": "-released", "title": "name"}
        params = {"key": self._config.rawg_api_key, "page": (offset // limit) + 1, "page_size": limit,
                  "ordering": order_map.get(sort_by, "-added"), "dates": f"{year_from}-01-01,{year_to}-12-31"}
        if search_text.strip(): params["search"] = search_text.strip()
        if genre and genre != "All": params["genres"] = genre.lower()
        if platform and platform != "All":
            pid = PLATFORM_IDS.get(platform.lower())
            if pid: params["platforms"] = pid
        try: data = self._get_json(f"{self.BASE_URL}?{urllib.parse.urlencode(params)}")
        except Exception as exc:
            self.last_error = f"RAWG: {exc}"
            return self._store.query_local_games(search_text, genre, platform, year_from, year_to, sort_by, limit, offset)
        parsed = []
        for it in data.get("results", []):
            rel = it.get("released") or ""
            yr = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else None
            gs = [g["name"] for g in it.get("genres", []) if isinstance(g, dict)]
            ps = [p["platform"]["name"] for p in it.get("platforms", []) if isinstance(p, dict) and isinstance(p.get("platform"), dict)]
            parsed.append(GameRecord(int(it["id"]), str(it.get("name", "")), str(it.get("slug", "")), "", yr,
                                     round(float(it.get("rating", 0.0)) * 20, 1), int(it.get("added", 0)), it.get("background_image"), gs, ps))
        if parsed: self._store.upsert_games(parsed)
        return parsed if parsed else self._store.query_local_games(search_text, genre, platform, year_from, year_to, sort_by, limit, offset)
