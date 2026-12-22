"""Pinned screenshot: a borderless floating toplevel (float + pin via window rule).

Being a real window, Hyprland treats it like any other: Super+drag moves it,
focus works, and the capture overlay can snap to it. Geometry is driven over
IPC (exact resize, then move: resize keeps the window centred).

left drag      move (compositor-driven, can cross monitors)
wheel          zoom around the pointer        Ctrl+wheel  opacity
double click   close                          Esc         close
Ctrl+C / S     copy / save                    1           original size
R              rotate                         right click menu
"""
import itertools
import sys

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from . import geom, hypr, output

ACCENT = (0x88 / 255, 0xAA / 255, 0xCC / 255)
MIN_SIDE, MAX_SCALE = 16, 8.0
TITLE = 'hyprtack-pin-'
_ids = itertools.count(1)


def _dispatch(expr):
    hypr.request('eval hl.dispatch(%s)' % expr)


class Pin:
    pins = set()

    def __init__(self, app, pixbuf, mon, rect):
        self.app, self.mon = app, mon
        self.pixbuf = pixbuf
        self.scale, self.opacity = 1.0, 1.0
        self.gx, self.gy = mon.x + rect.x, mon.y + rect.y   # global logical position
        self.addr = None
        self.hover = False
        self.pointer = (0, 0)
        self.moving = False
        self.placed = False
        self._natural()

        w, h = self.size()
        win = self.win = Gtk.Window(application=app, title=f'{TITLE}{next(_ids)}')
        win.add_css_class('hyprtack-pin')
        win.set_decorated(False)
        win.set_default_size(w, h)

        self.picture = Gtk.Picture()
        self.picture.set_content_fit(Gtk.ContentFit.FILL)
        self.picture.set_can_shrink(True)
        self.picture.set_size_request(1, 1)
        self.picture.set_opacity(0)    # hidden until Hyprland has placed the window
        self._set_texture()
        self.frame = Gtk.DrawingArea()
        self.frame.set_draw_func(self._draw_frame)
        self.frame.set_can_target(False)
        ov = Gtk.Overlay()
        ov.set_child(self.picture)
        ov.add_overlay(self.frame)
        win.set_child(ov)
        self.box = ov

        motion = Gtk.EventControllerMotion()
        motion.connect('enter', self._enter)
        motion.connect('motion', self._enter)
        motion.connect('leave', self._leave)
        ov.add_controller(motion)
        drag = Gtk.GestureDrag(button=1)
        drag.connect('drag-begin', self._drag_begin)
        drag.connect('drag-update', self._drag_update)
        drag.connect('drag-end', self._drag_end)
        ov.add_controller(drag)
        click = Gtk.GestureClick(button=0)
        click.connect('pressed', self._pressed)
        ov.add_controller(click)
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect('scroll', self._scroll)
        ov.add_controller(scroll)
        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self._key)
        win.add_controller(keys)
        self._actions()

        Pin.pins.add(self)
        win.connect('destroy', lambda *_: Pin.pins.discard(self))
        win.present()
        self._tries = 0
        GLib.timeout_add(10, self._find)

    # ── geometry

    def _natural(self):
        self.nw = self.pixbuf.get_width() / self.mon.scale
        self.nh = self.pixbuf.get_height() / self.mon.scale

    def size(self):
        return max(MIN_SIDE, round(self.nw * self.scale)), max(MIN_SIDE, round(self.nh * self.scale))

    def _find(self):
        """Wait for the window to map, learn its address, then place it."""
        self._tries += 1
        title = self.win.get_title()
        try:
            for c in hypr.query('clients'):
                if c.get('title') == title and c.get('class') == self.app.get_application_id():
                    self.addr = c['address']
                    break
        except Exception as e:  # noqa: BLE001
            print('[hyprtack] pin lookup failed:', e, file=sys.stderr, flush=True)
        if self.addr:
            self._apply()
            GLib.timeout_add(30, self._reveal)
            return False
        if self._tries > 100:          # ~1 s: show it wherever it is
            print('[hyprtack] pin window not found:', title, file=sys.stderr, flush=True)
            self._reveal()
            return False
        return True

    def _reveal(self):
        self.placed = True
        self.picture.set_opacity(self.opacity)
        return False

    def _refresh(self):
        """Pick up moves/resizes made by the compositor (drag, Super+drag)."""
        if not self.addr:
            return
        try:
            for c in hypr.query('clients'):
                if c['address'] == self.addr:
                    (self.gx, self.gy), (w, h) = c['at'], c['size']
                    if (w, h) != self.size():
                        self.scale = w / self.nw
                    return
        except Exception:  # noqa: BLE001
            pass

    def _apply(self):
        if self.placed:
            self.picture.set_opacity(self.opacity)
        if not self.addr:
            return
        w, h = self.size()
        sel = f'window="address:{self.addr}"'
        try:
            _dispatch(f'hl.dsp.window.resize({{x={w},y={h},{sel}}})')
            _dispatch(f'hl.dsp.window.move({{x={round(self.gx)},y={round(self.gy)},{sel}}})')
        except Exception:  # noqa: BLE001
            pass

    def _set_texture(self):
        p = self.pixbuf
        tex = Gdk.MemoryTexture.new(
            p.get_width(), p.get_height(),
            Gdk.MemoryFormat.R8G8B8A8 if p.get_has_alpha() else Gdk.MemoryFormat.R8G8B8,
            p.read_pixel_bytes(), p.get_rowstride())
        self.picture.set_paintable(tex)

    # ── input

    def _enter(self, ctrl, x, y):
        self.pointer = (x, y)
        if not self.hover:
            self.hover = True
            self.frame.queue_draw()

    def _leave(self, ctrl):
        self.hover = False
        self.frame.queue_draw()

    def _drag_begin(self, g, x, y):
        self.moving = False

    def _drag_update(self, g, dx, dy):
        if self.moving or (abs(dx) < 3 and abs(dy) < 3):
            return
        self.moving = True
        ok, sx, sy = g.get_start_point()
        surface = self.win.get_surface()
        if surface is None:
            return
        g.set_state(Gtk.EventSequenceState.CLAIMED)
        surface.begin_move(g.get_device(), 1, sx, sy, g.get_current_event_time())

    def _drag_end(self, g, dx, dy):
        self.moving = False

    def _pressed(self, g, n, x, y):
        button = g.get_current_button()
        if button == 1 and n == 2:
            self.close()
        elif button == 3:
            self._menu(x, y)

    def _scroll(self, ctrl, dx, dy):
        if dy == 0:
            return False
        state = ctrl.get_current_event_state()
        if state & Gdk.ModifierType.CONTROL_MASK:
            self.opacity = min(1.0, max(0.15, self.opacity - dy * 0.06))
            self._apply()
            return True
        new = min(MAX_SCALE, max(MIN_SIDE / min(self.nw, self.nh), self.scale * 1.1 ** (-dy)))
        self._zoom_to(new)
        return True

    def _zoom_to(self, new, about=None):
        self._refresh()
        w, h = self.size()
        self.scale = new
        nw, nh = self.size()
        cx, cy = about if about else self.pointer
        self.gx, self.gy = geom.zoom_about(self.gx, self.gy, w, h, cx, cy, nw, nh)
        self.pointer = (cx * nw / w, cy * nh / h)
        self._apply()

    def _key(self, ctrl, keyval, keycode, state):
        k = Gdk.keyval_to_lower(keyval)
        ctrl_down = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if k == Gdk.KEY_Escape:
            self.close()
        elif ctrl_down and k == Gdk.KEY_c:
            self.copy()
        elif ctrl_down and k == Gdk.KEY_s:
            self.save()
        elif k in (Gdk.KEY_1, Gdk.KEY_KP_1) or (ctrl_down and k == Gdk.KEY_0):
            w, h = self.size()
            self._zoom_to(1.0, (w / 2, h / 2))
        elif k == Gdk.KEY_r:
            self.rotate()
        else:
            return False
        return True

    # ── actions

    def _actions(self):
        group = Gio.SimpleActionGroup()
        for name, fn in (('copy', self.copy), ('save', self.save), ('rotate', self.rotate),
                         ('reset', lambda: self._zoom_to(1.0, (self.size()[0] / 2, self.size()[1] / 2))),
                         ('close', self.close), ('close-all', Pin.close_all)):
            a = Gio.SimpleAction.new(name, None)
            a.connect('activate', lambda _a, _p, fn=fn: fn())
            group.add_action(a)
        op = Gio.SimpleAction.new('opacity', GLib.VariantType.new('i'))
        op.connect('activate', lambda _a, p: self._set_opacity(p.get_int32() / 100))
        group.add_action(op)
        self.win.insert_action_group('pin', group)

    def _set_opacity(self, v):
        self.opacity = v
        self._apply()

    def _menu(self, x, y):
        menu = Gio.Menu()
        main = Gio.Menu()
        main.append('Copy', 'pin.copy')
        main.append('Save', 'pin.save')
        menu.append_section(None, main)
        view = Gio.Menu()
        view.append('Original size', 'pin.reset')
        view.append('Rotate 90°', 'pin.rotate')
        opacity = Gio.Menu()
        for v in (100, 80, 60, 40):
            opacity.append(f'{v}%', f'pin.opacity({v})')
        view.append_submenu('Opacity', opacity)
        menu.append_section(None, view)
        end = Gio.Menu()
        end.append('Close', 'pin.close')
        if len(Pin.pins) > 1:
            end.append(f'Close all {len(Pin.pins)} pins', 'pin.close-all')
        menu.append_section(None, end)
        pop = Gtk.PopoverMenu.new_from_model(menu)
        pop.set_parent(self.box)
        pop.set_has_arrow(False)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
        pop.connect('closed', lambda p: GLib.idle_add(p.unparent))
        pop.popup()

    def copy(self):
        try:
            output.copy_png(output.png(self.pixbuf))
        except Exception as e:  # noqa: BLE001
            output.notify('Copy failed', str(e)[:200])

    def save(self):
        try:
            output.notify('Screenshot saved', output.save_png(output.png(self.pixbuf)))
        except Exception as e:  # noqa: BLE001
            output.notify('Save failed', str(e)[:200])

    def rotate(self):
        self._refresh()
        w, h = self.size()
        cx, cy = self.gx + w / 2, self.gy + h / 2
        self.pixbuf = self.pixbuf.rotate_simple(GdkPixbuf.PixbufRotation.CLOCKWISE)
        self._natural()
        self._set_texture()
        nw, nh = self.size()
        self.gx, self.gy = cx - nw / 2, cy - nh / 2
        self._apply()

    def close(self):
        self.win.destroy()

    @classmethod
    def close_all(cls):
        for p in list(cls.pins):
            p.close()

    # ── drawing

    def _draw_frame(self, area, cr, w, h):
        if not self.hover:
            return
        cr.set_source_rgba(*ACCENT, 0.95)
        cr.set_line_width(1)
        cr.rectangle(.5, .5, w - 1, h - 1)
        cr.stroke()
