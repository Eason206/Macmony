"""Macmony host for an external iDroidmony Linux guest.

Use QEMU/HVF on Apple Silicon. The original Huawei partitions stay read-only.
Only keyboard, touch, time, frame counters and power signals cross the local
control channel. No host file sharing, forwarded ports or console commands.
"""
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import signal
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import zipfile
import zlib

from linuxvm import DISKS, cpio

VERSION = '0.1.1'
ARCHIVE_HASH = '82c43b5f3e48ae90f5f932b967b4f78f4df6faf346ddb4bb9d1080b7c529e736'
SOURCE = 'a6cef246bb6b3aa2d47d4608f46430f91b525c4a'
URL = ('https://github.com/ZONGRUICHD-Rd/iDroidmony/releases/download/'
       f'v{VERSION}/iDroidmony-{VERSION}-unsigned.ipa')
FILES = {
    'kernel':'e86d270b36761421b0b976778a28a7b7e5d5413567fa2a64d2d5bc9c223a19ff',
    'guest.erofs':'419b7cdf5686def3a28f3483ded001691bae59a15c39a2542b411a437b5a7c73',
    'data.sparse':'066e75a3040255ec76ffdad5e331210c65470ec8d8c0c36efca433b68441e43d',
}
DISPLAY = {'phone':(720,1620,320), 'pc':(1440,960,160)}


def verify(archive):
    h=hashlib.sha256()
    with archive.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):
            h.update(b)
    if h.hexdigest()!=ARCHIVE_HASH:
        raise ValueError('运行组件与上游发布的 SHA-256 不一致')


def install(archive,dest):
    """Use the pinned release's kernel and drivers, not its app or boot policy."""
    verify(archive)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage=Path(tmp)/'vm'
        stage.mkdir()
        with zipfile.ZipFile(archive) as src:
            for name in FILES:
                found=[m for m in src.infolist() if m.filename.endswith('.app/guest/'+name)]
                if len(found)!=1 or not 0<found[0].file_size<384<<20:
                    raise ValueError('上游包缺少运行组件 '+name)
                (stage/name).write_bytes(src.read(found[0]))
        (stage/'source-revision').write_text(SOURCE)
        stage.rename(dest)


def guest_dir(assets,device,venus=False):
    # A combined update may retain the existing phone guest while upgrading
    # the PC mount driver. Standard source builds use a shared guest.
    assets=Path(assets)
    if venus:return assets/'venus'
    pc=assets/'guest-pc'
    return pc if device=='pc' and pc.is_dir() else assets/'guest'


def wants_scanout(assets,device):
    """Only rebuilt PC guests can push RGBX over the display port."""
    return device=='pc' and (guest_dir(assets,device)/'fastscan').is_file()


def initrd(assets,device,venus=False):
    files=guest_dir(assets,device,venus)
    if (files/'source-revision').read_text().strip()!=SOURCE:
        raise ValueError('Linux 启动组件版本不符')
    records=[(d,0o40755,b'') for d in ('dev','proc','sys')]
    records.append(('init',0o100755,(files/'host').read_bytes()))
    if venus:
        records.append(('front.so',0o100755,(files/'front.so').read_bytes()))
    elif device=='pc' and (files/'pc-vulkan.so').is_file():
        records.append(('pc-vulkan.so',0o100755,(files/'pc-vulkan.so').read_bytes()))
    return gzip.compress(cpio(records),mtime=0)


