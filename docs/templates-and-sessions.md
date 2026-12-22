# Templates & Signed Cookie Sessions

## HTML Template Engine (`src/template.nili`)

`src/template.nili` provides a zero-dependency server-side renderer:

- `{{key}}` — auto-escaped HTML (`&`, `<`, `>`, `"`, `'`) to mitigate XSS.
- `{{{key}}}` — raw HTML output (used for trusted layout slots like `{{{content}}}`).
- `{% if key %}...{% else %}...{% endif %}` — conditional blocks driven by `set_bool` or non-empty/non-`"0"`/non-`"false"` string values.
- `template.render_layout(layout, body, &ctx)` — renders `body`, injects it as `{{{content}}}`, and renders `layout`.

```nili
mut ctx = template.new_ctx();
ctx.set("title", "Dashboard");
ctx.set("user", "ibrahim");
ctx.set_bool("logged_in", true);

html = template.render_layout(
    "<html><title>{{title}}</title><body>{{{content}}}</body></html>",
    "{% if logged_in %}<h1>Hello {{user}}</h1>{% else %}<h1>Guest</h1>{% endif %}",
    &ctx,
);
```

## Signed Cookie Sessions (`src/session.nili`)

`src/session.nili` implements pure-Nili **SHA-256** and **HMAC-SHA256** with constant-time signature comparison:

- `session.sha256_hex(input)` — FIPS 180-4 SHA-256 hex digest.
- `session.hmac_sha256_hex(key, message)` — RFC 2104 HMAC-SHA256 hex digest.
- `session.sign_value(payload, secret)` — returns `<payload>.<hmac_hex>`.
- `session.verify_value(signed, secret)` — splits on the final `.` and verifies in constant time (`Option[String]`).
- `session.build_cookie(name, value, max_age_sec, http_only, secure, same_site)` — emits hardened `Set-Cookie` headers.

See [`examples/ssr_blog.nili`](../examples/ssr_blog.nili) for a complete end-to-end SSR app combining templates, HMAC cookies, static CSS, forms, and JSON APIs.
