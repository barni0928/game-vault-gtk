from dataclasses import dataclass, field
import json
import os
from pathlib import Path

@dataclass
class AppConfig:
    config_dir: Path
    cache_dir: Path
    data_dir: Path
    db_path: Path
    covers_dir: Path
    runners_dir: Path
    prefixes_dir: Path
    downloads_dir: Path
    backups_dir: Path
    rawg_api_key: str = ""
    lang: str = "ru"
    provider_url: str = "https://tpb.run"
    mirrors: list[str] = field(default_factory=lambda: ["https://apibay.org"])

    @classmethod
    def load(cls) -> "AppConfig":
        xdg_config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        xdg_cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        xdg_data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))

        config_dir = xdg_config / "game-vault"
        cache_dir = xdg_cache / "game-vault"
        data_dir = xdg_data / "game-vault"
        covers_dir = cache_dir / "covers"
        runners_dir = data_dir / "runners"
        prefixes_dir = data_dir / "prefixes"
        backups_dir = data_dir / "backups"
        downloads_dir = Path.home() / "Games" / "Downloads"
        db_path = data_dir / "library.sqlite3"

        for d in (config_dir, cache_dir, data_dir, covers_dir, runners_dir, prefixes_dir, backups_dir, downloads_dir):
            d.mkdir(parents=True, exist_ok=True)

        rawg_key = os.environ.get("RAWG_API_KEY", "")
        env_file = config_dir / "env"
        if not rawg_key and env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("RAWG_API_KEY="):
                    rawg_key = line.split("=", 1)[1].strip().strip('"').strip("'")

        cfg_data = {}
        if (config_dir / "config.json").exists():
            try:
                cfg_data = json.loads((config_dir / "config.json").read_text(encoding="utf-8"))
            except Exception:
                pass

        prov_data = {}
        if (config_dir / "providers.json").exists():
            try:
                prov_data = json.loads((config_dir / "providers.json").read_text(encoding="utf-8"))
            except Exception:
                pass

        provider_url = (prov_data.get("provider_url") or cfg_data.get("provider_url") or "https://tpb.run").rstrip("/")
        mirrors = prov_data.get("mirrors") if isinstance(prov_data.get("mirrors"), list) else ["https://apibay.org"]

        return cls(
            config_dir=config_dir,
            cache_dir=cache_dir,
            data_dir=data_dir,
            db_path=db_path,
            covers_dir=covers_dir,
            runners_dir=runners_dir,
            prefixes_dir=prefixes_dir,
            downloads_dir=downloads_dir,
            backups_dir=backups_dir,
            rawg_api_key=rawg_key,
            lang=cfg_data.get("lang", "ru"),
            provider_url=provider_url,
            mirrors=[m.rstrip("/") for m in mirrors if isinstance(m, str)],
        )