def make_disk(template,path):
    if path.is_symlink():
        raise ValueError('数据盘不能是链接')
    if path.exists():
        if not path.is_file() or path.stat().st_size<1<<30:
            raise ValueError('数据盘不完整，原文件已保留')
        return
    unpacker=zlib.decompressobj(-15)
    raw=unpacker.decompress(template.read_bytes(),128<<20)
    if not unpacker.eof or len(raw)<16:
        raise ValueError('数据盘模板解压失败')
    magic,version,size=struct.unpack_from('<4sIQ',raw)
    if magic!=b'DMSP' or version!=1 or not 1<<30<=size<=128<<30:
        raise ValueError('数据盘模板格式错误')
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        disk=Path(tmp)/'init.img'
        with disk.open('xb') as f:
            f.truncate(size)
            i=16
            end=0
            while i<len(raw):
                offset,count=struct.unpack_from('<QQ',raw,i)
                i+=16
                if offset<end or offset+count>size or i+count>len(raw):
                    raise ValueError('无效的稀疏数据范围')
                f.seek(offset)
                f.write(raw[i:i+count])
                i+=count
                end=offset+count
            f.flush()
            os.fsync(f.fileno())
        os.link(disk,path)


def desktop_mode(value,quality="balanced"):
    # Use the active screen's logical aspect ratio. Limit software GPU load.
    if quality in ('metal','venus-fx'):
        # Same geometry for rendering, scanout and touch. Halving the native
        # axes cuts the number of pixels copied per frame to one quarter.
        x,y,_=desktop_mode(value,'sharp')
        x,y=max(320,round(x/32)*16),max(320,round(y/4)*2)
        return x,y,max(100,round(min(x,y)/6))
    fallback=(2560,1600,229) if quality in ('sharp','venus') else DISPLAY['pc']
    try:
        w,h=map(int,value.split('x'))
    except ValueError:
        return fallback
    if not (320<=w<=16384 and 320<=h<=16384):
        return fallback
    if quality in ('sharp','venus'):
        # Use the full long edge, including on MacBook displays with a notch.
        if w>=h:
            width,height=2560,max(320,round(1280*h/w)*2)
        else:
            width,height=max(320,round(160*w/h)*16),2560
        return width,height,max(120,round(min(width,height)/7))
    limit,high,pixels={"lite":(1440,720,1000000),"balanced":(1600,1000,1600000)}.get(quality,(1600,1000,1600000))
    scale=min(limit/w,high/h,(pixels/(w*h))**0.5)
    width,height=(max(320,round(n*scale/2)*2) for n in (w,h))
    # Avoid unaligned widths such as 1146 on the MacBook Air.
    width=max(320,round(width/16)*16)
    if abs((width/height)/(w/h)-1)>0.003:
        height=max(320,round(width*h/w/2)*2)
    return width,height,max(100,min(280,round(height/6)))


def display_for(device):
    if device=='pc':
        if os.getenv('MACMONY_QUALITY')=='compat':return 1080,720,120
        return desktop_mode(os.getenv('MACMONY_DESKTOP',''),os.getenv('MACMONY_QUALITY','balanced'))
    if device=='phone' and os.getenv('MACMONY_LITE')=='1':
        return 480,1080,213
    return DISPLAY[device]


def venus_hostmem():
    """Pick a PCI window the hypervisor can address, independent of guest RAM."""
    # The virt machine's large PCI region starts at 512 GiB. On a 36-bit
    # IPA host the 2 GiB BAR can break enumeration of all VirtIO devices.
    # 256 MiB fits in low MMIO. This limits mappings, not the Metal heap.
    import ctypes
    try:
        hv=ctypes.CDLL('/System/Library/Frameworks/Hypervisor.framework/Hypervisor')
        bits=ctypes.c_uint32()
        if hv.hv_vm_config_get_max_ipa_size(ctypes.byref(bits))==0 and bits.value>=40:
            return '2G'
    except (OSError,AttributeError):
        pass
    return '256M'


def screen_socket(work,venus,scanout):
    return work/('venus.sock' if venus else 'scanout.sock' if scanout else 'display.sock')


