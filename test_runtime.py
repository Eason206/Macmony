import subprocess
import sys
import unittest


def invoke(*args):
    return subprocess.run([sys.executable, 'macmony.py', *args], capture_output=True, text=True)


class RuntimeTests(unittest.TestCase):
    def test_argv(self):
        result = invoke('--trace', 'build/hello', '', '鸿蒙', '--flag')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'build/hello\n\n鸿蒙\n--flag\n')
        self.assertIn('svc 93(', result.stderr)

    def test_dynamic(self):
        result = invoke('--inspect', 'build/dynamic')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('/lib/ld-musl-aarch64.so.1', result.stdout)
        self.assertIn('--root', invoke('build/dynamic').stderr)

    def test_invalid(self):
        result = invoke('hello.S')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('Traceback', result.stderr)

    def test_interpreter(self):
        result = invoke('--root', 'build/root', 'build/dynamic', '装载成功')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'build/dynamic\n装载成功\n')


class FirmwareTests(unittest.TestCase):
    def test_checksum(self):
        import firmware
        import tempfile
        import io
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            target = Path(d)
            row = ('system', 3, 3, firmware.hashlib.sha256(b'abc').digest())
            firmware.extract(io.BytesIO(b'bc'), b'123a', [row], target)
            with self.assertRaises(ValueError):
                firmware.extract(io.BytesIO(b'bd'), b'123a', [row], target)
            self.assertEqual((target/'system.img').read_bytes(), b'abc')

    def test_partition_offsets(self):
        import firmware
        import struct
        row = struct.pack('<HH32s15xQ32s', 5, 87, b'/system', 100, b'a'*32)
        self.assertEqual(list(firmware.partitions(row, 200)), [('system',100,100,b'a'*32)])
        with self.assertRaises(ValueError):
            list(firmware.partitions(row, 101))

    def test_guest_root(self):
        import tempfile
        from pathlib import Path
        import unicorn as uc
        from guest import Guest
        cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        cpu.mem_map(0x1000,4096)
        with tempfile.TemporaryDirectory() as d:
            base = Path(d).resolve()
            root = base/'root'
            root.mkdir()
            (base/'outside').write_bytes(b'private')
            (root/'link').symlink_to(base/'outside')
            (root/'inside').write_bytes(b'guest')
            guest = Guest(root)
            for name in [b'/../outside', b'/link']:
                cpu.mem_write(0x1000, name+b'\0')
                self.assertLess(guest.call(cpu,56,0,0x1000,0), 0)
            cpu.mem_write(0x1000, b'/inside\0')
            self.assertEqual(guest.call(cpu,56,0,0x1000,2), -13)
            fd = guest.call(cpu,56,0,0x1000,0)
            self.assertEqual(guest.call(cpu,63,fd,0x1000,5),5)
            self.assertEqual(cpu.mem_read(0x1000,5),b'guest')
            guest.close()

class StartupTests(unittest.TestCase):
    def test_sparse_shadow_move(self):
        from guest import Guest
        import unicorn as uc
        from unicorn import arm64_const as reg
        cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        g = Guest(None)
        cpu.reg_write(reg.UC_ARM64_REG_X3, 0x22)
        addr = g.call(cpu,222,0,2**31,0)
        self.assertGreater(addr,0)
        self.assertEqual(list(cpu.mem_regions()),[])
        self.assertEqual(g.call(cpu,226,addr,4096,1),0)
        src = g.call(cpu,222,0,4096,3)
        cpu.mem_write(src,b'page')
        cpu.reg_write(reg.UC_ARM64_REG_X3,3)
        cpu.reg_write(reg.UC_ARM64_REG_X4,addr)
        self.assertEqual(g.call(cpu,216,src,4096,4096),addr)
        self.assertEqual(cpu.mem_read(addr,4),b'page')
        with self.assertRaises(uc.UcError):
            cpu.mem_read(src,1)

    def test_resume(self):
        from unittest.mock import patch
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import download
        import zipfile
        import io
        import os
        payload = io.BytesIO()
        with zipfile.ZipFile(payload,'w') as z:
            z.writestr('test',b'abcdef')
        raw = payload.getvalue()
        def fetch(args,check):
            lo,hi = map(int,args[-2].split('-'))
            self.assertEqual(lo,5)
            Path(args[args.index('-D')+1]).write_text(f'Content-Range: bytes {lo}-{hi}/{len(raw)}\n')
            Path(args[args.index('-o')+1]).write_bytes(raw[lo:hi+1])
        with TemporaryDirectory() as temp, patch.object(download,'Remote') as remote, patch.object(download.subprocess,'run',fetch):
            old = Path.cwd()
            try:
                os.chdir(temp)
                remote.return_value.size = len(raw)
                folder = Path('devices/phone/downloads')
                folder.mkdir(parents=True)
                (folder/f'{len(raw)}.partial').write_bytes(raw[:5])
                import fcntl
                with (folder/'.lock').open('a+b') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX)
                    with self.assertRaisesRegex(RuntimeError,'正在下载'):
                        download.download('phone')
                self.assertEqual(download.download('phone').read_bytes(), raw)
            finally:
                os.chdir(old)

class LinuxVMTests(unittest.TestCase):
    def test_newc_overlay(self):
        import linuxvm
        import gzip
        from recovery import entries
        from pathlib import Path
        cpio = linuxvm.cpio([('etc',0o40755,b''),('etc/one',0o100644,b'123'),('two',0o100755,b'ab')])
        self.assertEqual(list(entries(gzip.compress(cpio))), [(Path('etc/one'),b'123'), (Path('two'),b'ab')])

    def test_linux_image(self):
        import linuxvm
        import struct
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            kernel = Path(tmp)/'Image'
            stub = Path(tmp)/'stub'
            kernel.write_bytes(bytes(64))
            stub.write_bytes(bytes(128))
            with self.assertRaises(ValueError):
                linuxvm.boot_image(kernel,stub,720,1280)
            original = bytes(56)+b'ARM\x64'+bytes(4)
            kernel.write_bytes(original)
            combined = linuxvm.boot_image(kernel,stub,720,1280)
            self.assertEqual(combined[2<<20:], original)
            self.assertEqual(struct.unpack_from('>III',combined,116),(720,1280,2880))
            self.assertEqual(struct.unpack_from('<Q',combined,16)[0],len(combined))

class TransferRateTests(unittest.TestCase):
    def test_resume_and_idle(self):
        from download import TransferMeter
        from tempfile import TemporaryDirectory
        from pathlib import Path
        m = TransferMeter(2000, 6000)
        t = m.history[0][0]
        with TemporaryDirectory() as tmp:
            segment = Path(tmp)/'data'
            segment.write_bytes(bytes(1000))
            m.active[2000]=segment
            self.assertEqual(m.sample(t+2),(3000,500))
            m.done += 1000
            m.active.clear()
            self.assertEqual(m.sample(t+4),(3000,250))
            self.assertEqual(m.sample(t+16),(3000,0))
