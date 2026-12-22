# Akis

**Akis** (*flow* in Turkish) is a modular, Crystal **Kemal** / Python **Flask**-style native web framework written in [Nili](https://github.com/ibrahimnosql/nili). Zero external `curl`, zero C glue — built directly on `std.net`, `std.tls`, `std.http`, `std.json`, `std.thread`, and `std.text`.

![Akis Notes — Live SSR Dashboard](assets/akis-ssr-app.png)

## Highlights

- **Segment-indexed fast router** (`src/router.nili`): buckets routes by static first path segment with `:param`, `*wildcard`, automatic `HEAD` fallback (preserving exact `Content-Length`), RFC 9110 `405 Method Not Allowed` with `Allow`, and automatic `OPTIONS` `204` preflight.
- **HTML template engine** (`src/template.nili`): auto-escaped `{{key}}`, raw `{{{key}}}`, `{% if key %}...{% else %}...{% endif %}`, and layout composition (`render_layout`).
- **Signed cookie sessions** (`src/session.nili`): pure-Nili FIPS 180-4 **SHA-256** and **HMAC-SHA256** with constant-time signature verification and hardened `Set-Cookie` builder (`HttpOnly`, `Secure`, `SameSite`).
- **Production middleware & realtime** (`src/middleware.nili`): CORS, security headers, stateless `X-Request-Id`, weak FNV-1a `ETag` + `304 Not Modified`, Bearer token parsing, request logger, fixed-window rate limiting (`429`), chunked streaming, **Server-Sent Events (SSE)**, and **RFC 6455 WebSockets**.
- **Native HTTP/1.1 keep-alive & HTTPS**: sequential or pipelined requests, with a 64 KiB request head, an 8 MiB body and a five-second request deadline. `app.listen_tls` / `app.listen_tls_n` apply a separate five-second handshake deadline; a failed handshake closes only that peer.
- **Safe multi-threaded worker pool** (`src/workers.nili`): opt-in `workers.serve(...)` powered by `std.thread.each` — Nili's compiler statically proves route handlers do not share mutable global state across threads.
- **Confined static file serving** (`src/static_files.nili`): Linux `openat2` confines reads beneath the mount root without following symlinks (regular files up to 8 MiB, Linux 5.6+).
- **Multipart uploads**: `ctx.multipart()` returns field names, optional client filenames, content types and raw bytes. Incomplete forms are rejected, not returned partially. Up to 128 parts and 8 KiB of headers per part; the request body must begin with the opening boundary. Filenames and media types are client-provided metadata, not trusted paths or file validation.
- **Graceful shutdown (Linux)**: call `app.enable_graceful_shutdown()` before listening and before starting application threads. On `SIGINT` or `SIGTERM`, TCP, HTTPS and worker-pool servers stop taking new requests and let active handlers finish. HTTP reads and TLS handshakes keep their normal deadlines; Akis cannot interrupt a handler that does not return.

## Observed Local Benchmarks (Linux x86-64 loopback, `-O3`)

| Configuration | Requests | Total Time | Throughput | p50 | p95 | p99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Akis (`4 workers`, 8 conns, `/ping`)** | 4,000 | **97.1 ms** | **41,201 req/s** | 0.08 ms | 0.17 ms | 0.27 ms |
| **Akis (`4 workers`, 8 conns, `/users/42`)** | 4,000 | **97.1 ms** | **41,178 req/s** | 0.08 ms | 0.16 ms | 0.31 ms |
| **Akis (`1 worker`, 4 conns, `/ping`)** | 4,000 | 106.9 ms | 37,419 req/s | 0.02 ms | 0.03 ms | 0.10 ms |

*(Loopback HTTP/1.1 Keep-Alive benchmark via `make bench`.)*

![Akis Multi-Worker Benchmark](assets/akis-bench.png)

## Quickstart

```nili
import src.akis;
import src.workers;
import std.json;

func hello(ctx: &akis.Ctx) -> akis.Res {
    name = ctx.param("name").unwrap();
    return akis.json_res(200, "OK", f"{{\"hello\":{json.quote(name)}}}");
}

func main() {
    mut app = akis.new();
    app.after(akis.mw_cors);
    app.after(akis.mw_security_headers);
    app.after(akis.mw_etag);

    app.get("/hello/:name", hello);
    app.set_prefix("/api/v1");
    app.get("/ping", func(ctx: &akis.Ctx) -> akis.Res {
        return akis.json_res(200, "OK", "{\"pong\":true}");
    });
    app.clear_prefix();

    // Multi-threaded worker pool (stateless handlers):
    workers.serve(&app, "127.0.0.1", u16(8080), 4, "", 0).unwrap();
    // Or single-threaded / HTTPS:
    // app.listen("127.0.0.1", u16(8080)).unwrap();
    // app.listen_tls("127.0.0.1", u16(8443), "cert.pem", "key.pem").unwrap();
}
```

## Test Suite

![Akis Test Suite](assets/akis-terminal.png)

`make test` and `make examples` require the SQLite and OpenSSL link libraries (`libsqlite3-dev` and `libssl-dev` on Debian/Ubuntu). The compiler defaults to `nili` from `PATH`; override it with `NILI=/path/to/nili/build/nili`.

```sh
make test      # unit tests and Linux integration suite
make bench     # multi-worker HTTP/1.1 keep-alive throughput and latency
make examples  # compiles the example apps with -O3 into build/
```

## Architecture

```text
akis/
├── src/
│   ├── akis.nili          # App, Ctx, Res, middleware pipeline, Keep-Alive & HTTPS server
│   ├── router.nili        # Segment-indexed bucket router (HEAD, OPTIONS, 405 Allow)
│   ├── middleware.nili    # FNV-1a ETag/304, Request-Id, Bearer, logger, SSE helpers
│   ├── template.nili      # Auto-escaped HTML templates, conditionals, layout composition
│   ├── session.nili       # Pure-Nili SHA-256 + HMAC-SHA256 signed cookies
│   ├── static_files.nili  # Linux openat2-confined binary static file serving
│   ├── shutdown.nili      # Scoped Linux SIGINT/SIGTERM shutdown for listeners
│   └── workers.nili       # Safe multi-threaded worker pool (std.thread.each)
├── examples/
│   ├── rest_api.nili      # Full REST CRUD, groups, multipart, rate limit, WS, stream, TLS
│   ├── sqlite_api.nili    # Persistent SQLite REST CRUD, with bound parameters
│   ├── ssr_blog.nili      # Dark-mode SSR "Akis Notes" app (templates + HMAC cookies + CSS)
│   ├── realtime_sse.nili  # Server-Sent Events (/events) + WebSocket (/ws)
│   ├── bench_server.nili  # Stateless multi-worker benchmark server
│   └── public/style.css   # Dashboard stylesheet
├── docs/
│   ├── routing.md
│   ├── middleware.md
│   └── templates-and-sessions.md
├── tests/
│   ├── request_targets.nili
│   ├── test_modules.nili
│   ├── http_pipeline.py
│   ├── keep_alive.py
│   ├── multipart.py
│   ├── upload_echo.nili
│   ├── sqlite_api.py
│   ├── shutdown.py
│   ├── shutdown_server.nili
│   ├── static_files.py
│   ├── test_akis.sh
│   └── bench_akis.sh
└── assets/
    ├── akis-ssr-app.png
    ├── akis-bench.png
    └── akis-terminal.png
```

## Documentation & Examples

- [Routing Guide](docs/routing.md) — bucket indexing, `:param` / `*wildcard`, `HEAD`, `OPTIONS`, `405 Allow`
- [Middleware, Auth & Realtime](docs/middleware.md) — `ETag`, `Request-Id`, `Bearer`, rate limiting, SSE, worker pool
- [Templates & Signed Cookie Sessions](docs/templates-and-sessions.md) — SSR layouts, HTML escaping, HMAC-SHA256 cookies

| Example | Description |
| --- | --- |
| [`examples/rest_api.nili`](examples/rest_api.nili) | REST CRUD (`/items`), route groups (`/api/v1/ping`), multipart uploads, rate limiter, streaming, WebSocket, HTTPS |
| [`examples/ssr_blog.nili`](examples/ssr_blog.nili) | Full-stack SSR **Akis Notes** app with dark-mode UI, HMAC signed cookie login, HTML forms, and `/api/notes` |
| [`examples/realtime_sse.nili`](examples/realtime_sse.nili) | Live Server-Sent Events (`/events`) + WebSocket echo (`/ws`) |
| [`examples/bench_server.nili`](examples/bench_server.nili) | Stateless 4-worker server used by `make bench` |
| [`examples/sqlite_api.nili`](examples/sqlite_api.nili) | Persistent SQLite CRUD. Run `build/sqlite_api ./items.db` and use the loopback port printed at startup; restarting with the same database preserves `/items`. |

## License

[MIT](LICENSE)
