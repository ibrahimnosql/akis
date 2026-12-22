# Middleware, Auth & Realtime (SSE)

Akis runs a single validated middleware pipeline across HTTP, static, streaming, and WebSocket routes:

1. **`before` hooks** (`func(&Ctx) -> Option[Res]`): run after canonical path decoding and route parameter extraction. Returning `Some(res)` short-circuits the request and still flows through `after` hooks.
2. **Route handler / static mount / stream / WebSocket upgrade**.
3. **`after` hooks** (`func(&Ctx, &mut Res)`): decorate buffered responses, rejections, `404`s, and `405`s.

## Built-in Middlewares

| Middleware | Behavior |
| --- | --- |
| `akis.mw_cors` | Sets permissive CORS headers (`Origin`, `Methods`, `Headers`) |
| `akis.mw_security_headers` | Adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` |
| `akis.mw_powered_by` | Adds `X-Powered-By: Akis` and `X-Request-Method` |
| `akis.mw_request_id` | Adds a stateless `X-Request-Id` derived from timestamp + FNV-1a hash |
| `akis.mw_etag` | Computes weak FNV-1a `ETag` on `200 GET/HEAD` and returns `304 Not Modified` on `If-None-Match` hit |
| `akis.mw_gzip` | Negotiates gzip on `200 GET/HEAD` responses of at least 128 bytes. Honors `q=0`, uses gzip only when smaller, and advertises `Vary: Accept-Encoding` on both gzip and identity representations. |
| `akis.mw_logger` | Prints `[METHOD] /path -> status` |

## Bearer Tokens & Rate Limiting

```nili
if let Some(token) = akis.bearer_token(ctx) {
    // validate token
}

mut limiter = akis.rate_limiter(60, 1000); // 60 reqs / 1s fixed window
if !limiter.allow() {
    return akis.too_many_requests("rate limit exceeded"); // 429 + Retry-After: 1
}
```

## Server-Sent Events (SSE)

```nili
func events(conn: &http.Stream, ctx: &akis.Ctx) -> Result[int, String] {
    akis.sse_start(conn, i32(3000))?;
    akis.sse_event(conn, "tick", "{\"seq\":1}", i32(3000))?;
    return akis.stream_end(conn, i32(3000));
}
```

Import `std.http` for `http.Stream`. Register the same streaming handler with
`app.stream(...)` for HTTP or HTTPS. Chunked routes require HTTP/1.1 and close the
connection after the terminating chunk. They write their own headers; `before`
guards still run, and `after` hooks can decorate any buffered rejection.

For the realtime example, `build/realtime_sse PORT_FILE 0 CERT.pem KEY.pem`
serves `/events` over HTTPS on the port written to `PORT_FILE`.

## WebSocket over HTTP and HTTPS

Register a `func(&http.Stream, &akis.Ctx) -> Result[int, String]` with `app.ws`.
The same handler serves `ws://` on `app.listen` and `wss://` on
`app.listen_tls`. The `before` guard runs before the upgrade; configure it
to enforce any origin or authentication policy the application needs.
`akis.ws_recv` returns complete messages, answers Ping frames, and limits
incoming messages to 8 MiB. Use `akis.ws_send_text` for text or
`conn.ws_send(opcode, &payload, timeout_ms)` for binary and control frames.
When the handler receives Close, echo the payload with a Close frame and
return. The connection does not return to HTTP after an upgrade.

## Multi-Threaded Worker Pool (`src/workers.nili`)

`workers.serve(&app, host, port, workers, port_file, max_per_worker)` uses Nili's safe `std.thread.each`. The compiler statically proves at compile time that no route handler mutates shared global state across worker threads. Stateful single-process demos continue to use `app.listen(...)` / `app.listen_n(...)`.
