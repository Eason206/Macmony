"""Small read-only guest filesystem and private memory mappings."""
import os
import struct
import unicorn as uc
from unicorn import arm64_const as reg


class Guest:
    def __init__(self, root):
        self.root = root
        self.files = {}
        self.next_fd = 3
        self.heap = 0x5000000000
        self.reservations = []
        self.remaining = 128 << 20

    def close(self):
        for f in self.files.values():
            f.close()

    def openat(self, cpu, address, flags):
        if self.root is None or flags & (3 | 64 | 512):
            return -13
        name = bytearray()
        for i in range(4096):
            byte = cpu.mem_read(address+i, 1)[0]
            if not byte:
                break
            name.append(byte)
        else:
            return -36
        if not name.startswith(b'/'):
            return -2
        path = (self.root / os.fsdecode(bytes(name)).lstrip('/')).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            return -2
        if len(self.files) >= 128:
            return -24
        fd = self.next_fd
        self.next_fd += 1
        self.files[fd] = path.open('rb')
        return fd

    def call(self, cpu, number, a, b, c):
        d = cpu.reg_read(reg.UC_ARM64_REG_X3)
        try:
            if number == 56:
                return self.openat(cpu, b, c)
            if number in (57, 63, 67):
                if a not in self.files:
                    return -9
                if number == 57:
                    self.files.pop(a).close()
                    return 0
                f = self.files[a]
                n = min(c, 1 << 20)
                buf = os.pread(f.fileno(), n, d) if number == 67 else f.read(n)
                if buf:
                    cpu.mem_write(b, buf)
                return len(buf)
            if number == 80:
                if a not in self.files:
                    return -9
                st = os.fstat(self.files[a].fileno())
                buf = bytearray(128)
                struct.pack_into('<QQIIII', buf, 0, 1, st.st_ino, 0o100444, 1, 0, 0)
                struct.pack_into('<qi4xq', buf, 48, st.st_size, 4096, st.st_blocks)
                cpu.mem_write(b, bytes(buf))
                return 0
            if number == 222:
                length = (b+4095) & -4096
                if not a and not c and d & 32 and self.remaining < length <= 2**32:
                    # PROT_NONE regions consume address space only.
                    addr = self.heap
                    self.heap += length
                    self.reservations.append((addr, self.heap))
                    return addr
                if not length or length > self.remaining:
                    return -12
                addr = a or self.heap
                if addr % 4096:
                    return -22
                data = b''
                if not d & 32:
                    f = self.files.get(cpu.reg_read(reg.UC_ARM64_REG_X4))
                    if f is None:
                        return -9
                    data = os.pread(f.fileno(), length, cpu.reg_read(reg.UC_ARM64_REG_X5))
                if d & 16 and not any(lo <= addr and addr+length <= hi for lo,hi in self.reservations):
                    cpu.mem_unmap(addr, length)
                cpu.mem_map(addr, length, c & 7)
                if data:
                    cpu.mem_write(addr, data)
                if not a:
                    self.heap += length
                self.remaining -= length
                return addr
            if number == 216:
                # Move a prepared shadow page into its reserved address.
                target = cpu.reg_read(reg.UC_ARM64_REG_X4)
                if d != 3 or b != c or not 0 < b <= 16 << 20 or (a|b|target) % 4096:
                    return -22
                if not any(lo <= target and target+b <= hi for lo,hi in self.reservations):
                    return -22
                prot = next((p for lo,hi,p in cpu.mem_regions() if lo<=a and a+b<=hi+1),None)
                if prot is None:
                    return -14
                buf = bytes(cpu.mem_read(a,b))
                cpu.mem_unmap(target,b)
                cpu.mem_map(target,b,prot)
                cpu.mem_write(target,buf)
                cpu.mem_unmap(a,b)
                self.remaining += b
                return target
            if number in (215, 226):
                length = (b+4095) & -4096
                if number == 215:
                    cpu.mem_unmap(a, length)
                else:
                    if any(lo <= a and a+length <= hi for lo,hi in self.reservations):
                        if length > self.remaining:
                            return -12
                        try:
                            cpu.mem_map(a, length, c & 7)
                            self.remaining -= length
                        except uc.UcError:
                            cpu.mem_protect(a, length, c & 7)
                    else:
                        cpu.mem_protect(a, length, c & 7)
                return 0
        except (OSError, RuntimeError, OverflowError, ValueError, uc.UcError):
            return -14
        return -38
