"""UI-only page classes for DNS records, tunnels and logs."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")

from gi.repository import Gdk, Gtk, Pango  # noqa: E402

from .widgets import attach_copy_menu, ellipsized_label, info_row


class DnsRecordsPage(Gtk.Box):
    """DNS page widget tree plus list rendering; no Cloudflare logic here."""

    def __init__(
        self,
        *,
        on_search_changed: Callable[[], None],
        on_add_record: Callable[[], None],
        on_delete_selected: Callable[[], None],
        on_refresh: Callable[[], None],
        on_toggle_selected: Callable[[Gtk.CheckButton, str], None],
        on_toggle_proxy: Callable[[Gtk.Button, dict], None],
        on_open_record: Callable[[dict], None],
        on_status: Callable[[str], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.set_vexpand(True)
        self.set_hexpand(True)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(12)
        self.set_margin_end(12)

        self.on_toggle_selected = on_toggle_selected
        self.on_toggle_proxy = on_toggle_proxy
        self.on_open_record = on_open_record
        self.on_status = on_status

        header = Gtk.Box(spacing=8)
        header.set_hexpand(True)
        self.append(header)

        self.zone_title = ellipsized_label("DNS Records", hexpand=True)
        self.zone_title.add_css_class("title-3")
        header.append(self.zone_title)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_hexpand(True)
        self.search_entry.set_placeholder_text("Filter records locally")
        self.search_entry.connect("search-changed", lambda *_: on_search_changed())
        header.append(self.search_entry)

        add_record = Gtk.Button(label="Add Record")
        add_record.connect("clicked", lambda *_: on_add_record())
        header.append(add_record)

        delete_selected = Gtk.Button(label="Delete Selected")
        delete_selected.connect("clicked", lambda *_: on_delete_selected())
        header.append(delete_selected)

        refresh_records = Gtk.Button(label="Refresh")
        refresh_records.connect("clicked", lambda *_: on_refresh())
        header.append(refresh_records)

        self.records_list = Gtk.ListBox()
        self.records_list.set_selection_mode(Gtk.SelectionMode.NONE)
        records_scroll = Gtk.ScrolledWindow()
        records_scroll.set_vexpand(True)
        records_scroll.set_hexpand(True)
        records_scroll.set_child(self.records_list)
        self.append(records_scroll)

    def query(self) -> str:
        return self.search_entry.get_text().strip().lower()

    def render(self, zone_name: str, records: list[dict], selected_records: set[str]) -> None:
        self.zone_title.set_text(zone_name or "DNS Records")
        self._clear_listbox(self.records_list)

        for record in records:
            row = Gtk.ListBoxRow()
            row.record = record
            row.set_activatable(True)

            line = Gtk.Box(spacing=8)
            line.set_hexpand(True)
            line.set_margin_top(6)
            line.set_margin_bottom(6)
            line.set_margin_start(8)
            line.set_margin_end(8)

            check = Gtk.CheckButton()
            check.set_active(record["id"] in selected_records)
            check.connect("toggled", self.on_toggle_selected, record["id"])
            line.append(check)

            type_label = ellipsized_label(record.get("type", ""))
            type_label.set_size_request(70, -1)
            line.append(type_label)

            name_label = ellipsized_label(record.get("name", ""), hexpand=True)
            attach_copy_menu(name_label, lambda value=record.get("name", ""): value, self.on_status, label="Copy")
            line.append(name_label)

            content_label = ellipsized_label(record.get("content", ""), hexpand=True)
            attach_copy_menu(
                content_label,
                lambda value=record.get("content", ""): value,
                self.on_status,
                label="Copy",
            )
            line.append(content_label)

            if record.get("type") in {"A", "AAAA", "CNAME"}:
                proxy_button = Gtk.Button(label="Proxied" if record.get("proxied") else "DNS Only")
                proxy_button.connect("clicked", self.on_toggle_proxy, record)
                line.append(proxy_button)
            else:
                spacer = ellipsized_label("-", xalign=0)
                spacer.set_size_request(90, -1)
                line.append(spacer)

            row.set_child(line)
            self.records_list.append(row)

            gesture = Gtk.GestureClick()
            gesture.set_button(1)
            gesture.connect("pressed", self._on_row_pressed, row)
            row.add_controller(gesture)

    def _on_row_pressed(self, gesture: Gtk.GestureClick, n_press: int, _x: float, _y: float, row: Gtk.ListBoxRow) -> None:
        if n_press == 2:
            self.on_open_record(row.record)
            gesture.set_state(Gdk.EventSequenceState.CLAIMED)

    @staticmethod
    def _clear_listbox(listbox: Gtk.ListBox) -> None:
        child = listbox.get_first_child()
        while child:
            next_child = child.get_next_sibling()
            listbox.remove(child)
            child = next_child


class TunnelsPage(Gtk.Box):
    """Tunnels page widget tree and detail rendering."""

    def __init__(
        self,
        *,
        on_refresh: Callable[[], None],
        on_delete_tunnel: Callable[[], None],
        on_select_tunnel: Callable[[str], None],
        on_status: Callable[[str], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.set_vexpand(True)
        self.set_hexpand(True)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(12)
        self.set_margin_end(12)

        self.on_status = on_status

        header = Gtk.Box(spacing=8)
        header.set_hexpand(True)
        self.append(header)

        title = Gtk.Label(label="Tunnels", xalign=0)
        title.add_css_class("title-3")
        title.set_hexpand(True)
        header.append(title)

        refresh = Gtk.Button(label="Refresh Tunnels")
        refresh.connect("clicked", lambda *_: on_refresh())
        header.append(refresh)

        delete = Gtk.Button(label="Delete Tunnel")
        delete.connect("clicked", lambda *_: on_delete_tunnel())
        header.append(delete)

        paned = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        paned.set_vexpand(True)
        paned.set_hexpand(True)
        paned.set_resize_start_child(False)
        self.append(paned)

        self.tunnel_list = Gtk.ListBox()
        self.tunnel_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.tunnel_list.connect("row-selected", self._on_tunnel_selected, on_select_tunnel)
        list_scroll = Gtk.ScrolledWindow()
        list_scroll.set_min_content_width(280)
        list_scroll.set_vexpand(True)
        list_scroll.set_child(self.tunnel_list)
        paned.set_start_child(list_scroll)

        detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        detail_box.set_vexpand(True)
        detail_box.set_hexpand(True)
        detail_box.set_margin_top(8)
        detail_box.set_margin_bottom(8)
        detail_box.set_margin_start(8)
        detail_box.set_margin_end(8)
        paned.set_end_child(detail_box)

        self.tunnel_name = Gtk.Label(label="Select a tunnel", xalign=0)
        self.tunnel_name.add_css_class("title-3")
        detail_box.append(self.tunnel_name)

        self.tunnel_meta = Gtk.Label(xalign=0)
        self.tunnel_meta.set_wrap(True)
        self.tunnel_meta.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        detail_box.append(self.tunnel_meta)

        hosts_frame = Gtk.Frame(label="Public Hostnames")
        hosts_frame.set_vexpand(True)
        detail_box.append(hosts_frame)
        self.tunnel_hosts_list = Gtk.ListBox()
        self.tunnel_hosts_list.set_selection_mode(Gtk.SelectionMode.NONE)
        hosts_scroll = Gtk.ScrolledWindow()
        hosts_scroll.set_vexpand(True)
        hosts_scroll.set_child(self.tunnel_hosts_list)
        hosts_frame.set_child(hosts_scroll)

        connections_frame = Gtk.Frame(label="Active Connections")
        connections_frame.set_vexpand(True)
        detail_box.append(connections_frame)
        self.tunnel_connections_list = Gtk.ListBox()
        self.tunnel_connections_list.set_selection_mode(Gtk.SelectionMode.NONE)
        connections_scroll = Gtk.ScrolledWindow()
        connections_scroll.set_vexpand(True)
        connections_scroll.set_child(self.tunnel_connections_list)
        connections_frame.set_child(connections_scroll)

    def render_list(self, tunnels: list[dict], selected_tunnel_id: str | None) -> None:
        self._clear_listbox(self.tunnel_list)
        selected_row = None
        for tunnel in tunnels:
            row = Gtk.ListBoxRow()
            row.tunnel_id = tunnel["id"]
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            box.set_margin_top(8)
            box.set_margin_bottom(8)
            box.set_margin_start(8)
            box.set_margin_end(8)
            box.append(ellipsized_label(tunnel.get("name", "Unnamed")))
            box.append(ellipsized_label(tunnel.get("status", "unknown")))
            row.set_child(box)
            self.tunnel_list.append(row)
            if tunnel["id"] == selected_tunnel_id:
                selected_row = row
        if selected_row is not None:
            self.tunnel_list.select_row(selected_row)

    def render_detail(self, tunnel: dict, detail: dict) -> None:
        self.tunnel_name.set_text(tunnel.get("name", "Tunnel"))
        self.tunnel_meta.set_text(
            "\n".join(
                [
                    f"Status: {tunnel.get('status', 'unknown')}",
                    f"Created: {tunnel.get('created_at', 'n/a')}",
                    f"Source: {(detail.get('config') or {}).get('source', 'n/a')}",
                ]
            )
        )

        self._clear_listbox(self.tunnel_hosts_list)
        ingress = ((detail.get("config") or {}).get("config") or {}).get("ingress") or []
        host_count = 0
        for item in ingress:
            hostname = item.get("hostname")
            if not hostname:
                continue
            host_count += 1
            row = Gtk.ListBoxRow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            box.set_margin_top(8)
            box.set_margin_bottom(8)
            box.set_margin_start(8)
            box.set_margin_end(8)
            hostname_label = ellipsized_label(hostname, hexpand=True)
            service_label = ellipsized_label(item.get("service", ""), hexpand=True)
            attach_copy_menu(hostname_label, lambda value=hostname: value, self.on_status, label="Copy")
            attach_copy_menu(service_label, lambda value=item.get("service", ""): value, self.on_status, label="Copy")
            box.append(hostname_label)
            box.append(service_label)
            row.set_child(box)
            self.tunnel_hosts_list.append(row)
        if host_count == 0:
            self.tunnel_hosts_list.append(info_row("No public hostnames found."))

        self._clear_listbox(self.tunnel_connections_list)
        connections = detail.get("connections") or []
        if not connections:
            self.tunnel_connections_list.append(info_row("No active connections."))
        else:
            for item in connections:
                row = Gtk.ListBoxRow()
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                box.set_margin_top(8)
                box.set_margin_bottom(8)
                box.set_margin_start(8)
                box.set_margin_end(8)
                box.append(ellipsized_label(item.get("colo_name", "unknown")))
                box.append(ellipsized_label(item.get("opened_at", "n/a")))
                row.set_child(box)
                self.tunnel_connections_list.append(row)

    @staticmethod
    def _on_tunnel_selected(
        _listbox: Gtk.ListBox,
        row: Gtk.ListBoxRow | None,
        on_select_tunnel: Callable[[str], None],
    ) -> None:
        if row:
            on_select_tunnel(row.tunnel_id)

    @staticmethod
    def _clear_listbox(listbox: Gtk.ListBox) -> None:
        child = listbox.get_first_child()
        while child:
            next_child = child.get_next_sibling()
            listbox.remove(child)
            child = next_child


class LogsPage(Gtk.Box):
    """Logs page widget tree and render method."""

    def __init__(self, *, on_clear_logs: Callable[[], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.set_vexpand(True)
        self.set_hexpand(True)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(12)
        self.set_margin_end(12)

        header = Gtk.Box(spacing=8)
        self.append(header)
        title = Gtk.Label(label="Logs", xalign=0)
        title.add_css_class("title-3")
        title.set_hexpand(True)
        header.append(title)
        clear = Gtk.Button(label="Clear Logs")
        clear.connect("clicked", lambda *_: on_clear_logs())
        header.append(clear)

        self.logs_list = Gtk.ListBox()
        self.logs_list.set_selection_mode(Gtk.SelectionMode.NONE)
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)
        scroll.set_child(self.logs_list)
        self.append(scroll)

    def render(self, logs: list[dict]) -> None:
        self._clear_listbox(self.logs_list)
        for log in logs:
            row = Gtk.ListBoxRow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            box.set_margin_top(8)
            box.set_margin_bottom(8)
            box.set_margin_start(8)
            box.set_margin_end(8)
            box.append(Gtk.Label(label=f"[{log['time']}] {log['action']}", xalign=0))
            detail = Gtk.Label(label=log["detail"], xalign=0)
            detail.set_wrap(True)
            box.append(detail)
            row.set_child(box)
            self.logs_list.append(row)

    @staticmethod
    def _clear_listbox(listbox: Gtk.ListBox) -> None:
        child = listbox.get_first_child()
        while child:
            next_child = child.get_next_sibling()
            listbox.remove(child)
            child = next_child
