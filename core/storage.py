from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class JsonStore:
    def __init__(self, base_dir: str | Path = "data") -> None:
        self.base_dir = Path(base_dir)
        self.cache_dir = self.base_dir / "cache"
        self.combo_dir = self.base_dir / "combo"
        self.exports_dir = Path("exports")
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.combo_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)

    @property
    def subscriptions_file(self) -> Path:
        return self.base_dir / "subscriptions.json"

    @property
    def config_file(self) -> Path:
        return self.base_dir / "config.json"

    def load_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def save_json(self, path: Path, data: Any) -> None:
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load_subscriptions(self) -> list[dict[str, Any]]:
        return self.load_json(self.subscriptions_file, [])

    def save_subscriptions(self, rows: list[dict[str, Any]]) -> None:
        self.save_json(self.subscriptions_file, rows)

    def load_config(self) -> dict[str, Any]:
        default = {
            "proxy_mode": "direct",
            "proxy_url": "",
            "timeout": 15,
            "http_host": "127.0.0.1",
            "http_port": 8765,
            "http_public_ip": "",
        }
        return self.load_json(self.config_file, default)

    def save_config(self, config: dict[str, Any]) -> None:
        self.save_json(self.config_file, config)

    def cache_file(self, sub_id: str) -> Path:
        return self.cache_dir / f"{sub_id}.json"

    def combo_file(self, combo_id: str) -> Path:
        return self.combo_dir / f"{combo_id}.json"

    def list_combos(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for p in sorted(self.combo_dir.glob("*.json")):
            rows.append(self.load_json(p, {}))
        return [r for r in rows if r]
