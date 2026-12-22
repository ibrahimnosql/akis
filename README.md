# Akis

**Akis** (*flow* in Turkish) is a Crystal **Kemal** / Python **Flask**-style native web framework written in [Nili](https://github.com/ibrahimnosql/nili). Zero external `curl`, zero C glue — built directly on `std.net`, `std.tls`, `std.http`, `std.json`, and `std.text`.

## Quickstart

```nili
import src.akis;
import std.json;

func hello(ctx: &akis.Ctx) -> akis.Res {
    name = ctx.param("name").unwrap();
    return akis.json_res(200, "OK", f"{{\"hello\":{json.quote(name)}}}");
}

func main() {
    mut app = akis.new();
    app.after(akis.mw_cors);
    app.after(akis.mw_security_headers);
    app.get("/hello/:name", hello);
    app.listen("127.0.0.1", u16(8080)).unwrap();
}
```

## Features

- **Declarative routing**: `app.get`, `app.post`, `app.put`, `app.patch`, `app.delete`, `app.options`, `app.route`
- **Route prefix groups**: `app.set_prefix("/api/v1")` / `app.clear_prefix()` to namespace related routes cleanly
- **Dynamic params & wildcards**: `/hello/:name`, `/files/*path`
- **Middleware**: `app.before(fn)` receives the canonical path and route params and can reject HTTP, static, streaming or WebSocket requests. `app.after(fn)` receives buffered responses, including rejections and custom 404s; streaming and upgrade handlers write their own headers.
- **Rate limiting**: `akis.rate_limiter(max_req, window_ms)` fixed-window limiter with `limiter.allow()` and `akis.too_many_requests(message)` (`429` + `Retry-After: 1`)
- **Rich `Ctx`**: `param`, `query`, `header`, `cookie`, `form` (URL-decoded `+`/`%XX`), `multipart()` (`multipart/form-data` file uploads returning `Result[Vec[FormPart], String]`), `body_str`, `json` (`std.json`)
- **Rich `Res`**: `ok`, `text`, `html`, `json_res`, `redirect`, `no_content`, `bad_request`, `unauthorized`, `forbidden`, `not_found`, `too_many_requests`, `set_header`, `set_cookie`
- **HTTP/1.1 Keep-Alive**: reuses TCP connections across sequential requests with `Connection: keep-alive` / `Connection: close` handling
- **Native HTTPS server**: `app.listen_tls(host, port, cert_file, key_file)` and `app.listen_tls_n(...)` built directly on `std.tls`
- **Static files**: `app.static_dir("/static", "public")`. The longest matching mount serves binary files and its root `index.html`. Linux `openat2` confines each open beneath the configured root without following symlinks. Only regular files up to 8 MiB are served; static mounts require Linux 5.6 or later.
- **Chunked streaming & WebSockets**: `app.stream(...)` and `app.ws(...)` (RFC 6455)
- **Custom 404 handler**: `app.on_not_found(fn)`

## Run and test on Linux

```sh
NILI=/path/to/nili/build/nili AKIS_DEMO_KEY=local-example-key sh examples/run.sh
make test
# or with a custom compiler path:
make test NILI=/path/to/nili/build/nili
# or directly:
sh tests/test_akis.sh /path/to/nili/build/nili
```

The demo binds loopback on an ephemeral port. `AKIS_DEMO_KEY` is required only for the demo's `/admin` routes; an unset or empty key denies access. The server decodes URL segments once, rejects malformed targets with `400`, supports HTTP/1.1 Keep-Alive across sequential requests on a connection, and handles one connection at a time. Failed reads, writes, stream handlers and WebSocket handlers only close their current connection.

The demo's `/items` resource supports `GET` (list) and `POST` (create); `/items/:id` supports `GET`, `PUT` and `DELETE`. Create and update accept a JSON `name` string (nonblank, at most 200 UTF-8 bytes). Creation returns `201` with a `Location` header. Items are in memory and disappear when the demo exits. It also demonstrates `/api/v1/ping` (route group), `POST /upload` (`multipart/form-data`), `GET /limited` (fixed-window rate limiting), and optional TLS serving via cert/key arguments (`listen_tls_n`).
