"""Assemble a pristine guest tree using Droidmony's EROFS/ext4 reader."""
import argparse
import subprocess
import tempfile
from pathlib import Path

from firmware import DEVICES


def prepare(device, tool=Path("build/ref/image")):
    base = Path('devices') / device
    volume = base / 'files'
    dest = volume / 'root'
    if dest.exists():
        raise FileExistsError(f'{dest} 已存在，保留原有设备')
    if not tool.is_file():
        raise FileNotFoundError('请先执行 make reference')
    images = ['system', 'chip_prod', 'sys_prod', 'vendor', 'cust']
    for name in images:
        if not (base / (name+'.img')).is_file():
            raise FileNotFoundError(f'缺少 {name}.img')
    volume.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=volume) as stage:
        root = Path(stage)/'root'
        root.mkdir()
        (root/'CaseTest').touch()
        if (root/'casetest').exists():
            raise OSError('请在区分大小写的 APFS 卷中准备设备目录，以免覆盖同名文件')
        (root/'CaseTest').unlink()
        for name in images:
            print('正在安装分区',name,flush=True)
            src, prefix = ('system', '') if name=='system' else ('', '/'+name)
            image = base/(name+'.img')
            if name=='system':
                with image.open('rb') as stream:
                    stream.seek(1024+56)
                    if stream.read(2)==b'\x53\xef':
                        src = ''
            subprocess.run([tool, image, src, prefix, root], check=True)
        for name, target in {'bin':'system/bin','lib':'system/lib','etc':'system/etc',
                             'usr':'system/usr','init':'system/bin/init','chipset':'vendor'}.items():
            path = root/name
            if not path.exists() and not path.is_symlink():
                path.symlink_to(target)
        if not (root/'system/bin/init').is_file():
            raise ValueError('未找到 system/bin/init')
        with (root/'system/bin/init').open('rb') as f:
            hdr = f.read(20)
            if not hdr.startswith(b'\x7fELF\x02\x01') or hdr[18:20] != b'\xb7\0':
                raise ValueError('系统 init 不是 ARM64 ELF')
        root.rename(dest)
    print(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('device', choices=DEVICES)
    prepare(parser.parse_args().device)
