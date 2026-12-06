from dataclasses import dataclass
import json
import urllib.parse
import urllib.request
from game_vault.config import AppConfig

TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.stealth.si:80/announce",
    "udp://tracker.torrent.eu.org:451/announce",
]

@dataclass(frozen=True)
class ReleaseOption:
    title: str
    uri: str
    size_bytes: int
    seeders: int

class JsonSourceProvider:
    def __init__(self, config: AppConfig) -> None:
        self._config = config

    def search_releases(self, game_title: str) -> list[ReleaseOption]:
        urls = [self._config.provider_url] + [m for m in self._config.mirrors if m != self._config.provider_url]
        q = urllib.parse.quote(game_title)
        for base in urls:
            try:
                req = urllib.request.Request(
                    f"{base}/q.php?q={q}&cat=400",
                    headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"},
                )
                with urllib.request.urlopen(req, timeout=12) as resp:
                    items = json.loads(resp.read().decode("utf-8"))
                if not isinstance(items, list):
                    continue
                results = []
                for it in items:
                    ih = str(it.get("info_hash", "")).strip()
                    name = str(it.get("name", "")).strip()
                    if not ih or len(ih) not in (32, 40, 64) or name == "No results returned":
                        continue
                    tr = "".join(f"&tr={urllib.parse.quote(t)}" for t in TRACKERS)
                    urn = f"urn:btmh:1220{ih}" if len(ih) == 64 else f"urn:btih:{ih}"
                    magnet = f"magnet:?xt={urn}&dn={urllib.parse.quote(name)}{tr}"
                    results.append(ReleaseOption(name, magnet, max(0, int(float(it.get("size") or 0))), max(0, int(float(it.get("seeders") or 0)))))
                if results:
                    results.sort(key=lambda x: x.seeders, reverse=True)
                    return results
            except Exception:
                continue
        return []
