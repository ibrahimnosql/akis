# Akis

**Akis** (*flow* in Turkish) is a fast, minimal, native web framework written in [Nili](https://github.com/ibrahimnosql/nili). It runs directly on Nili's native `std.net`, `std.tls`, and `std.http` modules — no external `curl`, no C glue.

## Features

- Static, `:param`, and `*wildcard` route matching (`match_route`)
- Query-string parsing and typed request context (`Ctx`)
- Response builders (`text`, `json`, `not_found`, `with_header`)
- Middleware helpers (`apply_default_headers`)
- Chunked HTTP/1.1 streaming (`stream_start`, `stream_chunk`, `stream_end`)
- RFC 6455 WebSocket upgrade and frame helpers (`ws_upgrade`, `ws_send_text`, `ws_recv`)
- Graceful shutdown example (`examples/rest_api.nili`)

## Layout

```
src/akis.nili          # Core framework library
examples/rest_api.nili # REST/CRUD + middleware + streaming + WebSocket example
tests/test_akis.sh     # End-to-end loopback integration test suite
```

## Quick Test

```sh
sh tests/test_akis.sh /path/to/nili/build/nili
```
