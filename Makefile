NILI ?= /home/ibrahim/opensource/nili/build/nili

.PHONY: test clean

test:
	sh tests/test_akis.sh $(NILI)

clean:
	rm -rf build
