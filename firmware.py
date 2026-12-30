"""Read Huawei full update packages referenced by Droidmony 8cfea2b."""
import argparse
import hashlib
import io
import struct
import subprocess
import zipfile
from pathlib import Path

HOST = 'https://update.dbankcdn.com/download/data/pub_13/HWHOTA_hota_900_9/'
DEVICES = {
    'phone': ('6e/v3/v8JuxUb2TBejup8P2vgrrQ', 7050120690),
    'pc': ('b3/v3/1T3Rl5lJSrmu4ysms3HOZw', 11960779168),
}
WANTED = {'system', 'vendor', 'cust', 'chip_prod', 'sys_prod', 'updater_ramdisk', 'updater_ramdisk_a'}


class Remote(io.RawIOBase):
    def __init__(self, device):
        path, self.size = DEVICES[device]
        self.url = HOST + path + '/full/update_full_base.zip'
        self.pos = 0
        self.start = 0
        self.buf = b''

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def read(self, n=-1):
        n = min(self.size-self.pos, n if n >= 0 else self.size)
        if n <= 0:
            return b''
        if not self.start <= self.pos <= self.start+len(self.buf)-n:
            length = min(max(n, 131072), self.size-self.pos)
            end = self.pos+length-1
            raw = subprocess.check_output(['curl','-fsS','--retry','3','--max-time','90',
                '--max-filesize',str(length),'-r',f'{self.pos}-{end}',self.url])
            if len(raw) != length:
                raise IOError('固件分段长度不匹配')
            self.start, self.buf = self.pos, raw
        i = self.pos-self.start
        self.pos += n
        return self.buf[i:i+n]


def partitions(head, total):
    p = 0
    while p+4 <= len(head):
        kind, length = struct.unpack_from('<HH', head, p)
        p += 4
        if kind == 5 and length and length % 87 == 0 and p+length <= len(head):
            rows = [struct.unpack_from('<32s15xQ32s',head,i) for i in range(p,p+length,87)]
            pos = total-sum(row[1] for row in rows)
            if not p+length <= pos <= 131072:
                break
            for raw, size, digest in rows:
                yield raw.split(b'\0')[0].decode().lstrip('/'), pos, size, digest
                pos += size
            return
        p += length
    raise ValueError('无法识别 update.bin 分区表')


def extract(stream, head, rows, directory, recovery=False):
    directory.mkdir(parents=True, exist_ok=True)
    pos = 0
    pending = head
    def transfer(end, out=None, sha=None):
        nonlocal pending, pos
        while pos < end:
            if not pending:
                pending = stream.read(4 << 20)
                if not pending:
                    raise EOFError('固件被截断')
            count = min(end-pos, len(pending))
            chunk, pending = pending[:count], pending[count:]
            if out:
                out.write(chunk)
                sha.update(chunk)
            pos += count
    for name, start, size, digest in rows:
        if name not in WANTED or (recovery and not name.startswith('updater_')):
            continue
        print('正在校验分区',name,flush=True)
        transfer(start)
        dest = directory / (name+'.img')
        tmp = dest.with_suffix('.part')
        sha = hashlib.sha256()
        with tmp.open('wb') as out:
            transfer(start+size, out, sha)
        if sha.digest() != digest:
            tmp.unlink()
            raise ValueError(f'{name} SHA-256 校验失败')
        tmp.replace(dest)
        print(dest, sha.hexdigest(), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('device', choices=DEVICES)
    parser.add_argument('--zip', type=Path)
    parser.add_argument('--extract', action='store_true')
    parser.add_argument("--recovery", action="store_true")
    opt = parser.parse_args()
    source = opt.zip or Remote(opt.device)
    with zipfile.ZipFile(source) as archive:
        for name in ('packageinfo.mbn', 'package_info'):
            if name in archive.namelist():
                if archive.getinfo(name).file_size > 65536:
                    raise ValueError('固件机型信息过长')
                meta = archive.read(name).decode(errors='replace')
                expected = '20700105' if opt.device=='pc' else '20700107'
                if 'versionCode='+expected not in meta or ('HAD-W24' if opt.device == 'pc' else 'HBN-AL') not in meta:
                    raise ValueError('固件机型不匹配')
                break
        else:
            raise ValueError('缺少机型信息')
        info = archive.getinfo('update.bin')
        with archive.open(info) as stream:
            head = stream.read(65536)
            rows = list(partitions(head, info.file_size))
            for name, start, size, digest in rows:
                if name in WANTED and not (opt.extract or opt.recovery):
                    print(name, start, size, flush=True)
            wanted = [name for name,_,_,_ in rows if name in WANTED]
            if opt.extract and (len(wanted)!=6 or len(set(wanted))!=6 or not {'system','vendor','chip_prod','sys_prod','cust'}.issubset(wanted)):
                raise ValueError('缺少系统分区或分区重复')
            if opt.extract or opt.recovery:
                extract(stream, head, rows, Path('devices') / opt.device, opt.recovery)


if __name__ == '__main__':
    main()
