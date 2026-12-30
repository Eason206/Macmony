"""Macmony Linux/HVF backend. No host disk passthrough, network or shared folders."""
import json
import fcntl
import threading
import controls
import os
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import tempfile
import zlib
from recovery import entries

DISKS = ('system', 'vendor', 'chip_prod', 'sys_prod', 'cust')
MODULES = ('virtio_pci_legacy_dev','virtio_pci_modern_dev','virtio_pci','virtio_blk')


def cpio(records):
    output = bytearray()
    for i, (name, mode, data) in enumerate([*records,('TRAILER!!!',0,b'')],1):
        encoded = name.encode()+b'\0'
        fields = [i,mode,0,0,1,0,len(data),0,0,0,0,len(encoded),0]
        output.extend(b'070701'+b''.join(b'%08x'%x for x in fields)+encoded)
        output.extend(bytes(-len(output)%4))
        output.extend(data)
        output.extend(bytes(-len(output)%4))
    return output


def recovery_ramdisk(image, assets):
    raw = image.read_bytes()
    compressed = raw[raw.index(b'\x1f\x8b\x08'):]
    dec = zlib.decompressobj(31)
    disk = dec.decompress(compressed,256<<20)
    if not dec.eof:
        raise ValueError('恢复分区解压失败')
    cfg = 'etc/init.without_two_stages.cfg'
    doc = json.loads(next(data for name,data in entries(raw) if str(name)==cfg))
    job = next(job for job in doc['jobs'] if job['name']=='post-init')
    # QEMU has no physical misc or userdata. Both live in guest RAM only.
    job['cmds'][:0] = [
        'mkdir /dev/block 0755 root root','mkdir /dev/block/by-name 0755 root root',
        'symlink /dev/block/ram0 /dev/block/by-name/misc',
        'symlink /dev/block/ram1 /dev/block/by-name/userdata']
    service=next(s for s in doc['services'] if s['name']=='updater')
    service['path']=['/bin/dispatch']
    overlay = cpio([(cfg,0o100644,json.dumps(doc).encode()),
                    ('bin/dispatch',0o100755,(assets/'dispatch').read_bytes()),
                    ('lib64/libmacmony.so',0o100755,(assets/'libmacmony.so').read_bytes())])
    return disk+bytes(-len(disk)%4)+overlay


def system_ramdisk(kernel,assets):
    records = [(d,0o40755,b'') for d in ('dev','sys','proc','base','system','vendor','chip_prod',
                                         'sys_prod','cust','data','storage','mnt','tmp','run','log','metadata','config','eng_system','eng_chipset','module_update','updater','preload','sec_storage','sbin','patch_hw','anco_hmos')]
    records.append(('stage',0o100755,(assets/'stage').read_bytes()))
    for driver in MODULES:
        module = kernel.parent/(driver+'.ko')
        if module.is_file():
            records.append((module.name,0o100644,module.read_bytes()))
    return cpio(records)


def boot_image(kernel,stub,width,height):
    image = kernel.read_bytes()
    if image[56:60]!=b'ARM\x64' or struct.unpack_from('<Q',image,8)[0]:
        raise ValueError('需要未压缩、加载偏移为零的 ARM64 Linux Image')
    prefix = bytearray(stub.read_bytes())
    length = max(len(image),struct.unpack_from('<Q',image,16)[0])
    struct.pack_into('<Q',prefix,16,(2<<20)+length)
    struct.pack_into('>III',prefix,len(prefix)-12,width,height,width*4)
    return prefix.ljust(2<<20,b'\0')+image


def framebuffer(dtb, width, height):
    fb='/chosen/framebuffer@fc000000'
    mem='/reserved-memory/scanout@fc000000'
    def put(*args):
        subprocess.run(['fdtput',*args],check=True)
    put('-cp',dtb,mem,fb)
    for parent in ('/chosen','/reserved-memory'):
        put(dtb,parent,'ranges')
        for name in ('#address-cells','#size-cells'):
            put('-t','i',dtb,parent,name,'2')
    put(dtb,mem,'no-map')
    for node in (mem,fb):
        put('-t','x',dtb,node,'reg','0','fc000000','0','800000')
    for key,value in [('compatible','simple-framebuffer'),('format','x8r8g8b8'),('status','okay')]:
        put('-t','s',dtb,fb,key,value)
    for key,value in [('width',width),('height',height),('stride',width*4)]:
        put('-t','i',dtb,fb,key,str(value))


def guest_data(base):
    """Create the guest-only writable ext4 disk once. Never format an existing image."""
    target = base/'userdata.img'
    if target.is_symlink():
        raise ValueError('不接受指向其他文件的用户数据盘')
    if target.is_file():
        if target.stat().st_size < 1<<30:
            raise ValueError('用户数据盘不完整，已保留原文件')
        return target
    mkfs = shutil.which('mkfs.ext4',path='/opt/homebrew/opt/e2fsprogs/sbin:/usr/local/opt/e2fsprogs/sbin:/usr/sbin')
    if not mkfs:
        raise FileNotFoundError('创建数据盘需要 e2fsprogs')
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        disk=Path(tmp)/'userdata'
        with disk.open('xb') as out:
            out.truncate(4<<30)
        subprocess.run([mkfs,'-q','-F','-b','4096','-L','userdata',disk],check=True)
        os.link(disk,target)
    return target


