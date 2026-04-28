"""Secondary windows used by the main UI for configuration and DNS editing."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk  # noqa: E402


def show_record_dialog(
    parent: Gtk.Window,
    record: dict | None,
    on_submit: Callable[[dict], None],
) -> None:
    """Open the add/edit DNS record dialog and return normalized form input."""
    is_edit = record is not None
    dialog = Gtk.Dialog(transient_for=parent, modal=True, title="Edit DNS Record" if is_edit else "Add DNS Record")
    dialog.set_default_size(560, 260)
    dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    dialog.add_button("Save", Gtk.ResponseType.OK)
    box = dialog.get_content_area()

    grid = Gtk.Grid(column_spacing=8, row_spacing=8)
    grid.set_margin_top(12)
    grid.set_margin_bottom(12)
    grid.set_margin_start(12)
    grid.set_margin_end(12)
    box.append(grid)

    values = ["AUTO", "A", "AAAA", "CNAME", "TXT"]
    type_entry = Gtk.DropDown.new_from_strings(values)
    default_type = record.get("type", "AUTO") if record else "AUTO"
    type_entry.set_selected(values.index(default_type if default_type in values else "AUTO"))

    name_entry = Gtk.Entry()
    name_entry.set_text(record.get("name", "") if record else "")
    content_entry = Gtk.Entry()
    content_entry.set_text(record.get("content", "") if record else "")
    proxied_check = Gtk.CheckButton(label="Cloudflare Proxy")
    proxied_check.set_active(bool(record.get("proxied", True) if record else True))

    grid.attach(Gtk.Label(label="Type", xalign=0), 0, 0, 1, 1)
    grid.attach(type_entry, 1, 0, 1, 1)
    grid.attach(Gtk.Label(label="Name", xalign=0), 0, 1, 1, 1)
    grid.attach(name_entry, 1, 1, 1, 1)
    grid.attach(Gtk.Label(label="Content", xalign=0), 0, 2, 1, 1)
    grid.attach(content_entry, 1, 2, 1, 1)
    grid.attach(proxied_check, 1, 3, 1, 1)

    def on_response(_dialog: Gtk.Dialog, response: int) -> None:
        if response == Gtk.ResponseType.OK:
            on_submit(
                {
                    "type": type_entry.get_selected_item().get_string(),
                    "name": name_entry.get_text().strip(),
                    "content": content_entry.get_text().strip(),
                    "proxied": proxied_check.get_active(),
                }
            )
        dialog.destroy()

    dialog.connect("response", on_response)
    dialog.present()


def show_settings_dialog(
    parent: Gtk.Window,
    config: dict,
    on_submit: Callable[[dict], None],
) -> None:
    """Open the settings editor and return the updated config values."""
    dialog = Gtk.Dialog(transient_for=parent, modal=True, title="Settings")
    dialog.set_default_size(640, 360)
    dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    dialog.add_button("Save", Gtk.ResponseType.OK)
    box = dialog.get_content_area()

    grid = Gtk.Grid(column_spacing=8, row_spacing=8)
    grid.set_margin_top(12)
    grid.set_margin_bottom(12)
    grid.set_margin_start(12)
    grid.set_margin_end(12)
    box.append(grid)

    entries: dict[str, Gtk.Entry] = {}
    fields = [
        ("api_token", "Cloudflare API Token"),
        ("account_id", "Cloudflare Account ID"),
        ("ddns_domain", "DDNS Domain"),
        ("ddns_ipv4_url", "DDNS IPv4 URL"),
        ("ddns_ipv6_url", "DDNS IPv6 URL"),
        ("ddns_field", "DDNS JSON Field"),
        ("cache_ttl_seconds", "Cache TTL Seconds"),
    ]

    for row, (key, label) in enumerate(fields):
        grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
        entry = Gtk.Entry()
        entry.set_text(str(config.get(key, "")))
        if key == "api_token":
            entry.set_visibility(False)
        grid.attach(entry, 1, row, 1, 1)
        entries[key] = entry

    def on_response(_dialog: Gtk.Dialog, response: int) -> None:
        if response == Gtk.ResponseType.OK:
            payload = {key: entry.get_text().strip() for key, entry in entries.items()}
            payload["cache_ttl_seconds"] = int(payload["cache_ttl_seconds"] or "1800")
            on_submit(payload)
        dialog.destroy()

    dialog.connect("response", on_response)
    dialog.present()
