PY = .venv/bin/python
.PHONY: demo test
demo: build/hello .venv/ready
	$(PY) macmony.py build/hello '你好，Macmony'

.venv/ready: requirements.txt
	python3 -m venv .venv
	$(PY) -m pip install -r requirements.txt
	touch $@

build/hello.o: hello.S
	mkdir -p build
	clang --target=aarch64-linux-ohos -c $< -o $@

build/hello: build/hello.o
	ld.lld -static $< -o $@

build/dynamic: build/hello.o
	ld.lld -pie --dynamic-linker /lib/ld-musl-aarch64.so.1 $< -o $@

ifeq ($(shell uname -s),Darwin)
build/phone-layout-test: App/PhoneLayout.swift Tests/PhoneLayoutTests.swift
	mkdir -p build
	swiftc $^ -o $@

.PHONY: bezel-test
bezel-test: build/phone-layout-test
	./build/phone-layout-test
build/venus-video-test: Tests/VenusVideo.cpp vm/venus/video.inc vm/venus/rows.inc vm/venus/extent.inc
	mkdir -p build
	$(CXX) -std=c++17 -O2 $< -o $@

.PHONY: video-test
video-test: build/venus-video-test
	./build/venus-video-test

build/fastscan-test: Tests/FastScanTest.cpp vm/guest/fastscan.inc
	mkdir -p build
	$(CXX) -std=c++20 -O2 -pthread $< -o $@

.PHONY: fastscan-test
fastscan-test: build/fastscan-test
	./build/fastscan-test

build/usbport-test: Tests/USBPortTest.cpp vm/guest/usbport.inc
	mkdir -p build
	$(CXX) -std=c++17 -O2 $< -o $@

.PHONY: usbport-test display-test
usbport-test: build/usbport-test
	./build/usbport-test

display-test:
	python3 Tests/test-display.py

test: bezel-test video-test fastscan-test usbport-test
endif

test: .venv/ready build/hello build/dynamic
	$(PY) -m unittest -v

build/root/lib/ld-musl-aarch64.so.1: build/hello.o
	mkdir -p build/root/lib
	ld.lld -shared -e _start $< -o $@

test: build/root/lib/ld-musl-aarch64.so.1

.PHONY: firmware-info
firmware-info:
	$(PY) firmware.py phone
	$(PY) firmware.py pc
firmware-info: .venv/ready

.PHONY: reference
reference: .venv/ready build/hello
	sh build-reference.sh
	$(PY) macmony.py --root build build/ref/unicorn/msh / /hello hello 'Macmony 经 Droidmony 加载成功'

.PHONY: recovery-test
recovery-test:
	@set -e; for device in phone pc; do \
	    result=$$(sh run.sh "$$device" /bin/sh -c 'echo Macmony-$$((6*7))'); \
	    test "$$result" = Macmony-42; echo "$$device $$result"; \
	done

.PHONY: app
app: reference
	$(PY) -m pip install pyinstaller==6.16.0
	sh App/pack.sh
	sh App/build.sh
