NILI ?= nili

.PHONY: test bench examples new clean

test:
	sh tests/test_akis.sh "$(NILI)"

bench:
	sh tests/bench_akis.sh "$(NILI)"

examples:
	@echo "Building examples into build/..."
	@mkdir -p build
	@set -eu; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	cp -R src "$$tmp/src"; \
	for example in rest_api ssr_blog realtime_sse bench_server sqlite_api production_api; do \
		cp "examples/$$example.nili" "$$tmp/$$example.nili"; \
		case "$$example" in sqlite_api) set -- -lsqlite3 -lssl -lcrypto ;; *) set -- ;; esac; \
		"$(NILI)" build "$$tmp/$$example.nili" -o "build/$$example" -O3 "$$@"; \
	done

export DIR
new:
	sh scripts/akis-new.sh "$$DIR"

clean:
	rm -rf build
