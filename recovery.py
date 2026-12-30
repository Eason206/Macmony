"""Export regular files only, without creating guest links or special files."""
import sys
import zlib
from pathlib import Path


def entries(raw):
    start = raw.index(b'\x1f\x8b\x08')
    decoder = zlib.decompressobj(31)
    body = decoder.decompress(raw[start:], 256 << 20)
    if not decoder.eof:
        raise ValueError('恢复镜像过大或不完整')
    pos = 0
    while True:
        header = body[pos:pos+110]
        if header[:6] not in (b'070701', b'070702'):
            raise ValueError('无效 CPIO')
        mode, size, length = [int(header[6+i*8:14+i*8],16) for i in (1,6,11)]
        pos += 110
        name = body[pos:pos+length-1].decode()
        if name == 'TRAILER!!!':
            return
        pos = (pos+length+3) & -4
        if pos+size > len(body) or not 0 < length <= 4096:
            raise ValueError('无效文件长度')
        if mode & 0xf000 == 0x8000:
            path = Path(name)
            if path.is_absolute() or '..' in path.parts:
                raise ValueError(name)
            yield path, body[pos:pos+size]
        pos = (pos+size+3) & -4


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        image = Path(arg)
        root = image.parent / 'recovery'
        root.mkdir(exist_ok=False)
        for path, data in entries(image.read_bytes()):
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if data.startswith(b'\x7fELF') and '.so' not in path.name:
                print(target)
