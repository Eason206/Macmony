# 第三方代码和素材

这里列出 Macmony v0.5.0 使用的主要组件。各项许可只适用于对应的代码和资源。

- [Droidmony](https://github.com/NarYuki/Droidmony/tree/8cfea2bbe1c7e734a45596714e7a24f1494798f9) 的运行时使用 [AGPL-3.0](Droidmony-AGPL-3.0.txt)。Macmony 的 build-reference.sh 为 Unicorn 环境修改了 main.cc 的系统调用处理方式，改由模拟器截获调用。应用内 Contents/Resources/Source 提供原版运行时、修改后的 main-unicorn.cc、构建脚本及许可。固件机型和华为下载地址参考同一版本的 Firmware.kt。
- [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/tree/2.1.4) 为恢复命令提供 ARM64 指令模拟。[COPYING](Unicorn-COPYING) · [COPYING.LGPL2](Unicorn-COPYING.LGPL2) · [COPYING_GLIB](Unicorn-COPYING_GLIB)。发布页提供同版本上游源码包，运行应用不需要另行下载它。
- [pyelftools 0.32](https://github.com/eliben/pyelftools/tree/v0.32) 用于解析 ELF，见[许可](pyelftools.txt)。[PyInstaller 6.16.0](https://github.com/pyinstaller/pyinstaller/tree/v6.16.0) 用于打包，见[许可及引导程序例外](PyInstaller.txt)。Python 许可随应用放在 Contents/Resources/Notices。
- [OpenHarmony AccessToken](https://github.com/openharmony/kernel_linux_5.10/tree/2d4c72dffe4a20fe9e3892713ce10b659a78981a/drivers/accesstokenid) 的驱动仅由内核构建脚本按需获取。来源和修改见 vm/fetch-driver.sh、vm/kernel.sh 和 vm/binder.sh。内核和驱动源码不随应用二进制分发。
- [HarmonyMac](https://github.com/0x535a/HarmonyMac) 提供架构参考。QEMU、dtc 和 e2fsprogs 使用本机安装的版本。
- 图标、机型照片与银色边框由项目作者提供。设备及系统相关商标归各自权利人所有。仓库和应用不含 HarmonyOS 固件。
