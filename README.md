<div align="center">

# Akis

**Fast, native HTTP/HTTPS web framework for [Nili](https://github.com/ibrahimnosql/nili).**  
Clean routing, SSR templates, HMAC sessions, and HTTP/HTTPS streaming and WebSockets without a proxy or `curl` subprocess.

![Nili](https://img.shields.io/badge/language-Nili-38bdf8?style=flat-square)
![Platform](https://img.shields.io/badge/platform-Linux-1e293b?style=flat-square&logo=linux&logoColor=white)
![Throughput](https://img.shields.io/badge/throughput-41k%2B%20req%2Fs-34d399?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-818cf8?style=flat-square)

[Quickstart](#quickstart) · [Features](#features) · [Benchmarks](#benchmarks) · [Examples](#examples) · [Docs](#documentation)

</div>

<p align="center">
  <img src="assets/akis-ssr-app.png" alt="Akis Notes — Live SSR Dashboard" width="100%">
</p>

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
    app.after(akis.mw_security_headers);
    app.after(akis.mw_etag);

    app.get("/hello/:name", hello);
    app.set_prefix("/api/v1");
    app.get("/ping", func(ctx: &akis.Ctx) -> akis.Res {
        return akis.json_res(200, "OK", "{\"pong\":true}");
    });
    app.clear_prefix();

    workers.serve(&app, "127.0.0.1", u16(8080), 4, "", 0).unwrap();
}
```

For single-process apps with shared state, use `app.listen("127.0.0.1", u16(8080))` or native TLS via `app.listen_tls("127.0.0.1", u16(8443), "cert.pem", "key.pem")`.

## Features

| Subsystem | Module | What it does |
| --- | --- | --- |
| **Router** | `src/router.nili` | First-segment bucketed routing, `:param` & `*wildcard`, route groups, `HEAD` → `GET` fallback, `OPTIONS` `204` + `Allow`, RFC 9110 `405` |
| **Templates** | `src/template.nili` | Auto-escaped `{{var}}`, raw `{{{html}}}`, `{% if %}...{% else %}...{% endif %}`, layout composition |
| **Sessions** | `src/session.nili` | Pure-Nili SHA-256 & HMAC-SHA256 signed cookies with constant-time verify (`HttpOnly`, `Secure`, `SameSite`) |
| **Middleware & Realtime** | `src/middleware.nili` | CORS, security headers, stateless `X-Request-Id`, weak FNV-1a `ETag`/`304`, Bearer auth, rate limiter (`429`), chunked streaming, SSE, and WebSocket on HTTP and HTTPS listeners |
| **Worker Pool** | `src/workers.nili` | Safe multi-threaded `std.thread.each` server — Nili statically verifies handlers share no mutable globals |
| **Static Files** | `src/static_files.nili` | Linux `openat2`-confined binary serving without symlink traversal (up to 8 MiB, Linux 5.6+) |
| **Core Server** | `src/akis.nili` | HTTP/1.1 Keep-Alive, strict request limits, multipart uploads, forms, JSON, cookies, custom 404, native HTTPS |

## Benchmarks

Measured on Linux x86-64 loopback (`-O3`, HTTP/1.1 Keep-Alive via `make bench`):

| Configuration | Requests | Time | Throughput | p50 | p95 | p99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **4 workers · 8 conns · `/ping`** | 4,000 | **97.1 ms** | **41,201 req/s** | 0.08 ms | 0.17 ms | 0.27 ms |
| **4 workers · 8 conns · `/users/42`** | 4,000 | **97.1 ms** | **41,178 req/s** | 0.08 ms | 0.16 ms | 0.31 ms |
| **1 worker · 4 conns · `/ping`** | 4,000 | 106.9 ms | 37,419 req/s | 0.02 ms | 0.03 ms | 0.10 ms |

![Akis Multi-Worker Benchmark](assets/akis-bench.png)

## Running Tests & Building

```sh
make test      # unit tests + Linux integrations, including HTTPS streaming and WSS
make bench     # multi-worker Keep-Alive throughput & latency benchmark
make examples  # build the examples with -O3 into build/
```

Use a Nili compiler that provides `std.http.Stream` and its WebSocket methods.
Override it with `NILI=/path/to/nili/build/nili`. The test and example targets
need the system OpenSSL and SQLite link libraries.

![Akis Test Suite](assets/akis-terminal.png)

## Examples

| File | Description |
| --- | --- |
| [`examples/ssr_blog.nili`](examples/ssr_blog.nili) | **Akis Notes** — dark-mode SSR app with templates, HMAC cookie login, HTML forms, static CSS, and `/api/notes` |
| [`examples/rest_api.nili`](examples/rest_api.nili) | REST CRUD (`/items`), route groups (`/api/v1/ping`), multipart uploads, rate limiter, streaming, WebSocket, and HTTPS |
| [`examples/realtime_sse.nili`](examples/realtime_sse.nili) | Server-Sent Events (`/events`) and WebSocket echo (`/ws`) on either HTTP or HTTPS |
| [`examples/bench_server.nili`](examples/bench_server.nili) | Stateless 4-worker server used by `make bench` |

## Documentation

- [Routing Guide](docs/routing.md) — bucket indexing, `:param` / `*wildcard`, `HEAD`, `OPTIONS`, `405 Allow`
- [Middleware, Auth & Realtime](docs/middleware.md) — `ETag`, `Request-Id`, `Bearer`, rate limiting, SSE, worker pool
- [Templates & Signed Cookie Sessions](docs/templates-and-sessions.md) — SSR layouts, escaping, HMAC-SHA256 cookies

## Project Layout

```text
akis/
├── src/          akis, router, middleware, template, session, static_files, workers
├── examples/     ssr_blog, rest_api, realtime_sse, bench_server, public/style.css
├── docs/         routing.md, middleware.md, templates-and-sessions.md
├── tests/        request_targets, test_modules, http_pipeline, keep_alive, static_files, bench_akis
└── assets/       akis-ssr-app.png, akis-bench.png, akis-terminal.png
```

## License

[MIT](LICENSE)
