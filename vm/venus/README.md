# Experimental MateBook renderer

The Macmony PC profile can use an optional local Venus backend on Apple Silicon with macOS 26 or newer. It forwards guest Vulkan through VirtIO, virglrenderer and KosmicKrisp. This is mediated rendering, with a CPU copy of the presented image. It does not give the guest exclusive access to the GPU.

The Vulkan loader comes from UTM 5.0.9 and the ICD is the patched KosmicKrisp build published in FX Steam Launcher 1.15.2. `vm/venus/kk-bundle.sh` downloads both fixed-version archives, verifies their SHA-256, re-signs the standalone loader (the original framework signature is invalid after extraction), and stages the loader, ICD and license texts. `ensure_venus` installs them under `runtimes/vee-11.1.4-7/kk` and points `VK_DRIVER_FILES` at the generated ICD manifest. It replaces older loader installs.

The tested host runtime was [Vee qemu-11.1.4-vee7](https://github.com/Benehiko/vee/releases/tag/qemu-11.1.4-vee7), Darwin ARM64 archive SHA-256 `316eee6b97b65fb95890b0772af814ea492c8c6305e5c1b8458cba38cba27082`. Since v1.1.0 the release includes this unmodified archive. The first experimental boot verifies its SHA-256 and extracts it locally into the Macmony Application Support directory under `runtimes/vee-11.1.4-7`. The bin, lib, libexec and share directories must stay together. See [upstream backend requirements](https://github.com/Benehiko/vee/blob/main/docs/venus-macos.md).

Local builds include Venus by default. Set `MACMONY_BUILD_VENUS=0` to omit it. Set `ANDROID_NDK_HOME` for shader compilation. The Vulkan headers come from the pinned software graphics build unless overridden via `VULKAN_HEADERS`. The build uses the project's pinned iDroidmony checkout for the Vulkan front and blur shaders, with the guest source from the main build. Modifications and their build scripts are included under Resources/venus. See notices/README.md for guest licensing. The build caches the pinned host archive in build/venus. QEMU and third-party sources and build scripts are separate release assets. Licenses and patch information are inside the archive under share/licenses.

The original shared buffer path returns an empty memory type mask on this device. staging.inc uses host-visible coherent memory and copies rows to the native DMA buffer after queue completion. The current guest uses `fastscan.inc` to send the latest RGBX frame to the Mac via a private virtio serial port. Each frame starts with four little-endian UInt32 fields (magic 0x5852474d, width, height, byte count). No TCP listener is required. The older `stream.inc` is used only when rebuilding a legacy guest.

## Compatibility and latency

The native `venus` profile keeps a 2560-pixel long edge. The `venus-fx` profile renders at half the size along both axes and uses MetalFX when upscaling is supported. Both use the same virtual device and touch geometry. The firmware setting `persist.rosen.disableddgr.enabled=1` is intentional. Forcing DDGR on during the M2 test led to missing glyphs and a renderer crash even though KosmicKrisp was loaded.

On the 36-bit IPA M2 test host, a 2 GiB PCI window broke VirtIO enumeration, including block devices. The worker checks the Hypervisor.framework IPA limit and requests a 256 MiB window below 40 bits or if detection fails. This is a mapping window, separate from the Metal allocation budget.

KosmicKrisp can [skip draws during shader compilation](https://github.com/fxgl/steamac/blob/v1.15.2/host/kosmickrisp/patches/0106-kk-leave-draws-out-while-their-program-compiles.patch). The desktop may never repaint a skipped menu. The worker sets `MESA_KK_ASYNC_DRAWS=0` so the first draw waits. A new shader can briefly delay a frame.

Linear image offsets and pitches are cached after successful binding. CPU conversion uses ARM NEON for groups of eight pixels and scalar code for the tail. The shared Metal upload buffer is recycled only after the last GPU command and Swift view release it.

The bundled KosmicKrisp driver replaces the earlier MoltenVK path. The extracted UTM loader's stale framework signature had caused dyld to reject it; Vee then fell back to MoltenVK, where `virgl_render_server` repeatedly crashed in `bindMetalResources`. The loader is now re-signed and a stale runtime is upgraded. An isolated, signed-preview-app run on Apple M5 / macOS 27.4 selected KosmicKrisp (`Using "Apple M5"`), reached `state running`, and completed a 30-second synthetic scroll sample at 22.77 changed visible frames/s (p95 interval 79.0 ms); no worker signal-11 crash appeared during this run.

VirtIO GPU command errors 0x1200 / 0x1203 still occurred during that run. The sample confirms the loader-selection and crash-loop fix; it does not establish artifact-free rendering or broad workload stability. The separate earlier software-rendering comparison was 6.27 changed visible frames/s (p95 interval 445.3 ms), one generated-load run per mode.

The launch used a private Cocoa shim to keep QEMU's GL context without ordering its window on screen; the window probe saw no registered on-screen window during that run. The backend still reports repeated `virtio_gpu_virgl_process_cmd` errors (0x1200 / 0x1203) after the first picture, and the current sample does not establish artifact-free rendering, sustained stability, or compatibility with every HarmonyOS app. Keep unsaved work out of this experimental mode. Use MetalFX for normal use; a renderer error offers a user-confirmed restart in MetalFX mode.

## Native video in 1.2

On the M5, importing the native two-plane layout directly as a linear Metal-backed image produced green horizontal stripes. The bridge now advertises RGBA for these video imports and converts the decoder's NV12, NV21 and P010-family planes using the adapter's limited-range BT.709 coefficients. It respects the source stride and destination row pitch and refreshes recycled images on read transitions. The ordinary RGBX presentation path is unchanged. This CPU conversion adds work, and HDR tone mapping is not implemented.

Run `make video-test` on macOS to exercise padded rows, both chroma orders, 8/10-bit data and short buffers. The M5 boot test covered the stock animation at 2560 × 1610. It does not establish compatibility with every codec or application.
