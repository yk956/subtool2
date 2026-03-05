from __future__ import annotations

from typing import Any

import httpx
import yaml

from core.models import Combo, Subscription, now_iso
from core.sub_parser import parse_subscription_payload
from core.storage import JsonStore


class SubscriptionService:
    def __init__(self, store: JsonStore) -> None:
        self.store = store

    def list(self) -> list[Subscription]:
        return [Subscription(**row) for row in self.store.load_subscriptions()]

    def add(
        self, name: str, url: str, prefix: str = "", use_proxy: bool = True, enabled: bool = True
    ) -> Subscription:
        rows = self.store.load_subscriptions()
        sub = Subscription.create(name=name, url=url, prefix=prefix, use_proxy=use_proxy, enabled=enabled)
        rows.append(sub.to_dict())
        self.store.save_subscriptions(rows)
        return sub

    def get(self, sub_id: str) -> Subscription | None:
        for row in self.store.load_subscriptions():
            if row.get("id") == sub_id:
                return Subscription(**row)
        return None

    def update(
        self, sub_id: str, name: str, url: str, prefix: str = "", use_proxy: bool = True, enabled: bool = True
    ) -> bool:
        rows = self.store.load_subscriptions()
        updated = False
        for row in rows:
            if row.get("id") == sub_id:
                row["name"] = name
                row["url"] = url
                row["prefix"] = prefix
                row["use_proxy"] = use_proxy
                row["enabled"] = enabled
                row["updated_at"] = now_iso()
                updated = True
                break
        if updated:
            self.store.save_subscriptions(rows)
        return updated

    def delete(self, sub_id: str) -> None:
        rows = self.store.load_subscriptions()
        rows = [r for r in rows if r.get("id") != sub_id]
        self.store.save_subscriptions(rows)
        cache_file = self.store.cache_file(sub_id)
        if cache_file.exists():
            cache_file.unlink()

    def update_status(self, sub_id: str, status: str) -> None:
        rows = self.store.load_subscriptions()
        for row in rows:
            if row.get("id") == sub_id:
                row["last_status"] = status
                row["updated_at"] = now_iso()
                break
        self.store.save_subscriptions(rows)

    def save_cache(self, sub_id: str, proxies: list[dict[str, Any]], source_meta: dict[str, Any] | None = None) -> None:
        payload = {
            "sub_id": sub_id,
            "fetched_at": now_iso(),
            "proxies": proxies,
            "source_meta": source_meta or {},
        }
        self.store.save_json(self.store.cache_file(sub_id), payload)

    def read_cache(self, sub_id: str) -> dict[str, Any]:
        return self.store.load_json(self.store.cache_file(sub_id), {})

    def fetch_subscription(self, sub_id: str) -> dict[str, Any]:
        sub = self.get(sub_id)
        if not sub:
            return {"ok": False, "message": "订阅不存在"}
        if not sub.enabled:
            self.update_status(sub_id, "disabled")
            return {"ok": False, "message": "订阅已禁用"}

        cfg = self.store.load_config()
        proxy_url = self._resolve_proxy_url(cfg) if sub.use_proxy else ""
        timeout = self._safe_timeout(cfg.get("timeout", 15))

        try:
            with self._new_client(timeout=timeout, proxy_url=proxy_url) as client:
                resp = client.get(
                    sub.url,
                    headers={
                        "User-Agent": "ClashSubManager/0.1",
                        "Accept": "*/*",
                    },
                )
                resp.raise_for_status()

            proxies, meta = parse_subscription_payload(resp.content, fallback_name=sub.name)
            proxies = self._apply_prefix_to_proxies(proxies, sub.prefix)
            self.save_cache(
                sub_id=sub_id,
                proxies=proxies,
                source_meta={
                    "url": sub.url,
                    "status_code": resp.status_code,
                    "content_type": resp.headers.get("content-type", ""),
                    "format": meta.get("format", "unknown"),
                    "proxy_url": proxy_url or "",
                    "use_proxy": sub.use_proxy,
                },
            )
            self.update_status(sub_id, f"ok:{len(proxies)}")
            return {
                "ok": True,
                "message": f"成功: {len(proxies)} 节点 ({meta.get('format', 'unknown')})",
                "count": len(proxies),
                "format": meta.get("format", "unknown"),
            }
        except Exception as e:
            self.update_status(sub_id, f"err:{type(e).__name__}")
            return {"ok": False, "message": str(e)}

    def _new_client(self, timeout: int, proxy_url: str) -> httpx.Client:
        kwargs: dict[str, Any] = {
            "follow_redirects": True,
            "timeout": timeout,
        }
        if not proxy_url:
            return httpx.Client(**kwargs)

        try:
            return httpx.Client(proxy=proxy_url, **kwargs)
        except TypeError:
            return httpx.Client(proxies=proxy_url, **kwargs)

    def _resolve_proxy_url(self, cfg: dict[str, Any]) -> str:
        mode = str(cfg.get("proxy_mode", "direct")).strip().lower()
        raw = str(cfg.get("proxy_url", "")).strip()
        if mode == "direct" or not raw:
            return ""
        if "://" in raw:
            return raw
        if mode == "http":
            return f"http://{raw}"
        if mode == "socks5":
            return f"socks5://{raw}"
        return raw

    def _safe_timeout(self, raw: Any) -> int:
        try:
            return max(3, int(raw))
        except Exception:
            return 15

    def _apply_prefix_to_proxies(self, proxies: list[dict[str, Any]], prefix: str) -> list[dict[str, Any]]:
        pfx = prefix.strip()
        if not pfx:
            return proxies
        out: list[dict[str, Any]] = []
        for p in proxies:
            item = dict(p)
            base_name = str(item.get("name", "")).strip() or "node"
            item["name"] = f"{pfx}{base_name}"
            out.append(item)
        return out