def command(base, runtime, work, memory, cores, online=False, venus=None, scanout=False):
    width,height,dpi=display_for(base.name)
    if memory not in (3072,4096,6144,8192) or cores not in (2,4,6,8):
        raise ValueError('虚拟机配置错误')
    zone=Path('/etc/localtime').resolve().as_posix().partition('/zoneinfo/')[2]
    if not zone or not all(ch.isalnum() or ch in '/_+.-' for ch in zone):
        zone='UTC'
    glass=base.name=='pc' and os.getenv('MACMONY_GLASS')=='1'
    settings={'w':width,'h':height,'dpi':dpi,'hz':60,'apps':'all','glass':0 if glass else 2,
              'device.model':'HBN-AL10' if base.name=='phone' else 'HAD-W24',
              'battery':100,'charging':4,'slow':1,'anim':int(glass),'zone':zone}
    # Avoid stalls in the default software Vulkan buffer queue.
    if base.name=='phone' or max(width,height)==2560 or os.getenv('MACMONY_QUALITY')=='metal':
        settings['para']='persist.rosen.disableddgr.enabled=1'
    if venus:
        settings.update(rows='256,256,256,256,256',anim=1,para='persist.rosen.disableddgr.enabled=1')
    args=['qemu-system-aarch64','-no-user-config','-nodefaults','-no-reboot',
          '-machine','virt,accel=hvf,gic-version=3','-cpu','host','-m',str(memory),
          '-smp',str(cores),'-kernel',runtime/'kernel','-initrd',work/'initrd',
          '-serial','stdio','-display','none','-monitor','none',
          '-append','console=ttyAMA0 panic=-1 loglevel=6 '+' '.join(
              f'drmy.{k}={v}' for k,v in settings.items())]
    disks={n:base/(n+'.img') for n in DISKS}
    disks['guest']=runtime/'guest.erofs'
    disks['data']=base/'compat-data.img'
    for name,path in disks.items():
        if not path.is_file():raise FileNotFoundError('缺少分区 '+name)
        mode='discard=unmap,cache=writeback' if name=='data' else 'readonly=on'
        spec=f'if=none,format=raw,id={name},{mode},file='+str(path).replace(',',',,')
        args.extend(['-drive',spec,'-device',f'virtio-blk-pci,drive={name},serial={name}'])
    args.extend(['-device',f'virtio-gpu-pci,xres={width},yres={height}',
                 '-netdev','user,id=nic,restrict='+('off' if online else 'on'),'-device','virtio-net-pci,netdev=nic,romfile=',
                 '-device','virtio-rng-pci','-device','virtio-serial-pci'])
    for name,backend in [('ctl',f'socket,path={work}/ctl,server=on,wait=off'),('snd','null')]:
        args.extend(['-chardev',f'{backend},id={name}','-device',
                     f'virtserialport,chardev={name},name=moe.n4tsu.droidmony.{name}'])
    if venus:
        args[0]=venus/'bin/qemu-system-aarch64'
        args[args.index('-machine')+1]='virt,gic-version=3'
        args[args.index('-display')+1]='cocoa,gl=on'
        args.extend(['-accel','hvf,ipa-granule=4k'])
        args[args.index(f'virtio-gpu-pci,xres={width},yres={height}')]=(
            f'virtio-gpu-gl-pci,blob=true,venus=true,hostmem={venus_hostmem()},xres={width},yres={height}')
    screen=screen_socket(work,venus,scanout)
    if venus or scanout:
        args.extend(['-chardev',f'socket,id=mirror,path={screen},server=on,wait=off',
                     '-device','virtserialport,chardev=mirror,name=macmony.screen'])
    else:
        args.extend(['-vnc',f'unix:{screen}'])
    return args


