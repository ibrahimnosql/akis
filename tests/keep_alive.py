"""Exercise the same Akis framing contract on TCP and verified TLS."""
import json
import socket
import ssl
import sys

port = int(sys.argv[1])
context = ssl.create_default_context(cafile=sys.argv[2]) if len(sys.argv) > 2 else None


def connect():
    conn = socket.create_connection(('127.0.0.1', port), timeout=7)
    if context is not None:
        return context.wrap_socket(conn, server_hostname='localhost')
    return conn


def request(path, headers=b'', method=b'GET', body=b''):
    return method + b' ' + path + b' HTTP/1.1\r\nHost: localhost\r\n' + headers + b'\r\n' + body


def reply(stream):
    line = stream.readline()
    assert line.startswith(b'HTTP/1.1 '), line
    status = int(line.split()[1])
    headers = {}
    while True:
        line = stream.readline()
        assert line, (status, headers)
        if line == b'\r\n':
            break
        k, v = line.split(b':', 1)
        headers.setdefault(k.lower(), []).append(v.strip())
    assert len(headers[b'content-length']) == len(headers[b'connection']) == 1, headers
    length = int(headers[b'content-length'][0])
    body = stream.read(length)
    assert len(body) == length, (status, headers, body)
    return status, headers[b'connection'][0], json.loads(body)


def one(wire):
    with connect() as conn, conn.makefile('rb') as stream:
        conn.sendall(wire)
        response = reply(stream)
        assert stream.read(1) == b'', response
        return response


if context is not None:
    # A browser may cancel a TCP connection before sending the TLS ClientHello.
    with socket.create_connection(('127.0.0.1', port), timeout=2):
        pass

with connect() as conn, conn.makefile('rb') as stream:
    conn.sendall(request(b'/json', b'Content-Type: application/json\r\nContent-Length: 15\r\n',
                         b'POST', b'{"name":"nili"}'))
    conn.sendall(request(b'/health', b'Connection: disclose\r\n')
                 + request(b'/api/v1/ping', b'Connection: keep-alive\r\nConnection: Upgrade, cLoSe\r\n'))
    assert reply(stream) == (200, b'keep-alive', {'hello': 'nili'})
    assert reply(stream) == (200, b'keep-alive', {'status': 'ok', 'framework': 'akis'})
    assert reply(stream) == (200, b'close', {'pong': True})
    assert stream.read(1) == b''

# A bad second request must get a response even on a previously used connection.
with connect() as conn, conn.makefile('rb') as stream:
    conn.sendall(request(b'/health') + request(b'/health', b'Not a header\r\n'))
    assert reply(stream)[:2] == (200, b'keep-alive')
    assert reply(stream)[:2] == (400, b'close')
    assert stream.read(1) == b''

assert one(request(b'/json', b'Content-Length: 8388609\r\n', b'POST'))[:2] == (413, b'close')
oversized_head = request(b'/health', b'X-Big: ')[:-2]
assert one(oversized_head + b'x' * (65536 - len(oversized_head)))[:2] == (431, b'close')

with connect() as conn, conn.makefile('rb') as stream:
    conn.sendall(b'GET /health HTTP/1.1\r\nHost: local')
    assert reply(stream)[:2] == (408, b'close')
    assert stream.read(1) == b''

# The last allowed request advertises the actual connection lifetime.
assert one(request(b'/api/v1/ping')) == (200, b'close', {'pong': True})
print(f'Akis {"TLS" if context else "TCP"} pipeline, connection closure and limits passed (9 requests)')
