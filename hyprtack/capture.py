"""Capture session: freeze every monitor, select on any of them, then act.

mode 'full'  : select → adjust → toolbar (pin / save / copy)   (Super+Shift+S)
mode 'quick' : select → on release copy to clipboard + save file (Print)
"""
import math
import os
import subprocess
import sys
import time

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo
from gi.repository import Gtk4LayerShell as Layer

from . import geom, hypr, output
from .geom import Rect

ACCENT = (0x88 / 255, 0xAA / 255, 0xCC / 255)
PANEL = (0x10 / 255, 0x12 / 255, 0x16 / 255, 0.92)
TEXT = (0xD8 / 255, 0xDE / 255, 0xE9 / 255)
DIM = (0x8A / 255, 0x93 / 255, 0xA3 / 255)
FONT = 'JetBrainsMono Nerd Font 9'
LOUPE_N, LOUPE_CELL = 17, 7          # 17×17 source pixels, 7 px each
DRAG_THRESHOLD = 4

TOOLS = [  # id, icon (Nerd Font md-*), label
    ('pin', '\U000f0403', 'Pin'),
    ('save', '\U000f0193', 'Save'),
    ('copy', '\U000f018f', 'Copy'),
    ('close', '\U000f0156', ''),
]

DEBUG = bool(os.environ.get('HYPRTACK_DEBUG'))
_T0 = [0.0]


def _t(what):
    if DEBUG:
        print(f'[hyprtack] {1000 * (time.monotonic() - _T0[0]):6.1f} ms  {what}', file=sys.stderr, flush=True)


CURSORS = {'nw': 'nw-resize', 'se': 'se-resize', 'ne': 'ne-resize', 'sw': 'sw-resize',
           'n': 'n-resize', 's': 's-resize', 'e': 'e-resize', 'w': 'w-resize'}


PATCH, AWAY = 40, 100   # logical px: half-size of the area cleaned, warp distance


def _warp(x, y):
    hypr.request('eval hl.dispatch(hl.dsp.cursor.move({x=%d,y=%d}))' % (round(x), round(y)))


def _software_cursor():
    try:
        q = hypr.query('getoption cursor:no_hardware_cursors')
        return bool(q.get('int', q.get('bool', 0)))
    except Exception:  # noqa: BLE001
        return True


def _away_point(mon, cx, cy, clients):
    """A spot AWAY px from the cursor, on the same monitor and preferably inside
    the same window, so the brief warp neither crosses monitors nor shifts focus."""
    under = None
    for c in clients:
        if not c.get('mapped', True) or c.get('hidden'):
            continue
        (x, y), (w, h) = c['at'], c['size']
        if x <= cx < x + w and y <= cy < y + h and c.get('workspace', {}).get('id') in mon.workspaces:
            if under is None or c.get('focusHistoryID', 99) < under[4]:
                under = (x, y, w, h, c.get('focusHistoryID', 99))
    options = [(AWAY, 0), (-AWAY, 0), (0, AWAY), (0, -AWAY), (AWAY, AWAY), (-AWAY, -AWAY)]
    def inside(px, py, r):
        return r[0] <= px < r[0] + r[2] and r[1] <= py < r[1] + r[3]
    mr = (mon.x, mon.y, mon.lw, mon.lh)
    for dx, dy in options:
        px, py = cx + dx, cy + dy
        if inside(px, py, mr) and (under is None or inside(px, py, under)):
            return px, py
    for dx, dy in options:
        if inside(cx + dx, cy + dy, mr):
            return cx + dx, cy + dy
    return None