def gesture(line,width,height):
    """Encode an allowlisted Macmony event, yielding (guest message, delay)."""
    if line.startswith('mouse '):
        parts=line.split()
        if len(parts)==4:
            kind,x,y=map(int,parts[1:])
            if ((kind==0 and max(abs(x),abs(y))<=4096) or
                (kind==1 and x in (0,1,2) and y in (0,1)) or
                (kind==2 and abs(x)<=20 and y==0)):
                yield f'M {kind} {x} {y}',0
        return
    keys={'power':116,'volumeUp':115,'volumeDown':114,'back':158}
    if line in keys:
        yield f'K {keys[line]} 1',.16
        yield f'K {keys[line]} 0',.04
        return
    if line=='lift':
        yield 'U 0',0
        return
    if line.startswith('point '):
        _,xs,ys=line.split()
        x,y=int(xs),int(ys)
        if 0<=x<=32767 and 0<=y<=32767:
            yield f'T 0 {x*(width-1)//32767} {y*(height-1)//32767}',0
        return
    if line.startswith('key '):
        _,code,state=line.split()
        if 1<=int(code)<=248 and state in ('0','1'):
            yield f'K {int(code)} {state}',0
        return
    holding=line=='recent'
    if line in ('home','recent'):
        line='drag 16384 32650 16384 17800 220'
    parts=line.split()
    if len(parts)==3 and parts[0]=='tap':
        a,b=map(int,parts[1:])
        x,y=a,b
        duration=.13
        n=2
    elif len(parts)==6 and parts[0]=='drag':
        a,b,x,y,t=map(int,parts[1:])
        duration=min(.8,max(.1,t/1000))
        n=max(4,round(duration*50))
    else:return
    if min(a,b,x,y)<0 or max(a,b,x,y)>32767:return
    for i in range(n+1):
        xx=((n-i)*a+i*x)*(width-1)//(32767*n)
        yy=((n-i)*b+i*y)*(height-1)//(32767*n)
        yield f'T 0 {xx} {yy}',(.52 if holding and i==n else duration/n)
    yield 'U 0',.02


class FrameWatch:
    """Probe only after clicks. A static desktop alone is not a fault."""
    def __init__(self):
        self.lock=threading.Lock()
        self.frames=None
        self.reset()

    def reset(self):
        with self.lock:
            self.clicks=0
            self.warning=False
            self.next_probe=None

    def click(self,now):
        with self.lock:
            if not self.clicks:
                self.first=now
                self.next_probe=now
            self.clicks+=1

    def probe(self,now):
        with self.lock:
            if self.next_probe is None or now<self.next_probe:return False
            self.next_probe=now+2
            return True

    def sample(self,count,now):
        with self.lock:
            previous,self.frames=self.frames,count
            if previous is not None and count!=previous:
                notify=self.warning
                self.clicks=0
                self.warning=False
                self.next_probe=None
                if notify:return 'resumed'
            elif self.clicks>=2 and now-self.first>=8 and not self.warning:
                self.warning=True
                return 'unresponsive'
            elif self.clicks==1 and now-self.first>=10:
                self.clicks=0
                self.next_probe=None


VEE_SHA256='316eee6b97b65fb95890b0772af814ea492c8c6305e5c1b8458cba38cba27082'
KK_VERSION='steamac-1.15.2-3'


def kk_ready(path,final=None):
    kk=path/'kk'
    try:
        if (kk/'.version').read_text().strip()!=KK_VERSION:
            return False
    except OSError:
        return False
    try:
        manifest='share/vulkan/icd.d/KosmicKrisp_icd.json'
        expected=str(((final or path)/'kk/lib/libvulkan_kosmickrisp.dylib').resolve())
        # Manifests contain absolute paths and can be stale after moving a VM.
        for base in (kk,path):
            if json.loads((base/manifest).read_text())['ICD']['library_path']!=expected:
                return False
        return ((kk/'lib/libvulkan_kosmickrisp.dylib').is_file()
                and not (path/'lib/libvulkan.1.dylib').is_symlink()
                and (path/'lib/libvulkan.1.dylib').read_bytes()==(kk/'lib/libvulkan.1.dylib').read_bytes())
    except (OSError,ValueError,KeyError,TypeError):
        return False


