from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any
from uuid import uuid4


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


@dataclass
class Subscription:
    id: str
    name: str
    url: str
    prefix: str = ""
    use_proxy: bool = True
    enabled: bool = True
    updated_at: str = field(default_factory=now_iso)
    last_status: str = "never"

    @classmethod
    def create(
        cls, name: str, url: str, prefix: str = "", use_proxy: bool = True, enabled: bool = True
    ) -> "Subscription":
        return cls(id=new_id("sub"), name=name, url=url, prefix=prefix, use_proxy=use_proxy, enabled=enabled)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Combo:
    id: str
    name: str
    sub_ids: list[str]
    dedup: bool = True
    rename_rule: str = ""
    updated_at: str = field(default_factory=now_iso)

    @classmethod
    def create(cls, name: str, sub_ids: list[str], dedup: bool = True) -> "Combo":
        return cls(id=new_id("combo"), name=name, sub_ids=sub_ids, dedup=dedup)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
