"""Main window assembly layer that wires pages, sidebar widgets and actions."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from .actions import AppActions
from .cloudflare import CloudflareClient
from .pages import DnsRecordsPage, LogsPage, TunnelsPage
from .store import AccountRegistry, AppStore
from .widgets import attach_copy_menu, ellipsized_label

APP_ID = "cloudflare.dns.dashboard"


class MainWindow(Gtk.ApplicationWindow):
    """Window shell that owns shared state and delegates actions/page rendering."""

    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title="DNS Dashboard")
        self.set_default_size(1400, 900)
        self.set_name("cloudflare.dns.dashboard")
        # self.set_icon_name("cloudflare.dns.dashboard")

        self.account_registry = AccountRegistry(Path("data"))
        self.store = AppStore(self.account_registry.state_path())
        self.client = self.build_client()
        self.actions = AppActions(self)
        self.selected_zone_id: str | None = None
        self.selected_tunnel_id: str | None = None
        self.selected_records: set[str] = set()
        self.busy_count = 0
        self.ddns_reveal = {"ipv4": False, "ipv6": False}
        self.ddns_hide_sources: dict[str, int] = {}

        self._build_ui()
        self._load_cached_state()
        self.actions.refresh_zones_if_needed()
        self.actions.refresh_tunnels_if_needed()

    def build_client(self) -> CloudflareClient:
        config = self.store.config()
        return CloudflareClient(config["api_token"], config["account_id"])

    def _build_ui(self) -> None:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_vexpand(True)
        self.set_child(root)

        header = Gtk.HeaderBar()
        header.set_show_title_buttons(True)
        title = Gtk.Label(label="DNS Dashboard")
        title.add_css_class("title-3")
        header.set_title_widget(title)
        settings_button = Gtk.Button(label="Settings")
        settings_button.connect("clicked", lambda *_: self.actions.open_settings_dialog())
        header.pack_end(settings_button)
        self.set_titlebar(header)

        body = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        body.set_vexpand(True)
        body.set_resize_start_child(False)
        body.set_shrink_start_child(False)
        root.append(body)

        body.set_start_child(self._build_sidebar())

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        body.set_end_child(self.stack)

        self.dns_page = DnsRecordsPage(
            on_search_changed=self.render_dns_records,
            on_add_record=self.actions.open_add_record_dialog,
            on_delete_selected=self.actions.delete_selected_records,
            on_refresh=lambda: self.actions.refresh_zone_records(force=True),
            on_toggle_selected=lambda button, record_id: self.actions.toggle_record_selected(button.get_active(), record_id),
            on_toggle_proxy=lambda button, record: self.actions.toggle_proxy(record),
            on_open_record=self.actions.open_record_dialog,
            on_status=self.set_status,
        )
        self.stack.add_titled(self.dns_page, "dns", "DNS")

        self.tunnels_page = TunnelsPage(
            on_refresh=lambda: self.actions.refresh_tunnels(force=True),
            on_delete_tunnel=self.actions.delete_selected_tunnel,
            on_select_tunnel=self.actions.select_tunnel,
            on_status=self.set_status,
        )
        self.stack.add_titled(self.tunnels_page, "tunnels", "Tunnels")

        self.logs_page = LogsPage(on_clear_logs=self.actions.clear_logs)
        self.stack.add_titled(self.logs_page, "logs", "Logs")

    def _build_sidebar(self) -> Gtk.Widget:
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sidebar.set_size_request(340, -1)
        sidebar.set_vexpand(True)
        sidebar.set_margin_top(10)
        sidebar.set_margin_bottom(6)
        sidebar.set_margin_start(10)
        sidebar.set_margin_end(10)

        status_frame = Gtk.Frame(label="Status")
        sidebar.append(status_frame)
        status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        status_box.set_margin_top(8)
        status_box.set_margin_bottom(8)
        status_box.set_margin_start(10)
        status_box.set_margin_end(10)
        status_frame.set_child(status_box)
        self.status_label = ellipsized_label("Ready", hexpand=True)
        status_box.append(self.status_label)

        zones_frame = Gtk.Frame(label="DNS Zones")
        zones_frame.set_vexpand(True)
        sidebar.append(zones_frame)
        zones_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        zones_box.set_margin_top(10)
        zones_box.set_margin_bottom(10)
        zones_box.set_margin_start(10)
        zones_box.set_margin_end(10)
        zones_frame.set_child(zones_box)

        zones_actions = Gtk.Box(spacing=6)
        zones_box.append(zones_actions)
        refresh_zones = Gtk.Button(label="Refresh Zones")
        refresh_zones.connect("clicked", lambda *_: self.actions.refresh_zones(force=True))
        zones_actions.append(refresh_zones)

        self.zone_list = Gtk.ListBox()
        self.zone_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.zone_list.connect("row-selected", self._on_zone_selected)
        zones_scroll = Gtk.ScrolledWindow()
        zones_scroll.set_vexpand(True)
        zones_scroll.set_child(self.zone_list)
        zones_box.append(zones_scroll)

        ddns_frame = Gtk.Frame(label="DDNS")
        sidebar.append(ddns_frame)
        ddns_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        ddns_box.set_margin_top(8)
        ddns_box.set_margin_bottom(8)
        ddns_box.set_margin_start(8)
        ddns_box.set_margin_end(8)
        ddns_frame.set_child(ddns_box)

        self.ddns_ipv4_label = ellipsized_label("", hexpand=True)
        self.ddns_ipv6_label = ellipsized_label("", hexpand=True)
        ddns_values = Gtk.Box(spacing=8)
        ddns_box.append(ddns_values)
        ddns_values.append(Gtk.Label(label="IPv4", xalign=0))
        ddns_values.append(self.ddns_ipv4_label)
        ddns_values.append(Gtk.Label(label="IPv6", xalign=0))
        ddns_values.append(self.ddns_ipv6_label)

        sync_ddns = Gtk.Button(label="Sync")
        sync_ddns.connect("clicked", lambda *_: self.actions.refresh_ddns(sync_domain=True))
        ddns_box.append(sync_ddns)

        nav_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sidebar.append(nav_box)
        tunnels_button = Gtk.Button(label="Tunnels")
        tunnels_button.connect("clicked", lambda *_: self.show_page("tunnels"))
        nav_box.append(tunnels_button)
        logs_button = Gtk.Button(label="Logs")
        logs_button.connect("clicked", lambda *_: self.show_page("logs"))
        nav_box.append(logs_button)
        return sidebar

    def _build_ddns_row(self, title: str, key: str, value_label: Gtk.Label) -> Gtk.Box:
        row = Gtk.Box(spacing=6)
        title_label = Gtk.Label(label=title, xalign=0)
        title_label.set_size_request(45, -1)
        row.append(title_label)
        row.append(value_label)

        show_button = Gtk.Button(label="Show")
        show_button.connect("clicked", lambda *_: self.reveal_ddns_value(key))
        row.append(show_button)

        attach_copy_menu(value_label, lambda: self.store.ddns_result().get(key, ""), self.set_status, label="Copy")
        return row

    def _load_cached_state(self) -> None:
        self.render_zones()
        self.render_ddns()
        self.render_tunnels()
        self.render_logs()
        zones = self.store.zones()
        if zones:
            self.selected_zone_id = zones[0]["id"]
            self.show_page("dns")
            self.render_dns_records()
        else:
            self.render_dns_records()

    def reload_account(self) -> None:
        self.store = AppStore(self.account_registry.state_path())
        self.client = self.build_client()
        self.selected_zone_id = None
        self.selected_tunnel_id = None
        self.selected_records.clear()
        self.ddns_reveal = {"ipv4": False, "ipv6": False}
        self._load_cached_state()
        self.actions.refresh_zones_if_needed()
        self.actions.refresh_tunnels_if_needed()

    def show_page(self, name: str) -> None:
        self.stack.set_visible_child_name(name)
        if name == "logs":
            self.render_logs()

    def set_status(self, text: str) -> None:
        self.status_label.set_text(text)

    def run_task(self, pending_message: str, func, callback) -> None:
        self._set_busy(True, pending_message)

        def worker() -> None:
            try:
                result = func()
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._handle_task_error, str(exc))
                return
            GLib.idle_add(self._complete_task, callback, result)

        threading.Thread(target=worker, daemon=True).start()

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.busy_count += 1 if busy else -1
        self.busy_count = max(self.busy_count, 0)
        if message:
            self.set_status(message)
        elif self.busy_count == 0:
            self.set_status("Ready")

    def _handle_task_error(self, error: str) -> bool:
        self.store.add_log("ERROR", error)
        self.render_logs()
        self._set_busy(False, error)
        return False

    def _complete_task(self, callback, result: Any) -> bool:
        callback(result)
        self._set_busy(False)
        return False

    def render_zones(self) -> None:
        self._clear_listbox(self.zone_list)
        selected_row = None
        for zone in self.store.zones():
            row = Gtk.ListBoxRow()
            row.zone_id = zone["id"]
            line = Gtk.Box(spacing=8)
            line.set_margin_top(6)
            line.set_margin_bottom(6)
            line.set_margin_start(8)
            line.set_margin_end(8)
            label = ellipsized_label(zone["name"], hexpand=True)
            attach_copy_menu(label, lambda value=zone["name"]: value, self.set_status, label="Copy")
            line.append(label)
            row.set_child(line)
            self.zone_list.append(row)
            if zone["id"] == self.selected_zone_id:
                selected_row = row
        if selected_row is not None:
            self.zone_list.select_row(selected_row)

    def render_dns_records(self) -> None:
        if not self.selected_zone_id:
            self.dns_page.render("", [], self.selected_records)
            return
        zones = {zone["id"]: zone for zone in self.store.zones()}
        zone = zones.get(self.selected_zone_id)
        records = self.store.zone_records(self.selected_zone_id)
        query = self.dns_page.query()
        if query:
            records = [
                record
                for record in records
                if query in record.get("name", "").lower() or query in record.get("content", "").lower()
            ]
        self.dns_page.render(zone["name"] if zone else "", records, self.selected_records)

    def render_tunnels(self) -> None:
        self.tunnels_page.render_list(self.store.tunnels(), self.selected_tunnel_id)

    def render_tunnel_detail(self, detail: dict) -> None:
        tunnels = {item["id"]: item for item in self.store.tunnels()}
        tunnel = tunnels.get(self.selected_tunnel_id or "", {})
        self.tunnels_page.render_detail(tunnel, detail)

    def render_ddns(self) -> None:
        ddns = self.store.ddns_result()
        self.ddns_ipv4_label.set_text(self._mask_ip(ddns.get("ipv4", ""), self.ddns_reveal["ipv4"]))
        self.ddns_ipv6_label.set_text(self._mask_ip(ddns.get("ipv6", ""), self.ddns_reveal["ipv6"]))

    def render_logs(self) -> None:
        self.logs_page.render(self.store.snapshot()["logs"])

    def reveal_ddns_value(self, key: str) -> None:
        self.ddns_reveal[key] = True
        self.render_ddns()
        source_id = self.ddns_hide_sources.get(key)
        if source_id:
            GLib.source_remove(source_id)
        self.ddns_hide_sources[key] = GLib.timeout_add_seconds(3, self._hide_ddns_value, key)

    def _hide_ddns_value(self, key: str) -> bool:
        self.ddns_reveal[key] = False
        self.ddns_hide_sources.pop(key, None)
        self.render_ddns()
        return False

    def detect_record_type(self, type_value: str, content: str) -> str:
        if type_value != "AUTO":
            return type_value
        value = content.strip()
        if ":" in value:
            return "AAAA"
        if any((not char.isdigit()) and char != "." for char in value):
            return "CNAME"
        return "A"

    def refresh_zone_cache(self, zone_id: str) -> None:
        self.store.set_zone_records(zone_id, self.client.list_dns_records(zone_id))

    def _on_zone_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row:
            self.actions.select_zone(row.zone_id)

    @staticmethod
    def _mask_ip(value: str, reveal: bool) -> str:
        if not value:
            return "N/A"
        if reveal:
            return value
        return "*" * max(8, min(len(value), 16))

    @staticmethod
    def _clear_listbox(listbox: Gtk.ListBox) -> None:
        child = listbox.get_first_child()
        while child:
            next_child = child.get_next_sibling()
            listbox.remove(child)
            child = next_child


class DnsGtkApplication(Adw.Application):
    """Application wrapper that owns the single main window."""

    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self) -> None:
        window = self.props.active_window
        if not window:
            window = MainWindow(self)
        window.present()


def main() -> None:
    """Entry point used by app.py."""
    GLib.set_prgname("dns-gtk")
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.DEFAULT)
    app = DnsGtkApplication()
    app.run([])
