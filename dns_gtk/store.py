from __future__ import annotations

import json
import shutil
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


class AccountRegistry:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.path = base_dir / "accounts.json"
        self.legacy_state_path = base_dir / "state.json"
        self.data: dict[str, Any] = {}
        self.data = self._load()

    def _load(self) -> dict[str, Any]:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            with self.path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        else:
            data = {"current_account": "default", "accounts": []}

        accounts = data.get("accounts") or []
        if not accounts:
            accounts = [{"name": "default", "data_dir": "accounts/default"}]
            data["accounts"] = accounts
        if not data.get("current_account"):
            data["current_account"] = accounts[0]["name"]

        self.data = data
        self._ensure_account_dirs(data)
        self._migrate_legacy_state(data)
        self._save(data)
        return data

    def _ensure_account_dirs(self, data: dict[str, Any]) -> None:
        for account in data.get("accounts", []):
            self.account_dir(account["name"]).mkdir(parents=True, exist_ok=True)

    def _migrate_legacy_state(self, data: dict[str, Any]) -> None:
        if not self.legacy_state_path.exists():
            return
        current_state = self.state_path(data.get("current_account", "default"))
        if not current_state.exists():
            current_state.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.legacy_state_path, current_state)

    def _save(self, data: dict[str, Any] | None = None) -> None:
        payload = data if data is not None else self.data
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)

    def accounts(self) -> list[dict[str, str]]:
        return deepcopy(self.data["accounts"])

    def current_account(self) -> str:
        return str(self.data["current_account"])

    def state_path(self, name: str | None = None) -> Path:
        return self.account_dir(name or self.current_account()) / "state.json"

    def account_dir(self, name: str) -> Path:
        account = self._find_account(name)
        if account:
            return self.base_dir / account["data_dir"]
        return self.base_dir / "accounts" / self._safe_name(name)

    def switch(self, name: str) -> None:
        account_name = name.strip() or "default"
        if not self._find_account(account_name):
            self.data["accounts"].append(
                {
                    "name": account_name,
                    "data_dir": f"accounts/{self._safe_name(account_name)}",
                }
            )
        self.data["current_account"] = account_name
        self.account_dir(account_name).mkdir(parents=True, exist_ok=True)
        self._save()

    def _find_account(self, name: str) -> dict[str, str] | None:
        return next((item for item in self.data["accounts"] if item["name"] == name), None)

    @staticmethod
    def _safe_name(name: str) -> str:
        safe = "".join(char if char.isalnum() or char in "-_" else "_" for char in name.strip())
        return safe or "default"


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
