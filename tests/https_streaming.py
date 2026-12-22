"""Check HTTPS streaming wire framing and delivery using a verified TLS client."""
import json
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time


HOST = '127.0.0.1'
TIMEOUT = 5
TESTS = Path(__file__).resolve().parent


def wait_port(proc, path):
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise AssertionError(f'HTTPS fixture exited with status {proc.returncode}')
        if path.exists():
            text = path.read_text()
            if text:
                return int(text)
        time.sleep(0.01)
    raise AssertionError('HTTPS fixture did not publish its port')


def connect(context, port):
    with socket.create_connection((HOST, port), timeout=TIMEOUT) as tcp:
        return context.wrap_socket(tcp, server_hostname='localhost')


def request(client, path, headers=''):
    client.sendall(f'GET {path} HTTP/1.1\r\nHost: localhost\r\n{headers}\r\n'.encode())


def response_head(wire, status):
    line = wire.readline()
    assert line.startswith(f'HTTP/1.1 {status} '.encode()), line
    headers = {}
    while (line := wire.readline()) != b'\r\n':
        assert line.endswith(b'\r\n'), line
        name, value = line[:-2].split(b':', 1)
        headers.setdefault(name.lower(), []).append(value.strip())
    return headers


def streamed_head(wire, media_type):
    headers = response_head(wire, 200)
    assert headers[b'content-type'][0].split(b';')[0] == media_type, headers
    assert headers.get(b'transfer-encoding') == [b'chunked'], headers
    assert headers.get(b'connection') == [b'close'], headers
    assert b'content-length' not in headers, headers
    return headers


def chunk(wire, expected):
    size_line = wire.readline()
    assert re.fullmatch(rb'[0-9a-fA-F]+\r\n', size_line), size_line
    size = int(size_line, 16)
    assert size == len(expected), (size, expected)
    assert wire.read(size + 2) == expected + b'\r\n', expected


def end_stream(wire):
    chunk(wire, b'')
    assert wire.read(1) == b'', 'unexpected bytes after terminating chunk'


def check_events(context, port):
    with socket.create_server((HOST, 0)) as control:
        control.settimeout(TIMEOUT)
        with connect(context, port) as client, client.makefile('rb') as wire:
            request(client, f'/events/{control.getsockname()[1]}/Ada')
            gate, _ = control.accept()
            with gate:
                gate.settimeout(TIMEOUT)
                headers = streamed_head(wire, b'text/event-stream')
                assert headers.get(b'cache-control') == [b'no-cache'], headers
                chunk(wire, b'event: first\ndata: hello Ada\ndata: next line\ndata: \n\n')
                # The handler cannot generate the second record until this byte.
                gate.sendall(b'R')
            chunk(wire, b'event: second\ndata: released\n\n')
            end_stream(wire)


def check_guard(context, port):
    with connect(context, port) as client, client.makefile('rb') as wire:
        request(client, '/guarded/route-param')
        headers = response_head(wire, 403)
        assert b'transfer-encoding' not in headers, headers
        assert json.loads(wire.read(int(headers[b'content-length'][0]))) == {'error': 'stream denied'}

        # A rejected stream is a buffered response, so reuse the same connection.
        request(client, '/guarded/route-param', 'X-Allow-Stream: yes\r\n')
        streamed_head(wire, b'text/plain')
        chunk(wire, 'café-'.encode('utf-8'))
        chunk(wire, b'route-param')
        end_stream(wire)

    with connect(context, port) as client, client.makefile('rb') as wire:
        client.sendall(b'GET /guarded/old-client HTTP/1.0\r\nX-Allow-Stream: yes\r\n\r\n')
        headers = response_head(wire, 400)
        assert b'transfer-encoding' not in headers, headers
        assert json.loads(wire.read(int(headers[b'content-length'][0]))) == {
            'error': 'streaming requires HTTP/1.1',
        }

    with connect(context, port) as client, client.makefile('rb') as wire:
        request(client, '/health')
        headers = response_head(wire, 200)
        assert wire.read(int(headers[b'content-length'][0])) == b'healthy'


def main(compiler):
    with tempfile.TemporaryDirectory(prefix='akis-https-streaming-') as tmp:
        work = Path(tmp)
        shutil.copytree(TESTS.parent / 'src', work / 'src')
        source = work / 'https_streaming_server.nili'
        shutil.copyfile(TESTS / source.name, source)
        binary = work / 'server'
        subprocess.run([compiler, 'build', source, '-o', binary], check=True, timeout=60)
        cert, key = work / 'cert.pem', work / 'key.pem'
        subprocess.run([
            'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
            '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost',
            '-keyout', key, '-out', cert,
        ], check=True, capture_output=True, timeout=TIMEOUT)
        context = ssl.create_default_context(cafile=str(cert))
        port_file = work / 'port'
        with subprocess.Popen([binary, port_file, cert, key]) as proc:
            try:
                port = wait_port(proc, port_file)
                check_events(context, port)
                check_guard(context, port)
                assert proc.wait(timeout=TIMEOUT) == 0, proc.returncode
            finally:
                if proc.poll() is None:
                    proc.kill()
    print('Akis HTTPS streaming passed (incremental SSE, chunk framing, buffered guard)')


if __name__ == '__main__':
    main(sys.argv[1])
