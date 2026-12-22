"""Run the built SQLite example on loopback, then restart it against the same file."""
from contextlib import closing, contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time


@contextmanager
def server(exe, directory, database, run, requests):
    port_file = directory / f"port-{run}"
    with subprocess.Popen([exe, database, port_file, str(requests)], cwd=directory) as process:
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise AssertionError(f"SQLite API exited before listening: {process.returncode}")
                if port_file.exists():
                    port_text = port_file.read_text().strip()
                    if port_text:
                        break
                time.sleep(0.01)
            else:
                raise AssertionError("SQLite API did not publish its port")
            yield int(port_text)
            status = process.wait(timeout=5)
            assert status == 0, f"SQLite API exited with status {status}"
        finally:
            if process.poll() is None:
                process.kill()


def expect(port, method, path, status, expected, body=None, location=None):
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if isinstance(body, dict):
        body = json.dumps(body, ensure_ascii=False).encode()
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as conn:
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        data = response.read()
        assert response.status == status, (method, path, response.status, data)
        assert response.getheader("Content-Type") == "application/json", response.headers
        assert response.getheader("Location") == location, response.headers
        assert json.loads(data) == expected, (method, path, data, expected)


def startup_failure(exe, database, port_file, expected):
    result = subprocess.run([exe, database, port_file], capture_output=True, text=True, timeout=5)
    assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
    assert expected in result.stderr, result.stderr
    assert not port_file.exists(), port_file


def main(exe):
    with tempfile.TemporaryDirectory(prefix="akis-sqlite-") as tmp:
        directory = Path(tmp)
        database = directory / "items with spaces.sqlite"
        first = {"id": 1, "name": 'O\'Reilly "notes"; café — 東京'}
        second = {"id": 2, "name": "é" * 100}  # 200 bytes, not 200 characters.
        updated = {"id": 1, "name": "revision\nnext line 🐈"}
        missing = {"error": "not found"}
        invalid_name = {"error": "name must be a nonblank JSON string of at most 200 bytes without NUL"}
        invalid_id = {"error": "item id must be a positive integer"}
        invalid_bodies = [b'{', b'[]', b'{}', b'{"name":123}', b'{"name":" \\t"}',
                          b'{"name":"nul\\u0000byte"}', {"name": "é" * 101}]
        invalid_ids = ["0", "-1", "+1", "1x", "9223372036854775808"]

        with server(exe, directory, database.name, 1, 9 + len(invalid_bodies) + len(invalid_ids)) as port:
            expect(port, "GET", "/items", 200, [])
            for body in invalid_bodies:
                expect(port, "POST", "/items", 400, invalid_name, body)
            for item_id in invalid_ids:
                expect(port, "GET", f"/items/{item_id}", 400, invalid_id)
            expect(port, "POST", "/items", 201, first, {"name": first["name"]}, "/items/1")
            expect(port, "POST", "/items", 201, second, {"name": second["name"]}, "/items/2")
            expect(port, "GET", "/items", 200, [first, second])
            expect(port, "GET", "/items/1", 200, first)
            expect(port, "PUT", "/items/1", 400, invalid_name, {"name": False})
            expect(port, "PUT", "/items/1", 200, updated, {"name": updated["name"]})
            expect(port, "DELETE", "/items/2", 200, {"deleted": True})
            expect(port, "GET", "/items/2", 404, missing)

        with server(exe, directory, database, 2, 12) as port:
            expect(port, "GET", "/items", 200, [updated])
            expect(port, "GET", "/items/1", 200, updated)
            expect(port, "GET", "/items/2", 404, missing)
            expect(port, "GET", "/items/4294967297", 404, missing)  # Must not wrap to item 1.
            expect(port, "PUT", "/items/2", 404, missing, {"name": "still gone"})
            expect(port, "DELETE", "/items/2", 404, missing)
            with closing(sqlite3.connect(database)) as writer:
                writer.execute("BEGIN IMMEDIATE")
                expect(port, "POST", "/items", 500, {"error": "database unavailable"}, {"name": "busy"})
            third = {"id": 3, "name": "after restart"}
            expect(port, "POST", "/items", 201, third, {"name": third["name"]}, "/items/3")
            expect(port, "DELETE", "/items/3", 200, {"deleted": True})
            expect(port, "DELETE", "/items/1", 200, {"deleted": True})
            expect(port, "GET", "/items/1", 404, missing)
            expect(port, "GET", "/items", 200, [])

        port_file = directory / "failed-port"
        startup_failure(exe, directory / "missing-parent" / "items.sqlite", port_file, "SQLite open:")
        incompatible = directory / "incompatible.sqlite"
        with closing(sqlite3.connect(incompatible)) as connection:
            connection.execute("CREATE TABLE items (other TEXT)")
        startup_failure(exe, incompatible, port_file, "SQLite schema:")

    print("Akis SQLite CRUD, input rejection, backend errors and restart persistence passed")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
