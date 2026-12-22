import unittest

from hyprtack import geom
from hyprtack.geom import Rect

MONS = [
    {'name': 'eDP-2', 'id': 0, 'x': 0, 'y': 0, 'width': 2560, 'height': 1600, 'scale': 1.0,
     'transform': 0, 'activeWorkspace': {'id': 1}, 'specialWorkspace': {'id': 0}},
    {'name': 'HDMI-A-1', 'id': 1, 'x': 2560, 'y': 0, 'width': 3840, 'height': 2160, 'scale': 2.0,
     'transform': 1, 'activeWorkspace': {'id': 9}, 'specialWorkspace': {'id': -98}},
    {'name': 'off', 'id': 2, 'x': 0, 'y': 0, 'width': 10, 'height': 10, 'scale': 1, 'disabled': True,
     'activeWorkspace': {'id': 3}, 'specialWorkspace': {}},
]


class Geom(unittest.TestCase):
    def test_monitors(self):
        a, b = geom.monitors_from_json(MONS)
        self.assertEqual((a.lw, a.lh, a.workspaces), (2560, 1600, (1,)))
        self.assertEqual((b.lw, b.lh, b.workspaces), (1080, 1920, (9, -98)))  # rotated, scale 2
        self.assertIs(geom.monitor_at([a, b], 2600, 10), b)
        self.assertIsNone(geom.monitor_at([a, b], -5, 10))

    def test_candidates_order(self):
        a, b = geom.monitors_from_json(MONS)
        clients = [
            {'at': [0, 37], 'size': [1280, 1563], 'workspace': {'id': 1}, 'focusHistoryID': 0},
            {'at': [100, 100], 'size': [400, 300], 'workspace': {'id': 1}, 'floating': True, 'focusHistoryID': 3},
            {'at': [2600, 50], 'size': [500, 500], 'workspace': {'id': 9}, 'focusHistoryID': 1},
            {'at': [2700, 60], 'size': [300, 300], 'workspace': {'id': -98}, 'focusHistoryID': 5},
            {'at': [0, 0], 'size': [50, 50], 'workspace': {'id': 2}, 'focusHistoryID': 2},  # hidden workspace
        ]
        layers = {'2': [{'namespace': 'waybar', 'x': 0, 'y': 0, 'w': 2560, 'h': 36}],
                  '3': [{'namespace': 'hyprtack-overlay', 'x': 0, 'y': 0, 'w': 2560, 'h': 1600}]}
        ca = geom.candidates(a, clients, layers)
        self.assertEqual(ca[0], Rect(0, 0, 2560, 36))             # bar first, own overlay skipped
        self.assertEqual(ca[1], Rect(100, 100, 400, 300))         # floating above tiled
        self.assertEqual(ca[-1], Rect(0, 0, 2560, 1600))          # monitor fallback
        self.assertEqual(geom.hit(ca, 150, 150), Rect(100, 100, 400, 300))
        self.assertEqual(geom.hit(ca, 900, 900), Rect(0, 37, 1280, 1563))
        cb = geom.candidates(b, clients)
        self.assertEqual(cb[0], Rect(140, 60, 300, 300))          # special workspace on top
        self.assertEqual(cb[1], Rect(40, 50, 500, 500))

    def test_resize_and_clamp(self):
        r = Rect(10, 10, 100, 50)
        self.assertEqual(geom.resize(r, 'se', 20, 10), Rect(10, 10, 120, 60))
        self.assertEqual(geom.resize(r, 'nw', 150, 0), Rect(110, 10, 50, 50))   # crossing flips
        b = Rect(0, 0, 200, 100)
        self.assertEqual(geom.clamp_rect(r.moved(500, 0), b, keep_size=True), Rect(100, 10, 100, 50))
        self.assertEqual(geom.clamp_rect(Rect(-10, -10, 50, 50), b), Rect(0, 0, 40, 40))
        self.assertEqual(geom.handle_at(r, 110, 60), 'se')
        self.assertIsNone(geom.handle_at(r, 60, 35))

    def test_toolbar_and_zoom(self):
        b = Rect(0, 0, 1000, 800)
        self.assertEqual(geom.place_toolbar(Rect(100, 100, 300, 200), 200, 38, b), Rect(200, 308, 200, 38))
        self.assertEqual(geom.place_toolbar(Rect(100, 700, 300, 90), 200, 38, b).y, 700 - 8 - 38)
        full = geom.place_toolbar(Rect(0, 0, 1000, 800), 200, 38, b)
        self.assertTrue(b.contains(full.x, full.y) and full.bottom <= 800)
        # zoom ×2 around (50, 20) inside a 100×40 pin at margin (10, 10): that point stays put
        mx, my = geom.zoom_about(10, 10, 100, 40, 50, 20, 200, 80)
        self.assertEqual((mx + 50 * 2, my + 20 * 2), (10 + 50, 10 + 20))


if __name__ == '__main__':
    unittest.main()
