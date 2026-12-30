import argparse
from guest import Guest
import os
import struct
import sys

import unicorn as uc
from unicorn import arm64_const as reg
from elftools.elf.elffile import ELFFile
from elftools.common.exceptions import ELFError

PAGE = 4096
TOP = 0x7fff00000000
STACK = 2**20


def load(cpu, stream, inspect, root=None, loader=False):
    elf = ELFFile(stream)
    if (elf.elfclass, elf.little_endian, elf['e_machine']) != (64, True, 'EM_AARCH64'):
        raise ValueError('需要小端 ARM64 ELF')
    segments = list(elf.iter_segments())
    interp = next((s.get_interp_name() for s in segments if s['p_type'] == 'PT_INTERP'), None)
    entry = elf['e_entry']
    if inspect:
        print(f"{elf['e_type']} ARM64 entry={entry:#x} interpreter={interp or '无'}")
        for s in segments:
            if s['p_type'] == 'PT_DYNAMIC':
                for tag in s.iter_tags('DT_NEEDED'):
                    print('需要', tag.needed)
        return
    if elf['e_type'] not in ('ET_EXEC', 'ET_DYN'):
        raise ValueError('仅支持 ET_EXEC 或 ET_DYN')
    if interp and (root is None or loader):
        raise ValueError(f'动态 ELF 需要 --root，解释器为 {interp}')
    base = (0x7000000000 if loader else 0x40000000) if elf['e_type']=='ET_DYN' else 0
    entry += base
    pages = {}
    phdr = None
    size = os.fstat(stream.fileno()).st_size
    for s in segments:
        if s['p_type'] != 'PT_LOAD':
            continue
        addr, length, offset, n, flags = (s[k] for k in
            ('p_vaddr', 'p_memsz', 'p_offset', 'p_filesz', 'p_flags'))
        addr += base
        if n > length or offset+n > size or addr+length > TOP-STACK or length > 128<<20:
            raise ValueError('非法或过大的加载段')
        if offset <= elf['e_phoff'] and elf['e_phoff']+elf['e_phnum']*elf['e_phentsize'] <= offset+n:
            phdr = addr+elf['e_phoff']-offset
        prot = (flags & 4)>>2 | (flags & 2) | (flags & 1)<<2
        for page in range(addr & -PAGE, addr+length, PAGE):
            if page not in pages:
                if len(pages) >= 32768:
                    raise ValueError('映射超过 128 MiB')
                cpu.mem_map(page, PAGE)
            pages[page] = pages.get(page, 0) | prot
        if n:
            stream.seek(offset)
            cpu.mem_write(addr, stream.read(n))
    for page, prot in pages.items():
        cpu.mem_protect(page, PAGE, prot)
    if not pages.get(entry & -PAGE, 0) & uc.UC_PROT_EXEC or entry % 4:
        raise ValueError('入口不可执行')
    aux = [6, PAGE, 9, entry, 7, 0]
    if phdr is not None:
        aux += [3, phdr, 4, elf['e_phentsize'], 5, elf['e_phnum']]
    if interp:
        path = (root / interp.lstrip('/')).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f'根目录内找不到解释器 {interp}')
        with path.open('rb') as lib:
            start, _, ld_base = load(cpu, lib, False, root, True)
        aux[5] = ld_base
        return start, aux, base
    return entry, aux, base


