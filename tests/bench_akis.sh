#!/bin/sh
set -eu
nili=${1:-${NILI:-nili}}
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

cp -R "$root/src" "$tmp/src"
cp "$root/examples/bench_server.nili" "$tmp/bench_server.nili"
"$nili" build "$tmp/bench_server.nili" -o "$tmp/bench_server" -O3

run_bench() {
    workers=$1
    total_reqs=$2
    conns=$3
    path=$4
    pf="$tmp/port_${workers}"
    rm -f "$pf"
    "$tmp/bench_server" "$pf" "$workers" 0 >/dev/null 2>&1 &
    pid=$!
    tries=0
    while [ ! -s "$pf" ] && [ "$tries" -lt 100 ]; do sleep 0.05; tries=$((tries + 1)); done
    port=$(cat "$pf")
    python3 - "$port" "$workers" "$total_reqs" "$conns" "$path" <<'PY'
import socket, sys, threading, time
port, workers, total, conns, path = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
req = f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: keep-alive\r\n\r\n".encode()
latencies = []
lock = threading.Lock()
per_conn = total // conns

def worker(count):
    local = []
    done = 0
    while done < count:
        with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            leftover = b""
            while done < count:
                t0 = time.perf_counter()
                s.sendall(req)
                buf = leftover
                while b"\r\n\r\n" not in buf:
                    chunk = s.recv(4096)
                    if not chunk:
                        raise RuntimeError("eof")
                    buf += chunk
                head, rest = buf.split(b"\r\n\r\n", 1)
                cl = 0
                should_close = False
                for line in head.decode().split("\r\n"):
                    low = line.lower()
                    if low.startswith("content-length:"):
                        cl = int(low.split(":", 1)[1].strip())
                    elif low.startswith("connection:") and "close" in low:
                        should_close = True
                while len(rest) < cl:
                    chunk = s.recv(4096)
                    if not chunk:
                        raise RuntimeError("eof body")
                    rest += chunk
                leftover = rest[cl:]
                local.append((time.perf_counter() - t0) * 1000.0)
                done += 1
                if should_close:
                    break
    with lock:
        latencies.extend(local)

t_start = time.perf_counter()
threads = [threading.Thread(target=worker, args=(per_conn + (1 if i < total % conns else 0),)) for i in range(conns)]
for t in threads: t.start()
for t in threads: t.join()
elapsed = time.perf_counter() - t_start
latencies.sort()
def pct(p): return latencies[min(len(latencies)-1, int(len(latencies) * p))]
rps = len(latencies) / elapsed
print(f"Akis ({workers} workers, {conns} conns, {path}): {len(latencies)} reqs in {elapsed*1000:.1f} ms | {rps:,.0f} req/s | p50={pct(0.50):.2f}ms p95={pct(0.95):.2f}ms p99={pct(0.99):.2f}ms")
PY
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
}

run_bench 1 4000 4 /ping
run_bench 4 4000 8 /ping
run_bench 4 4000 8 /users/42
