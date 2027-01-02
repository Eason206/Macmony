<div align="center">
  <img src="docs/icon.png" width="136" height="136" alt="Macmony 图标 / Macmony icon">
  <h1>Macmony</h1>
  <p>想在 Mac 上跑鸿蒙，就动手试了试。<br>I wanted to run HarmonyOS on a Mac, so I gave it a try.</p>
  <p>
    <a href="https://github.com/Eason206/Macmony/releases/tag/v1.2.1"><strong>下载 v1.2.1 · Download v1.2.1</strong></a> ·
    <a href="docs/DEVELOPMENT.md">自己编译 · Build from source</a> ·
    <a href="https://github.com/Eason206/Macmony/issues">提个 Issue · Report an issue</a>
  </p>
  <p><a href="#中文">中文</a> · <a href="#english">English</a></p>
</div>

---

## 中文

最开始是看到 [Droidmony](https://github.com/NarYuki/Droidmony) 能在安卓手机里跑鸿蒙。我就想，Mac 也是 ARM 啊，能不能也试一下？

后来发现，CPU 这关过了，显卡还在后面等着我。

第一次在 Mac 上看到 HarmonyOS 的开机动画，我以为这事差不多了。结果它就一直停在那儿。

后来终于看到了蓝色的小箭头。点一下，出来的是华为的「选择语言」。这个瞬间还挺开心的。

### 本地构建的显示选项

在 MateBook 的「虚拟机设置」中选「Vulkan → MetalFX · 流畅 · 实验性」，保存并重启。这个模式用虚拟 GPU 渲染，长边为 1280 像素，再由 Mac 放大。想保留更多细节可以选「Vulkan → Metal · 实验性」使用原生 2.5K。遇到花屏或驱动退出时，切回「MetalFX · 2.5K 超分」。后者由鸿蒙在 CPU 上渲染，Mac 负责放大和显示。

新建 MateBook 默认四核，已有虚拟机保留原设置。本地构建采用私有串口传帧，并为开发者选项提供一个未连接的虚拟 USB 端口。下方发布版的测试数据仅供参考。

### 1.2.1，图标终于不花了

修复了 MateBook 上部分图标、头像和缩略图的条纹。**用实验 GPU 模式不需要自己找 QEMU。** 下载上面的应用 ZIP，进入 MateBook 的虚拟机设置，选「Vulkan → Metal · 实验性」，保存并重启。这个模式要求 Apple Silicon 和 macOS 26 或更新版本，直接使用随包附带的 Vee QEMU 11.1.4，不依赖系统 PATH。

### 1.2，开机时那一屏绿条终于没了

我之前以为又是红蓝通道反了。后来把画面截在送进 Mac 之前，发现那会儿就已经是绿的了。现在开机时能看到原来的星点、圆环，还有最后的 HarmonyOS 标志。

下载包带了我在 M5 上用的 Vee QEMU 11.1.4、Vulkan 加载器和 KosmicKrisp。MateBook 的 Vulkan → Metal 模式支持原生 2.5K，仍然是实验选项。已有用户更新前请正常关机，退出应用再替换。想从终端直接打开已安装的 MateBook，可以在 Macmony 退出时运行 `open -a Macmony --args --boot-pc`。

### 图形驱动

[Issue #1](https://github.com/Eason206/Macmony/issues/1) 里有位朋友跟我用的是同款 MacBook Air。回头一看，上一版压根没把我本机的实验驱动打进去。这次把 Venus 和配套的 Vee 运行组件装进了下载包，并换成 UTM 的 Vulkan loader 与修补过的 KosmicKrisp 驱动，也改了触控板连续滚动的处理。

用 Apple Silicon 和 macOS 26 或更新版本，在 MateBook 的「虚拟机设置 → 显示清晰度」选择「Vulkan → Metal · 实验性」，保存后重启虚拟机。第一次会从应用内解压约 400 MB。它通过 Metal 转译 Vulkan，属于实验性的虚拟 GPU 加速。

**日常用建议先留在默认模式。** 在 M5 / macOS 27.4 的隔离测试里，Venus 已能以 2560×1610 进入桌面；一次 30 秒合成滚动样本测得 25.2 个画面变化/秒（p95 间隔 75.6 毫秒），同一测试下原生分辨率的软件路径为 6.27 个/秒（p95 445.3 毫秒）。GPU 路径日志仍有 VirtIO GPU 命令错误，也没有覆盖长时间运行及各应用；先别在里面处理未保存的重要内容。切换到实验模式后需重启虚拟机。细节和限制见[驱动说明](vm/venus/README.md)。

### 1.0，终于能把壁纸看清了

之前 MateBook 能开机，能看到密码框，偏偏打不进去字。等键盘能用了，又盯着一片黑的桌面查了好久。最后发现，锁屏和桌面用的是同一段 3 秒的视频。

这版让实体键盘在开机时就接入，去掉了全屏右上角的悬浮键盘。还改了几个会让天气、浏览器和主题闪退的图形初始化问题。老用户如果还在看黑色背景，可以试试[原厂动态壁纸修复工具](docs/WALLPAPER.md)。它需要手动运行一次。

> [!IMPORTANT]
> **v1.2.1** 电脑版默认使用 MetalFX 放大画面。想试原生 2.5K，可以在虚拟机设置里切换，重启后生效。这两种模式下鸿蒙内部使用 CPU 软件渲染，部分设备可能黑屏或卡住。应用尚未通过 Apple 公证。

### 怎么跑

准备一台 Apple Silicon Mac，系统版本至少 macOS 13。macOS 26 及以上可以用内置 QEMU；旧版系统请先运行 `brew install qemu`。可以直接下载 [Releases](https://github.com/Eason206/Macmony/releases) 里的 `Macmony-arm64.zip`，或按[这里](docs/DEVELOPMENT.md#构建和验证)自己编译。应用还没有 Apple 公证。

1. 打开 Macmony，左边选设备，点「下载并安装」。有匹配的华为完整更新包也可以直接选本地 ZIP。
2. 等它从华为下载固件。能暂停、续传，切换设备也不影响进度。第一次开机还会从 iDroidmony 的 GitHub 发布页取大约 81 MB 的运行组件。
3. 看到欢迎页，点下面的蓝色按钮。默认离线，虚拟机要联网的话先在齿轮里打开，再重新启动。

### 目前试了这两台

| 设备 | HarmonyOS | 下载大小 | 实测进度 |
| --- | --- | ---: | --- |
| Pura 70 Pro+ · HBN-AL10 | 7.0.0.107 | 7.05 GB | 首次设置、激活跳过、进入桌面（软件渲染较慢） |
| MateBook Pro · HAD-W24 | 7.0.0.105 | 11.96 GB | 完整系统实验性启动，部分情况可能无法显示 |

手机记得留至少 19 GB，电脑留 34 GB。原来的「恢复工具」还在，只想试 Shell 的话不用下完整包。要进正常系统，点上面的「启动 HarmonyOS」。

### 操作

手机旁边有音量、电源、Home、后台、上一页和设置。Home 模拟从屏幕下方向上滑，后台会多停一下。首次设置期间部分手势可能被系统拦住。银色边框可以在左下角关掉。

电脑里点击画面就能把键盘焦点交给虚拟机，右上角可以切换全屏。macOS 保留的快捷键不一定传得进去。鼠标目前模拟触摸，声音还没有接到 Mac 上。

如果卡住了，可以到「设备文件」里找对应设备的 `harmony.log`，带上 Mac 芯片、系统版本和最后几行日志去 [Issues](https://github.com/Eason206/Macmony/issues) 找我。记得先遮掉个人信息。

### 谢谢

[Droidmony](https://github.com/NarYuki/Droidmony) 让我有了这个想法，恢复 Shell 也用到了它的运行时。[HarmonyMac](https://github.com/0x535a/HarmonyMac) 给了我用 Linux 内核启动鸿蒙用户态的思路。手机真正亮起来还得感谢 [iDroidmony](https://github.com/ZONGRUICHD-Rd/iDroidmony)，这里使用了它的 Linux 客体、软件渲染和驱动组件。Mac 上的启动器、设备管理和输入显示由 Macmony 实现。其他依赖和修改记录见[第三方说明](notices/README.md)。

这是个人实验项目，和华为没有隶属关系。请只使用你有权使用的固件。

---

## English

It started when I saw [Droidmony](https://github.com/NarYuki/Droidmony) running HarmonyOS inside an Android phone. I thought: a Mac is ARM too, so why not try it here?

Then I found out that getting past the CPU was only the beginning — the GPU was still waiting for me.

The first time I saw the HarmonyOS boot animation on my Mac, I thought I was almost done. Then it just sat there.

Eventually I saw the little blue arrow. I clicked it, and Huawei's "Choose your language" screen appeared. That moment made me pretty happy.

### Display options in source builds

On MateBook, select **Vulkan → MetalFX · Smooth · Experimental** and restart for a 1280-pixel long edge with virtual GPU rendering and host upscaling. **Vulkan → Metal** keeps the native 2.5K resolution. For a software-rendered fallback, choose **MetalFX · 2.5K upscaling**. New PC profiles use four cores. Existing preferences are preserved. The release measurements below refer to earlier builds.

### New in 1.2.1

Fixed striped icons, avatars and thumbnails on MateBook. The app ZIP includes Vee QEMU 11.1.4. On Apple Silicon with macOS 26 or newer, select **Vulkan → Metal** in MateBook settings and restart. This mode launches the bundled runtime directly, even if another QEMU is on your PATH.

### New in 1.2

The MateBook Vulkan → Metal path now converts native video buffers before presenting them. This fixes the green stripes reproduced during the boot animation on an M5. GPU translation remains experimental. Stop your VM and quit the old app before upgrading. Use `open -a Macmony --args --boot-pc` to open an installed MateBook from the terminal when the launcher is closed.

### Graphics

The Apple Silicon download now includes the experimental Venus driver and the matching Vee runtime. Trackpad scrolling now follows continuous gestures. On macOS 26 or later, choose **Vulkan → Metal** in MateBook VM display settings, save and restart the VM. The first experimental launch extracts around 400 MB locally.

On an M5 / macOS 27.4 test machine, Venus reached the HarmonyOS desktop at 2560×1610. One 30-second synthetic scrolling sample showed 25.2 changed visible frames per second (75.6 ms p95 interval), versus 6.27 fps (445.3 ms p95) with the native-resolution software path under the same harness. The backend still logs VirtIO GPU command errors, and sustained stability and app compatibility are unverified. Keep important unsaved work out of this experimental mode. [Technical notes](vm/venus/README.md)

### What changed in 1.0

The MateBook now registers its keyboard at boot. The floating keyboard button is gone, and the graphics fixes address startup crashes in Weather, Browser and Themes. If the lock screen and desktop are both black, try the [optional wallpaper converter](docs/WALLPAPER.md). It runs locally and requires a separate step.

> [!IMPORTANT]
> **v1.2.1** uses MetalFX upscaling by default on the PC profile. You can select native 2.5K in VM settings and restart. Both of those modes use CPU rendering in HarmonyOS. Black screens and freezes can still occur. The app is not notarized by Apple.

### How to run

You need an Apple Silicon Mac running macOS 13 or later. The bundled Vee QEMU 11.1.4 works on macOS 26 and later. On older versions, install QEMU with `brew install qemu`. Download `Macmony-arm64.zip` from [Releases](https://github.com/Eason206/Macmony/releases), or follow [these instructions](docs/DEVELOPMENT.md) to build it yourself. The app is not notarized by Apple.

1. Open Macmony, pick a device on the left, and click "Download and Install" (下载并安装). If you already have a matching full Huawei update package, you can choose the local ZIP instead.
2. Let it download the firmware from Huawei. Downloads can be paused and resumed, and switching devices does not interrupt them. The first boot also downloads about 81 MB of runtime components from iDroidmony's GitHub releases.
3. When the welcome screen appears, click the blue button below it. The VM is offline by default; to let it connect to the internet, turn networking on in the gear menu and restart it.

### The two devices tested so far

| Device | HarmonyOS | Download size | What works so far |
| --- | --- | ---: | --- |
| Pura 70 Pro+ · HBN-AL10 | 7.0.0.107 | 7.05 GB | First-time setup, activation skip, home screen (slow with software rendering) |
| MateBook Pro · HAD-W24 | 7.0.0.105 | 11.96 GB | Full system boots experimentally; may not display correctly in some cases |

Keep at least 19 GB free for the phone and 34 GB for the PC. The old "Recovery Tool" is still there, so you do not need the full package if you only want to try the shell. To boot the normal system, click "Start HarmonyOS" (启动 HarmonyOS).

### Controls

Next to the phone screen are volume, power, Home, recent apps, back, and settings buttons. Home simulates a swipe up from the bottom of the screen, and recent apps pauses a little longer. Some gestures may be intercepted by the system during first-time setup. You can hide the silver bezel from the bottom-left corner.

On the PC image, click the screen to give keyboard focus to the VM; use the top-right corner to toggle full screen. Some macOS shortcuts may not be passed through. The mouse currently emulates touch, and audio is not connected to the Mac yet.

If the VM gets stuck, open "Device Files" (设备文件) and find that device's `harmony.log`. Report it on [Issues](https://github.com/Eason206/Macmony/issues) with your Mac chip, macOS version, and the last few log lines. Please redact your personal information first.

### Thanks

[Droidmony](https://github.com/NarYuki/Droidmony) gave me the initial idea, and its runtime is also used for the recovery shell. [HarmonyMac](https://github.com/0x535a/HarmonyMac) showed me how to boot the HarmonyOS user space with a Linux kernel. Getting the phone to actually light up would not have happened without [iDroidmony](https://github.com/ZONGRUICHD-Rd/iDroidmony); Macmony uses its Linux guest, software rendering, and driver components. The Mac launcher, device management, and input and display layers are implemented by Macmony. See [third-party notices](notices/README.md) for other dependencies and modifications.

This is a personal experiment and is not affiliated with Huawei. Please only use firmware you have the right to use.