def grab(monitors, cursor=None, clients=()):
    """Screencopy every monitor in parallel (uncompressed PPM through a pipe).

    With cursor.no_hardware_cursors Hyprland paints the pointer into
    screencopy frames whatever grim asks, and cursor.invisible does not take
    effect reliably before the next frame. So: grab, warp the pointer a little
    aside, re-grab the small area it covered, paste that in, warp back.
    """
    shots = _grab(monitors)
    _t('grim all')
    if not cursor or not _software_cursor():
        return shots
    cx, cy = cursor
    mon = geom.monitor_at(monitors, cx, cy)
    if mon is None or mon.name not in shots:
        return shots
    away = _away_point(mon, cx, cy, clients)
    if away is None:
        return shots
    dst = shots[mon.name]
    f = dst.get_width() / mon.lw
    lx0, ly0 = max(mon.x, cx - PATCH), max(mon.y, cy - PATCH)
    lx1, ly1 = min(mon.x + mon.lw, cx + PATCH), min(mon.y + mon.lh, cy + PATCH)
    if lx1 <= lx0 or ly1 <= ly0:
        return shots
    try:
        _warp(*away)
        geom_arg = f'{round(lx0)},{round(ly0)} {round(lx1 - lx0)}x{round(ly1 - ly0)}'
        clean = _collect({0: _grim(['-g', geom_arg, '-s', f'{f:g}'])}).get(0)
    finally:
        try:
            _warp(cx, cy)
        except Exception:  # noqa: BLE001
            pass
    if clean is None:
        return shots
    x0, y0 = round((round(lx0) - mon.x) * f), round((round(ly0) - mon.y) * f)
    w = min(clean.get_width(), dst.get_width() - x0)
    h = min(clean.get_height(), dst.get_height() - y0)
    if w > 0 and h > 0:
        dst = dst.copy()                # new_from_bytes pixbufs are read-only
        shots[mon.name] = dst
        clean.copy_area(0, 0, w, h, dst, x0, y0)
    return shots


def _ppm(data):
    """Wrap grim's binary PPM (P6, maxval 255) as a Pixbuf without decoding."""
    fields, i = [], 0
    while len(fields) < 4:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b'#':
            i = data.index(b'\n', i) + 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        fields.append(data[i:j])
        i = j
    i += 1                                   # single whitespace before raster
    if fields[0] != b'P6' or fields[3] != b'255':
        raise ValueError('unexpected PPM from grim')
    w, h = int(fields[1]), int(fields[2])
    raster = GLib.Bytes.new(data[i:i + w * h * 3])
    return GdkPixbuf.Pixbuf.new_from_bytes(raster, GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3)


