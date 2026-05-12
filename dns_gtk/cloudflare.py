from __future__ import annotations

import ipaddress
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class CloudflareError(RuntimeError):
    pass


class CloudflareClient:
    def __init__(self, api_token: str, account_id: str) -> None:
        self.api_token = api_token.strip()
        self.account_id = account_id.strip()

    def is_ready(self) -> bool:
        return bool(self.api_token)

    def list_zones(self) -> list[dict[str, Any]]:
        data = self._request("GET", "/zones")
        return data["result"]

    def list_dns_records(self, zone_id: str) -> list[dict[str, Any]]:
        data = self._request("GET", f"/zones/{zone_id}/dns_records")
        records = data["result"]
        return [
            record
            for record in records
            if record.get("type") != "MX"
            and not (record.get("type") == "AAAA" and record.get("content") == "100::")
        ]

    def create_dns_record(
        self,
        zone_id: str,
        record_type: str,
        name: str,
        content: str,
        proxied: bool,
    ) -> dict[str, Any]:
        payload = {
            "type": record_type,
            "name": name,
            "content": content,
            "ttl": 1,
        }
        if record_type in {"A", "AAAA", "CNAME"}:
            payload["proxied"] = proxied

        data = self._request("POST", f"/zones/{zone_id}/dns_records", payload)
        return data["result"]

    def update_dns_record(
        self,
        zone_id: str,
        record_id: str,
        record_type: str,
        name: str,
        content: str,
        proxied: bool,
    ) -> dict[str, Any]:
        payload = {
            "type": record_type,
            "name": name,
            "content": content,
            "ttl": 1,
        }
        if record_type in {"A", "AAAA", "CNAME"}:
            payload["proxied"] = proxied

        data = self._request("PATCH", f"/zones/{zone_id}/dns_records/{record_id}", payload)
        return data["result"]

    def set_record_proxied(self, zone_id: str, record: dict[str, Any], proxied: bool) -> dict[str, Any]:
        record_type = record.get("type", "")
        if record_type not in {"A", "AAAA", "CNAME"}:
            raise CloudflareError(f"Record type {record_type} does not support proxy mode.")

        payload = {
            "type": record_type,
            "name": record.get("name", ""),
            "content": record.get("content", ""),
            "ttl": record.get("ttl", 1) or 1,
            "proxied": proxied,
        }
        data = self._request("PATCH", f"/zones/{zone_id}/dns_records/{record['id']}", payload)
        return data["result"]

    def delete_dns_record(self, zone_id: str, record_id: str) -> None:
        self._request("DELETE", f"/zones/{zone_id}/dns_records/{record_id}")

    def list_tunnels(self) -> list[dict[str, Any]]:
        if not self.account_id:
            raise CloudflareError("Cloudflare Account ID is required for tunnels.")
        data = self._request("GET", f"/accounts/{self.account_id}/cfd_tunnel")
        return data["result"]

    def get_tunnel_detail(self, tunnel_id: str) -> dict[str, Any]:
        if not self.account_id:
            raise CloudflareError("Cloudflare Account ID is required for tunnels.")

        config = self._request(
            "GET",
            f"/accounts/{self.account_id}/cfd_tunnel/{tunnel_id}/configurations",
            allow_failure=True,
        )
        connections = self._request(
            "GET",
            f"/accounts/{self.account_id}/cfd_tunnel/{tunnel_id}/connections",
            allow_failure=True,
        )
        return {
            "config": config.get("result"),
            "connections": connections.get("result", []),
        }

    def delete_tunnel(self, tunnel_id: str) -> None:
        if not self.account_id:
            raise CloudflareError("Cloudflare Account ID is required for tunnels.")
        self._request("DELETE", f"/accounts/{self.account_id}/cfd_tunnel/{tunnel_id}")

    def sync_ddns(
        self,
        domain: str,
        ipv4: str | None,
        ipv6: str | None,
        zones: list[dict[str, Any]],
    ) -> list[str]:
        if not domain:
            return []

        zone = next((item for item in zones if domain.endswith(item["name"])), None)
        if not zone:
            raise CloudflareError(f"Unable to match DDNS domain to a known zone: {domain}")

        existing = self._request(
            "GET",
            f"/zones/{zone['id']}/dns_records?name={urllib.parse.quote(domain)}",
        )["result"]
        messages: list[str] = []

        if ipv4 and self._is_ip_version(ipv4, 4):
            messages.extend(self._upsert_record(zone["id"], domain, "A", ipv4, existing))
        if ipv6 and self._is_ip_version(ipv6, 6):
            messages.extend(self._upsert_record(zone["id"], domain, "AAAA", ipv6, existing))

        return messages

    def fetch_json_field(self, url: str, field_path: str) -> str:
        request = urllib.request.Request(url, headers={"User-Agent": "dns-gtk"})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise CloudflareError(f"Failed to fetch DDNS endpoint: {url}") from exc

        value: Any = payload
        for key in field_path.split("."):
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                raise CloudflareError(f"Field path '{field_path}' not found in DDNS response.")

        return str(value)

    @staticmethod
    def _is_ip_version(value: str, version: int) -> bool:
        try:
            return ipaddress.ip_address(value).version == version
        except ValueError:
            return False

    def _upsert_record(
        self,
        zone_id: str,
        domain: str,
        record_type: str,
        content: str,
        existing: list[dict[str, Any]],
    ) -> list[str]:
        record = next((item for item in existing if item["type"] == record_type), None)
        if record and record.get("content") == content:
            return [f"{record_type} unchanged: {domain} -> {content}"]

        if record:
            self._request(
                "PATCH",
                f"/zones/{zone_id}/dns_records/{record['id']}",
                {"content": content},
            )
            return [f"{record_type} updated: {domain} -> {content}"]

        self._request(
            "POST",
            f"/zones/{zone_id}/dns_records",
            {"type": record_type, "name": domain, "content": content, "ttl": 1},
        )
        return [f"{record_type} created: {domain} -> {content}"]

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        allow_failure: bool = False,
    ) -> dict[str, Any]:
        if not self.api_token:
            raise CloudflareError("Cloudflare API token is not configured.")

        url = f"https://api.cloudflare.com/client/v4{path}"
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
            "User-Agent": "dns-gtk",
        }
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(url, headers=headers, data=data, method=method)

        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            if allow_failure:
                return {"success": False, "result": []}
            body = exc.read().decode("utf-8", errors="ignore")
            raise CloudflareError(f"Cloudflare HTTP {exc.code}: {body}") from exc
        except urllib.error.URLError as exc:
            if allow_failure:
                return {"success": False, "result": []}
            raise CloudflareError(f"Network error: {exc.reason}") from exc

        result = json.loads(raw)
        if not result.get("success") and not allow_failure:
            errors = result.get("errors") or [{"message": "Unknown Cloudflare error"}]
            raise CloudflareError(errors[0].get("message", "Unknown Cloudflare error"))
        return result
