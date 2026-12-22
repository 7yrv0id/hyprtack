import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINE = 'require("hyprtack")  -- added by hyprtack install.sh'


@unittest.skipIf(os.getuid() == 0, 'install.sh refuses to run as root')
class Install(unittest.TestCase):
    """Runs install.sh in a throwaway HOME, with the system tools stubbed out."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / 'home'
        self.hypr = self.home / '.config' / 'hypr'
        self.hypr.mkdir(parents=True)
        self.main, self.conf = self.hypr / 'hyprland.lua', self.hypr / 'hyprtack.lua'
        self.stubs = Path(tmp.name) / 'stubs'
        self.stubs.mkdir()
        self.stub('pacman', 'exit 0')
        self.stub('busctl', 'exit 1')       # not running
        self.stub('sudo', 'echo "sudo $*"')

    def stub(self, name, body):
        p = self.stubs / name
        p.write_text(f'#!/bin/sh\n{body}\n')
        p.chmod(0o755)

    def run_it(self, *args):
        env = {'HOME': str(self.home), 'PATH': f'{self.stubs}:/usr/bin:/bin'}
        return subprocess.run([ROOT / 'install.sh', *args], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=20)

    def test_install_update_uninstall(self):
        self.main.write_text('-- mine\n')
        r = self.run_it('--yes')
        self.assertEqual(r.returncode, 0, r.stderr)
        exe = self.home / '.local/bin/hyprtack'
        self.assertTrue(os.access(exe, os.X_OK))
        self.assertEqual(self.main.read_text(), f'-- mine\n\n{LINE}\n')
        self.assertIn(f'local hyprtack = "{exe}"', self.conf.read_text())
        self.assertEqual([p.read_text() for p in self.hypr.glob('*.bak-*')], ['-- mine\n'])

        self.conf.write_text('-- my keys\n')            # an update keeps user settings
        self.assertEqual(self.run_it('--yes').returncode, 0)
        self.assertEqual(self.conf.read_text(), '-- my keys\n')
        self.assertEqual(self.main.read_text().count('require'), 1)

        self.assertEqual(self.run_it('--uninstall').returncode, 0)
        self.assertFalse(exe.exists() or (self.home / '.local/lib/hyprtack').exists())
        self.assertEqual(self.main.read_text(), '-- mine\n\n')
        self.assertTrue(self.conf.exists())             # nobody agreed to delete it

    def test_no_terminal_means_no_config_change(self):
        self.main.write_text('-- mine\n')
        self.assertEqual(self.run_it().returncode, 0)
        self.assertEqual(self.main.read_text(), '-- mine\n')
        self.assertFalse(self.conf.exists())

    def test_hand_written_setup_is_left_alone(self):
        mine = 'hl.bind("Print", hl.dsp.exec_cmd("hyprtack quick"))\n' + 'local x = 1\n' * 50_000
        self.main.write_text(mine)
        self.run_it('--yes')
        self.assertEqual(self.main.read_text(), mine)
        self.run_it('--uninstall', '--yes')
        self.assertEqual(self.main.read_text(), mine)

    def test_symlinked_config_stays_a_symlink(self):
        real = self.home / 'dotfiles.lua'
        real.write_text('-- mine\n')
        self.main.symlink_to(real)
        self.run_it('--yes')
        self.assertIn(LINE, real.read_text())
        self.run_it('--uninstall', '--yes')
        self.assertTrue(self.main.is_symlink())
        self.assertNotIn(LINE, real.read_text())

    def test_missing_packages(self):
        self.stub('pacman', 'echo grim; exit 127')
        r = self.run_it()
        self.assertEqual(r.returncode, 1)
        self.assertIn('grim', r.stdout)
        self.assertFalse((self.home / '.local').exists())
        self.assertIn('sudo pacman -S --needed grim', self.run_it('--yes').stdout)

    def test_no_lua_config(self):
        r = self.run_it('--yes')
        self.assertEqual(r.returncode, 0)
        self.assertIn('hyprland.conf is not supported', r.stderr)


if __name__ == '__main__':
    unittest.main()
