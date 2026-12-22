"""Exercise the built Akis production API example over Linux loopback."""
from collections import Counter
from contextlib import closing, contextmanager
import gzip
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time


REQUESTS = 17
TIMEOUT = 5
ARTIFACT = b"0123456789abcdefghijklmnopqrstuvwxyz-akis-range-demo\n"


@contextmanager
def server(exe):
    with tempfile.TemporaryDirectory(prefix="akis-production-api-") as tmp:
        port_file = Path(tmp) / "port"
        with subprocess.Popen([exe, port_file, str(REQUESTS)], cwd=tmp) as process:
            try:
                deadline = time.monotonic() + TIMEOUT
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise AssertionError(f"API exited before listening: {process.returncode}")
                    try:
                        port = port_file.read_text().strip()
                    except FileNotFoundError:
                        port = ""
                    if port:
                        break
                    time.sleep(0.01)
                else:
                    raise AssertionError("API did not publish its loopback port")

                yield int(port)
                status = process.wait(timeout=TIMEOUT)
                assert status == 0, f"API exited with status {status}"
            finally:
                if process.poll() is None:
                    process.kill()


def json_body(headers, body):
    assert headers.get_content_type() == "application/json", headers
    return json.loads(body)


def expect_validation(payload, fields):
    assert payload["error"] == "validation failed", payload
    assert {detail["field"] for detail in payload["details"]} == fields, payload


def expect_representation(headers, body, encoding=None):
    assert headers.get("Content-Encoding") == encoding, headers
    assert headers.get("Content-Length") == str(len(body)), headers
    vary = {token.strip().lower() for value in headers.get_all("Vary", [])
            for token in value.split(",")}
    assert "accept-encoding" in vary, headers


def check(port):
    requests = []

    def request(method, path, status, *, payload=None, headers=None):
        with closing(HTTPConnection("127.0.0.1", port, timeout=TIMEOUT)) as conn:
            # Omit Accept-Encoding unless requested explicitly; http.client normally adds identity.
            conn.putrequest(method, path, skip_accept_encoding=True)
            conn.putheader("Connection", "close")
            for name, value in (headers.items() if isinstance(headers, dict) else headers or ()):
                conn.putheader(name, value)
            body = None
            if payload is not None:
                body = json.dumps(payload).encode()
                conn.putheader("Content-Type", "application/json")
                conn.putheader("Content-Length", str(len(body)))
            conn.endheaders(body)
            with conn.getresponse() as response:
                assert response.status == status, (method, path, response.status, status)
                # HTTPResponse.read() hides any bytes sent after the headers of a HEAD response.
                data = response.fp.read(1) if method == "HEAD" else response.read()
                requests.append((method, path, response.status))
                return response.headers, data

    spec = json_body(*request("GET", "/openapi.json", 200))
    assert spec["openapi"] == "3.1.0", spec
    assert spec["info"]["title"] == "Akis Production API", spec["info"]
    operations = {
        "/health": ("get", "200"),
        "/auth/login": ("post", "200"),
        "/api/me": ("get", "200"),
        "/api/users": ("post", "201"),
        "/download": ("get", "206"),
        "/metrics": ("get", "200"),
        "/openapi.json": ("get", "200"),
    }
    for path, (method, status) in operations.items():
        responses = spec["paths"][path][method]["responses"]
        assert status in responses, (path, method, responses)

    plain_headers, plain_docs = request("GET", "/docs", 200)
    assert plain_headers.get_content_type() == "text/html", plain_headers
    assert b"Akis Production API" in plain_docs and b'href="/openapi.json"' in plain_docs
    expect_representation(plain_headers, plain_docs)

    invalid_login = {"username": "ab", "email": "not-an-email"}
    expect_validation(json_body(*request("POST", "/auth/login", 422, payload=invalid_login)),
                      {"username", "email"})
    missing = json_body(*request("GET", "/api/me", 401))
    assert "Bearer token" in missing["error"], missing

    # Functional roundtrip with the example's demo fixture, not a production auth check.
    login = {"username": "demo-user", "email": "demo@example.test"}
    issued = json_body(*request("POST", "/auth/login", 200, payload=login))
    assert issued["token_type"] == "Bearer" and isinstance(issued["token"], str) and issued["token"]
    claims = json_body(*request("GET", "/api/me", 200,
                                headers={"Authorization": f"Bearer {issued['token']}"}))
    assert claims == {"sub": login["username"], "role": "member"}, claims

    user = {"name": "Ada", "email": "ada@example.test", "age": 36, "role": "viewer"}
    created = json_body(*request("POST", "/api/users", 201, payload=user))
    assert created == user, created
    invalid_user = {"name": "A", "email": "invalid", "age": 12, "role": "other"}
    expect_validation(json_body(*request("POST", "/api/users", 422, payload=invalid_user)),
                      {"name", "email", "age", "role"})

    full, artifact = request("GET", "/download", 200)
    assert full.get("Accept-Ranges") == "bytes" and artifact == ARTIFACT
    partial, chunk = request("GET", "/download", 206, headers={"Range": "bytes=7-15"})
    assert partial.get("Content-Range") == f"bytes 7-15/{len(artifact)}", partial
    assert partial.get("Accept-Ranges") == "bytes", partial
    assert chunk == artifact[7:16], chunk
    unsatisfiable, _ = request("GET", "/download", 416, headers={"Range": f"bytes={len(artifact)}-"})
    assert unsatisfiable.get("Content-Range") == f"bytes */{len(artifact)}", unsatisfiable

    gzip_request = {"Accept-Encoding": "gzip"}
    gzip_headers, compressed = request("GET", "/docs", 200, headers=gzip_request)
    expect_representation(gzip_headers, compressed, "gzip")
    assert gzip.decompress(compressed) == plain_docs
    refused, identity = request("GET", "/docs", 200, headers=[
        ("Accept-Encoding", "*;q=0.5"), ("Accept-Encoding", "gzip;q=0"),
    ])
    expect_representation(refused, identity)
    assert identity == plain_docs

    for requested, get_headers in ((None, plain_headers), (gzip_request, gzip_headers)):
        head, body = request("HEAD", "/docs", 200, headers=requested)
        assert body == b"", "HEAD sent bytes after the headers"
        for name in ("Content-Type", "Content-Length", "Content-Encoding", "Vary"):
            assert head.get_all(name) == get_headers.get_all(name), (requested, name, head, get_headers)

    # A scrape sees prior traffic, including the previous scrape but not itself.
    for _ in range(2):
        status_counts = Counter(status // 100 for _, _, status in requests)
        route_counts = Counter((method, path) for method, path, _ in requests)
        expected = {"akis_http_requests_total": len(requests)}
        for group in range(2, 6):
            expected[f'akis_http_responses_total{{class="{group}xx"}}'] = status_counts[group]
        for (method, path), count in route_counts.items():
            expected[f'akis_http_route_hits_total{{method="{method}",path="{path}"}}'] = count

        _, metrics = request("GET", "/metrics", 200)
        actual = {}
        for line in metrics.decode().splitlines():
            if line.startswith(("akis_http_requests_total ", "akis_http_responses_total{",
                                "akis_http_route_hits_total{")):
                name, value = line.split()
                assert name not in actual, line
                actual[name] = int(value)
        assert actual == expected, (actual, expected)

    assert len(requests) == REQUESTS, len(requests)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} /absolute/built/production_api")
    with server(Path(sys.argv[1]).resolve(strict=True)) as port:
        check(port)
    print(f"Akis production API smoke passed ({REQUESTS} loopback requests)")
