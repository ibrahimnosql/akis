"""Exercise Linux signal drain over real TCP, TLS, and worker listeners."""
import contextlib
from pathlib import Path
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time


HOST = '127.0.0.1'
TIMEOUT = 3
ROOT = Path(__file__).resolve().parent.parent


def wait_port(proc, path):
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise AssertionError((proc.returncode, proc.communicate()))
        try:
            data = path.read_text()
        except FileNotFoundError:
            data = ''
        if data:
            return int(data)
        time.sleep(0.01)
    raise AssertionError(f'listener did not publish {path.name}')


@contextlib.contextmanager
def server(binary, work, mode, label, *args):
    port_file = work / label
    with subprocess.Popen([binary, mode, port_file, *args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc:
        try:
            yield proc, wait_port(proc, port_file)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=TIMEOUT)


def verify_exit(proc, port, expected=0):
    stdout, stderr = proc.communicate(timeout=TIMEOUT)
    assert proc.returncode == expected, (proc.returncode, stdout, stderr)
    assert not stdout, stdout
    try:
        with socket.create_connection((HOST, port), timeout=TIMEOUT):
            raise AssertionError('listener still accepts after the process exited')
    except ConnectionRefusedError:
        pass


def request(path, control):
    return f'GET /{path}/{control} HTTP/1.1\r\nHost: localhost\r\n\r\n'.encode()


def verify_response(client):
    with client.makefile('rb') as stream:
        status = stream.readline()
        assert status == b'HTTP/1.1 200 OK\r\n', status
        headers = {}
        while True:
            line = stream.readline()
            if line == b'\r\n':
                break
            key, value = line.split(b':', 1)
            headers[key.lower()] = value.strip()
        assert headers[b'connection'] == b'close', headers
        assert stream.read(int(headers[b'content-length'])) == b'drained'
        assert stream.read(1) == b'', 'a subsequent pipelined response was sent'


def inflight(binary, work, mode, extra, context):
    with server(binary, work, mode, f'{mode}-inflight', *extra) as (proc, port):
        with socket.create_server((HOST, 0)) as control:
            control.settimeout(TIMEOUT)
            control_port = control.getsockname()[1]
            denied = request('unexpected', control_port)
            with contextlib.ExitStack() as clients:
                raw = clients.enter_context(socket.create_connection((HOST, port), timeout=TIMEOUT))
                client = raw if context is None else clients.enter_context(
                    context.wrap_socket(raw, server_hostname='localhost'))
                client.sendall(request('inflight', control_port) + denied)
                marker, _ = control.accept()
                with marker:
                    marker.settimeout(TIMEOUT)
                    assert marker.recv(1) == b'S', 'the first handler never started'
                    proc.send_signal(signal.SIGTERM)
                    proc.send_signal(signal.SIGINT)
                    # Try another connection while the first handler still owns
                    # the server. The kernel can queue it, but no route may run.
                    if context is None:
                        try:
                            next_client = clients.enter_context(socket.create_connection((HOST, port), timeout=TIMEOUT))
                            next_client.sendall(denied)
                        except (ConnectionRefusedError, ConnectionResetError, BrokenPipeError):
                            pass
                    marker.sendall(b'R')
                verify_response(client)
                verify_exit(proc, port)
            control.setblocking(False)
            try:
                unexpected, _ = control.accept()
            except BlockingIOError:
                pass
            else:
                with unexpected:
                    raise AssertionError('a subsequent request reached its handler')


def main(compiler):
    with tempfile.TemporaryDirectory(prefix='akis-shutdown-') as tmp:
        work = Path(tmp)
        shutil.copytree(ROOT / 'src', work / 'src')
        source = work / 'shutdown_server.nili'
        shutil.copyfile(ROOT / 'tests' / source.name, source)
        binary = work / 'shutdown_server'
        subprocess.run([compiler, 'build', source, '-o', binary], check=True, timeout=20)
        cert, key = work / 'cert.pem', work / 'key.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-keyout', key, '-out', cert, '-days', '1', '-subj', '/CN=localhost',
                        '-addext', 'subjectAltName=DNS:localhost'], check=True, timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        context = ssl.create_default_context(cafile=cert)
        for mode in ('tcp', 'tls', 'workers'):
            extra = (cert, key) if mode == 'tls' else ()
            with server(binary, work, mode, f'{mode}-idle', *extra) as (proc, port):
                try:
                    proc.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    pass
                else:
                    raise AssertionError((mode, 'exited while idle', proc.communicate()))
                proc.send_signal(signal.SIGINT)
                verify_exit(proc, port)
            inflight(binary, work, mode, extra, context if mode == 'tls' else None)

        restored = work / 'ordinary-port'
        with server(binary, work, 'restore-mask', 'restoring-port', restored) as (proc, _):
            proc.send_signal(signal.SIGTERM)
            port = wait_port(proc, restored)
            proc.send_signal(signal.SIGTERM)
            verify_exit(proc, port, -signal.SIGTERM)
    print('Akis graceful shutdown passed (TCP, TLS, workers, restored signal mask)')


if __name__ == '__main__':
    main(sys.argv[1])
