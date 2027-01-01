"""Offline MateBook 7.0.0.105 stock theme conversion. Requires ffmpeg and e2fsprogs."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

THEME = '/c/root/data/service/el1/public/themes/100/a/system/long_take/base/'
STOCK = {
    'script.json': '923e8f8aa971e0d2bd73465d32109dd31e52a2604f68016d4f0d3fbb5b921ef9',
    'script.xml': '8aa7dc26a0ae11778982ff1fd9d815c430680fafab114a489664eaec89e7019b',
    'resources/video.mp4': '866362b8b480b984617aec45d83dde8cb869b02122f079c48fea049d064662da',
}


def offline(disk):
    status = subprocess.run(['lsof', '-t', str(disk)], capture_output=True)
    if status.returncode != 1 or status.stderr or status.stdout:
        raise RuntimeError('请先关闭虚拟机并确认数据盘未被占用')
    return disk.stat().st_ino, disk.stat().st_mtime_ns


def convert(disk):
    if disk.is_symlink() or disk.name != 'compat-data.img' or disk.parent.name != 'pc':
        raise ValueError('只支持 MateBook 的 pc/compat-data.img')
    disk = disk.resolve(strict=True)
    stamp = offline(disk)
    tools = Path('/opt/homebrew/opt/e2fsprogs/sbin')
    def read(image, name):
        return subprocess.check_output([tools/'debugfs', '-R', 'cat '+THEME+name, image],
                                       stderr=subprocess.PIPE)
    with tempfile.TemporaryDirectory(dir=disk.parent) as tmp:
        work = Path(tmp)
        image = work/'converted.img'
        subprocess.run(['cp', '-c', disk, image], check=True)
        data = {name: read(image, name) for name in STOCK}
        if any(hashlib.sha256(data[n]).hexdigest() != STOCK[n] for n in STOCK):
            raise ValueError('主题已更换、已转换或版本不同，保留原样')
        for name in ('script.xml', 'script.json'):
            (work/name).write_bytes(data[name].replace(b'3120', b'1620').replace(b'2080', b'1080'))
        subprocess.run(['ffmpeg','-loglevel','error','-i','pipe:0','-an','-vf','scale=1620:1080',
                        '-c:v','libx264','-crf','17','-preset','veryfast','-g','15','-bf','0',
                        '-movflags','+faststart','video.mp4'],input=data['resources/video.mp4'],
                       cwd=work, check=True)
        count = subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
                                         '-show_entries','stream=nb_frames','-of','csv=p=0',
                                         work/'video.mp4']).strip()
        if count != b'181':
            raise ValueError('动画帧数不符')
        edits = ''.join(f'rm {THEME}{n}\nwrite {Path(n).name} {THEME}{n}\n' for n in STOCK)
        subprocess.run([tools/'debugfs','-w','-f','-',image], input=edits.encode(),cwd=work,check=True)
        for n in STOCK:
            if read(image, n) != (work/Path(n).name).read_bytes():
                raise RuntimeError('主题文件校验失败')
        subprocess.run([tools/'e2fsck','-fn',image],check=True)
        if offline(disk) != stamp:
            raise RuntimeError('数据盘发生变化，取消更新')
        backup = Path(tempfile.mkdtemp(prefix='before-wallpaper-',dir=disk.parent))/disk.name
        subprocess.run(['cp','-c',disk,backup],check=True)
        if offline(disk) != stamp:
            raise RuntimeError('数据盘发生变化，取消更新')
        os.replace(image,disk)
        print('原盘备份', backup)


if __name__ == '__main__':
    convert(Path(sys.argv[1]))