def install_kk(path, assets, final):
    src=assets/'venus/kk'
    if not all((src/p).is_file() for p in ('lib/libvulkan.1.dylib','lib/libvulkan_kosmickrisp.dylib')):
        raise RuntimeError('KosmicKrisp 运行组件缺失，请重新安装 Macmony')
    stage=path/'.kk-new'
    if stage.exists():
        shutil.rmtree(stage)
    shutil.copytree(src,stage)
    for p in (stage/'lib/libvulkan.1.dylib',stage/'lib/libvulkan_kosmickrisp.dylib'):
        p.chmod(0o755)
    # Vee loads lib/libvulkan.1.dylib by relative path. Keep its original
    # (MoltenVK) entry as a backup and put the Khronos loader in its place.
    target=path/'lib/libvulkan.1.dylib'
    backup=path/'lib/libvulkan.1.dylib.vee'
    if target.exists() or target.is_symlink():
        if backup.exists() or backup.is_symlink():
            target.unlink()
        else:
            target.rename(backup)
    shutil.copy2(stage/'lib/libvulkan.1.dylib',target)
    target.chmod(0o755)
    manifest=json.dumps({'file_format_version':'1.0.1','ICD':{
        'api_version':'1.4.363','library_path':str((final/'kk/lib/libvulkan_kosmickrisp.dylib').resolve())
    }},ensure_ascii=False)+'\n'
    for base in (stage,path):
        icd=base/'share/vulkan/icd.d/KosmicKrisp_icd.json'
        icd.parent.mkdir(parents=True,exist_ok=True)
        icd.write_text(manifest)
        # Vee's worker starts with a minimal environment, so the loader finds
        # drivers through the prefix's share/vulkan/icd.d. Disable its
        # MoltenVK fallback instead of relying on enumeration order.
        molten=base/'share/vulkan/icd.d/MoltenVK_icd.json'
        if molten.exists():
            molten.rename(base/'share/vulkan/icd.d/MoltenVK_icd.json.vee')
    (stage/'.version').write_text(KK_VERSION+'\n')
    old=path/'kk.old'
    if old.exists():
        shutil.rmtree(old)
    if (path/'kk').exists():
        (path/'kk').rename(old)
    stage.rename(path/'kk')
    if old.exists():
        shutil.rmtree(old)