def _grim(args):
    return subprocess.Popen(['grim', *args, '-t', 'ppm', '-'],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def _collect(procs):
    out = {}
    for key, p in procs.items():
        try:
            data, _ = p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            print('[hyprtack] grim timed out:', key, file=sys.stderr, flush=True)
            continue
        if p.returncode or not data:
            continue
        out[key] = _ppm(data)
    return out


def _grab(monitors):
    return _collect({m.name: _grim(['-o', m.name]) for m in monitors})


class Shot:
    """One frozen monitor."""

    def __init__(self, mon, pixbuf):
        self.mon = mon
        self.pixbuf = pixbuf
        self.f = pixbuf.get_width() / mon.lw        # physical px per logical px
        self.texture = Gdk.MemoryTexture.new(
            pixbuf.get_width(), pixbuf.get_height(),
            Gdk.MemoryFormat.R8G8B8A8 if pixbuf.get_has_alpha() else Gdk.MemoryFormat.R8G8B8,
            pixbuf.read_pixel_bytes(), pixbuf.get_rowstride())
        self._pixels = None
        self.cands = []
        self.window = None
        self.area = None

    def snap(self, v):
        """Round a logical coordinate onto this monitor's physical pixel grid."""
        return round(v * self.f) / self.f

    def pixel(self, lx, ly):
        """Colour and physical position of the pixel under a logical coordinate."""
        px = min(max(int(lx * self.f), 0), self.pixbuf.get_width() - 1)
        py = min(max(int(ly * self.f), 0), self.pixbuf.get_height() - 1)
        return (*self.rgb(px, py), px, py)

    def rgb(self, px, py):
        """Colour at a physical pixel (must be inside the image)."""
        if self._pixels is None:
            self._pixels = self.pixbuf.get_pixels()
        i = py * self.pixbuf.get_rowstride() + px * self.pixbuf.get_n_channels()
        return self._pixels[i], self._pixels[i + 1], self._pixels[i + 2]

    def crop(self, r):
        x0 = max(0, int(round(r.x * self.f)))
        y0 = max(0, int(round(r.y * self.f)))
        x1 = min(self.pixbuf.get_width(), int(round(r.right * self.f)))
        y1 = min(self.pixbuf.get_height(), int(round(r.bottom * self.f)))
        if x1 <= x0 or y1 <= y0:
            return None
        return self.pixbuf.new_subpixbuf(x0, y0, x1 - x0, y1 - y0).copy()


class Session:
    active = None
    _watch = None                     # (Gdk monitor list, signal handler id)

    @classmethod
    def start(cls, app, mode):
        if cls.active is not None:
            return
        _T0[0] = time.monotonic()
        try:
            monitors = geom.monitors_from_json(hypr.query('monitors'))
            clients = hypr.query('clients')
            layers = hypr.query('layers')
            cur = hypr.query('cursorpos')
            _t('ipc')
            pixbufs = grab(monitors, (cur['x'], cur['y']), clients)
        except Exception as e:  # noqa: BLE001 — surface any capture failure to the user
            output.notify('Capture failed', str(e)[:200])
            return
        if not pixbufs:
            output.notify('Capture failed', 'grim returned no image')
            return
        _t('grab')
        cls.active = Session(app, mode, monitors, pixbufs, clients, layers, cur)
        _t('windows built')

    def __init__(self, app, mode, monitors, pixbufs, clients, layers, cur):
        self.app, self.mode = app, mode
        self.shots = {}
        for m in monitors:
            if m.name in pixbufs:
                s = Shot(m, pixbufs[m.name])
                s.cands = geom.candidates(m, clients, (layers.get(m.name) or {}).get('levels'))
                self.shots[m.name] = s
        self.state = 'hover'          # hover | new | selected | move | resize
        self.sel_shot = None
        self.sel = None               # Rect, logical, local to sel_shot
        self.drag_origin = None
        self.drag_rect = None
        self.handle = None
        self.cursor = None            # (shot, x, y)
        self.toolbar = None           # (Rect, [(id, Rect)])
        self.tool_hover = None
        self.closed = False
        # A monitor came or went: the frozen frames are stale, and layer-shell
        # would move an orphaned overlay onto another monitor. Cancel.
        mons = Gdk.Display.get_default().get_monitors()
        self._watch = (mons, mons.connect('items-changed', lambda *_: GLib.idle_add(self.close)))
        start = geom.monitor_at([s.mon for s in self.shots.values()], cur['x'], cur['y'])
        for s in self.shots.values():
            self._open(s)
            if start and s.mon.name == start.name:
                self.cursor = (s, cur['x'] - s.mon.x, cur['y'] - s.mon.y)

    # ── windows

    def _open(self, shot):
        gmon = None
        mons = Gdk.Display.get_default().get_monitors()
        for i in range(mons.get_n_items()):
            if mons.get_item(i).get_connector() == shot.mon.name:
                gmon = mons.get_item(i)
        win = Gtk.Window(application=self.app)
        win.add_css_class('hyprtack-overlay')
        Layer.init_for_window(win)
        Layer.set_namespace(win, 'hyprtack-overlay')
        Layer.set_layer(win, Layer.Layer.OVERLAY)
        for edge in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
            Layer.set_anchor(win, edge, True)
        Layer.set_exclusive_zone(win, -1)
        Layer.set_keyboard_mode(win, Layer.KeyboardMode.EXCLUSIVE)
        if gmon:
            Layer.set_monitor(win, gmon)
        pic = Gtk.Picture.new_for_paintable(shot.texture)
        pic.set_content_fit(Gtk.ContentFit.FILL)
        pic.set_can_shrink(True)
        area = Gtk.DrawingArea(hexpand=True, vexpand=True)
        area.set_draw_func(lambda a, cr, w, h: self._draw(shot, cr, w, h))
        area.set_cursor_from_name('crosshair')
        ov = Gtk.Overlay()
        ov.set_child(pic)
        ov.add_overlay(area)
        win.set_child(ov)

        motion = Gtk.EventControllerMotion()
        motion.connect('motion', lambda c, x, y: self._motion(shot, x, y))
        motion.connect('enter', lambda c, x, y: self._motion(shot, x, y))
        area.add_controller(motion)
        drag = Gtk.GestureDrag(button=1)
        drag.connect('drag-begin', lambda g, x, y: self._drag_begin(shot, x, y))
        drag.connect('drag-update', lambda g, dx, dy: self._drag_update(shot, dx, dy))
        drag.connect('drag-end', lambda g, dx, dy: self._drag_end(shot, dx, dy))
        area.add_controller(drag)
        click = Gtk.GestureClick(button=0)
        click.connect('pressed', lambda g, n, x, y: self._click(shot, g.get_current_button(), n, x, y))
        area.add_controller(click)
        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self._key)
        win.add_controller(keys)
        shot.window, shot.area = win, area
        # Destroyed from outside: end the session, or Session.active would
        # block every later capture.
        win.connect('destroy', lambda *_: self.close())
        win.present()

    def _redraw(self):
        for s in self.shots.values():
            if s.area:
                s.area.queue_draw()

    def _set_cursor(self, shot, x, y):
        """Move the pointer; only the monitors it left and entered need a redraw."""
        old = self.cursor[0] if self.cursor else None
        self.cursor = (shot, x, y)
        for s in (shot, old if old is not shot else None):
            if s and s.area:
                s.area.queue_draw()

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self._watch:
            self._watch[0].disconnect(self._watch[1])
            self._watch = None
        for s in self.shots.values():
            if s.window:
                s.window.destroy()
            s.window = s.area = None
        Session.active = None

    # ── input

    def _motion(self, shot, x, y):
        if self.closed:
            return
        self._update_cursor_shape(shot, x, y)
        self._set_cursor(shot, x, y)

    def _update_cursor_shape(self, shot, x, y):
        name = 'crosshair'
        if self.state == 'selected' and shot is self.sel_shot:
            if self.toolbar and self.toolbar[0].contains(x, y):
                name = 'default'
            elif self.mode == 'full' and (h := geom.handle_at(self.sel, x, y)):
                name = CURSORS[h]
            elif self.sel.contains(x, y):
                name = 'move'
        self.tool_hover = None
        if self.toolbar and shot is self.sel_shot:
            for tid, r in self.toolbar[1]:
                if r.contains(x, y):
                    self.tool_hover = tid
        shot.area.set_cursor_from_name(name)

    def _drag_begin(self, shot, x, y):
        self.drag_origin = (shot, x, y)
        if self.state == 'selected' and shot is self.sel_shot:
            if self.toolbar and self.toolbar[0].contains(x, y):
                self.drag_origin = None          # toolbar: handled by click
                return
            h = geom.handle_at(self.sel, x, y) if self.mode == 'full' else None
            if h:
                self.state, self.handle, self.drag_rect = 'resize', h, self.sel
            elif self.sel.contains(x, y):
                self.state, self.drag_rect = 'move', self.sel
            else:
                self.drag_origin = None          # outside: right-click resets, Esc exits
            return
        if self.state == 'hover':
            self.state = 'new'
            self.sel_shot = shot

    def _drag_update(self, shot, dx, dy):
        if self.closed or not self.drag_origin:
            return
        s, ox, oy = self.drag_origin
        bounds = Rect(0, 0, s.mon.lw, s.mon.lh)
        # pointer may wander onto another monitor: coordinates stay relative to s
        x = min(max(ox + dx, 0), s.mon.lw)
        y = min(max(oy + dy, 0), s.mon.lh)
        if self.state == 'new':
            if abs(dx) < DRAG_THRESHOLD and abs(dy) < DRAG_THRESHOLD:
                return
            self.sel = geom.normalize(s.snap(ox), s.snap(oy), s.snap(x), s.snap(y))
        elif self.state == 'move':
            r = self.drag_rect.moved(s.snap(dx), s.snap(dy))
            self.sel = geom.clamp_rect(r, bounds, keep_size=True)
        elif self.state == 'resize':
            r = geom.resize(self.drag_rect, self.handle, s.snap(dx), s.snap(dy), min_size=1 / s.f)
            self.sel = geom.clamp_rect(r, bounds)
        self._set_cursor(s, x, y)

    def _drag_end(self, shot, dx, dy):
        # Closing mid-drag (Esc) can still deliver a drag-end: it must not finish.
        if self.closed or not self.drag_origin:
            return
        s, ox, oy = self.drag_origin
        self.drag_origin = None
        if self.state == 'new':
            if self.sel is None or self.sel.w < 1 / s.f or self.sel.h < 1 / s.f:
                # a click: take the window / bar / monitor under the pointer
                self.sel = geom.hit(s.cands, ox, oy) or Rect(0, 0, s.mon.lw, s.mon.lh)
            self.sel_shot = s
            self.state = 'selected'
            if self.mode == 'quick':
                self.finish('quick')
                return
        elif self.state in ('move', 'resize'):
            self.state = 'selected'
        self._redraw()

    def _click(self, shot, button, n_press, x, y):
        if button == 3:
            if self.state == 'selected':
                self.state, self.sel, self.sel_shot, self.toolbar = 'hover', None, None, None
                self._redraw()
            else:
                self.close()
            return
        if button != 1 or self.state != 'selected' or shot is not self.sel_shot:
            return
        if self.toolbar:
            for tid, r in self.toolbar[1]:
                if r.contains(x, y):
                    self.finish(tid)
                    return
        if n_press == 2 and self.sel.contains(x, y):
            self.finish('copy')

    def _key(self, ctrl, keyval, keycode, state):
        mods = state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK)
        ctrl_down = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        k = Gdk.keyval_to_lower(keyval)
        if k == Gdk.KEY_Escape:
            self.close()
            return True
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) or (ctrl_down and k == Gdk.KEY_c):
            self._ensure_selection()
            if self.sel:
                self.finish('quick' if self.mode == 'quick' else 'copy')
            return True
        if ctrl_down and k == Gdk.KEY_s:
            self._ensure_selection()
            if self.sel:
                self.finish('quick' if self.mode == 'quick' else 'save')
            return True
        if not mods and k == Gdk.KEY_c and self.cursor:
            s, x, y = self.cursor
            r, g, b, _, _ = s.pixel(x, y)
            self.close()
            try:
                output.copy_text(f'#{r:02X}{g:02X}{b:02X}')
            except Exception as e:  # noqa: BLE001
                output.notify('Copy failed', str(e)[:200])
            return True
        arrows = {Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0), Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1)}
        if k in arrows and self.state == 'selected':
            s = self.sel_shot
            dx, dy = (v / s.f for v in arrows[k])
            bounds = Rect(0, 0, s.mon.lw, s.mon.lh)
            if shift:
                r = Rect(self.sel.x, self.sel.y, max(1 / s.f, self.sel.w + dx), max(1 / s.f, self.sel.h + dy))
                self.sel = geom.clamp_rect(r, bounds)
            else:
                self.sel = geom.clamp_rect(self.sel.moved(dx, dy), bounds, keep_size=True)
            self._redraw()
            return True
        return False

    def _ensure_selection(self):
        if self.sel is None and self.cursor:
            s, x, y = self.cursor
            self.sel = geom.hit(s.cands, x, y)
            self.sel_shot = s

    # ── actions

    def finish(self, action):
        if action == 'close':
            self.close()
            return
        shot, r = self.sel_shot, self.sel
        image = shot.crop(r) if shot and r else None
        mon, gname = (shot.mon, shot.mon.name) if shot else (None, None)
        self.close()
        if image is None:
            return
        # Let the overlay disappear first; encoding and wl-copy happen right after.
        def run():
            try:
                if action == 'pin':
                    from .pin import Pin
                    Pin(self.app, image, mon, r)
                elif action == 'copy':
                    output.copy_png(output.png(image))
                elif action == 'save':
                    path = output.save_png(output.png(image))
                    output.notify('Screenshot saved', path)
                elif action == 'quick':
                    data = output.png(image)
                    output.save_png(data)
                    output.copy_png(data)
            except Exception as e:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                output.notify('Screenshot action failed', str(e)[:200])
            return False
        GLib.idle_add(run)

    # ── drawing

    def _draw(self, shot, cr, w, h):
        if DEBUG and not getattr(shot, '_drawn', False):
            shot._drawn = True
            _t('first draw ' + shot.mon.name)
        here = self.cursor and self.cursor[0] is shot
        focus = None
        if self.sel is not None and self.sel_shot is shot and self.state != 'hover':
            focus = self.sel
        elif self.state == 'hover' and here:
            focus = geom.hit(shot.cands, self.cursor[1], self.cursor[2])
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.set_source_rgba(0, 0, 0, 0.5)
        cr.rectangle(0, 0, w, h)
        if focus:
            cr.rectangle(focus.x, focus.y, focus.w, focus.h)
        cr.fill()
        cr.set_fill_rule(cairo.FILL_RULE_WINDING)
        if focus:
            cr.set_source_rgb(*ACCENT)
            cr.set_line_width(1.5 if self.state != 'hover' else 2)
            cr.rectangle(focus.x + .5, focus.y + .5, max(0, focus.w - 1), max(0, focus.h - 1))
            cr.stroke()
        selecting = self.state in ('new', 'selected', 'move', 'resize') and self.sel_shot is shot and self.sel
        if selecting:
            self._size_label(cr, shot, self.sel)
            if self.mode == 'full' and self.state != 'new':
                self._handles(cr, self.sel)
        if self.sel_shot is shot:
            self.toolbar = None
        if self.mode == 'full' and self.state == 'selected' and self.sel_shot is shot:
            self._toolbar(cr, shot)
        if here and self.state in ('hover', 'new', 'resize'):
            self._loupe(cr, shot, self.cursor[1], self.cursor[2])

    def _text(self, cr, text, font=FONT):
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription.from_string(font))
        layout.set_text(text, -1)
        return layout

    def _pill(self, cr, x, y, w, h, radius=4):
        cr.new_sub_path()
        cr.arc(x + w - radius, y + radius, radius, -math.pi / 2, 0)
        cr.arc(x + w - radius, y + h - radius, radius, 0, math.pi / 2)
        cr.arc(x + radius, y + h - radius, radius, math.pi / 2, math.pi)
        cr.arc(x + radius, y + radius, radius, math.pi, 1.5 * math.pi)
        cr.close_path()

    def _size_label(self, cr, shot, r):
        pw, ph = round(r.w * shot.f), round(r.h * shot.f)
        layout = self._text(cr, f'{pw} × {ph}')
        tw, th = layout.get_pixel_size()
        x = r.x
        y = r.y - th - 10 if r.y - th - 10 >= 2 else r.y + 6
        if y > r.y:
            x += 6
        cr.set_source_rgba(*PANEL)
        self._pill(cr, x, y, tw + 12, th + 6)
        cr.fill()
        cr.set_source_rgb(*TEXT)
        cr.move_to(x + 6, y + 3)
        PangoCairo.show_layout(cr, layout)

    def _handles(self, cr, r):
        for hx, hy in geom.handle_points(r).values():
            cr.rectangle(round(hx) - 3, round(hy) - 3, 6, 6)
            cr.set_source_rgb(*ACCENT)
            cr.fill_preserve()
            cr.set_source_rgba(0, 0, 0, 0.6)
            cr.set_line_width(1)
            cr.stroke()

    def _toolbar(self, cr, shot):
        pad, gap, height = 10, 2, 30
        items = []
        for tid, icon, label in TOOLS:
            layout = self._text(cr, icon + ('  ' + label if label else ''), 'JetBrainsMono Nerd Font 10')
            items.append((tid, layout, layout.get_pixel_size()[0] + pad * 2))
        total = sum(i[2] for i in items) + gap * (len(items) - 1) + 8
        bounds = Rect(0, 0, shot.mon.lw, shot.mon.lh)
        tb = geom.place_toolbar(self.sel, total, height + 8, bounds)
        cr.set_source_rgba(*PANEL)
        self._pill(cr, tb.x, tb.y, tb.w, tb.h, 6)
        cr.fill_preserve()
        cr.set_source_rgba(*ACCENT, 0.5)
        cr.set_line_width(1)
        cr.stroke()
        x = tb.x + 4
        rects = []
        for tid, layout, bw in items:
            br = Rect(x, tb.y + 4, bw, height)
            if tid == self.tool_hover:
                cr.set_source_rgba(*ACCENT, 0.22)
                self._pill(cr, br.x, br.y, br.w, br.h, 4)
                cr.fill()
            tw, th = layout.get_pixel_size()
            cr.set_source_rgb(*(TEXT if tid != 'close' else DIM))
            cr.move_to(br.x + pad, br.y + (height - th) / 2)
            PangoCairo.show_layout(cr, layout)
            rects.append((tid, br))
            x += bw + gap
        self.toolbar = (tb, rects)

    def _loupe(self, cr, shot, x, y):
        n, cell = LOUPE_N, LOUPE_CELL
        r, g, b, px, py = shot.pixel(x, y)
        info = [f'{px}, {py}', f'#{r:02X}{g:02X}{b:02X}', 'C: copy color']
        size = n * cell
        layouts = [self._text(cr, t) for t in info]
        lh = sum(l.get_pixel_size()[1] for l in layouts) + 6 + 2 * len(layouts)
        bounds = Rect(0, 0, shot.mon.lw, shot.mon.lh)
        bx, by = geom.place_near_cursor(x, y, size + 2, size + lh + 2, bounds)
        cr.set_source_rgba(*PANEL)
        cr.rectangle(bx, by, size + 2, size + lh + 2)
        cr.fill()
        half = n // 2
        pixels_w, pixels_h = shot.pixbuf.get_width(), shot.pixbuf.get_height()
        for j in range(n):
            for i in range(n):
                sx, sy = px + i - half, py + j - half
                if 0 <= sx < pixels_w and 0 <= sy < pixels_h:
                    pr, pg, pb = shot.rgb(sx, sy)
                    cr.set_source_rgb(pr / 255, pg / 255, pb / 255)
                else:
                    cr.set_source_rgb(0.05, 0.05, 0.05)
                cr.rectangle(bx + 1 + i * cell, by + 1 + j * cell, cell, cell)
                cr.fill()
        cr.set_source_rgba(*ACCENT, 0.9)
        cr.set_line_width(1)
        cr.rectangle(bx + 1 + half * cell + .5, by + 1 + half * cell + .5, cell - 1, cell - 1)
        cr.stroke()
        cr.set_source_rgba(*ACCENT, 0.6)
        cr.rectangle(bx + .5, by + .5, size + 1, size + lh + 1)
        cr.stroke()
        ty = by + size + 6
        for i, layout in enumerate(layouts):
            if i == 1:
                cr.set_source_rgb(r / 255, g / 255, b / 255)
                cr.rectangle(bx + 6, ty + 3, 10, 10)
                cr.fill()
                cr.move_to(bx + 22, ty)
            else:
                cr.move_to(bx + 6, ty)
            cr.set_source_rgb(*TEXT)
            PangoCairo.show_layout(cr, layout)
            ty += layout.get_pixel_size()[1] + 2
