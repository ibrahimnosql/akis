NILI ?= /home/ibrahim/opensource/nili/build/nili

.PHONY: test bench examples clean

test:
	sh tests/test_akis.sh $(NILI)

bench:
	sh tests/bench_akis.sh $(NILI)

examples:
	@echo "Building examples into build/..."
	@mkdir -p build
	@tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	cp -R src "$$tmp/src"; \
	cp examples/rest_api.nili "$$tmp/rest_api.nili"; \
	cp examples/ssr_blog.nili "$$tmp/ssr_blog.nili"; \
	cp examples/realtime_sse.nili "$$tmp/realtime_sse.nili"; \
	cp examples/bench_server.nili "$$tmp/bench_server.nili"; \
	$(NILI) build "$$tmp/rest_api.nili" -o build/rest_api -O3; \
	$(NILI) build "$$tmp/ssr_blog.nili" -o build/ssr_blog -O3; \
	$(NILI) build "$$tmp/realtime_sse.nili" -o build/realtime_sse -O3; \
	$(NILI) build "$$tmp/bench_server.nili" -o build/bench_server -O3

clean:
	rm -rf build