def stack(cpu, args, aux, libpath=None):
    cpu.mem_map(TOP-STACK, STACK, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    sp = TOP

    def push(data):
        nonlocal sp
        sp -= len(data)
        if sp < TOP-STACK:
            raise ValueError('参数过长')
        cpu.mem_write(sp, data)
        return sp

    argv = [push(os.fsencode(arg)+b'\0') for arg in args]
    env = [push(b"LD_LIBRARY_PATH="+os.fsencode(libpath)+b"\0")] if libpath else []
    words = [len(args), *argv, 0, *env, 0, *aux, 25, push(os.urandom(16)), 31, argv[0], 0, 0]
    sp = (sp-len(words)*8) & -16
    cpu.mem_write(sp, struct.pack(f'<{len(words)}Q', *words))
    cpu.reg_write(reg.UC_ARM64_REG_SP, sp)


class Process:
    status = None
    exec_request = None

    def __init__(self, trace, root, pid=100):
        self.pid = pid
        self.guest = Guest(root)
        self.trace = trace

    def interrupt(self, cpu, exception, data):
        if exception != 2:
            raise ValueError(f'ARM64 异常 {exception}')
        number, a, b, c = [cpu.reg_read(r) for r in
            (reg.UC_ARM64_REG_X8, reg.UC_ARM64_REG_X0, reg.UC_ARM64_REG_X1, reg.UC_ARM64_REG_X2)]
        if self.trace:
            print(f'svc {number}({a:#x}, {b:#x}, {c:#x})', file=sys.stderr)
        if number == 221 and self.pid == 1:
            def string(ptr):
                data = bytearray()
                while len(data) < 4096:
                    value = cpu.mem_read(ptr+len(data),1)[0]
                    if not value:
                        return os.fsdecode(bytes(data))
                    data.append(value)
                raise ValueError('进程参数过长')
            args = []
            for i in range(64):
                ptr, = struct.unpack('<Q', cpu.mem_read(b+i*8,8))
                if not ptr:
                    break
                args.append(string(ptr))
            self.exec_request = (string(a), args)
            print('init 请求执行', self.exec_request, flush=True)
            cpu.emu_stop()
            return
        if number in (93, 94):
            self.status = a & 255
            cpu.emu_stop()
            return
        if number == 64:
            if a not in (1, 2):
                result = -9
            elif not c:
                result = 0
            else:
                try:
                    result = os.write(a, cpu.mem_read(b, min(c, 65536)))
                except (uc.UcError, OverflowError):
                    result = -14
        elif number in (174,175,176,177):
            result = 0
        elif number in (96, 172, 178):
            result = self.pid
        else:
            result = self.guest.call(cpu, number, a, b, c)
        cpu.reg_write(reg.UC_ARM64_REG_X0, result & ((1<<64)-1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--inspect', action='store_true')
    parser.add_argument('--trace', action='store_true')
    parser.add_argument("--pid1",action="store_true")
    from pathlib import Path
    parser.add_argument('--libpath')
    parser.add_argument('--root', type=Path)
    parser.add_argument('file')
    parser.add_argument('args', nargs=argparse.REMAINDER)
    opt = parser.parse_args()
    return execute(opt)


def execute(opt, stage=1):
    cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    cpu.ctl_set_cpu_model(reg.UC_CPU_ARM64_MAX)
    with open(opt.file, 'rb') as stream:
        loaded = load(cpu, stream, opt.inspect, opt.root.resolve() if opt.root else None)
    if opt.inspect:
        return 0
    entry, aux, _ = loaded
    stack(cpu, [opt.file, *opt.args], aux, opt.libpath)
    process = Process(opt.trace, opt.root.resolve() if opt.root else None, 1 if opt.pid1 else 100)
    cpu.hook_add(uc.UC_HOOK_INTR, process.interrupt)
    try:
        cpu.emu_start(entry, 0xffffffffffffffff, timeout=3000000, count=20000000)
    finally:
        process.guest.close()
    if process.exec_request:
        path, args = process.exec_request
        if stage != 1 or path != '/bin/init' or args[:2] != [path, '--second-stage'] or opt.args[:2] != ['/','/bin/init']:
            raise ValueError(f'尚不支持 execve {path}')
        opt.args = ['/', path, *args]
        print('正在执行第二阶段 init', flush=True)
        return execute(opt, stage=2)
    if process.status is None:
        raise ValueError('执行超限或未正常退出')
    return process.status


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, ELFError, uc.UcError, struct.error) as error:
        sys.exit(f'Macmony: {error}')
