# Macmony

Apple Silicon 上的 HarmonyOS 启动实验。macOS 启动器使用 SwiftUI，系统启动实验通过 QEMU 和 Hypervisor.framework 运行 Linux ARM64 内核。恢复 Shell 使用独立的 Unicorn 用户态运行时。

## 使用华为固件

应用面向 macOS 13 以上的 Apple Silicon Mac。在侧栏选设备，点「下载并安装」。macOS 26 及以上的完整构建包含 Vee QEMU，旧系统需要先安装 Homebrew QEMU。有完整固件的可以在更多菜单选择本地 ZIP。只接受指定机型和版本。预留至少 19 GB（手机）或 34 GB（电脑）空间，应用数据增多后需要更多空间。

- 运行目录在 `~/Library/Application Support/Macmony`。每台设备单独保留下载和分区。应用通过 HTTPS 从华为下载更新包，支持断点续传。提取时核对分区表内的 SHA-256，不验证发行者签名。请只使用已获授权且来源可信的固件。
- 首次启动从 [iDroidmony v0.1.1 发布页](https://github.com/ZONGRUICHD-Rd/iDroidmony/releases/tag/v0.1.1) 获取约 81 MB 的包。校验包哈希后只提取 kernel、guest.erofs 和 data.sparse。每次启动重新核对三个文件的哈希。Macmony 不运行上游 iOS 应用。内核和固件均不在分发包里。
- `harmony_guest.py` 调用 QEMU 和 Hypervisor.framework。system、vendor、chip_prod、sys_prod、cust 和驱动盘只读，用户数据写入每台设备自己的 `compat-data.img`。它是标称 64 GiB 的稀疏文件，实际占用随写入增长。旧实验的 userdata.img 会保留。虚拟机默认离线，设置中可为具体设备开启用户态 NAT，重启后生效。没有共享 Mac 目录或转发入站端口。
- 启动时从应用内的客体程序创建临时 initramfs。Mac 端不提供证书服务，客体保留原有密钥初始化并直接走无证书分支，省去固定的 30 秒轮询和重复发送的开机视频。
- 手机默认两核，流畅模式为 480×1080，关闭后为 720×1620。MateBook 默认四核，保留已有设置。电脑按显示器比例生成画面，MetalFX 与 Vulkan → MetalFX 的长边为 1280，原生 2.5K 与 Vulkan → Metal 的长边为 2560。只有两个 Vulkan 档位启用 Venus 和 KosmicKrisp。
- 带 `fastscan` 标记的电脑客体通过私有 virtio 串口发送最新 RGBX 帧。Mac 直接读入共享 Metal 缓冲区。手机和旧软件渲染客体继续使用本地 RFB。输入与关机使用独立的私有串口。失焦时松开按键，鼠标模拟单指触摸，音频输出尚未接入。
- MateBook 设置中的 `PcUsbDebugSwitchController` 会读取首个 USB 端口的 `id`。启动程序根据固件驱动编号注册原有的 `usb_host`，在虚拟 sysfs 中提供空总线、断开状态与 `dual_role_pd/port0`。不连接实体 USB 设备，不开启 HDC，也不修改原厂 USB 库。
- 端口存在时，设置仍可能因 USB 系统服务（SA 4201）冷启动超时而闪退。MateBook 客体只在识别出单一的原厂 USB 服务配置且未指定回收策略时，才在临时覆盖层为它设置 `recycle-strategy` 为 `low-memory`。这样服务空闲后可以继续驻留，内存紧张时仍可回收。原有启动条件、权限与调试状态保持不变。参见 [USB 服务的空闲卸载](https://github.com/openharmony/usb_usb_manager/blob/master/services/native/src/usb_service.cpp) 和 [SAMGR 的回收策略](https://github.com/openharmony/systemabilitymgr_samgr/blob/master/services/samgr/native/source/schedule/system_ability_state_scheduler.cpp)。
- 首次启动时请等安装系统应用完成。日志在 `devices/phone/harmony.log` 或 `devices/pc/harmony.log`。启动标志、运行事件和首次设置是不同的检查点。测试需确认实际能点击切换页面。账号、条款和激活由用户自己处理。
- 「恢复工具」是单独的调试入口。「在线准备」只提取恢复环境。「打开 Shell」每次执行一条命令，例如 `echo $((6*7))`。「启动系统恢复」才需要另备 dtc 和 `kernel/Image`，使用 recovery.log。

## 构建和验证

需要 Git、Xcode（推荐 26 以上以编译 Icon Composer 资源）、Python 3.11、Homebrew 的 llvm、lld 和 Android NDK。设置 ANDROID_NDK_HOME 指向 NDK 根目录。NDK 提供 DRM 头文件和恢复环境的交叉编译工具。vm/guest/deps.py 在 build 目录按固定提交取得 iDroidmony 客体源码，校验 Alpine 的编译依赖，使用 Clang 生成静态 ARM64 启动程序。vm/guest/build-host.sh 和 desktop.inc 记录显示密度、PC 驱动映射等改动；保留上游在 `gen` 覆盖层写入 `sys_prod/etc/oobe/oobe_page.json` 的逻辑，按与 Droidmony 相同的页面键删除激活锁和恢复密钥页面，但不启用上游对 AppKit 的二进制改动。无需在目标机安装 Android 模拟器。若 Xcode 不支持 .icon，则使用相同设计预编译的 icns。

```sh
make test
make display-test  # 在有图形会话的 Mac 上额外验证 Metal、MetalFX 和帧传输
make app
open build/Macmony.app
```

`make test` 包括手机边框布局、视频转换、帧传输、USB 端口和 Python 测试。完整的 `make display-test` 会在临时目录编译 Swift，使用本地套接字和离屏纹理做读回校验。CPU 编码计时不代表整机帧率。

如果 Command Line Tools 缺少 SwiftUI 宏插件，可设置 `SDKROOT` 指向已安装的兼容 SDK（本机验证为 macOS 26.5）。Homebrew LLVM 的依赖版本不匹配时，可以将 `MACMONY_LLVM_BIN` 设置为 `$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/darwin-x86_64/bin`，并确保宿主构建用的 `ld.lld` 也可运行。可用 `make PY=/绝对路径/venv/bin/python test app` 指定已安装项目依赖的 Python 环境。

### MateBook 回归检查

在关闭虚拟机后用数据盘副本测试。先检查 `harmony.log` 中的驱动编号、`first picture`、`scanout ready` 和启动时间，再核对画面、打开和关闭菜单。Vulkan 模式应有 `kk: encoder render`，检查是否出现 `DIED on signal`。解锁后打开「设置 → 系统 → 开发者选项」，返回并分别等待 90 秒和 3 分钟再打开。确认页面可交互，设置进程没有重启，日志中没有新增的 `LoadSystemAbility SA:4201 timeout` 或 `PcUsbDebugSwitchController` 异常。无需打开 USB 调试。

分发包位于 `build/Macmony-arm64.zip`。本地使用临时签名，未做 Developer ID 签名或 Apple 公证。GitHub Actions 尝试构建开发包，不会自动发布 Release。发布前请检查所有依赖的许可、对应源码及分发条件。

### 首次设置的重启测试

使用已初始化的用户数据盘重启，等到出现欢迎按钮，点击进入语言选择。继续到地区选择后验证上一步，避免仅根据启动动画、背景或运行标志判断成功。测试账户激活前请由使用者自己确认协议。

手机首次设置中的激活异常页由客体启动程序在每次开机时写入的 `gen/sys_prod/etc/oobe/oobe_page.json` 跳过，只删除 `activation_lock`、`activation_lock_fail`、`recover_key`、`recovery_key_cloud` 四个页面，不替换原厂向导。用 `compat-data.img` 副本验证时，向导会从欢迎页经过语言、地区、快速启用、协议与声明、隐私、WLAN，继续到锁屏密码和华为账号登录，不再停留在「设备激活异常」。账号登录、服务条款和后续激活仍由使用者本人处理，未验证进入桌面。该文件位于临时 `gen` 层，每次开机重新生成。

在开发机上，手机向导加载资源时会反复产生 THREAD_BLOCK_6S，日志记录的实际检查间隔只有 30 ms。参考[框架的定时器实现](https://github.com/openharmony/ability_ability_runtime/blob/master/frameworks/native/appkit/dfr/watchdog.cpp)，参数以千分比表示。客体启动脚本将其设置为 3000，软件渲染下每 9 秒检查一次，并移除上游对单个应用的例外。该设置只影响虚拟机内的应用无响应检测。对开机向导或桌面应用都没有修改二进制文件。

### 仅用于恢复模式的内核要求

本机验证使用面向 QEMU virt 的 Linux 6.12.52，4 KiB 页、零加载偏移、未压缩 ARM64 Image，启用 initramfs、PL011、simpledrm、DRM fbdev、原生 Binder 设备（关闭 BinderFS）、OpenHarmony AccessToken、RAM 块设备、devtmpfs、PCI、virtio-blk、virtio-input、evdev、EROFS 和 ext4。如果 virtio PCI/块驱动是模块，在 Image 同目录提供匹配的 virtio_pci_legacy_dev.ko、virtio_pci_modern_dev.ko、virtio_pci.ko 和 virtio_blk.ko。不要使用真实手机分区或 Mac 的系统盘。内核仅作为虚拟机启动输入。

- linuxvm.py 配置无网络的虚拟机，使用 默认 4 个虚拟 CPU、4 GiB 内存，不共享 Mac 目录。仅恢复实验在虚拟机内使用开发用 permissive 策略。主机安全设置不变。
- vm/scanout.S 经 QEMU fw_cfg 选择 RAMFB，向未改动的 Linux Image 转交启动参数。虚拟设备树为 simpledrm 预留 8 MiB。恢复环境通过 vm/dispatch.S 启动原版 updater。vm/input.cpp 对接 HDI 输入接口，将不透明 ARGB 帧适配为 simpledrm 支持的 XRGB 并刷新显示。该适配只用于恢复环境。
- vm/stage.c 在完整系统实验中装入匹配的 virtio 模块，挂载只读系统分区与单独的数据盘并执行原版 init。完整系统仍需要服务、设备驱动、图形合成和输入适配。
- prepare.py 和 volume.sh 为早期 CLI 提取实验保留。图形版的虚拟机直接使用分区，不需要创建 APFS 稀疏卷。

### 参考及来源

参考 [HarmonyMac 的架构说明](https://github.com/0x535a/HarmonyMac) 和 [Droidmony 的设计文档](https://github.com/NarYuki/Droidmony/blob/main/docs/how-it-works.md)。正常启动使用 [iDroidmony 客体](https://github.com/ZONGRUICHD-Rd/iDroidmony/tree/v0.1.1/ios/guest)。Macmony 自行实现 macOS 的虚拟机管理、画面接收和输入处理。QEMU 接口参考 [fw_cfg 规范](https://www.qemu.org/docs/master/specs/fw_cfg.html) 和 [RAMFB 实现](https://github.com/qemu/qemu/blob/master/hw/display/ramfb.c)。

恢复 Shell 构建依赖 [Droidmony 固定版本](https://github.com/NarYuki/Droidmony/tree/8cfea2bbe1c7e734a45596714e7a24f1494798f9)，上游为 AGPL-3.0。build-reference.sh 下载上游或读取 DROIDMONY_SRC，在 build/ref 下构建原版 msh 和仅用于 Unicorn 的变体。修改版在模拟器层接收 SVC，避免依赖 Linux 的 seccomp。包内 Source 目录附上上游运行时源码、修改、脚本和许可。请勿在模拟器外运行此变体。Unicorn 后端不提供完整安全隔离。

App/Macmony.icon 和备用图标来自项目所有者提供的设计。

### 内核构建实验

`sh vm/fetch-driver.sh` 获取并校验 [OpenHarmony AccessToken 驱动](https://github.com/openharmony/kernel_linux_5.10/tree/2d4c72dffe4a20fe9e3892713ce10b659a78981a/drivers/accesstokenid) 的 GPL 源码。单独的 ARM64 Linux 构建环境中，`vm/kernel.sh` 接收干净的临时 Linux 6.12 源码树、输出目录和依赖目录三个绝对路径。依赖目录中除驱动文件外还需提供名为 base-config 的兼容内核配置。脚本对临时源码树添加任务字段和驱动，适配 6.12 原型要求，启用 Binder、DMA heap、virtio 与 simpledrm。请勿在有未提交改动的内核源码树中运行。此实验尚未提供通用的预编译内核，构建应用时不会自动构建内核。

下载器对每个设备单独加锁。速度由最近 12 秒的传输量估算，包括尚未完成写入的网络分段。续传时从最后一个完整分段开始。下载期间可切换到另一台设备，侧栏保留任务进度。设备照片和应用图标均由项目所有者提供。

手机恢复模式使用 720×1620 的 RAMFB，经专用临时目录中的 Unix 套接字传给原生窗口，不开放 TCP 端口。App/Devices 下的透明设备素材仅用于界面和边框。vm/binder.sh 在内核中为每笔 Binder 事务记录发送者的真实 AccessToken 和进程号，原有的服务权限检查仍由鸿蒙处理。
