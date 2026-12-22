"""Minimal Hyprland IPC over the instance socket (no hyprctl processes)."""
import json
import os
import socket


def _candidates():
    runtime = os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}'
    base = os.path.join(runtime, 'hypr')
    sig = os.environ.get('HYPRLAND_INSTANCE_SIGNATURE')
    if sig:
        yield os.path.join(base, sig, '.socket.sock')
    # The daemon can outlive a Hyprland restart: fall back to live instances.
    try:
        dirs = sorted(os.scandir(base), key=lambda e: e.stat().st_mtime, reverse=True)
    except OSError:
        return
    for d in dirs:
        if d.name != sig:
            yield os.path.join(d.path, '.socket.sock')


_good = None


def request(command, timeout=2.0):
    global _good
    paths = [_good] if _good else []
    paths += [p for p in _candidates() if p != _good]
    last = None
    for path in paths:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            s.connect(path)
            s.sendall(command.encode())
            chunks = []
            while True:
                b = s.recv(65536)
                if not b:
                    break
                chunks.append(b)
            _good = path
            return b''.join(chunks)
        except OSError as e:
            last = e
        finally:
            s.close()
    raise RuntimeError(f'Hyprland IPC unavailable: {last}')


def query(what):
    return json.loads(request('j/' + what))
