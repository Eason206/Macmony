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


class ButtonTests(unittest.TestCase):
    def test_recovery_actions(self):
        from unittest.mock import patch
        import controls
        with patch.object(controls,'exchange') as sent,patch.object(controls.time,'sleep'):
            for name,key in [('volumeDown','volumedown'),('volumeUp','volumeup'),('power','power')]:
                controls.dispatch(None,name,True)
                sent.assert_called_with(None,'send-key',{'keys':[{'type':'qcode','data':key}],'hold-time':180})
            for name in ('home','recent','quit','reset','tap -1 10','tap 10 32768'):
                with self.assertRaises(ValueError):
                    controls.dispatch(None,name,True)
            self.assertEqual(sent.call_count,3)
            controls.dispatch(None,'tap 32767 0',True)
            self.assertEqual(sent.call_count,6)
            self.assertEqual(sent.call_args.args[2]['events'][0]['data']['down'],False)

    def test_normal_keys(self):
        from unittest.mock import patch
        import controls
        with patch.object(controls,'exchange') as sent,patch.object(controls.time,'sleep'):
            for name,keys in [('recent',['alt','tab']),('home',['ac_home']),('back',['ac_back'])]:
                controls.dispatch(None,name,False)
                self.assertEqual([k['data'] for k in sent.call_args.args[2]['keys']],keys)

    def test_guest_rejects_invalid_memory(self):
        from unittest.mock import patch
        from pathlib import Path
        import os
        import linuxvm
        with patch.dict(os.environ,{'MACMONY_RAM':'256'}), patch('shutil.which',return_value='/test'):
            with self.assertRaisesRegex(ValueError,'配置'):
                linuxvm.launch(Path('phone'),Path('.'),Path(__file__))

    def test_vm_lock(self):
        import linuxvm, fcntl
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            with (Path(root)/'.vm-lock').open('a+b') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                with self.assertRaisesRegex(RuntimeError,'已有虚拟机'):
                    linuxvm.run(root,'.',__file__)


class HuaweiGuestTests(unittest.TestCase):
    def test_sparse_disk_atomicity(self):
        import struct, zlib, tempfile
        from pathlib import Path
        from harmony_guest import make_disk
        with tempfile.TemporaryDirectory() as tmp:
            disk=Path(tmp)/'disk'
            template=Path(tmp)/'sparse'
            header=struct.pack('<4sIQ',b'DMSP',1,2**30)
            data=struct.pack('<QQ',4096,4)+b'test'
            def write(blob):
                c=zlib.compressobj(wbits=-15)
                template.write_bytes(c.compress(blob)+c.flush())
            write(header+data+data)
            with self.assertRaises(ValueError):
                make_disk(template,disk)
            self.assertFalse(disk.exists())
            write(header+data)
            make_disk(template,disk)
            template.unlink()
            make_disk(template,disk)
            with disk.open('rb') as f:
                f.seek(4096)
                self.assertEqual(f.read(4),b'test')

    def test_channel_is_not_a_shell(self):
        from harmony_guest import gesture
        for bad in ('X 1 id','C 1 ls','H','U 3','key 3 1\nH','tap -1 4'):
            try:
                self.assertEqual(list(gesture(bad,720,1620)),[])
            except ValueError:
                pass
        self.assertEqual(list(gesture('point 32767 0',1440,960)),[('T 0 1439 0',0)])
        self.assertEqual(list(gesture('key 30 1',1440,960)),[('K 30 1',0)])

    def test_only_writable_disk_is_guest_data(self):
        import tempfile
        from pathlib import Path
        from harmony_guest import command,DISKS
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/'pc'
            base.mkdir()
            for n in DISKS:
                (base/(n+'.img')).touch()
            (base/'guest.erofs').touch()
            (base/'compat-data.img').touch()
            args=command(base,base,base,4096,4)
            disks=[args[i+1] for i,s in enumerate(args) if s=='-drive']
            self.assertEqual(len(disks),7)
            self.assertEqual(sum('readonly=on' in d for d in disks),6)
            self.assertIn('id=data,',next(d for d in disks if 'readonly=on' not in d))
            self.assertTrue(all('hostfwd' not in str(a) for a in args))

    def test_firmware_profiles(self):
        import tempfile
        from pathlib import Path
        from harmony_guest import command, DISKS
        with tempfile.TemporaryDirectory() as tmp:
            for name,model,size,dpi in (('phone','HBN-AL10','720x1620',320),('pc','HAD-W24','1440x960',160)):
                base=Path(tmp)/name
                base.mkdir()
                for file in [*(n+'.img' for n in DISKS),'guest.erofs','compat-data.img']:
                    (base/file).touch()
                args=command(base,base,base,4096,4)
                config=args[args.index('-append')+1].split()
                self.assertIn('drmy.device.model='+model,config)
                self.assertIn('drmy.dpi='+str(dpi),config)
                self.assertIn('drmy.hz=60',config)
                self.assertEqual('drmy.para=persist.rosen.disableddgr.enabled=1' in config,name=='phone')
                w,h=size.split('x')
                self.assertIn(f'virtio-gpu-pci,xres={w},yres={h}',args)
                self.assertIn('user,id=nic,restrict=on',args)
                self.assertIn('user,id=nic,restrict=off',command(base,base,base,4096,4,True))
                self.assertEqual(args[args.index('-vnc')+1],f'unix:{base}/display.sock')

    def test_reject_corrupted_runtime(self):
        import tempfile
        from pathlib import Path
        import harmony_guest as h
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            package=home/'invalid.ipa'
            package.write_bytes(b'bad package')
            folder=home/'runtimes'/f'iDroidmony-{h.VERSION}-mm1'
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                h.install(package,folder)
            self.assertFalse(folder.exists())
            folder.mkdir(parents=True)
            (folder/'source-revision').write_text(h.SOURCE)
            (folder/'kernel').write_bytes(b'broken')
            with self.assertRaisesRegex(ValueError,'校验失败'):
                h.ensure_runtime(home)


