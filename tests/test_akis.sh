#!/bin/sh
set -eu
nili=${1:-${NILI:-nili}}
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

cp -R "$root/src" "$tmp/src"
cp "$root/tests/request_targets.nili" "$tmp/request_targets.nili"
"$nili" test "$tmp/request_targets.nili"
python3 "$root/tests/static_files.py" prepare "$tmp"

cat > "$tmp/client.nili" <<'EOF'
import std.http;
import std.text;

func to_bytes(s: str) -> Vec[u8] {
    mut out: Vec[u8] = Vec.new();
    for b in s.bytes() { out.push(b); }
    return out;
}

func main() {
    port = u16(parse_int(arg(1)).unwrap());
    base = f"http://127.0.0.1:{port}";
    empty_h: Vec[String] = Vec.new();

    // 1. Declarative route + JSON
    r1 = http.get(f"{base}/health", &empty_h).unwrap();
    if r1.status != 200 || !r1.body.contains("\"framework\":\"akis\"") { panic(f"health failed: {r1.status} {r1.body}"); }

    // 2. Dynamic :param + ?query
    r2 = http.get(f"{base}/hello/ibrahim?lang=tr", &empty_h).unwrap();
    if r2.status != 200 || !r2.body.contains("merhaba ibrahim") { panic(f"hello failed: {r2.status} {r2.body}"); }

    // 3. URL-encoded form parsing (+ and %21)
    mut fh: Vec[String] = Vec.new();
    fh.push(String.from("Content-Type: application/x-www-form-urlencoded"));
    r3 = http.post(f"{base}/form", &fh, "msg=hello+akis%21").unwrap();
    if r3.status != 200 || !r3.body.contains("hello akis!") { panic(f"form failed: {r3.status} {r3.body}"); }

    // 4. JSON body parsing via std.json
    mut jh: Vec[String] = Vec.new();
    jh.push(String.from("Content-Type: application/json"));
    r4 = http.post(f"{base}/json", &jh, "{\"name\":\"kemal\"}").unwrap();
    if r4.status != 200 || !r4.body.contains("kemal") { panic(f"json failed: {r4.status} {r4.body}"); }

    // 5. Cookie parsing
    mut ch: Vec[String] = Vec.new();
    ch.push(String.from("Cookie: theme=dark; sid=abc99"));
    r5 = http.get(f"{base}/cookie", &ch).unwrap();
    if r5.status != 200 || !r5.body.contains("abc99") { panic(f"cookie failed: {r5.status} {r5.body}"); }

    // 6. before() middleware guard: 401 without key, 200 with key
    r6 = http.get(f"{base}/admin/secret", &empty_h).unwrap();
    if r6.status != 401 { panic(f"expected 401 without key, got {r6.status}"); }
    mut ah: Vec[String] = Vec.new();
    ah.push(String.from("X-API-Key: local-demo-key"));
    r7 = http.get(f"{base}/admin/secret", &ah).unwrap();
    if r7.status != 200 || !r7.body.contains("granted") { panic(f"admin failed: {r7.status} {r7.body}"); }

    // 7. Static files + path traversal rejection
    r8 = http.get(f"{base}/static/index.html", &empty_h).unwrap();
    if r8.status != 200 || !r8.body.contains("Hello from Akis static") { panic(f"static failed: {r8.status} {r8.body}"); }
    r9 = http.get(f"{base}/static/../secret", &empty_h).unwrap();
    if r9.status != 400 { panic(f"expected 400 for an invalid target, got {r9.status}"); }

    // 8. Custom 404 handler
    r10 = http.get(f"{base}/missing", &empty_h).unwrap();
    if r10.status != 404 || !r10.body.contains("/missing") { panic(f"custom 404 failed: {r10.status} {r10.body}"); }

    // 9. Chunked streaming
    r11 = http.get(f"{base}/stream", &empty_h).unwrap();
    if r11.status != 200 || r11.body != "akis-kemal-stream" { panic(f"stream failed: {r11.status} {r11.body}"); }

    // 10. WebSocket
    using ws = http.ws_connect("127.0.0.1", port, "/ws", i32(2000)).unwrap() {
        payload = to_bytes("selam");
        http.ws_send(&ws, http.WsOpcode.Text, &payload, true, i32(2000)).unwrap();
        reply = http.ws_recv(&ws, i32(2000)).unwrap();
        if text.from_bytes(&reply.payload).unwrap() != "akis:selam" { panic("WS echo mismatch"); }
        empty: Vec[u8] = Vec.new();
        http.ws_send(&ws, http.WsOpcode.Close, &empty, true, i32(2000)).unwrap();
        close = http.ws_recv(&ws, i32(2000)).unwrap();
        match close.opcode {
            http.WsOpcode.Close => {}
            _ => { panic("expected WS Close"); }
        }
    }
    // 11. Route prefix group (/api/v1/ping)
    r12 = http.get(f"{base}/api/v1/ping", &empty_h).unwrap();
    if r12.status != 200 || !r12.body.contains("\"pong\":true") { panic(f"group route failed: {r12.status} {r12.body}"); }

    // 12. Multipart file upload
    mp_body = "--B123\r\nContent-Disposition: form-data; name=\"file\"; filename=\"note.txt\"\r\nContent-Type: text/plain\r\n\r\nhello-upload\r\n--B123--\r\n";
    mut mph: Vec[String] = Vec.new();
    mph.push(String.from("Content-Type: multipart/form-data; boundary=B123"));
    r13 = http.post(f"{base}/upload", &mph, mp_body).unwrap();
    if r13.status != 200 || !r13.body.contains("note.txt") || !r13.body.contains("12") { panic(f"upload failed: {r13.status} {r13.body}"); }

    // 13. Fixed-window rate limiter (2 allowed, 3rd returns 429)
    rl1 = http.get(f"{base}/limited", &empty_h).unwrap();
    rl2 = http.get(f"{base}/limited", &empty_h).unwrap();
    rl3 = http.get(f"{base}/limited", &empty_h).unwrap();
    if rl1.status != 200 || rl2.status != 200 || rl3.status != 429 {
        panic(f"rate limit failed: {rl1.status} {rl2.status} {rl3.status}");
    }

    print("Akis Kemal/Flask-style suite passed (routing, groups, params, query, forms, multipart, JSON, cookies, middleware, rate limit, static, traversal block, custom 404, streaming, WebSocket)");
}
EOF