class ComboService:
    def __init__(self, store: JsonStore) -> None:
        self.store = store

    def list(self) -> list[Combo]:
        combos = []
        for row in self.store.list_combos():
            combos.append(Combo(**row))
        return combos

    def add(self, name: str, sub_ids: list[str], dedup: bool = True) -> Combo:
        combo = Combo.create(name=name, sub_ids=sub_ids, dedup=dedup)
        self.store.save_json(self.store.combo_file(combo.id), combo.to_dict())
        return combo

    def get(self, combo_id: str) -> Combo | None:
        path = self.store.combo_file(combo_id)
        row = self.store.load_json(path, {})
        if not row:
            return None
        return Combo(**row)

    def update(self, combo_id: str, name: str, sub_ids: list[str], dedup: bool = True) -> bool:
        combo = self.get(combo_id)
        if not combo:
            return False
        combo.name = name
        combo.sub_ids = sub_ids
        combo.dedup = dedup
        combo.updated_at = now_iso()
        self.store.save_json(self.store.combo_file(combo_id), combo.to_dict())
        return True

    def delete(self, combo_id: str) -> None:
        path = self.store.combo_file(combo_id)
        if path.exists():
            path.unlink()

    def merge_proxies(self, sub_ids: list[str], dedup: bool = True) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()

        for sub_id in sub_ids:
            payload = self.store.load_json(self.store.cache_file(sub_id), {})
            for proxy in payload.get("proxies", []):
                key = self._proxy_key(proxy)
                if dedup and key in seen:
                    continue
                seen.add(key)
                merged.append(proxy)
        self._ensure_unique_names(merged)
        return merged

    def export_combo_yaml(self, name: str, proxies: list[dict[str, Any]]) -> str:
        text = self.render_proxies_yaml(proxies)
        out_path = self.store.exports_dir / f"{name}.yaml"
        out_path.write_text(text, encoding="utf-8")
        return str(out_path)

    def render_combo_yaml(self, combo: Combo) -> str:
        proxies = self.merge_proxies(combo.sub_ids, dedup=combo.dedup)
        return self.render_proxies_yaml(proxies)

    def render_proxies_yaml(self, proxies: list[dict[str, Any]]) -> str:
        doc = self._build_clash_doc(proxies)
        return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False)

    def _build_clash_doc(self, proxies: list[dict[str, Any]]) -> dict[str, Any]:
        if not proxies:
            return {"proxies": [], "proxy-groups": [], "rules": []}
        names = [p.get("name", "unnamed") for p in proxies]
        return {
            "proxies": proxies,
            "proxy-groups": [
                {
                    "name": "AUTO",
                    "type": "select",
                    "proxies": names,
                }
            ],
            "rules": ["MATCH,AUTO"],
        }

    def _proxy_key(self, p: dict[str, Any]) -> str:
        return "|".join(
            [
                str(p.get("type", "")),
                str(p.get("server", "")),
                str(p.get("port", "")),
                str(p.get("uuid", p.get("password", ""))),
            ]
        )

    def _ensure_unique_names(self, proxies: list[dict[str, Any]]) -> None:
        counter: dict[str, int] = {}
        for p in proxies:
            base = str(p.get("name", "node")).strip() or "node"
            if base not in counter:
                counter[base] = 1
                p["name"] = base
                continue
            counter[base] += 1
            p["name"] = f"{base}_{counter[base]}"
