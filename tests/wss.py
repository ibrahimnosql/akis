#!/usr/bin/env python3
"""Exercise the HTTPS example with 11 requests (5 upgrades and 6 HTTP GETs)."""
import base64
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
import socket
import ssl
import struct
import sys


RFC_KEY = 'dGhlIHNhbXBsZSBub25jZQ=='
RFC_ACCEPT = 's3pPLMBiTxaQ9kYGzzhZRbK+xOo='
WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
TIMEOUT = 5


def upgrade_headers(version='13', key=None):
    if key is None:
        key = base64.b64encode(os.urandom(16)).decode('ascii')
    return {
        'Connection': 'Upgrade',
        'Upgrade': 'websocket',
        'Sec-WebSocket-Version': version,
        'Sec-WebSocket-Key': key,
    }


def send_frame(conn, opcode, payload, *, final=True):
    mask = os.urandom(4)
    header = bytes([(0x80 if final else 0) | opcode])
    if len(payload) <= 125:
        header += bytes([0x80 | len(payload)])
    elif len(payload) < 65536:
        header += b'\xfe' + struct.pack('!H', len(payload))
    else:
        header += b'\xff' + struct.pack('!Q', len(payload))
    masked = bytes(value ^ mask[i % 4] for i, value in enumerate(payload))
    conn.sendall(header + mask + masked)


def expect_frame(stream, opcode, payload):
    # With no negotiated extensions, these server frames must be final, unmasked,
    # and use the shortest length encoding.
    length = len(payload)
    if length <= 125:
        expected_header = bytes([0x80 | opcode, length])
    elif length < 65536:
        expected_header = bytes([0x80 | opcode, 126]) + struct.pack('!H', length)
    else:
        expected_header = bytes([0x80 | opcode, 127]) + struct.pack('!Q', length)
    header = stream.read(len(expected_header))
    assert header == expected_header, (header, expected_header)
    received = stream.read(length)
    assert received == payload, (received, payload)


def close_websocket(conn, stream, code=1000, reason=b''):
    payload = struct.pack('!H', code) + reason
    send_frame(conn, 0x8, payload)
    expect_frame(stream, 0x8, payload)


def run(port, cafile):
    context = ssl.create_default_context(cafile=cafile)

    @contextmanager
    def websocket(key=None, *, reuse_https=False):
        headers = upgrade_headers(key=key)
        request = (
            f'GET /ws HTTP/1.1\r\nHost: localhost:{port}\r\n'
            + ''.join(f'{name}: {value}\r\n' for name, value in headers.items())
            + '\r\n'
        )
        with socket.create_connection(('127.0.0.1', port), timeout=TIMEOUT) as tcp:
            with context.wrap_socket(tcp, server_hostname='localhost') as conn, conn.makefile('rb') as stream:
                if reuse_https:
                    # An HTTP response and the upgrade must stay ordered even
                    # when both request heads arrive in the same TLS record.
                    request = f'GET /health HTTP/1.1\r\nHost: localhost:{port}\r\n\r\n' + request
                conn.sendall(request.encode('ascii'))
                if reuse_https:
                    assert stream.readline().split()[:2] == [b'HTTP/1.1', b'200']
                    buffered = http.client.parse_headers(stream)
                    assert json.loads(stream.read(int(buffered['Content-Length']))) == {
                        'status': 'ok', 'framework': 'akis',
                    }
                status = stream.readline()
                assert status.split()[:2] == [b'HTTP/1.1', b'101'], status
                response = http.client.parse_headers(stream)
                assert response.get('Upgrade', '').lower() == 'websocket', response
                connection_tokens = {
                    token.strip().lower()
                    for value in response.get_all('Connection', [])
                    for token in value.split(',')
                }
                assert 'upgrade' in connection_tokens, response
                if key == RFC_KEY:
                    accept = RFC_ACCEPT
                else:
                    nonce = headers['Sec-WebSocket-Key']
                    digest = hashlib.sha1((nonce + WS_GUID).encode('ascii')).digest()
                    accept = base64.b64encode(digest).decode('ascii')
                assert response.get_all('Sec-WebSocket-Accept') == [accept], response
                yield conn, stream

    def get(path, headers=None):
        conn = http.client.HTTPSConnection('localhost', port, context=context, timeout=TIMEOUT)
        try:
            conn.request('GET', path, headers=headers or {'Connection': 'close'})
            with conn.getresponse() as response:
                return response.status, response.headers, response.read()
        finally:
            conn.close()

    with websocket(RFC_KEY, reuse_https=True) as (conn, stream):
        text = 'merhaba, dünya 🌍'.encode('utf-8')
        send_frame(conn, 0x1, text)
        expect_frame(stream, 0x1, b'akis:' + text)
        close_websocket(conn, stream)

    with websocket() as (conn, stream):
        for binary in (bytes(range(256)), bytes(range(256)) * 256):
            send_frame(conn, 0x2, binary)
            expect_frame(stream, 0x2, binary)
        close_websocket(conn, stream)

    with websocket() as (conn, stream):
        # A UTF-8 sequence may straddle continuation boundaries.
        text = 'fragmented café'.encode('utf-8')
        send_frame(conn, 0x1, text[:-1], final=False)
        ping = b'akis ping'
        send_frame(conn, 0x9, ping)
        expect_frame(stream, 0xA, ping)
        send_frame(conn, 0x0, text[-1:])
        expect_frame(stream, 0x1, b'akis:' + text)
        close_websocket(conn, stream)

    with websocket() as (conn, stream):
        close_websocket(conn, stream, 1001, 'görüşürüz'.encode('utf-8'))

    with websocket() as (conn, stream):
        send_frame(conn, 0x1, b'non-UTF-8: \xff')
        expect_frame(stream, 0x8, struct.pack('!H', 1007))

    status, _, body = get('/health')
    assert status == 200 and json.loads(body) == {'status': 'ok', 'framework': 'akis'}, (status, body)

    status, headers, body = get('/admin/ws', upgrade_headers())
    assert status == 401 and json.loads(body)['error'] == 'missing or invalid X-API-Key', (status, body)
    assert headers.get('Sec-WebSocket-Accept') is None, headers

    status, _, body = get('/ws')
    assert status == 400, (status, body)

    status, headers, body = get('/ws', upgrade_headers(version='12'))
    assert status == 426, (status, body)
    assert headers.get_all('Sec-WebSocket-Version') == ['13'], headers
    assert headers.get('Upgrade') == 'websocket', headers

    status, headers, body = get('/ws', upgrade_headers(key='bm90LTE2LWJ5dGVz'))
    assert status == 400, (status, body)
    assert headers.get('Sec-WebSocket-Accept') is None, headers
    print('Akis verified WSS framing, upgrade responses, and HTTPS recovery passed (11 requests)')


if __name__ == '__main__':
    run(int(sys.argv[1]), sys.argv[2])
