# Macmony

Apple Silicon 上的 HarmonyOS 启动实验。macOS 启动器使用 SwiftUI，系统启动实验通过 QEMU 和 Hypervisor.framework 运行 Linux ARM64 内核。恢复 Shell 使用独立的 Unicorn 用户态运行时。

**当前版本无法完成设备激活。** 恢复预览展示固件内的 updater 在虚拟机中自己生成的首帧。它是静态的，尚不响应界面中的按键或触摸。这个页面与正常启动时的首次设置向导不同。请勿将预览当作完整系统支持。

## 使用

应用最低部署目标为 macOS 13，当前只在开发用 Apple Silicon Mac 上测试。运行时的设备根目录为 `~/Library/Application Support/Macmony`。每个机型在 devices 下分别保留下载和分区。仓库与应用包不包含华为固件、Linux 内核或用户数据。

1. 在侧栏选择 MateBook Pro 或 Pura 70 Pro+。「恢复工具」中的「在线准备」只下载取得恢复镜像所需的部分。「打开 Shell」可执行原版 Shell 单条命令，例如 `echo $((6*7))`。每条命令单独创建进程。
2. 「预览恢复画面」需要本机安装 QEMU 与 dtc，并在设备根目录的 kernel 目录放入可信的兼容 Linux 内核 Image。手机预览嵌入 Macmony，可开关银色手机边框。电脑预览在独立 QEMU 窗口显示。首次出现画面可能需要十几秒。
3. 完整系统实验使用「下载并安装」或更多菜单里的本地 ZIP。只接受指定型号和版本。Pura 70 Pro+ 7.0.0.107 的完整包约 7.05 GB，MateBook Pro 7.0.0.105 约 11.96 GB。分别预留 19 和 34 GB。通过 HTTPS 分段下载，支持断点续传，逐分区核对包内 SHA-256，不验证发行者签名。只使用已获授权且可信的文件。
4. 完整系统启动使用只读的 system、vendor、chip_prod、sys_prod 和 cust 分区。首次启动需安装 Homebrew 的 e2fsprogs。每台设备单独使用 4 GiB 稀疏 ext4 数据盘 userdata.img。停止虚拟机相当于断电，下次启动可能需要日志恢复。诊断输出保存在各设备目录下的 boot.log。启动器全屏和键盘映射测试只作用于启动器，系统输入服务尚未接通。

## 构建和验证

需要 Git、Xcode（推荐 26 以上以编译 Icon Composer 资源）、Python 3.11、ld.lld 和 Android NDK。设置 ANDROID_NDK_HOME 指向 NDK 根目录。NDK 用于交叉编译一个独立的 Linux DRM 辅助程序。无需在目标机安装 Android 模拟器。若 Xcode 不支持 .icon，则使用相同设计预编译的 icns。

```sh
make test
make app
open build/Macmony.app
```

分发包位于 `build/Macmony-arm64.zip`。本地使用临时签名，未做 Developer ID 签名或 Apple 公证。GitHub Actions 尝试构建开发包，不会自动发布 Release。发布前请检查所有依赖的许可、对应源码及分发条件。

### 内核要求

本机验证使用面向 QEMU virt 的 Linux 6.12.52，4 KiB 页、零加载偏移、未压缩 ARM64 Image，启用 initramfs、PL011、simpledrm、DRM fbdev、原生 Binder 设备（关闭 BinderFS）、OpenHarmony AccessToken、RAM 块设备、devtmpfs、PCI、virtio-blk、EROFS 和 ext4。如果 virtio PCI/块驱动是模块，在 Image 同目录提供匹配的 virtio_pci_legacy_dev.ko、virtio_pci_modern_dev.ko、virtio_pci.ko 和 virtio_blk.ko。不要使用真实手机分区或 Mac 的系统盘。内核仅作为虚拟机启动输入。

- linuxvm.py 配置无网络的虚拟机，使用 4 个虚拟 CPU、3 GiB 内存，不共享 Mac 目录。仅恢复实验在虚拟机内使用开发用 permissive 策略。主机安全设置不变。
- vm/scanout.S 经 QEMU fw_cfg 选择 RAMFB，向未改动的 Linux Image 转交启动参数。虚拟设备树为 simpledrm 预留 8 MiB。vm/modeset.c 在恢复环境中校验并展示本次启动生成的 BMP 首帧。没有内置鸿蒙画面。
- vm/stage.c 在完整系统实验中装入匹配的 virtio 模块，挂载只读系统分区与单独的数据盘并执行原版 init。完整系统仍需要服务、设备驱动、图形合成和输入适配。
- prepare.py 和 volume.sh 为早期 CLI 提取实验保留。图形版的虚拟机直接使用分区，不需要创建 APFS 稀疏卷。

### 参考及来源

参考 [HarmonyMac 的架构说明](https://github.com/0x535a/HarmonyMac) 和 [Droidmony 的设计文档](https://github.com/NarYuki/Droidmony/blob/main/docs/how-it-works.md)。虚拟机引导与显示代码在本项目中独立实现。QEMU 接口参考 [fw_cfg 规范](https://www.qemu.org/docs/master/specs/fw_cfg.html) 和 [RAMFB 实现](https://github.com/qemu/qemu/blob/master/hw/display/ramfb.c)。

恢复 Shell 构建依赖 [Droidmony 固定版本](https://github.com/NarYuki/Droidmony/tree/8cfea2bbe1c7e734a45596714e7a24f1494798f9)，上游为 AGPL-3.0。build-reference.sh 下载上游或读取 DROIDMONY_SRC，在 build/ref 下构建原版 msh 和仅用于 Unicorn 的变体。修改版在模拟器层接收 SVC，避免依赖 Linux 的 seccomp。包内 Source 目录附上上游运行时源码、修改、脚本和许可。请勿在模拟器外运行此变体。Unicorn 后端不提供完整安全隔离。

App/Macmony.icon 和备用图标来自项目所有者提供的设计。

### 内核构建实验

`sh vm/fetch-driver.sh` 获取并校验 [OpenHarmony AccessToken 驱动](https://github.com/openharmony/kernel_linux_5.10/tree/2d4c72dffe4a20fe9e3892713ce10b659a78981a/drivers/accesstokenid) 的 GPL 源码。单独的 ARM64 Linux 构建环境中，`vm/kernel.sh` 接收干净的临时 Linux 6.12 源码树、输出目录和依赖目录三个绝对路径。依赖目录中除驱动文件外还需提供名为 base-config 的兼容内核配置。脚本对临时源码树添加任务字段和驱动，适配 6.12 原型要求，启用 Binder、DMA heap、virtio 与 simpledrm。请勿在有未提交改动的内核源码树中运行。此实验尚未提供通用的预编译内核，构建应用时不会自动构建内核。

下载器对每个设备单独加锁。速度由最近 12 秒的传输量估算，包括尚未完成写入的网络分段。续传时从最后一个完整分段开始。下载期间可切换到另一台设备，侧栏保留任务进度。设备照片和应用图标均由项目所有者提供。

手机使用 720×1620 的 RAMFB，经专用临时目录中的 Unix 套接字传给原生窗口，不开放 TCP 端口。App/Devices 下的透明设备素材仅用于界面和边框。vm/binder.sh 在内核中为每笔 Binder 事务记录发送者的真实 AccessToken 和进程号，原有的服务权限检查仍由鸿蒙处理。
