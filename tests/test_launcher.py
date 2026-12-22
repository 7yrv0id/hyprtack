import os
import subprocess
import tempfile
import unittest
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parent.parent / 'bin' / 'hyprtack'
APP = 'io.github._7yrv0id.hyprtack'


class Launcher(unittest.TestCase):
    def run_it(self, *args):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / 'gapplication'
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            fake.chmod(0o755)
            return subprocess.run([LAUNCHER, *args], capture_output=True, text=True, timeout=10,
                                  env={**os.environ, 'PATH': d + ':' + os.environ['PATH']})

    def test_commands_become_actions(self):
        for args, sent in (('full', ['capture', "'full'"]), ('quick', ['capture', "'quick'"]),
                           ('close-pins', ['close-pins']), ('quit', ['quit'])):
            self.assertEqual(self.run_it(args).stdout.splitlines(), ['action', APP, *sent])

    def test_help_and_unknown_command(self):
        self.assertIn('Usage:', self.run_it('--help').stdout)
        r = self.run_it('fulll')
        self.assertEqual((r.returncode, r.stdout), (2, ''))
        self.assertIn("unknown command 'fulll'", r.stderr)


if __name__ == '__main__':
    unittest.main()
