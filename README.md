# Akis

**Akis** (*flow* in Turkish) is a native web framework written in [Nili](https://github.com/ibrahimnosql/nili). Its Linux HTTP server uses Nili's `std.net` and `std.http`, without launching external processes to handle requests.

## Features

- Static, `:param`, and `*wildcard` route matching (`match_route`)
- UTF-8 percent decoding for path segments and query parameters, with a typed request context (`Ctx`)
- Response builders (`text`, `json`, `not_found`, `bad_request`) and `Res.set_header`
- Middleware helpers (`apply_default_headers`)
- Chunked HTTP/1.1 streaming (`stream_start`, `stream_chunk`, `stream_end`)
- RFC 6455 WebSocket upgrade and frame helpers (`ws_upgrade`, `ws_send_text`, `ws_recv`)
- `serve_one` owns each accepted connection and distinguishes listener, request and handler errors

## Layout

```
src/akis.nili          # Core framework library
examples/rest_api.nili # REST/CRUD + middleware + streaming + WebSocket example
tests/test_akis.sh     # End-to-end loopback integration test suite
```

Path matching accepts a single optional trailing slash. It rejects empty internal segments, dot segments, and encoded path separators rather than treating them as equivalent routes. Wildcards must be terminal. Query parsing decodes `%HH` and treats `+` as a space; path parameters keep literal `+`. `parse_query` and `make_ctx` return errors on malformed input. `Ctx.query` returns the first value for a repeated key.

## Run on Linux

```sh
NILI=/path/to/nili/build/nili sh examples/run.sh
sh tests/test_akis.sh /path/to/nili/build/nili
```

The sample binds `127.0.0.1` on an ephemeral port and prints the URL. It handles one connection at a time. Malformed requests get JSON `400`; a disconnect or handler error closes only that connection. The sample is for local development, not a hardened deployment.