class DownloadQueueTests(unittest.TestCase):
    def test_ordered_commit(self):
        from download import ordered_ranges
        from threading import Event
        ready=Event()
        def load(n):
            if n==0:
                self.assertTrue(ready.wait(2))
            if n==1:
                ready.set()
            return n
        self.assertEqual(list(ordered_ranges(load,range(23),3)),list(range(23)))

    def test_abort_at_first_bad_range(self):
        from download import ordered_ranges
        def load(n):
            if n==2:
                raise IOError('failed')
            return n
        saved=[]
        with self.assertRaisesRegex(IOError,'failed'):
            for n in ordered_ranges(load,range(10),3):
                saved.append(n)
        self.assertEqual(saved,[0,1])


    def test_lite_phone_keeps_geometry(self):
        import os
        from unittest.mock import patch
        from harmony_guest import display_for, DISPLAY
        with patch.dict(os.environ,{'MACMONY_LITE':'1'}):
            self.assertEqual(display_for('pc'),DISPLAY['pc'])
            w,h,dpi=display_for('phone')
            self.assertEqual((w,h,dpi),(480,1080,213))
            self.assertEqual(w*9,h*4)


class DesktopModeTests(unittest.TestCase):
    def test_desktop_geometry(self):
        from harmony_guest import desktop_mode, DISPLAY
        for raw in ('','0x0','-50x720','not a mode','12x12x12','99999x400'):
            self.assertEqual(desktop_mode(raw),DISPLAY['pc'])
        for w,h in [(1470,923),(1440,900),(1920,1080),(2560,1080),(3840,2160),(1200,1920),(1440,960)]:
            x,y,dpi=desktop_mode(f'{w}x{h}')
            self.assertLess(abs((x/y)/(w/h)-1),0.004)
            self.assertLessEqual(x,1920)
            self.assertLessEqual(y,1200)
            self.assertEqual((x%16,y%2),(0,0))
            self.assertTrue(100<=dpi<=280)

    def test_modes_and_mouse(self):
        from harmony_guest import desktop_mode, gesture
        modes=[desktop_mode('1470x923',m) for m in ('lite','balanced','sharp')]
        self.assertLess(modes[0][0],modes[1][0])
        self.assertLess(modes[1][0],modes[2][0])
        for line in ['mouse 0 9 -5','mouse 1 0 1','mouse 1 0 0','mouse 2 -1 0']:
            self.assertEqual(list(gesture(line,1920,1200)),[('M '+line[6:],0)])
        for line in ['mouse 0 8000 1','mouse 1 3 1','mouse 2 60 0','mouse 3 1 1']:
            self.assertFalse(list(gesture(line,1920,1200)))


    def test_compat_display(self):
        from unittest.mock import patch
        import os
        from harmony_guest import display_for,gesture
        with patch.dict(os.environ,{'MACMONY_QUALITY':'compat'}):
            self.assertEqual(display_for('pc'),(1080,720,120))
            self.assertEqual(list(gesture('point 32767 32767',1080,720)),[('T 0 1079 719',0)])

    def test_native_2k5(self):
        from harmony_guest import desktop_mode
        for host,expected in [('1470x923',(2560,1608)),('1440x900',(2560,1600)),('1920x1080',(2560,1440)),('900x1440',(1600,2560)),('',(2560,1600))]:
            self.assertEqual(desktop_mode(host,'sharp')[:2],expected)

    def test_metal_geometry(self):
        from harmony_guest import desktop_mode
        self.assertEqual(desktop_mode('1470x923','metal')[:2],(1280,804))
        self.assertEqual(desktop_mode('1920x1080','metal')[:2],(1280,720))

