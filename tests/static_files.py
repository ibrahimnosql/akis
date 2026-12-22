#!/usr/bin/env python3
"""Exercise static serving against files owned by the loopback test fixture."""
import http.client
import os
from pathlib import Path
import sys


LIMIT = 8 * 1024 * 1024
BINARY = bytes(range(256)) * 33


def prepare(root):
    public = root / 'public'
    site = root / 'site'
    (public / 'data').mkdir(parents=True)
    (site / 'static').mkdir(parents=True)
    (site / 'staticity').mkdir()
    (root / 'outside').mkdir()
    (public / 'index.html').write_text('<h1>Hello from Akis static</h1>\n')
    (site / 'index.html').write_text('site index\n')
    (site / 'static' / 'index.html').write_text('shorter mount must not win\n')
    (site / 'static' / 'shadow.txt').write_text('shorter mount must not be a fallback\n')
    (site / 'staticity' / 'index.html').write_text('separate path segment\n')
    (public / 'data' / 'binary file.bin').write_bytes(BINARY)
    (root / 'outside' / 'fixture.txt').write_text('not a public asset\n')
    (public / 'file-link.txt').symlink_to('../outside/fixture.txt')
    (public / 'dir-link').symlink_to('../outside', target_is_directory=True)
    os.mkfifo(public / 'fifo')
    for name, size in [('limit.bin', LIMIT), ('over.bin', LIMIT + 1)]:
        with (public / name).open('wb') as file:
            file.truncate(size)


def check(port):
    def get(path):
        client = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            client.request('GET', path)
            response = client.getresponse()
            return response.status, response.getheader('Content-Type'), response.read()
        finally:
            client.close()

    assert get('/') == (200, 'text/html; charset=utf-8', b'site index\n')
    assert get('/static/') == (200, 'text/html; charset=utf-8', b'<h1>Hello from Akis static</h1>\n')
    assert get('/staticity/index.html')[2] == b'separate path segment\n'
    assert get('/static/data/binary%20file.bin') == (200, 'application/octet-stream', BINARY)
    for path in ('file-link.txt', 'dir-link/fixture.txt', 'fifo', 'data', 'shadow.txt'):
        status, _, body = get(f'/static/{path}')
        assert status == 404 and b'route not found' in body, (path, status, body)
    assert get('/static/over.bin')[0] == 503
    status, media, body = get('/static/limit.bin')
    assert status == 200 and media == 'application/octet-stream' and len(body) == LIMIT
    assert body.count(b'\0') == LIMIT
    assert get('/health')[0] == 200
    print('Akis static mount precedence, confinement, binary data, and size limit passed')


if __name__ == '__main__':
    operation, value = sys.argv[1:]
    if operation == 'prepare':
        prepare(Path(value))
    elif operation == 'check':
        check(int(value))
    else:
        raise SystemExit('expected prepare or check')
