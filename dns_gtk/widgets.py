"""Reusable GTK widgets and clipboard helpers for the desktop UI."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")

from gi.repository import Gdk, GLib, GObject, Gtk, Pango  # noqa: E402


def copy_to_clipboard(text: str) -> bool:
    """Copy plain text into the GTK clipboard using a typed GObject value."""
    display = Gdk.Display.get_default()
    if not display:
        return False

    clipboard = display.get_clipboard()
    value = GObject.Value()
    value.init(GObject.TYPE_STRING)
    value.set_string(text)
    clipboard.set(value)
    return True


def attach_copy_menu(
    widget: Gtk.Widget,
    text_getter: Callable[[], str],
    on_copied: Callable[[str], None],
    label: str = "Copy",
) -> None:
    """Attach a secondary-click popover menu with a single copy action."""
    gesture = Gtk.GestureClick()
    gesture.set_button(3)

    def on_pressed(_gesture: Gtk.GestureClick, _n_press: int, x: float, y: float) -> None:
        text = text_getter().strip()
        if not text:
            return

        popover = Gtk.Popover()
        popover.set_has_arrow(True)
        popover.set_parent(widget)
        popover.set_position(Gtk.PositionType.BOTTOM)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        button = Gtk.Button(label=label)
        button.add_css_class("flat")

        def do_copy(_button: Gtk.Button) -> None:
            if copy_to_clipboard(text):
                on_copied("Copied.")
            else:
                on_copied("Clipboard unavailable.")
            popover.popdown()

        button.connect("clicked", do_copy)
        box.append(button)
        popover.set_child(box)

        rect = Gdk.Rectangle()
        rect.x = int(x)
        rect.y = int(y)
        rect.width = 1
        rect.height = 1
        popover.set_pointing_to(rect)
        popover.popup()

    gesture.connect("pressed", on_pressed)
    widget.add_controller(gesture)


def ellipsized_label(text: str, *, hexpand: bool = False, xalign: float = 0.0) -> Gtk.Label:
    """Create a single-line label that truncates automatically with window size."""
    label = Gtk.Label(label=text, xalign=xalign)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    label.set_single_line_mode(True)
    label.set_hexpand(hexpand)
    return label


def info_row(text: str) -> Gtk.ListBoxRow:
    """Create a lightweight informational row for empty-state messages."""
    row = Gtk.ListBoxRow()
    label = Gtk.Label(label=text, xalign=0)
    label.set_margin_top(8)
    label.set_margin_bottom(8)
    label.set_margin_start(8)
    label.set_margin_end(8)
    row.set_child(label)
    return row
