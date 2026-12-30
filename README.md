<div align="center">
  <img src="docs/icon.png" width="136" height="136" alt="Macmony 图标">
  <h1>Macmony</h1>
  <p>想在 Mac 上跑鸿蒙，就动手试了试。</p>
  <p>
    <a href="https://github.com/Eason206/Macmony/releases/tag/v0.5.0"><strong>下载 v0.5.0</strong></a> ·
    <a href="docs/DEVELOPMENT.md">自己编译</a> ·
    <a href="https://github.com/Eason206/Macmony/issues">提个 Issue</a>
  </p>
</div>

最开始是看到 [Droidmony](https://github.com/NarYuki/Droidmony) 能在安卓手机里跑鸿蒙。我就想，Mac 也是 ARM 啊，能不能也试一下？

后来发现，CPU 这关过了，显卡还在后面等着我。

现在手机固件已经能启动一批系统服务了，连开机向导的应用包都装上了。可惜点「尝试启动」，等到的还是黑屏。反倒是恢复模式先出了画面，我还给它套了个银色手机框。

> [!IMPORTANT]
> **还进不了首次设置和桌面。** 恢复预览是虚拟机里的鸿蒙自己画出来的第一帧，目前只能看，点不了。想试试的话，先别急着下十几个 G 的完整固件。

## 先玩一下

用的是 Apple Silicon 的 Mac 的话，可以去 [Releases](https://github.com/Eason206/Macmony/releases) 下载 `Macmony-arm64.zip`。目标系统是 macOS 13 或更新版本。这个包还没做 Apple 公证，打不开的话可以看看[本地构建步骤](docs/DEVELOPMENT.md#构建和验证)。

1. 解压打开 Macmony，左边随便选一台设备。
2. 在「恢复工具」里点 **在线准备**。这里只下载提取恢复环境需要的部分。
3. 点 **打开 Shell**，输入 `echo $((6*7))`，回车。

如果你看到了 `42`，就是固件里的 `/bin/sh` 算出来的。每条命令都会重新开一个进程，所以别奇怪为什么上次的 `cd` 没生效。

**预览画面和启动系统还要另外准备内核。** ZIP 里不带固件和内核。需要 QEMU、dtc 和适配过的 ARM64 Linux 内核，完整启动还要 e2fsprogs。具体放哪、要开什么选项，都写在[这里](docs/DEVELOPMENT.md#内核要求)了。

## 目前试了这两台

| 机型 | 固件 | 完整包 | 试到哪了 |
| --- | --- | ---: | --- |
| Pura 70 Pro+ | HarmonyOS 7.0.0.107 | 7.05 GB | 恢复首帧、Shell、完整固件启动测试 |
| MateBook Pro | HarmonyOS 7.0.0.105 | 11.96 GB | 恢复首帧、Shell，完整系统还没验证 |

下载可以暂停，切到另一台设备也不会断。速度和剩余时间都放在进度条下面了。手机边框不喜欢的话，左下角可以关掉。

## 还在折腾的事

- [ ] 让鸿蒙的渲染服务真的画出开机向导。现在卡在华为 Vulkan 驱动的 `vkCreateDevice`。
- [ ] 把鼠标和键盘接进系统。现在键盘测试只能看到键码。
- [ ] 让大家不用自己折腾内核就能看到画面。

如果你也在玩这个，欢迎来 [Issues](https://github.com/Eason206/Macmony/issues) 聊聊。报错的话，带上 Mac 芯片、macOS 版本和卡在哪一步就很好了。日志贴相关几行就行，记得遮掉自己的信息。

## 谢谢

[Droidmony](https://github.com/NarYuki/Droidmony) 让我有了这个想法，恢复 Shell 也用到了它的运行时。[HarmonyMac](https://github.com/0x535a/HarmonyMac) 给了我用 Linux 内核启动鸿蒙用户态的思路。还用到了 [QEMU](https://www.qemu.org/)、[Unicorn](https://github.com/unicorn-engine/unicorn) 和 [OpenHarmony](https://github.com/openharmony)。[源码和许可说明](notices/README.md) 单独放了一页。

这是个人实验项目，和华为没有隶属关系。请只使用你有权使用的固件。
