"""Clipboard, files and notifications."""
import os
import subprocess
import time
from pathlib import Path

SCREENSHOTS = Path(os.environ.get('HYPRTACK_DIR') or Path.home() / 'Pictures' / 'Screenshots')


def png(pixbuf):
    ok, data = pixbuf.save_to_bufferv('png', ['compression'], ['3'])
    if not ok:
        raise RuntimeError('PNG encoding failed')
    return data


def _wl_copy(data, mime):
    # wl-copy forks a background owner that serves the clipboard and keeps
    # inherited fds open, so never wait on its pipes: feed stdin, wait for the
    # parent only. Its diagnostics go to a temp file.
    import tempfile
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(['wl-copy', '--type', mime], stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, stderr=err)
        broken = False
        try:
            with p.stdin:
                p.stdin.write(data)
        except BrokenPipeError:            # exited early: its stderr says why
            broken = True
        try:
            rc = p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise RuntimeError('wl-copy timed out') from None
        if rc or broken:
            err.seek(0)
            why = err.read().decode(errors='replace').strip()[:200]
            raise RuntimeError('wl-copy: ' + (why or f'exited early (status {rc})'))


def copy_png(data):
    _wl_copy(data, 'image/png')


def copy_text(text):
    _wl_copy(text.encode(), 'text/plain;charset=utf-8')


def save_png(data, directory=None):
    directory = Path(directory or SCREENSHOTS)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    for n in range(1000):
        path = directory / (stamp + (f'-{n + 1}' if n else '') + '.png')
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            continue
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        return str(path)
    raise RuntimeError('could not find an unused file name')


def notify(summary, body=''):
    try:
        subprocess.Popen(['notify-send', '-a', 'hyprtack', '-t', '3000', summary, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
