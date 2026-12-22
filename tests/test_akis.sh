#!/bin/sh
set -eu
nili=${1:-${NILI:-nili}}
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# Keep imports relative to the sample and test file.
cp -R "$root/src" "$tmp/src"
cp "$root/tests/request_targets.nili" "$tmp/request_targets.nili"
"$nili" test "$tmp/request_targets.nili"

cat > "$tmp/client.nili" <<'EOF'
import std.http;
import std.json;
import std.net;
import std.text;

func to_bytes(s: str) -> Vec[u8] {
    mut out: Vec[u8] = Vec.new();
    for b in s.bytes() { out.push(b); }
    return out;
}

func raw_request(port: u16, raw: str) -> String {
    using stream = net.tcp_connect_timeout("127.0.0.1", port, i32(2000)).unwrap() {
        request = to_bytes(raw);
        stream.write_all(&request, i32(2000)).unwrap();
        mut wire: Vec[u8] = Vec.new();
        mut chunk = stream.read_timeout(1024, i32(2000)).unwrap();
        while len(chunk) > 0 {
            for byte in chunk { wire.push(byte); }
            chunk = stream.read_timeout(1024, i32(2000)).unwrap();
        }
        return text.from_bytes(&wire).unwrap();
    }
}

func main() {
    port = u16(parse_int(arg(1)).unwrap());
    base = f"http://127.0.0.1:{port}";
    headers: Vec[String] = Vec.new();

    rejected = raw_request(port, "GET\r\n\r\n");
    if !rejected.starts_with("HTTP/1.1 400 ") || !rejected.contains("{\"error\":\"invalid request\"}") {
        panic("malformed request did not receive a JSON 400");
    }
    using abandoned = net.tcp_connect_timeout("127.0.0.1", port, i32(2000)).unwrap() {}

    h = http.get(f"{base}/health", &headers).unwrap();
    if h.status != 200 || h.body != "{\"status\":\"ok\"}" { panic(f"health failed: {h.status} {h.body}"); }

    middleware = raw_request(port, "GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n");
    if !middleware.contains("\r\nX-Powered-By: Akis\r\n") || !middleware.contains("\r\nX-Request-Method: GET\r\n") {
        panic("middleware headers did not reach the client");
    }

    label = "widget \"quoted\" with \\ and a newline\n";
    c = http.post(f"{base}/items", &headers, label).unwrap();
    created = json.parse(c.body).unwrap();
    if c.status != 201 || json.int_at(&created, "id").unwrap() != 1 || json.text_at(&created, "name").unwrap() != label {
        panic(f"POST /items failed: {c.status} {c.body}");
    }

    l = http.get(f"{base}/items", &headers).unwrap();
    listed = json.parse(l.body).unwrap();
    if l.status != 200 || json.text_at(&listed, "0.name").unwrap() != label { panic(f"GET /items failed: {l.status} {l.body}"); }

    g = http.get(f"{base}/items/1", &headers).unwrap();
    got = json.parse(g.body).unwrap();
    if g.status != 200 || json.text_at(&got, "name").unwrap() != label { panic(f"GET /items/1 failed: {g.status} {g.body}"); }

    encoded = http.get(f"{base}/items/%31?ref=%26", &headers).unwrap();
    if encoded.status != 200 || encoded.body != g.body { panic("encoded path did not reach the same item"); }

    invalid = http.get(f"{base}/items/1?q=%GG", &headers).unwrap();
    if invalid.status != 400 { panic("malformed query did not get 400"); }

    d = http.request("DELETE", f"{base}/items/1", &headers, "").unwrap();
    if d.status != 200 || !d.body.contains("true") { panic(f"DELETE /items/1 failed: {d.status} {d.body}"); }

    m = http.get(f"{base}/items/1", &headers).unwrap();
    if m.status != 404 { panic(f"expected 404 after delete, got {m.status}"); }

    s = http.get(f"{base}/stream", &headers).unwrap();
    if s.status != 200 || s.body != "akis-stream-ok" { panic(f"GET /stream failed: {s.status} {s.body}"); }

    using ws = http.ws_connect("127.0.0.1", port, "/ws", i32(2000)).unwrap() {
        payload = to_bytes("selam");
        http.ws_send(&ws, http.WsOpcode.Ping, &payload, true, i32(2000)).unwrap();
        pong = http.ws_recv(&ws, i32(2000)).unwrap();
        if pong.opcode != http.WsOpcode.Pong || text.from_bytes(&pong.payload).unwrap() != "selam" {
            panic("WS Ping did not receive a matching Pong");
        }
        http.ws_send(&ws, http.WsOpcode.Text, &payload, true, i32(2000)).unwrap();
        reply = http.ws_recv(&ws, i32(2000)).unwrap();
        if text.from_bytes(&reply.payload).unwrap() != "akis:selam" {
            panic("WS echo mismatch");
        }
        empty: Vec[u8] = Vec.new();
        http.ws_send(&ws, http.WsOpcode.Close, &empty, true, i32(2000)).unwrap();
        close = http.ws_recv(&ws, i32(2000)).unwrap();
        match close.opcode {
            http.WsOpcode.Close => {}
            _ => { panic("expected WS Close"); }
        }
    }
    using abandoned_ws = http.ws_connect("127.0.0.1", port, "/ws", i32(2000)).unwrap() {}
    after = http.get(f"{base}/health", &headers).unwrap();
    if after.status != 200 { panic("server stopped after a connection error"); }
    print("Akis REST, middleware, streaming, WebSocket and connection recovery tests passed");
}
EOF

"$nili" build "$tmp/client.nili" -o "$tmp/client"

NILI="$nili" timeout -k 1s 30s sh "$root/examples/run.sh" "$tmp/port" 15 &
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
wait "$spid"
