# MateBook 原厂动态壁纸修复

仅适用于 MateBook Pro（HAD-W24）7.0.0.105 的原厂主题。锁屏和桌面共用一段 HEVC 视频。这个工具用本机 FFmpeg 把它转换成 H.264，保留 60 fps 和全部 181 帧，分辨率从 3120 × 2080 调整为 1620 × 1080。虚拟机的屏幕分辨率不变。

**先保存工作，在 Macmony 里停止 MateBook，然后彻底退出 Macmony。** 转换完成前不要重新开机。需要 Apple Silicon、APFS 本地数据盘、Python 3 和 Homebrew。把 Macmony.app 放进「应用程序」或个人应用程序目录，打开终端执行下面的命令。

The optional converter only supports the original MateBook 7.0.0.105 theme. It re-encodes the shared lock and desktop animation locally as H.264 at 1620 × 1080, preserving 181 frames at 60 fps. The VM display resolution stays the same. Save your work, stop the VM, quit Macmony and keep it closed until conversion finishes. Use an APFS disk, Python 3 and Homebrew.

```sh
brew install ffmpeg e2fsprogs
app="$HOME/Applications/Macmony.app"
[ -d "$app" ] || app="/Applications/Macmony.app"
python3 "$app/Contents/Resources/guest/wallpaper.py" "$HOME/Library/Application Support/Macmony/devices/pc/compat-data.img"
```

工具先校验三个原始文件，只在副本上转换，检查文件系统后才替换数据盘。已转换或换过主题的设备会停止操作。看到「原盘备份」后可以重开 MateBook。如果要回滚，请先退出 Macmony，移走当前数据盘，再将打印路径中的原盘复制回原位置。回滚会恢复整个虚拟机到转换前的状态，包括应用和个人文件。

The tool checks the original files, edits a clone and verifies the filesystem before replacing the disk. It refuses already converted or unfamiliar themes. The final line prints the original disk backup path. To roll back, quit Macmony, move the current disk aside and copy the backup to its original location. This restores the entire VM to its earlier state, including apps and personal files.
