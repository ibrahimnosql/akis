#!/bin/sh
set -eu
nili=${1:-/home/ibrahim/opensource/nili/build/nili}
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# Keep imports relative to the sample and test file.
cp -R "$root/src" "$tmp/src"
cp "$root/examples/rest_api.nili" "$tmp/rest_api.nili"
cp "$root/tests/request_targets.nili" "$tmp/request_targets.nili"
"$nili" test "$tmp/request_targets.nili"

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
    headers: Vec[String] = Vec.new();

    h = http.get(f"{base}/health", &headers).unwrap();
    if h.status != 200 || h.body != "{\"status\":\"ok\"}" { panic(f"health failed: {h.status} {h.body}"); }

    c = http.post(f"{base}/items", &headers, "widget").unwrap();
    if c.status != 201 || !c.body.contains("\"id\":1") { panic(f"POST /items failed: {c.status} {c.body}"); }

    l = http.get(f"{base}/items", &headers).unwrap();
    if l.status != 200 || !l.body.contains("widget") { panic(f"GET /items failed: {l.status} {l.body}"); }

    g = http.get(f"{base}/items/1", &headers).unwrap();
    if g.status != 200 || !g.body.contains("widget") { panic(f"GET /items/1 failed: {g.status} {g.body}"); }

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
    print("Akis REST/CRUD, middleware, streaming and WebSocket tests passed");
}
EOF

"$nili" build "$tmp/rest_api.nili" -o "$tmp/server"
"$nili" build "$tmp/client.nili" -o "$tmp/client"

"$tmp/server" "$tmp/port" 10 &
spid=$!
trap 'kill "$spid" 2>/dev/null || true; rm -rf "$tmp"' EXIT

for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    test -s "$tmp/port" && break
    sleep 0.05
done
port=$(cat "$tmp/port")
timeout -k 1s 15s "$tmp/client" "$port"
wait "$spid"
