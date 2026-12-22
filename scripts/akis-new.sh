#!/bin/sh
set -eu
if [ "$#" -ne 1 ] || [ -z "$1" ]; then
    echo "usage: sh scripts/akis-new.sh <target-dir>" >&2
    exit 1
fi

dest=$1
root=$(cd "$(dirname "$0")/.." && pwd)
name=$(basename -- "$dest")
health_literal=$(python3 -c '
import json
import sys

payload = json.dumps({"status": "ok", "app": sys.argv[1]}, separators=(",", ":"))
print(json.dumps(payload))
' "$name")

mkdir -p -- "$(dirname -- "$dest")"
mkdir -- "$dest"
mkdir -- "$dest/public"
cp -R -- "$root/src" "$dest/src"

cat > "$dest/main.nili" <<EOF
import std.json;
import src.akis;
import src.workers;

func health(ctx: &akis.Ctx) -> akis.Res {
    return akis.json_res(200, "OK", $health_literal);
}

func hello(ctx: &akis.Ctx) -> akis.Res {
    who = ctx.param("name").unwrap_or(String.from("world"));
    return akis.json_res(200, "OK", f"{{\"hello\":{json.quote(&who)}}}");
}

func main() {
    mut app = akis.new();
    app.after(akis.mw_security_headers);
    app.after(akis.mw_request_id);
    app.after(akis.mw_gzip);
    app.get("/health", health);
    app.get("/hello/:name", hello);
    if arg_count() > 1 {
        workers.serve(&app, "127.0.0.1", u16(0), 4, arg(1), 0).unwrap();
    } else {
        workers.serve(&app, "127.0.0.1", u16(8080), 4, "", 0).unwrap();
    }
}
EOF

cat > "$dest/Makefile" <<'EOF'
NILI ?= nili

.PHONY: build run clean

build:
	mkdir -p build
	"$(NILI)" build main.nili -o build/app -O3

run: build
	./build/app

clean:
	rm -rf build
EOF

cat > "$dest/README.md" <<EOF
# $name

Generated with Akis.

\`\`\`sh
make run
\`\`\`
EOF

echo "Created Akis project at $dest"
