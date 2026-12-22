# Akis

**Akis** (*flow* in Turkish) is a Crystal **Kemal** / Python **Flask**-style native web framework written in [Nili](https://github.com/ibrahimnosql/nili). Zero external `curl`, zero C glue — built directly on `std.net`, `std.http`, `std.json`, and `std.text`.

## Quickstart

```nili
import src.akis;

func hello(ctx: &akis.Ctx) -> akis.Res {
    name = ctx.param("name").unwrap();
    return akis.json_res(200, "OK", f"{{\"hello\":\"{name}\"}}");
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
- **Dynamic params & wildcards**: `/hello/:name`, `/files/*path`
- **Before/After middleware pipeline**: `app.before(fn)` (short-circuit auth/guards), `app.after(fn)` (CORS, security headers, `X-Powered-By`)
- **Rich `Ctx`**: `param`, `query`, `header`, `cookie`, `form` (URL-decoded `+`/`%XX`), `body_str`, `json` (`std.json`)
- **Rich `Res`**: `ok`, `text`, `html`, `json_res`, `redirect`, `no_content`, `bad_request`, `unauthorized`, `forbidden`, `not_found`, `set_header`, `set_cookie`
- **Static files**: `app.static_dir("/static", "public")` with MIME detection and `..` / `\0` / `\` traversal blocking
- **Chunked streaming & WebSockets**: `app.stream(...)` and `app.ws(...)` (RFC 6455)
- **Custom 404 handler**: `app.on_not_found(fn)`

## Test

```sh
sh tests/test_akis.sh /path/to/nili/build/nili
```
