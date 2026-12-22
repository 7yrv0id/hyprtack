"""Resident GTK application. Trigger: gapplication action io.github._7yrv0id.hyprtack capture "'full'"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# bin/hyprtack preloads gtk4-layer-shell for this process only; children (grim,
# wl-copy, notify-send) must not inherit it: it drags GTK into each of them
# and costs ~150 ms per grim.
_pre = [p for p in os.environ.get('LD_PRELOAD', '').split(':') if p and 'gtk4-layer-shell' not in p]
if _pre:
    os.environ['LD_PRELOAD'] = ':'.join(_pre)
else:
    os.environ.pop('LD_PRELOAD', None)

import gi  # noqa: E402

gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gtk4LayerShell', '1.0')
gi.require_version('Pango', '1.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from hyprtack import __version__  # noqa: E402

APP_ID = 'io.github._7yrv0id.hyprtack'
CSS = b"""
window.hyprtack-overlay, window.hyprtack-pin { background: transparent; box-shadow: none; }
"""


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()  # resident: zero start-up latency on the hotkey
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS, len(CSS))
        from gi.repository import Gdk
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        capture = Gio.SimpleAction.new('capture', GLib.VariantType.new('s'))
        capture.connect('activate', self._capture)
        self.add_action(capture)
        close_pins = Gio.SimpleAction.new('close-pins', None)
        close_pins.connect('activate', lambda *_: self._close_pins())
        self.add_action(close_pins)
        quit_ = Gio.SimpleAction.new('quit', None)
        quit_.connect('activate', lambda *_: self.quit())
        self.add_action(quit_)

    def do_activate(self):
        pass

    def _capture(self, action, param):
        from hyprtack.capture import Session
        mode = param.get_string()
        Session.start(self, 'quick' if mode == 'quick' else 'full')

    def _close_pins(self):
        from hyprtack.pin import Pin
        Pin.close_all()


def main():
    if '--version' in sys.argv:
        print('hyprtack', __version__)
        return 0
    return App().run(sys.argv)


if __name__ == '__main__':
    sys.exit(main())