def run(base, assets, kernel, recovery=False, monitor=None):
    base=Path(base).resolve()
    if not Path(kernel).is_file():
        raise FileNotFoundError('未配置兼容的 ARM64 Linux Image')
    if not base.is_dir():
        raise FileNotFoundError('设备目录不存在')
    with (base/'.vm-lock').open('a+b') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('该设备已有虚拟机正在运行') from exc
        return launch(base, assets, kernel, recovery, monitor)


def launch(base, assets, kernel, recovery=False, monitor=None):
    base,assets,kernel = [Path(p).resolve() for p in (base,assets,kernel)]
    os.environ['PATH']='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'
    for name in ('fdtput','qemu-system-aarch64'):
        if not shutil.which(name):
            raise FileNotFoundError('缺少 QEMU 或 dtc，请安装 Homebrew 的 qemu 和 dtc')
    if not kernel.is_file():
        raise FileNotFoundError('未配置兼容的 ARM64 Linux Image')
    width,height = (720,1620) if base.name=='phone' else (1280,720)
    cpus=os.environ.get('MACMONY_CPUS','4')
    memory=os.environ.get('MACMONY_RAM','3072')
    if cpus not in ('2','4','6','8') or memory not in ('3072','4096','6144','8192'):
        raise ValueError('无效的虚拟机配置')
    machine='virt,accel=hvf,gic-version=3'
    common=['qemu-system-aarch64','-cpu','host','-smp',cpus,'-m',memory,'-nic','none','-device','ramfb','-device','virtio-keyboard-pci,addr=9','-device','virtio-tablet-pci,addr=10']
    with tempfile.TemporaryDirectory(prefix='macmony-',dir='/tmp') as tmp:
        work = Path(tmp)
        dtb = work/'vm.dtb'
        subprocess.run([*common,'-M',machine+',dumpdtb='+str(dtb),'-display','none'],check=True)
        framebuffer(dtb,width,height)
        (work/'Image').write_bytes(boot_image(kernel,assets/'scanout.bin',width,height))
        drives = []
        if recovery:
            img = base/('updater_ramdisk.img' if base.name=='phone' else 'updater_ramdisk_a.img')
            disk = recovery_ramdisk(img,assets)
            init = '/bin/init'
        else:
            disk = system_ramdisk(kernel,assets)
            init = '/stage'
            for index,name in enumerate(DISKS):
                img = base/(name+'.img')
                if not img.is_file():
                    raise FileNotFoundError(f'缺少 {name} 分区')
                drives += ['-drive',f'if=none,id=d{index},format=raw,readonly=on,file='+str(img).replace(',',',,'),
                           '-device',f'virtio-blk-pci,drive=d{index},addr={index+2}']
            data=guest_data(base)
            drives += ['-drive','if=none,id=userdisk,format=raw,file='+str(data).replace(',',',,'),
                       '-device','virtio-blk-pci,drive=userdisk,addr=7']
        (work/'ramdisk').write_bytes(disk)
        label='Recovery' if recovery else 'System'
        print('正在启动独立虚拟机 · '+label,flush=True)
        # Recovery uses an isolated development guest policy for virtual devices.
        cmdline='console=ttyAMA0 rdinit='+init+' panic=-1 loglevel=7 audit_backlog_limit=2048'
        if not recovery:
            cmdline+=' ohos.boot.hardware=virt ohos.boot.mode=normal ohos.boot.root_package=true'
        if recovery:
            cmdline+=' enforcing=0'
        display=['-display','cocoa','-monitor','none'] if monitor is None else [
            '-display','none','-monitor','unix:'+str(monitor)+',server=on,wait=off']
        embedded = monitor is None and base.name=='phone'
        if embedded:
            display=['-display','none','-vnc','unix:'+str(work/'display.sock'),'-monitor','none']
        qmp=work/'control.sock'
        cmd=[*common,'-qmp','unix:'+str(qmp)+',server=on,wait=off','-M',machine,'-dtb',dtb,'-kernel',work/'Image','-initrd',work/'ramdisk',
             '-append',cmdline,'-name','Macmony '+label,'-no-reboot','-serial','stdio',*display,*drives]
        with (base/('recovery.log' if recovery else 'boot.log')).open('w',buffering=1) as log:
            guest=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            if monitor is None:
                threading.Thread(target=controls.forward,args=(qmp,0,recovery),daemon=True).start()
            old=signal.signal(signal.SIGTERM,lambda *_: guest.terminate())
            fault=False
            try:
                for raw in guest.stdout:
                    line=raw.decode(errors='replace').strip()
                    if any(s in line for s in ('Kernel panic','Macmony: stopped at','ProcessCriticalProcessFault')) or (
                            not recovery and 'reboot: Restarting system' in line):
                        fault=True
                    if embedded and 'Initialized simpledrm' in line:
                        print('@screen '+str(work/'display.sock'),flush=True)
                        embedded=False
                    log.write(line+'\n')
                    if any(k in line for k in ('Macmony:', 'Kernel panic', 'ServiceExec ', 'simpledrm ', 'SAMGR:', 'ProcessCriticalProcessFault', 'qemu-system-','Run /')):
                        log.flush()
                        print(line,flush=True)
                code = guest.wait()
                if recovery and code==0 and not fault:
                    print('恢复环境已关闭',flush=True)
                if fault:
                    print(f'虚拟机启动中断，详情见设备目录下的 {Path(log.name).name}',flush=True)
                    return 70
                return code
            finally:
                signal.signal(signal.SIGTERM,old)
                if guest.poll() is None:
                    guest.terminate()
                    guest.wait()
