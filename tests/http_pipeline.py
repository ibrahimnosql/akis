#!/usr/bin/env python3
"""Check the sample's real HTTP dispatch using an independent loopback client."""
import http.client
import json
import socket
import sys


def run(port):
    def request(method, path, body=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        try:
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    assert request('POST', '/form', 'msg=hello', {'Content-Type': 'text/plain'})[0] == 400
    form = {'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}
    assert request('POST', '/form', 'msg=%oops', form)[0] == 400

    status, _, body = request('GET', '/hello/%22Akis%22?lang=tr')
    assert status == 200 and json.loads(body) == {'greeting': 'merhaba "Akis"'}
    assert request('GET', '/hello/person?lang=%bad%')[0] == 400

    for path in ('/admin/stream', '/admin/%73tream'):
        status, headers, body = request('GET', path)
        assert status == 401 and json.loads(body)['error']
        assert headers['X-Content-Type-Options'] == 'nosniff'
    status, _, body = request('GET', '/admin/stream', headers={'X-API-Key': 'local-demo-key'})
    assert status == 200 and body == b'akis-kemal-stream'

    upgrade = {'Connection': 'Upgrade', 'Upgrade': 'websocket', 'Sec-WebSocket-Version': '13',
               'Sec-WebSocket-Key': 'dGhlIHNhbXBsZSBub25jZQ=='}
    status, headers, _ = request('GET', '/admin/ws', headers=upgrade)
    assert status == 401 and headers['X-Content-Type-Options'] == 'nosniff'
    status, _, body = request('GET', '/ws')
    assert status == 400 and json.loads(body)['error'] == 'invalid WebSocket upgrade'

    with socket.create_connection(('127.0.0.1', port), timeout=3) as conn:
        conn.sendall(b'GET\r\n\r\n')
        with conn.makefile('rb') as response:
            wire = response.read()
            assert wire.startswith(b'HTTP/1.1 400 ') and b'{"error":"invalid request"}' in wire
    assert request('GET', '/health')[0] == 200
    print('Akis request validation, stream/upgrade middleware, and connection recovery passed')


if __name__ == '__main__':
    run(int(sys.argv[1]))
