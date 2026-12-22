"""Pure geometry helpers (no GTK): monitors, window candidates, selection edits, toolbar placement."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h

    def contains(self, px, py):
        return self.x <= px < self.right and self.y <= py < self.bottom

    def clip(self, other):
        x1, y1 = max(self.x, other.x), max(self.y, other.y)
        x2, y2 = min(self.right, other.right), min(self.bottom, other.bottom)
        if x2 <= x1 or y2 <= y1:
            return None
        return Rect(x1, y1, x2 - x1, y2 - y1)

    def moved(self, dx, dy):
        return Rect(self.x + dx, self.y + dy, self.w, self.h)

    def ints(self):
        return Rect(int(round(self.x)), int(round(self.y)), int(round(self.w)), int(round(self.h)))


@dataclass(frozen=True)
class Monitor:
    name: str
    id: int
    x: int            # layout position, logical px
    y: int
    lw: float         # logical size
    lh: float
    scale: float
    workspaces: tuple  # visible workspace ids (active, special)

    @property
    def rect(self):
        return Rect(self.x, self.y, self.lw, self.lh)


def monitors_from_json(items):
    out = []
    for m in items:
        if m.get('disabled') or m.get('dpmsStatus') is False:
            continue
        w, h = m['width'], m['height']
        if m.get('transform', 0) % 2:
            w, h = h, w
        scale = float(m.get('scale') or 1)
        ws = [m.get('activeWorkspace', {}).get('id')]
        special = m.get('specialWorkspace', {}).get('id')
        if special:
            ws.append(special)
        out.append(Monitor(m['name'], m['id'], m['x'], m['y'], w / scale, h / scale, scale,
                           tuple(i for i in ws if i is not None)))
    return out


def monitor_at(monitors, gx, gy):
    for m in monitors:
        if m.rect.contains(gx, gy):
            return m
    return None


def candidates(mon, clients, layers=None, own_prefix='hyprtack-'):
    """Snap targets on one monitor, topmost first, in monitor-local logical coords.

    Order: layer surfaces (top/overlay, e.g. the bar), special-workspace windows, pinned,
    fullscreen, floating, tiled; within a tier the most recently focused first.
    """
    bounds = Rect(0, 0, mon.lw, mon.lh)
    special = set(mon.workspaces[1:])
    tiers = []
    for c in clients:
        if not c.get('mapped', True) or c.get('hidden'):
            continue
        ws = (c.get('workspace') or {}).get('id')
        if ws not in mon.workspaces and not (c.get('pinned') and c.get('monitor') == mon.id):
            continue
        (x, y), (w, h) = c['at'], c['size']
        r = Rect(x - mon.x, y - mon.y, w, h).clip(bounds)
        if not r:
            continue
        tier = (1 if ws in special else 1.5 if c.get('pinned') else 2 if c.get('fullscreen')
                else 3 if c.get('floating') else 4)   # pinned (hyprtack pins) draw above the rest
        tiers.append((tier, c.get('focusHistoryID', 99), r))
    out = []
    for level in ('3', '2'):  # overlay, top
        for s in ((layers or {}).get(level) or []):
            if s.get('namespace', '').startswith(own_prefix):
                continue
            r = Rect(s['x'] - mon.x, s['y'] - mon.y, s['w'], s['h']).clip(bounds)
            if r and r.w * r.h < bounds.w * bounds.h * 0.9:
                out.append(r)
    out += [r for _, _, r in sorted(tiers, key=lambda t: (t[0], t[1]))]
    out.append(bounds)
    return out


def hit(cands, px, py):
    for r in cands:
        if r.contains(px, py):
            return r
    return None


def normalize(ax, ay, bx, by):
    return Rect(min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay))


def clamp_rect(r, bounds, keep_size=False):
    if keep_size:
        x = min(max(r.x, bounds.x), bounds.right - r.w)
        y = min(max(r.y, bounds.y), bounds.bottom - r.h)
        return Rect(x, y, r.w, r.h)
    c = r.clip(bounds)
    return c or Rect(r.x, r.y, 0, 0)


HANDLES = ('nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w')


def handle_points(r):
    cx, cy = r.x + r.w / 2, r.y + r.h / 2
    return {'nw': (r.x, r.y), 'n': (cx, r.y), 'ne': (r.right, r.y), 'e': (r.right, cy),
            'se': (r.right, r.bottom), 's': (cx, r.bottom), 'sw': (r.x, r.bottom), 'w': (r.x, cy)}


def handle_at(r, px, py, radius=7):
    for name, (hx, hy) in handle_points(r).items():
        if abs(px - hx) <= radius and abs(py - hy) <= radius:
            return name
    return None


def resize(r, handle, dx, dy, min_size=1):
    x1, y1, x2, y2 = r.x, r.y, r.right, r.bottom
    if 'w' in handle:
        x1 += dx
    if 'e' in handle:
        x2 += dx
    if 'n' in handle:
        y1 += dy
    if 's' in handle:
        y2 += dy
    r2 = normalize(x1, y1, x2, y2)
    return Rect(r2.x, r2.y, max(min_size, r2.w), max(min_size, r2.h))


def place_toolbar(sel, tw, th, bounds, gap=8):
    """Below the selection, right-aligned; else above; else inside the bottom edge."""
    x = min(max(bounds.x + 4, sel.right - tw), bounds.right - tw - 4)
    if sel.bottom + gap + th <= bounds.bottom - 4:
        return Rect(x, sel.bottom + gap, tw, th)
    if sel.y - gap - th >= bounds.y + 4:
        return Rect(x, sel.y - gap - th, tw, th)
    return Rect(x, sel.bottom - th - gap, tw, th)


def place_near_cursor(px, py, w, h, bounds, off=20):
    x = px + off if px + off + w <= bounds.right else px - off - w
    y = py + off if py + off + h <= bounds.bottom else py - off - h
    return max(bounds.x, x), max(bounds.y, y)


def zoom_about(margin_x, margin_y, w, h, cx, cy, new_w, new_h):
    """Keep the point (cx, cy) inside a w×h box fixed while it becomes new_w×new_h."""
    rx, ry = new_w / w, new_h / h
    return margin_x + cx - cx * rx, margin_y + cy - cy * ry
