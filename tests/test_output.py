import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hyprtack import output


class Save(unittest.TestCase):
    def test_same_second_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as d, mock.patch('time.strftime', return_value='S'):
            sub = Path(d) / 'new'
            paths = [Path(output.save_png(b, sub)) for b in (b'1', b'2')]
            self.assertEqual([p.name for p in paths], ['S.png', 'S-2.png'])
            self.assertEqual([p.read_bytes() for p in paths], [b'1', b'2'])


class WlCopy(unittest.TestCase):
    def fake(self, script):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        exe = Path(d.name) / 'wl-copy'
        exe.write_text('#!/bin/sh\n' + script)
        exe.chmod(0o755)
        p = mock.patch.dict(os.environ, PATH=d.name + ':' + os.environ['PATH'], OUT=d.name + '/out')
        p.start()
        self.addCleanup(p.stop)
        return Path(d.name) / 'out'

    def test_data_arrives(self):
        out = self.fake('cat > "$OUT"\n')
        output.copy_text('#AABBCC')
        self.assertEqual(out.read_bytes(), b'#AABBCC')

    def test_early_exit_reports_stderr_not_broken_pipe(self):
        self.fake('echo "no compositor" >&2\nexit 1\n')
        with self.assertRaisesRegex(RuntimeError, 'no compositor'):
            output.copy_png(b'x' * 5_000_000)


if __name__ == '__main__':
    unittest.main()
