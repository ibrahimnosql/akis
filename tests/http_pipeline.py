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

    media = {'Content-Type': 'application/json'}

    def resource(method, path, status, name=None):
        data = json.dumps({'name': name}) if name is not None else None
        received, headers, body = request(method, path, data, media)
        assert received == status, (method, path, received, body)
        return json.loads(body), headers

    assert resource('GET', '/items', 200)[0] == []
    assert resource('POST', '/items', 400, '  ')[0]['error']
    assert resource('POST', '/items', 400, 'x' * 201)[0]['error']
    assert resource('POST', '/items', 400, 'é' * 101)[0]['error']

    initial = 'blue "widget" \\ previous\nline'
    created, headers = resource('POST', '/items', 201, initial)
    assert created == {'id': 1, 'name': initial} and headers['Location'] == '/items/1'
    assert resource('GET', '/items', 200)[0] == [created]
    assert resource('GET', '/items/1', 200)[0] == created

    updated, _ = resource('PUT', '/items/1', 200, 'repaired')
    assert updated == {'id': 1, 'name': 'repaired'}
    assert resource('GET', '/items/1', 200)[0] == updated
    assert resource('GET', '/items/0', 400)[0]['error']
    assert resource('PUT', '/items/999', 404, 'missing')[0]['error']
    assert resource('DELETE', '/items/1', 200)[0] == {'deleted': True}
    assert resource('GET', '/items/1', 404)[0]['error']
    assert resource('GET', '/items', 200)[0] == []
    at_limit = 'é' * 100
    successor, headers = resource('POST', '/items', 201, at_limit)
    assert successor == {'id': 2, 'name': at_limit} and headers['Location'] == '/items/2'
    print('Akis declarative REST CRUD, JSON validation, and Location headers passed')


if __name__ == '__main__':
    run(int(sys.argv[1]))
