# Routing in Akis

Akis uses a segment-indexed router (`src/router.nili`) that buckets routes by their static first path segment:

- **Root routes** (`/`) live in `root_indices`.
- **Static-prefix routes** (`/items`, `/items/:id`, `/api/v1/ping`) are grouped into per-segment buckets.
- **Dynamic-prefix routes** (`/:tenant/dashboard`, `/*rest`) live in `dynamic_indices` and act as fallback candidates.

## Declarative Route Methods

```nili
app.get("/health", health);
app.head("/health", health);
app.post("/items", create_item);
app.put("/items/:id", update_item);
app.patch("/items/:id", patch_item);
app.delete("/items/:id", delete_item);
app.options("/items", options_item);
```

## Route Prefix Groups

```nili
app.set_prefix("/api/v1");
app.get("/ping", v1_ping);
app.get("/users/:id", v1_user);
app.clear_prefix();
```

## Dynamic Parameters & Wildcards

- `:name` captures a single decoded path segment (`ctx.param("name")`).
- Typed parameter constraints: `:id<int>` (ASCII digits), `:slug<alpha>` (alphanumeric + `-`/`_`), and `:id<uuid>` (36-char hex UUID format). Captured parameter names omit the `<type>` suffix.
- `*path` captures the remaining tail joined by `/` (`ctx.param("path")`).
- Duplicate parameter names in a single pattern are rejected.
- Path segments are decoded once; `%2F`, `%5C`, control characters, `.`, and `..` are rejected with `400 Bad Request`.

## Automatic HTTP Semantics (RFC 9110)

- **`HEAD` fallback**: A `HEAD` request matches `GET` routes automatically, preserves the exact `Content-Length` header, and omits the response body.
- **`405 Method Not Allowed`**: When a path matches one or more routes with different HTTP methods, Akis returns `405` with an RFC 9110 `Allow` header listing the valid methods (plus `HEAD` when `GET` exists, and `OPTIONS`).
- **`OPTIONS` preflight**: When no explicit `OPTIONS` handler is registered for a matching path, Akis returns `204 No Content` with the computed `Allow` header.
- **Route inspection**: Call `app.print_routes()` or `app.startup_banner(url)` to print the registered HTTP, stream, WebSocket, and static mount table.
