from __future__ import annotations

import json
import threading
import time
from copy import deepcopy
from pathlib import Path
from typing import Any


DEFAULT_STATE: dict[str, Any] = {
    "config": {
        "api_token": "",
        "account_id": "",
        "ddns_domain": "",
        "ddns_ipv4_url": "https://api-ipv4.ip.sb/jsonip",
        "ddns_ipv6_url": "https://api-ipv6.ip.sb/jsonip",
        "ddns_field": "ip",
        "cache_ttl_seconds": 1800,
    },
    "cache": {
        "zones": [],
        "zones_synced_at": 0,
        "zone_records": {},
        "zone_records_synced_at": {},
        "tunnels": [],
        "tunnels_synced_at": 0,
        "tunnel_details": {},
        "tunnel_details_synced_at": {},
        "ddns": {
            "ipv4": "",
            "ipv6": "",
            "updated_at": 0,
        },
    },
    "logs": [],
}


class AppStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.RLock()
        self.state = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            return deepcopy(DEFAULT_STATE)

        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)

        merged = deepcopy(DEFAULT_STATE)
        self._merge_dict(merged, data)
        return merged

    def save(self) -> None:
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8") as handle:
                json.dump(self.state, handle, indent=2, ensure_ascii=False)

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return deepcopy(self.state)

    def config(self) -> dict[str, Any]:
        with self.lock:
            return deepcopy(self.state["config"])

    def update_config(self, updates: dict[str, Any]) -> None:
        with self.lock:
            self.state["config"].update(updates)
            self.save()

    def add_log(self, action: str, detail: str) -> None:
        with self.lock:
            self.state["logs"].insert(
                0,
                {
                    "id": int(time.time() * 1000),
                    "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "action": action,
                    "detail": detail,
                },
            )
            self.state["logs"] = self.state["logs"][:200]
            self.save()

    def clear_logs(self) -> None:
        with self.lock:
            self.state["logs"] = []
            self.save()

    def set_zones(self, zones: list[dict[str, Any]]) -> None:
        with self.lock:
            self.state["cache"]["zones"] = zones
            self.state["cache"]["zones_synced_at"] = time.time()
            self.save()

    def zones(self) -> list[dict[str, Any]]:
        with self.lock:
            return deepcopy(self.state["cache"]["zones"])

    def set_zone_records(self, zone_id: str, records: list[dict[str, Any]]) -> None:
        with self.lock:
            self.state["cache"]["zone_records"][zone_id] = records
            self.state["cache"]["zone_records_synced_at"][zone_id] = time.time()
            self.save()

    def zone_records(self, zone_id: str) -> list[dict[str, Any]]:
        with self.lock:
            return deepcopy(self.state["cache"]["zone_records"].get(zone_id, []))

    def set_tunnels(self, tunnels: list[dict[str, Any]]) -> None:
        with self.lock:
            self.state["cache"]["tunnels"] = tunnels
            self.state["cache"]["tunnels_synced_at"] = time.time()
            self.save()

    def tunnels(self) -> list[dict[str, Any]]:
        with self.lock:
            return deepcopy(self.state["cache"]["tunnels"])

    def set_tunnel_detail(self, tunnel_id: str, detail: dict[str, Any]) -> None:
        with self.lock:
            self.state["cache"]["tunnel_details"][tunnel_id] = detail
            self.state["cache"]["tunnel_details_synced_at"][tunnel_id] = time.time()
            self.save()

    def tunnel_detail(self, tunnel_id: str) -> dict[str, Any] | None:
        with self.lock:
            detail = self.state["cache"]["tunnel_details"].get(tunnel_id)
            return deepcopy(detail) if detail else None

    def set_ddns_result(self, ipv4: str, ipv6: str) -> None:
        with self.lock:
            self.state["cache"]["ddns"] = {
                "ipv4": ipv4,
                "ipv6": ipv6,
                "updated_at": time.time(),
            }
            self.save()

    def ddns_result(self) -> dict[str, Any]:
        with self.lock:
            return deepcopy(self.state["cache"]["ddns"])

    def is_stale(self, key: str, item_id: str | None = None) -> bool:
        with self.lock:
            ttl = int(self.state["config"]["cache_ttl_seconds"])
            cache = self.state["cache"]

            if key == "zones":
                synced_at = cache["zones_synced_at"]
            elif key == "tunnels":
                synced_at = cache["tunnels_synced_at"]
            elif key == "zone_records":
                synced_at = cache["zone_records_synced_at"].get(item_id or "", 0)
            elif key == "tunnel_details":
                synced_at = cache["tunnel_details_synced_at"].get(item_id or "", 0)
            else:
                synced_at = 0

            return not synced_at or (time.time() - synced_at) > ttl

    @staticmethod
    def _merge_dict(target: dict[str, Any], source: dict[str, Any]) -> None:
        for key, value in source.items():
            if key in target and isinstance(target[key], dict) and isinstance(value, dict):
                AppStore._merge_dict(target[key], value)
            else:
                target[key] = value
