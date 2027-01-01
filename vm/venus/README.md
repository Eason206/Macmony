# Experimental MateBook renderer

The Macmony PC profile can use an optional local Venus backend on Apple Silicon with macOS 26 or newer. It forwards guest Vulkan through VirtIO, virglrenderer and MoltenVK. This is mediated rendering, with a CPU copy of the presented image. It does not give the guest exclusive access to the GPU.

The tested host runtime was [Vee qemu-11.1.4-vee7](https://github.com/Benehiko/vee/releases/tag/qemu-11.1.4-vee7), Darwin ARM64 archive SHA-256 `316eee6b97b65fb95890b0772af814ea492c8c6305e5c1b8458cba38cba27082`. It lives outside the app in the Macmony Application Support directory under `runtimes/vee-11.1.4-7`. The bin, lib, libexec and share directories must stay together. See [upstream backend requirements](https://github.com/Benehiko/vee/blob/main/docs/venus-macos.md).

For local builds set `MACMONY_BUILD_VENUS=1`, `ANDROID_NDK_HOME` and `VULKAN_HEADERS` (the include directory of Khronos Vulkan-Headers containing vulkan/vulkan_ohos.h). The build uses the project's pinned iDroidmony checkout for the Vulkan front and blur shaders, with the guest source from the main build. Modifications and their build scripts are included under Resources/venus. See notices/README.md for guest licensing. No host QEMU download is performed by this option.

The original shared buffer path returns an empty memory type mask on this device. staging.inc uses host-visible coherent memory and copies rows to the native DMA buffer after queue completion. stream.inc sends the latest RGBX frame to the Mac via a private virtio serial port. Each frame starts with four little-endian UInt32 fields (magic 0x5852474d, width, height, byte count). No TCP listener is required.

Known limits include green video frames during boot, incomplete multi-plane format support, stalls on synchronous readback and a reproducible MoltenVK bindMetalResources crash on the login screen of a test profile. Do not use this experimental mode for important unsaved work. Choose MetalFX for normal use. A renderer error offers a user-confirmed restart in MetalFX mode.