def ensure_venus(root, assets, *, graphics=True):
    """Extract the pinned, signed Vee runtime and KosmicKrisp only when selected."""
    dest=root/'vee-11.1.4-7'
    def base_ready(path):
        return (all((path/p).is_file() and os.access(path/p,os.X_OK)
                    for p in ('bin/qemu-system-aarch64','libexec/virgl_render_server'))
                and (path/'lib/libMoltenVK.dylib').is_file() and (path/'share/qemu').is_dir())
    def ready(path):
        return base_ready(path) and (not graphics or kk_ready(path,dest))
    root.mkdir(parents=True,exist_ok=True)
    with (root/'.vee-install.lock').open('a+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if ready(dest):
            return dest
        if dest.exists():
            if not base_ready(dest):
                raise RuntimeError('Vee 运行组件不完整，请移走 runtimes/vee-11.1.4-7 后重试')
            print('正在准备 Vulkan → Metal 实验驱动…',flush=True)
            install_kk(dest,assets,dest)
            if not ready(dest):
                raise RuntimeError('KosmicKrisp 运行组件安装不完整')
            return dest
        archive=assets/'venus/vee.tar.gz'
        if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest()!=VEE_SHA256:
            raise RuntimeError('Vee 运行组件缺失或校验失败，请重新安装 Macmony')
        print('正在准备 Vulkan → Metal 实验驱动…' if graphics else '正在解压内置 QEMU…',flush=True)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            stage=Path(tmp)/'vee'
            stage.mkdir()
            subprocess.run(['/usr/bin/tar','-xzf',str(archive),'-C',str(stage)],check=True)
            if not base_ready(stage):
                raise RuntimeError('Vee 运行组件解压不完整')
            if graphics:
                install_kk(stage,assets,dest)
            if not ready(stage):
                raise RuntimeError('KosmicKrisp 运行组件安装不完整')
            stage.rename(dest)
    return dest


def session(base,runtime,assets,*,test_monitor=False):
    base=Path(base).resolve()
    runtime=Path(runtime).resolve()
    os.environ['PATH']='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'
    venus=None
    env=os.environ.copy()
    if base.name=='pc' and os.getenv('MACMONY_QUALITY') in ('venus','venus-fx'):
        shim=(Path(assets)/'venus/headless-cocoa.dylib').resolve()
        if not shim.is_file() or ':' in str(shim):
            raise RuntimeError('缺少可用的 Venus 无窗口组件，请重新构建 Macmony')
        venus=ensure_venus(runtime.parent,Path(assets))
        icd=str(venus/'kk/share/vulkan/icd.d/KosmicKrisp_icd.json')
        # A desktop can stop repainting after a single update. Dropping draws
        # during shader compilation leaves the first menu blank until reopened.
        env.update(MESA_KK_ASYNC_DRAWS='0',
                   RENDER_SERVER_EXEC_PATH=str(venus/'libexec/virgl_render_server'),
                   DYLD_INSERT_LIBRARIES=str(shim),
                   DYLD_FALLBACK_LIBRARY_PATH=str(venus/'kk/lib')+':'+str(venus/'lib'),
                   VK_DRIVER_FILES=icd,VK_ICD_FILENAMES=icd)
    bundled=None
    if not venus and not shutil.which('qemu-system-aarch64'):
        import platform
        if (platform.system()=='Darwin' and int(platform.mac_ver()[0].split('.')[0])>=26
                and (Path(assets)/'venus/vee.tar.gz').is_file()):
            bundled=ensure_venus(runtime.parent,Path(assets),graphics=False)
        else:
            raise RuntimeError('未找到 QEMU，请先安装 Homebrew 的 qemu 软件包')
    width,height,_=display_for(base.name)
    ram=int(os.getenv('MACMONY_RAM','4096'))
    cores=int(os.getenv('MACMONY_CPUS','4' if base.name=='pc' else '2'))
    with (base/'.vm-lock').open('a+b') as lock,tempfile.TemporaryDirectory(prefix='macmony-',dir='/tmp') as tmp:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('该设备已有虚拟机正在运行') from exc
        make_disk(runtime/'data.sparse',base/'compat-data.img')
        work=Path(tmp)
        (work/'initrd').write_bytes(initrd(assets,base.name,bool(venus)))
        scanout=not venus and wants_scanout(assets,base.name)
        args=command(base,runtime,work,ram,cores,os.getenv('MACMONY_NETWORK')=='1',venus,scanout)
        if bundled:
            args[0]=bundled/'bin/qemu-system-aarch64'
        screen=screen_socket(work,venus,scanout)
        if test_monitor:
            args.extend(['-qmp',f'unix:{work}/monitor,server=on,wait=off'])
            print('Diagnostic directory',tmp,flush=True)
        print('正在启动 HarmonyOS · 兼容运行时',flush=True)
        with (base/'harmony.log').open('wb') as log:
            vm=subprocess.Popen(args,env=env,start_new_session=True,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
            stopping=threading.Event()
            previous=signal.signal(signal.SIGTERM,lambda *_:stopping.set())
            try:
                for _ in range(900 if venus or bundled else 200):
                    if vm.poll() is not None or stopping.is_set():break
                    if (work/'ctl').exists() and screen.exists():break
                    time.sleep(.05)
                if stopping.is_set():return 0
                if vm.poll() is not None or not (work/'ctl').exists() or not screen.exists():
                    raise RuntimeError('虚拟机启动失败，请检查设备目录下的 harmony.log')
                with socket.socket(socket.AF_UNIX) as channel:
                    channel.connect(str(work/'ctl'))
                    if venus:
                        gpu=next(opt for opt in args if str(opt).startswith('virtio-gpu-gl-pci,'))
                        print(f'Venus · KosmicKrisp · {gpu}',flush=True)
                        print('@renderer '+str(vm.pid),flush=True)
                    print('@screen '+str(screen),flush=True)
                    send_lock=threading.Lock()
                    def send(data):
                        with send_lock:channel.sendall((data+'\n').encode())
                    watch=FrameWatch()
                    def inputs():
                        try:
                            pending=b''
                            while not stopping.is_set():
                                data=os.read(0,512)
                                if not data:
                                    if not test_monitor:stopping.set()
                                    return
                                lines=(pending+data).split(b'\n')
                                pending=lines.pop()
                                if len(pending)>64:pending=b'invalid '
                                for line in lines:
                                    try:
                                        if line.startswith(b"key "):keyboard_used.set()
                                        if line==b'lift' and started.is_set() and base.name=='pc':
                                            watch.click(time.monotonic())
                                            send('F')
                                        for payload,delay in gesture(line.decode('ascii'),width,height):
                                            send(payload)
                                            if delay:time.sleep(delay)
                                    except ValueError:
                                        continue
                        except (OSError,ValueError):return
                    started=threading.Event()
                    keyboard_used=threading.Event()
                    def events():
                        with channel.makefile('rb') as stream:
                            for raw in stream:
                                if raw.startswith(b'film'):continue
                                line=raw[:512].decode(errors='replace').strip()
                                if line.startswith('frames '):
                                    if line[7:].isdigit():
                                        change=watch.sample(int(line[7:]),time.monotonic())
                                        if change:print('@guest '+change,flush=True)
                                    continue
                                if line.startswith(('state preparing','state stopping','again ','asleep 1')):
                                    watch.reset()
                                if line.startswith(('pointer ready','state ','error ','apps ','again ','frames ','asleep ','reveal','hello ')):
                                    print('@guest '+line,flush=True)
                                if line=='state running':
                                    # The guest attaches its keyboard on the first K event.
                                    # A release with no preceding press produces no character.
                                    if base.name=='pc' and not keyboard_used.is_set():
                                        send('K 42 0')
                                        keyboard_used.set()
                                    started.set()
                                if line.startswith('hello '):
                                    send('N '+str(int(time.time()*1000)))
                                    print('@controls ready',flush=True)
                    for job in (events,inputs):threading.Thread(target=job,daemon=True).start()
                    renderer_failed=False
                    deadline=time.monotonic()+150
                    while vm.poll() is None and not stopping.wait(1):
                        if venus and not renderer_failed:
                            with (base/'harmony.log').open('rb') as diagnostics:
                                diagnostics.seek(max(0,os.fstat(diagnostics.fileno()).st_size-65536))
                                renderer_failed=b'DIED on signal' in diagnostics.read()
                            if renderer_failed:print('@guest renderer-failed',flush=True)
                        if watch.probe(time.monotonic()):
                            try:send('F')
                            except OSError:break
                        if deadline and time.monotonic()>deadline and not started.is_set():
                            print('@guest stalled',flush=True)
                            deadline=None
                    if stopping.is_set() and vm.poll() is None:
                        try:
                            send('OFF')
                            vm.wait(15)
                        except (OSError,subprocess.TimeoutExpired):pass
            finally:
                signal.signal(signal.SIGTERM,previous)
                if vm.poll() is None:vm.terminate()
                vm.wait()
        return 0 if stopping.is_set() else vm.returncode


def ensure_runtime(home):
    """Install a versioned external guest alongside, not inside, device data."""
    root=home/'runtimes'
    root.mkdir(exist_ok=True,parents=True)
    dest=root/f'iDroidmony-{VERSION}-mm1'
    with (root/'.lock').open('a+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if not dest.exists():
            print('正在获取 iDroidmony 的 Linux 运行组件（约 81 MB）…',flush=True)
            archive=root/f'iDroidmony-{VERSION}.ipa'
            subprocess.run(['/usr/bin/curl','-q','-fsSL','--proto','=https','--proto-redir','=https',
                            '--connect-timeout','20','--retry','3','--max-filesize','81449692',
                            '-o',archive,URL],check=True)
            install(archive,dest)
            archive.unlink()
        if (dest/'source-revision').read_text().strip()!=SOURCE:
            raise RuntimeError('运行组件版本不符')
        for name,expected in FILES.items():
            component=dest/name
            if (not component.is_file() or component.stat().st_size>384<<20
                or hashlib.sha256(component.read_bytes()).hexdigest()!=expected):
                raise ValueError('运行组件校验失败，请移走 runtimes 内对应的运行目录后重试')
        return dest
