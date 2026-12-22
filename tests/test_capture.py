import subprocess
import unittest
from types import SimpleNamespace as NS
from unittest import mock

import gi

for _name, _version in (('Gtk', '4.0'), ('Gdk', '4.0'), ('Gtk4LayerShell', '1.0'), ('PangoCairo', '1.0')):
    gi.require_version(_name, _version)

from hyprtack import capture, geom  # noqa: E402
from hyprtack.geom import Rect  # noqa: E402


def monitor(x=0, y=0, w=1920, h=1080, scale=1.0, ws=1):
    return geom.Monitor('M', 0, x, y, w / scale, h / scale, scale, (ws,))


def image(w, h):
    """Every pixel's red channel is its x, green its y."""
    raster = bytes(v for y in range(h) for x in range(w) for v in (x % 256, y % 256, 7))
    return capture._ppm(b'P6\n%d %d\n255\n' % (w, h) + raster)


class Ppm(unittest.TestCase):
    def test_wrap(self):
        p = image(3, 2)
        self.assertEqual((p.get_width(), p.get_height()), (3, 2))
        self.assertEqual(bytes(p.get_pixels())[-3:], bytes((2, 1, 7)))

    def test_comment_and_bad_depth(self):
        self.assertEqual(capture._ppm(b'P6\n# grim\n1 1\n255\nabc').get_width(), 1)
        with self.assertRaises(ValueError):
            capture._ppm(b'P6\n1 1\n65535\nabcdef')


class AwayPoint(unittest.TestCase):
    def test_stays_in_window_and_monitor(self):
        win = {'at': [-1920, 0], 'size': [300, 300], 'workspace': {'id': 1}}
        mon = monitor(x=-1920)
        self.assertEqual(capture._away_point(mon, -1910, 10, [win]), (-1810, 10))
        self.assertEqual(capture._away_point(mon, -1630, 10, [win]), (-1730, 10))  # window edge: go left

    def test_monitor_corner_without_window(self):
        self.assertEqual(capture._away_point(monitor(), 1919, 1079, []), (1819, 1079))

    def test_no_room(self):
        self.assertIsNone(capture._away_point(monitor(w=50, h=50), 25, 25, []))


class ShotPixels(unittest.TestCase):
    def test_physical_lookup_is_exact_at_fractional_scale(self):
        shot = capture.Shot(monitor(w=200, h=4, scale=1.75), image(200, 4))
        for x in range(200):
            self.assertEqual(shot.rgb(x, 3), (x, 3, 7))
        self.assertEqual(shot.pixel(1e6, 1e6), (199, 3, 7, 199, 3))   # clamped


class Collect(unittest.TestCase):
    def test_hung_child_is_killed_and_skipped(self):
        p = mock.Mock(returncode=0)
        p.communicate.side_effect = [subprocess.TimeoutExpired('grim', 5), (b'', None)]
        with mock.patch('sys.stderr'):
            self.assertEqual(capture._collect({'M': p}), {})
        p.kill.assert_called_once()


class SessionState(unittest.TestCase):
    def session(self, mode='quick'):
        s = capture.Session.__new__(capture.Session)
        s.mode, s.state, s.closed = mode, 'new', False
        s.sel, s.cursor, s.toolbar = Rect(0, 0, 50, 50), None, None
        self.a, self.b, self.c = (NS(f=1, cands=[], mon=monitor(), window=mock.Mock(), area=mock.Mock())
                                  for _ in range(3))
        s.shots = {'a': self.a, 'b': self.b, 'c': self.c}
        s.sel_shot, s.drag_origin = self.a, (self.a, 0, 0)
        s.finish = mock.Mock()
        capture.Session.active = s
        self.addCleanup(setattr, capture.Session, 'active', None)
        return s

    def test_drag_end_finishes(self):
        s = self.session()
        s._drag_end(self.a, 50, 50)
        s.finish.assert_called_once_with('quick')

    def test_late_events_after_close_do_nothing(self):
        s = self.session()
        s.close()
        s._drag_update(self.a, 50, 50)
        s._drag_end(self.a, 50, 50)
        s._motion(self.a, 5, 5)
        s.finish.assert_not_called()
        self.assertIsNone(capture.Session.active)

    def test_motion_redraws_only_left_and_entered_monitor(self):
        s = self.session('full')
        s.state, s.cursor = 'hover', (self.a, 1, 1)
        s._motion(self.b, 5, 5)
        self.a.area.queue_draw.assert_called_once()
        self.b.area.queue_draw.assert_called_once()
        self.c.area.queue_draw.assert_not_called()


if __name__ == '__main__':
    unittest.main()
