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
    print("Akis Kemal/Flask-style suite passed (routing, params, query, forms, JSON, cookies, middleware, static, traversal block, custom 404, streaming, WebSocket)");
}
EOF

"$nili" build "$tmp/client.nili" -o "$tmp/client"

AKIS_DEMO_KEY=local-demo-key NILI="$nili" timeout -k 1s 40s sh "$root/examples/run.sh" "$tmp/port" 35 "$tmp/public" "$tmp/site" &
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