"$nili" build "$tmp/client.nili" -o "$tmp/client"

AKIS_DEMO_KEY=local-demo-key NILI="$nili" timeout -k 1s 40s sh "$root/examples/run.sh" "$tmp/port" 55 "$tmp/public" "$tmp/site" &
spid=$!
trap 'kill "$spid" 2>/dev/null || true; rm -rf "$tmp"' EXIT

tries=0
while [ ! -s "$tmp/port" ] && [ "$tries" -lt 100 ]; do
    sleep 0.05
    tries=$((tries + 1))
done
test -s "$tmp/port" || { echo 'Akis did not publish a listening port' >&2; exit 1; }
port=$(cat "$tmp/port")
timeout -k 1s 15s "$tmp/client" "$port"
python3 "$root/tests/http_pipeline.py" "$port"
python3 "$root/tests/static_files.py" check "$port"
wait "$spid"

# 14. HTTP/1.1 Keep-Alive (3 sequential requests over ONE TCP socket).
AKIS_DEMO_KEY=local-demo-key NILI="$nili" timeout -k 1s 20s sh "$root/examples/run.sh" "$tmp/kaport" 3 "$tmp/public" "$tmp/site" &
kpid=$!
tries=0
while [ ! -s "$tmp/kaport" ] && [ "$tries" -lt 100 ]; do sleep 0.05; tries=$((tries + 1)); done
kaport=$(cat "$tmp/kaport")
python3 - "$kaport" <<'PY'
import socket, sys
port = int(sys.argv[1])
with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
    for i in range(3):
        conn = "close" if i == 2 else "keep-alive"
        req = f"GET /health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: {conn}\r\n\r\n".encode()
        s.sendall(req)
        data = b""
        while b"\r\n\r\n" not in data:
            data += s.recv(4096)
        head, rest = data.split(b"\r\n\r\n", 1)
        assert b"200 OK" in head, head
        cl = 0
        for line in head.decode().split("\r\n"):
            if line.lower().startswith("content-length:"):
                cl = int(line.split(":", 1)[1].strip())
        while len(rest) < cl:
            rest += s.recv(4096)
        assert b"\"framework\":\"akis\"" in rest[:cl], rest
print("Akis HTTP/1.1 Keep-Alive (3 reqs / 1 socket) passed")
PY
wait "$kpid"

# 15. Native HTTPS server test (listen_tls_n + verified CA client).
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$tmp/key.pem" -out "$tmp/cert.pem" \
    -days 1 -subj "/CN=127.0.0.1" -addext "subjectAltName=IP:127.0.0.1,DNS:localhost" >/dev/null 2>&1
cat > "$tmp/tls_client.nili" <<'EOF'
import std.http;
func main() {
    port = u16(parse_int(arg(1)).unwrap());
    ca = arg(2);
    h: Vec[String] = Vec.new();
    r = http.request_with_ca("GET", f"https://127.0.0.1:{port}/health", &h, "", ca, i32(3000)).unwrap();
    if r.status != 200 || !r.body.contains("\"framework\":\"akis\"") {
        panic(f"HTTPS health failed: {r.status} {r.body}");
    }
    print("Akis native HTTPS server test passed");
}
EOF
"$nili" build "$tmp/tls_client.nili" -o "$tmp/tls_client"
AKIS_DEMO_KEY=local-demo-key NILI="$nili" timeout -k 1s 20s sh "$root/examples/run.sh" "$tmp/tport" 1 "$tmp/public" "$tmp/cert.pem" "$tmp/key.pem" &
tpid=$!
tries=0
while [ ! -s "$tmp/tport" ] && [ "$tries" -lt 100 ]; do sleep 0.05; tries=$((tries + 1)); done
tport=$(cat "$tmp/tport")
timeout -k 1s 10s "$tmp/tls_client" "$tport" "$tmp/cert.pem"
wait "$tpid"
