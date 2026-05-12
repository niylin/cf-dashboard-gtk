"""Business actions for data loading, mutation and UI state transitions."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from .cloudflare import CloudflareError
from .dialogs import show_confirm_dialog, show_record_dialog, show_settings_dialog

if TYPE_CHECKING:
    from .ui import MainWindow


class AppActions:
    """Imperative action handlers kept separate from widget construction."""

    def __init__(self, window: "MainWindow") -> None:
        self.window = window

    def refresh_zones_if_needed(self) -> None:
        if self.window.client.is_ready() and (
            self.window.store.is_stale("zones") or not self.window.store.zones()
        ):
            self.refresh_zones(force=True)

    def refresh_tunnels_if_needed(self) -> None:
        if self.window.client.is_ready() and self.window.client.account_id and (
            self.window.store.is_stale("tunnels") or not self.window.store.tunnels()
        ):
            self.refresh_tunnels(force=True)

    def refresh_zones(self, force: bool = False) -> None:
        if not self.window.client.is_ready():
            self.window.set_status("Set Cloudflare API token in Settings first.")
            return
        if not force and not self.window.store.is_stale("zones"):
            self.window.render_zones()
            self.window.set_status("Zones loaded from cache.")
            return

        def task() -> list[dict]:
            zones = self.window.client.list_zones()
            self.window.store.set_zones(zones)
            self.window.store.add_log("SYNC", f"Fetched {len(zones)} zones from Cloudflare.")
            return zones

        self.window.run_task("Refreshing zones...", task, lambda _zones: self._after_zones_refresh())

    def _after_zones_refresh(self) -> None:
        self.window.client = self.window.build_client()
        self.window.render_zones()
        self.window.render_logs()
        if not self.window.selected_zone_id and self.window.store.zones():
            self.window.selected_zone_id = self.window.store.zones()[0]["id"]
        if self.window.selected_zone_id:
            self.refresh_zone_records(force=False)

    def select_zone(self, zone_id: str) -> None:
        self.window.selected_zone_id = zone_id
        self.window.selected_records.clear()
        self.window.show_page("dns")
        self.refresh_zone_records(force=False)

    def refresh_zone_records(self, force: bool = False) -> None:
        zone_id = self.window.selected_zone_id
        if not zone_id:
            return
        if not force and not self.window.store.is_stale("zone_records", zone_id):
            self.window.render_dns_records()
            self.window.set_status("DNS records loaded from cache.")
            return

        def task() -> list[dict]:
            records = self.window.client.list_dns_records(zone_id)
            self.window.store.set_zone_records(zone_id, records)
            self.window.store.add_log("SYNC", f"Fetched DNS records for zone {zone_id}.")
            return records

        self.window.run_task(
            "Refreshing DNS records...",
            task,
            lambda _records: self._after_zone_records_refresh(zone_id),
        )

    def _after_zone_records_refresh(self, zone_id: str) -> None:
        if zone_id == self.window.selected_zone_id:
            self.window.render_dns_records()
        self.window.render_logs()

    def toggle_record_selected(self, active: bool, record_id: str) -> None:
        if active:
            self.window.selected_records.add(record_id)
        else:
            self.window.selected_records.discard(record_id)

    def toggle_proxy(self, record: dict) -> None:
        if not self.window.selected_zone_id:
            return
        new_value = not bool(record.get("proxied"))

        def task() -> None:
            self.window.client.set_record_proxied(self.window.selected_zone_id, record, new_value)
            self.window.store.add_log(
                "UPDATE",
                f"Proxy set to {'Proxied' if new_value else 'DNS Only'} for {record['name']}",
            )
            self.window.refresh_zone_cache(self.window.selected_zone_id)

        self.window.run_task("Updating proxy mode...", task, lambda _result: self._after_record_change())

    def open_add_record_dialog(self) -> None:
        self.open_record_dialog(record=None)

    def open_record_dialog(self, record: dict | None) -> None:
        if not self.window.selected_zone_id:
            self.window.set_status("Select a zone first.")
            return

        def handle_submit(form: dict) -> None:
            name = form["name"]
            content = form["content"]
            proxied = form["proxied"]
            if not name or not content:
                self.window.set_status("Name and content are required.")
                return

            record_type = self.window.detect_record_type(form["type"], content)
            if record_type not in {"A", "AAAA", "CNAME"}:
                proxied = False

            def task() -> None:
                if record:
                    self.window.client.update_dns_record(
                        self.window.selected_zone_id,
                        record["id"],
                        record_type,
                        name,
                        content,
                        proxied,
                    )
                    self.window.store.add_log("UPDATE", f"{record_type} {name} -> {content}")
                else:
                    self.window.client.create_dns_record(
                        self.window.selected_zone_id,
                        record_type,
                        name,
                        content,
                        proxied,
                    )
                    self.window.store.add_log("ADD", f"{record_type} {name} -> {content}")
                self.window.refresh_zone_cache(self.window.selected_zone_id)

            self.window.run_task(
                "Updating DNS record..." if record else "Creating DNS record...",
                task,
                lambda _result: self._after_record_change(),
            )

        show_record_dialog(self.window, record, handle_submit)

    def delete_selected_records(self) -> None:
        zone_id = self.window.selected_zone_id
        if not zone_id or not self.window.selected_records:
            self.window.set_status("No DNS records selected.")
            return

        record_ids = list(self.window.selected_records)

        def task() -> None:
            for record_id in record_ids:
                self.window.client.delete_dns_record(zone_id, record_id)
            self.window.store.add_log("DELETE", f"Deleted {len(record_ids)} DNS record(s).")
            self.window.refresh_zone_cache(zone_id)

        self.window.run_task("Deleting DNS records...", task, lambda _result: self._after_record_change())

    def _after_record_change(self) -> None:
        self.window.selected_records.clear()
        self.window.render_dns_records()
        self.window.render_logs()

    def refresh_tunnels(self, force: bool = False) -> None:
        if not self.window.client.is_ready():
            self.window.set_status("Set Cloudflare API token in Settings first.")
            return
        if not self.window.client.account_id:
            self.window.set_status("Set Cloudflare Account ID in Settings to use tunnels.")
            return
        if not force and not self.window.store.is_stale("tunnels"):
            self.window.render_tunnels()
            self.window.set_status("Tunnels loaded from cache.")
            return

        def task() -> list[dict]:
            tunnels = self.window.client.list_tunnels()
            self.window.store.set_tunnels(tunnels)
            self.window.store.add_log("SYNC", f"Fetched {len(tunnels)} tunnels from Cloudflare.")
            return tunnels

        self.window.run_task("Refreshing tunnels...", task, lambda _tunnels: self._after_tunnels_refresh())

    def _after_tunnels_refresh(self) -> None:
        self.window.render_tunnels()
        self.window.render_logs()

    def select_tunnel(self, tunnel_id: str) -> None:
        self.window.selected_tunnel_id = tunnel_id
        self.window.show_page("tunnels")
        self.refresh_tunnel_detail(force=False)

    def refresh_tunnel_detail(self, force: bool = False) -> None:
        tunnel_id = self.window.selected_tunnel_id
        if not tunnel_id:
            return
        cached = self.window.store.tunnel_detail(tunnel_id)
        if cached and not force and not self.window.store.is_stale("tunnel_details", tunnel_id):
            self.window.render_tunnel_detail(cached)
            self.window.set_status("Tunnel detail loaded from cache.")
            return

        def task() -> dict:
            detail = self.window.client.get_tunnel_detail(tunnel_id)
            self.window.store.set_tunnel_detail(tunnel_id, detail)
            self.window.store.add_log("SYNC", f"Fetched tunnel detail for {tunnel_id}.")
            return detail

        self.window.run_task("Refreshing tunnel detail...", task, self._after_tunnel_detail)

    def _after_tunnel_detail(self, detail: dict) -> None:
        self.window.render_tunnel_detail(detail)
        self.window.render_logs()

    def delete_selected_tunnel(self) -> None:
        tunnel_id = self.window.selected_tunnel_id
        if not tunnel_id:
            self.window.set_status("Select a tunnel first.")
            return
        tunnels = {item["id"]: item for item in self.window.store.tunnels()}
        tunnel = tunnels.get(tunnel_id, {})
        tunnel_name = tunnel.get("name", tunnel_id)

        def confirmed() -> None:
            def task() -> None:
                self.window.client.delete_tunnel(tunnel_id)
                self.window.store.add_log("DELETE", f"Deleted tunnel {tunnel_name}.")
                self.window.store.set_tunnels(self.window.client.list_tunnels())

            self.window.run_task("Deleting tunnel...", task, lambda _result: self._after_tunnel_delete(tunnel_id))

        show_confirm_dialog(
            self.window,
            "Delete Tunnel",
            f"Delete tunnel '{tunnel_name}'? This cannot be undone.",
            "Delete",
            confirmed,
        )

    def _after_tunnel_delete(self, tunnel_id: str) -> None:
        if self.window.selected_tunnel_id == tunnel_id:
            self.window.selected_tunnel_id = None
        self.window.render_tunnels()
        self.window.render_logs()
        self.window.set_status("Tunnel deleted.")

    def refresh_ddns(self, sync_domain: bool = False) -> None:
        config = self.window.store.config()
        if not config["ddns_ipv4_url"] and not config["ddns_ipv6_url"]:
            self.window.set_status("Configure at least one DDNS endpoint in Settings first.")
            return

        def task() -> tuple[str, str, list[str]]:
            ipv4 = ""
            ipv6 = ""
            if config["ddns_ipv4_url"]:
                try:
                    ipv4 = self.window.client.fetch_json_field(config["ddns_ipv4_url"], config["ddns_field"])
                except CloudflareError as exc:
                    ipv4 = f"Error: {exc}"

            if config["ddns_ipv6_url"]:
                try:
                    ipv6 = self.window.client.fetch_json_field(config["ddns_ipv6_url"], config["ddns_field"])
                except CloudflareError as exc:
                    ipv6 = f"Error: {exc}"

            messages: list[str] = []
            if sync_domain:
                if not self.window.client.is_ready():
                    raise CloudflareError("Cloudflare API token is required to sync DDNS domain.")
                zones = self.window.store.zones()
                if not zones:
                    zones = self.window.client.list_zones()
                    self.window.store.set_zones(zones)
                messages = self.window.client.sync_ddns(config["ddns_domain"], ipv4, ipv6, zones)

            self.window.store.set_ddns_result(ipv4, ipv6)
            self.window.store.add_log("DDNS", f"IPv4={ipv4 or 'skipped'}, IPv6={ipv6 or 'skipped'}")
            for message in messages:
                self.window.store.add_log("DDNS", message)
            return ipv4, ipv6, messages

        self.window.run_task("Syncing DDNS...", task, lambda _result: self._after_ddns_refresh())

    def _after_ddns_refresh(self) -> None:
        self.window.render_ddns()
        self.window.render_logs()

    def open_settings_dialog(self) -> None:
        def handle_submit(updates: dict) -> None:
            account_profile = updates.pop("account_profile")
            is_new_account = updates.pop("is_new_account", False)
            previous_profile = self.window.account_registry.current_account()
            if account_profile != previous_profile:
                if is_new_account:
                    self.window.account_registry.switch(account_profile)
                    self.window.reload_account()
                    self.window.store.update_config(updates)
                else:
                    self.window.store.update_config(updates)
                    self.window.account_registry.switch(account_profile)
                    self.window.reload_account()
                self.window.store.add_log("CONFIG", f"Switched account profile to {account_profile}.")
                self.window.render_logs()
                self.window.set_status(f"Switched to account profile {account_profile}.")
            else:
                self.window.store.update_config(updates)
                self.window.client = self.window.build_client()
                self.window.store.add_log("CONFIG", "Updated local configuration.")
                self.window.render_logs()
                self.window.set_status("Settings saved.")

        show_settings_dialog(
            self.window,
            self.window.store.config(),
            self.window.account_registry.accounts(),
            self.window.account_registry.current_account(),
            handle_submit,
        )

    def clear_logs(self) -> None:
        self.window.store.clear_logs()
        self.window.render_logs()
        self.window.set_status("Logs cleared.")
