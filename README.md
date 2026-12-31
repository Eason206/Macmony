<div align="center">
  <img src="docs/icon.png" width="136" height="136" alt="Macmony 图标">
  <h1>Macmony</h1>
  <p>想在 Mac 上跑鸿蒙，就动手试了试。</p>
  <p>
    <a href="https://github.com/Eason206/Macmony/releases/tag/v0.7.0"><strong>下载 · v0.7.0</strong></a> ·
    <a href="docs/DEVELOPMENT.md">自己编译</a> ·
    <a href="https://github.com/Eason206/Macmony/issues">提个 Issue</a>
  </p>
</div>

最开始是看到 [Droidmony](https://github.com/NarYuki/Droidmony) 能在安卓手机里跑鸿蒙。我就想，Mac 也是 ARM 啊，能不能也试一下？

后来发现，CPU 这关过了，显卡还在后面等着我。

第一次在 Mac 上看到 HarmonyOS 的开机动画，我以为这事差不多了。结果它就一直停在那儿。

后来终于看到了橙色的小箭头。点一下，出来的是华为的「选择语言」。这个瞬间还挺开心的。

> [!IMPORTANT]
> 当前为 v0.7.0。之前发的 v0.5.0 只能看系统恢复的第一帧。手机端已修复首次设置和激活跳过等问题；GPU 加速还没有做，软件渲染会慢一些。MateBook Pro 仍是实验性的，可能无法显示。应用没有 Apple 公证。界面跟随系统语言，支持简体中文、繁體中文、English、日本語、한국어，其他语言回退英文。

## 怎么跑

准备一台 Apple Silicon Mac，系统版本至少 macOS 13。安装 QEMU（`brew install qemu`）。可以直接下载 [Releases](https://github.com/Eason206/Macmony/releases) 里的 `Macmony-arm64.zip`，或按[这里](docs/DEVELOPMENT.md#构建和验证)自己编译。应用还没有 Apple 公证。

1. 打开 Macmony，左边选设备，点「下载并安装」。有匹配的华为完整更新包也可以直接选本地 ZIP。
2. 等它从华为下载固件。能暂停、续传，切换设备也不影响进度。第一次开机还会从 iDroidmony 的 GitHub 发布页取大约 81 MB 的运行组件。
3. 看到欢迎页，点下面的橙色按钮。默认离线，虚拟机要联网的话先在齿轮里打开，再重新启动。

## 目前试了这两台

| 设备 | HarmonyOS | 下载大小 | 实测进度 |
| --- | --- | ---: | --- |
| Pura 70 Pro+ · HBN-AL10 | 7.0.0.107 | 7.05 GB | 首次设置、激活跳过、进入桌面（软件渲染较慢） |
| MateBook Pro · HAD-W24 | 7.0.0.105 | 11.96 GB | 完整系统实验性启动，部分情况可能无法显示 |

手机记得留至少 19 GB，电脑留 34 GB。原来的「恢复工具」还在，只想试 Shell 的话不用下完整包。要进正常系统，点上面的「启动 HarmonyOS」。

## 操作

手机旁边有音量、电源、Home、后台、上一页和设置。Home 模拟从屏幕下方向上滑，后台会多停一下。首次设置期间部分手势可能被系统拦住。银色边框可以在左下角关掉。

电脑里点击画面就能把键盘焦点交给虚拟机，右上角可以切换全屏。macOS 保留的快捷键不一定传得进去。鼠标目前模拟触摸，声音还没有接到 Mac 上。

如果卡住了，可以到「设备文件」里找对应设备的 `harmony.log`，带上 Mac 芯片、系统版本和最后几行日志去 [Issues](https://github.com/Eason206/Macmony/issues) 找我。记得先遮掉个人信息。

## 谢谢

[Droidmony](https://github.com/NarYuki/Droidmony) 让我有了这个想法，恢复 Shell 也用到了它的运行时。[HarmonyMac](https://github.com/0x535a/HarmonyMac) 给了我用 Linux 内核启动鸿蒙用户态的思路。手机真正亮起来还得感谢 [iDroidmony](https://github.com/ZONGRUICHD-Rd/iDroidmony)，这里使用了它的 Linux 客体、软件渲染和驱动组件。Mac 上的启动器、设备管理和输入显示由 Macmony 实现。其他依赖和修改记录见[第三方说明](notices/README.md)。

这是个人实验项目，和华为没有隶属关系。请只使用你有权使用的固件。