class FrameWatchTests(unittest.TestCase):
    def test_static_and_recovery(self):
        from harmony_guest import FrameWatch
        w=FrameWatch()
        self.assertFalse(w.probe(100))
        w.click(101)
        self.assertIsNone(w.sample(9,101))
        self.assertIsNone(w.sample(9,112))
        self.assertFalse(w.probe(113))
        w.click(120)
        w.click(121)
        self.assertIsNone(w.sample(9,127))
        self.assertEqual(w.sample(9,129),'unresponsive')
        self.assertIsNone(w.sample(9,130))
        self.assertEqual(w.sample(10,131),'resumed')
        self.assertFalse(w.probe(132))

class VenusTests(unittest.TestCase):
    def test_bundled_runtime(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import harmony_guest as h
        with tempfile.TemporaryDirectory() as td:
            assets=Path(td)
            root=assets/'runtimes'
            archive=assets/'venus/vee.tar.gz'
            archive.parent.mkdir()
            archive.write_bytes(b'corrupt')
            with self.assertRaises(RuntimeError):
                h.ensure_venus(root,assets)
            self.assertFalse((root/'vee-11.1.4-7').exists())
            pkg=assets/'pkg'
            (pkg/'share/qemu').mkdir(parents=True)
            for name in ['bin/qemu-system-aarch64','libexec/virgl_render_server','lib/libMoltenVK.dylib']:
                f=pkg/name
                f.parent.mkdir()
                f.touch(mode=0o755)
            (pkg/'lib/libvulkan.1.dylib').write_bytes(b'moltenvk')
            (pkg/'share/vulkan/icd.d').mkdir(parents=True)
            (pkg/'share/vulkan/icd.d/MoltenVK_icd.json').write_text('{}')
            kk=assets/'venus/kk'
            (kk/'lib').mkdir(parents=True)
            for name in ['libvulkan.1.dylib','libvulkan_kosmickrisp.dylib']:
                (kk/'lib'/name).write_bytes(b'kk')
            subprocess.run(['/usr/bin/tar','-czf',archive,'-C',pkg,'.'],check=True)
            with patch.object(h,'VEE_SHA256',hashlib.sha256(archive.read_bytes()).hexdigest()):
                base=h.ensure_venus(root,assets,graphics=False)
                self.assertFalse((base/'kk').exists())
                dest=h.ensure_venus(root,assets)
            archive.unlink()
            self.assertEqual(h.ensure_venus(root,assets),dest)
            self.assertTrue((dest/'lib/libMoltenVK.dylib').is_file())
            self.assertTrue(h.kk_ready(dest))
            self.assertEqual((dest/'lib/libvulkan.1.dylib').read_bytes(),b'kk')
            self.assertEqual((dest/'lib/libvulkan.1.dylib.vee').read_bytes(),b'moltenvk')
            icd=dest/'kk/share/vulkan/icd.d/KosmicKrisp_icd.json'
            self.assertIn(str(dest/'kk/lib/libvulkan_kosmickrisp.dylib'),icd.read_text())
            prefix=dest/'share/vulkan/icd.d'
            self.assertEqual((prefix/'KosmicKrisp_icd.json').read_text(),icd.read_text())
            self.assertFalse((prefix/'MoltenVK_icd.json').exists())
            self.assertTrue((prefix/'MoltenVK_icd.json.vee').exists())
            # Existing Vee runtimes are upgraded in place with the new driver.
            (dest/'kk/.version').write_text('old')
            self.assertEqual(h.ensure_venus(root,assets),dest)
            self.assertTrue(h.kk_ready(dest))
            loader=dest/'lib/libvulkan.1.dylib'
            loader.write_bytes(b'old framework binary')
            self.assertFalse(h.kk_ready(dest))
            self.assertEqual(h.ensure_venus(root,assets),dest)
            self.assertEqual(loader.read_bytes(),b'kk')
            icd.write_text('{}')
            self.assertFalse(h.kk_ready(dest))
            h.ensure_venus(root,assets)
            self.assertTrue(h.kk_ready(dest))
            moved=assets/'moved "root"'
            root.rename(moved)
            dest=moved/dest.name
            self.assertFalse(h.kk_ready(dest))
            self.assertEqual(h.ensure_venus(moved,assets),dest)
            self.assertTrue(h.kk_ready(dest))

    def test_venus_session(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import os, harmony_guest as h
        with TemporaryDirectory() as td, patch.dict(os.environ,{},clear=True), \
                patch.object(h,'ensure_venus',return_value=Path(td)/'vee'), \
                patch.object(h.subprocess,'Popen',side_effect=InterruptedError) as start:
            root=Path(td)
            base=root/'pc'
            base.mkdir()
            (root/'venus').mkdir()
            for name in ('host','headless-cocoa.dylib','front.so'):
                (root/'venus'/name).touch()
            (root/'venus/source-revision').write_text(h.SOURCE)
            (root/'guest.erofs').touch()
            for n in h.DISKS:(base/(n+'.img')).touch()
            with (base/'compat-data.img').open('wb') as disk:
                disk.truncate(1<<30)
            for quality,width in [('venus-fx',1280),('venus',2560)]:
                os.environ['MACMONY_QUALITY']=quality
                with self.assertRaises(InterruptedError):
                    h.session(base,root,root)
                args=start.call_args.args[0]
                self.assertEqual(args[0],root/'vee/bin/qemu-system-aarch64')
                self.assertIn(f'drmy.w={width} ',args[args.index('-append')+1])
                self.assertIn('persist.rosen.disableddgr.enabled=1',args[args.index('-append')+1])
                self.assertEqual(start.call_args.kwargs['env']['MESA_KK_ASYNC_DRAWS'],'0')

    def test_venus_pci_window(self):
        import ctypes, harmony_guest as h
        from unittest.mock import patch
        for width,expected in [(36,'256M'),(40,'2G'),(42,'2G')]:
            def query(arg):
                ctypes.cast(arg,ctypes.POINTER(ctypes.c_uint32))[0]=width
                return 0
            with patch('ctypes.CDLL') as sdk:
                sdk.return_value.hv_vm_config_get_max_ipa_size.side_effect=query
                self.assertEqual(h.venus_hostmem(),expected)
        with patch('ctypes.CDLL',side_effect=OSError):
            self.assertEqual(h.venus_hostmem(),'256M')

    def test_venus_fx(self):
        from pathlib import Path
        from unittest.mock import patch
        import os, tempfile, harmony_guest as h
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{'MACMONY_DESKTOP':'1470x923','MACMONY_QUALITY':'venus-fx'}):
            base=Path(t)/'pc'
            base.mkdir()
            for f in [*(s+'.img' for s in h.DISKS),'guest.erofs','compat-data.img']:
                (base/f).touch()
            self.assertEqual(h.display_for('pc'),(1280,804,134))
            self.assertEqual(h.desktop_mode('','venus-fx')[:2],(1280,800))
            self.assertEqual(h.desktop_mode('900x1440','venus-fx')[:2],(800,1280))
            with patch.object(h,'venus_hostmem',return_value='256M'):
                args=h.command(base,base,base,4096,4,venus=base)
            self.assertIn('drmy.w=1280 drmy.h=804',args[args.index('-append')+1])
            self.assertIn('virtio-gpu-gl-pci,blob=true,venus=true,hostmem=256M,xres=1280,yres=804',args)
            self.assertNotIn('-vnc',args)
            self.assertEqual(list(h.gesture('point 32767 32767',1280,804)),[('T 0 1279 803',0)])

    def test_stream_and_flags(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import harmony_guest as h,os
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{'MACMONY_DESKTOP':'1470x923','MACMONY_QUALITY':'venus'}):
            base=Path(t)/'pc'
            base.mkdir()
            for f in [*(s+'.img' for s in h.DISKS),'guest.erofs','compat-data.img']:
                (base/f).touch()
            self.assertEqual(h.display_for('pc'),(2560,1608,230))
            args=h.command(base,base,base,6144,2,venus=base)
            self.assertEqual(Path(args[0]),base/'bin/qemu-system-aarch64')
            self.assertNotIn('-vnc',args)
            self.assertIn('hvf,ipa-granule=4k',args)
            self.assertIn('cocoa,gl=on',args)
            self.assertIn('user,id=nic,restrict=on',args)
            self.assertIn('virtserialport,chardev=mirror,name=macmony.screen',args)
            self.assertTrue(any('venus.sock' in str(a) for a in args))
            self.assertIn('drmy.rows=256,256,256,256,256',args[args.index('-append')+1])
            self.assertIn('persist.rosen.disableddgr.enabled=1',args[args.index('-append')+1])
            self.assertTrue(any('venus=true' in str(a) for a in args))
            fallback=h.command(base,base,base,6144,2)
            self.assertIn('-vnc',fallback)
            self.assertNotIn('drmy.rows',fallback[fallback.index('-append')+1])
            self.assertFalse(any('macmony.screen' in str(a) for a in fallback))

class PCDriverTests(unittest.TestCase):
    def test_scanout_follows_selected_guest(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import harmony_guest as h
        with TemporaryDirectory() as td:
            assets=Path(td)
            (assets/'guest').mkdir()
            self.assertFalse(h.wants_scanout(assets,'pc'))
            (assets/'guest/fastscan').touch()
            self.assertTrue(h.wants_scanout(assets,'pc'))
            self.assertFalse(h.wants_scanout(assets,'phone'))
            (assets/'guest-pc').mkdir()
            self.assertFalse(h.wants_scanout(assets,'pc'))
            (assets/'guest-pc/fastscan').touch()
            self.assertTrue(h.wants_scanout(assets,'pc'))
            self.assertEqual(h.guest_dir(assets,'pc',venus=True),assets/'venus')

    def test_session_display_and_cores(self):
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import harmony_guest as h
        # Inspect the actual launch command without starting a VM.
        with TemporaryDirectory() as td, patch.dict(os.environ,{},clear=True), \
                patch.object(h.shutil,'which',return_value='/usr/bin/qemu-system-aarch64'), \
                patch.object(h.subprocess,'Popen',side_effect=InterruptedError) as start:
            root=Path(td)
            (root/'guest').mkdir()
            (root/'guest/host').write_bytes(b'guest')
            (root/'guest/source-revision').write_text(h.SOURCE)
            (root/'guest/fastscan').write_text('1\n')
            (root/'guest.erofs').touch()
            for device,override,expected in [('phone',None,'2'),('pc',None,'4'),('pc','6','6')]:
                base=root/device
                base.mkdir(exist_ok=True)
                for n in h.DISKS:(base/(n+'.img')).touch()
                with (base/'compat-data.img').open('wb') as disk:
                    disk.truncate(1<<30)
                if override:os.environ['MACMONY_CPUS']=override
                with self.assertRaises(InterruptedError):
                    h.session(base,root,root)
                args=start.call_args.args[0]
                self.assertEqual(args[args.index('-smp')+1],expected)
                self.assertEqual('-vnc' in args,device=='phone')
                self.assertEqual(any('scanout.sock' in str(a) for a in args),device=='pc')
                self.assertEqual('virtserialport,chardev=mirror,name=macmony.screen' in args,device=='pc')

    def test_adapter_is_pc_software_only(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import harmony_guest as h
        with TemporaryDirectory() as td:
            assets=Path(td)
            for name in ('guest','guest-pc','venus'):
                d=assets/name
                d.mkdir()
                (d/'source-revision').write_text(h.SOURCE)
                (d/'host').write_bytes(name.encode())
                (d/'front.so').write_bytes(b'venus')
                (d/'pc-vulkan.so').write_bytes(b'software')
            with patch.object(h,'cpio',return_value=b'') as make:
                for name,venus in [('pc',False),('pc',True),('phone',False)]:
                    h.initrd(assets,name,venus)
                    names=[r[0] for r in make.call_args.args[0]]
                    self.assertEqual('pc-vulkan.so' in names,name=='pc' and not venus)
                    self.assertEqual('front.so' in names,venus)
                    self.assertNotIn('mmprobe',names)
