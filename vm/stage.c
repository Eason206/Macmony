// Macmony: minimal Linux PID 1 for a disposable QEMU virt machine.
// Mount only virtual drives, all read-only. No host shares or host devices.
typedef unsigned long Word;
static long call(long n,Word a,Word b,Word c,Word d,Word e) {
    register long nr asm("x8")=n;
    register Word x0 asm("x0")=a,x1 asm("x1")=b,x2 asm("x2")=c,x3 asm("x3")=d,x4 asm("x4")=e;
    asm volatile("svc 0":"+r"(x0):"r"(nr),"r"(x1),"r"(x2),"r"(x3),"r"(x4):"memory");
    return x0;
}
#define sc(n,a,b,c,d,e) call(n,(Word)(a),(Word)(b),(Word)(c),(Word)(d),(Word)(e))
static void msg(const char *s) {
    Word n=0;
    while(s[n]) n++;
    sc(64,2,s,n,0,0);
}
static void stop(const char *s) {
    msg("Macmony: stopped at "); msg(s); msg("\n");
    sc(142,0xfee1dead,672274793,0x4321fedc,0,0);
    for (;;) sc(124,0,0,0,0,0);
}
static long openfile(const char *name) { return sc(56,-100,name,0,0,0); }
static int exists(const char *path) {
    long fd=openfile(path);
    if(fd<0) return 0;
    sc(57,fd,0,0,0,0);
    return 1;
}
static void module(const char *name) {
    long fd=openfile(name);
    if(fd<0) return; // a driver can be built into the kernel
    long r=sc(273,fd,"",0,0,0);
    sc(57,fd,0,0,0,0);
    if(r && r!=-17) stop(name);
}
static void linkto(const char *src,const char *dst) {
    if(sc(36,src,-100,dst,0,0)<0) stop(dst);
}
// Linux Binder devices are registered by the kernel. Preserve their actual
// device numbers while switching from early devtmpfs to ueventd-managed tmpfs.
static const char *ipc[]={"/dev/binder","/dev/hwbinder","/dev/vndbinder","/dev/access_token_id"};
static unsigned long device_numbers[4];
static void detect_ipc(void) {
    for(int i=0;i<4;i++) {
        Word st[16];
        if(sc(79,-100,ipc[i],st,0,0)==0) device_numbers[i]=st[4];
    }
}
static void init_binder(void) {
    if(!device_numbers[0])stop("native binder missing");
    for(int i=0;i<4;i++) {
        if(device_numbers[i] && sc(33,-100,ipc[i],0020600,device_numbers[i],0)<0)stop(ipc[i]);
    }
    msg("Macmony: guest IPC devices registered\n");
}
static void partition(const char *disk,const char *where) {
    long delay[]={0,50000000};
    for(int i=0;i<100 && !exists(disk);i++) sc(101,delay,0,0,0,0);
    if(sc(40,disk,where,"erofs",1,0)<0 && sc(40,disk,where,"ext4",1,"noload")<0) stop(disk);
    msg("Macmony: mounted "); msg(where); msg("\n");
}
void _start(void) {
    msg("Macmony: starting ARM64 guest\n");
    if(sc(40,"devtmpfs","/dev","devtmpfs",0,0)<0) stop("/dev");
    sc(40,"proc","/proc","proc",0,0);
    sc(40,"sysfs","/sys","sysfs",0,0);
    if(sc(40,"selinuxfs","/sys/fs/selinux","selinuxfs",0,0)<0)stop("mount selinuxfs");
    module("/virtio_pci_legacy_dev.ko");
    module("/virtio_pci_modern_dev.ko");
    module("/virtio_pci.ko");
    module("/virtio_blk.ko");

    detect_ipc();
    sc(40,"tmpfs","/log","tmpfs",0,"mode=0755");

    partition("/dev/vda","/base");
    const char *system=exists("/base/system/bin/init")?"/base/system":"/base";
    if(sc(40,system,"/system",0,4096,0)<0) stop("/system");
    partition("/dev/vdb","/vendor");
    partition("/dev/vdc","/chip_prod");
    partition("/dev/vdd","/sys_prod");
    partition("/dev/vde","/cust");
    if(sc(40,"/dev/vdf","/data","ext4",1030,0)<0)stop("mount userdata");
    // HarmonyOS ueventd owns /dev. Discard the bootstrap devtmpfs once
    // the virtio volumes are mounted, then create only early console nodes.
    if(sc(39,"/dev",2,0,0,0)<0)stop("detach bootstrap dev");
    if(sc(40,"tmpfs","/dev","tmpfs",0,"mode=0755")<0)stop("mount dev tmpfs");
    sc(166,0,0,0,0,0);
    sc(33,-100,"/dev/console",0020600,0x501,0);
    sc(33,-100,"/dev/null",0020666,0x103,0);
    sc(33,-100,"/dev/zero",0020666,0x105,0);
    sc(33,-100,"/dev/kmsg",0020600,0x10b,0);
    sc(33,-100,"/dev/random",0020666,0x108,0);
    sc(33,-100,"/dev/urandom",0020666,0x109,0);
    sc(34,-100,"/dev/block",0755,0,0);
    sc(34,-100,"/dev/block/by-name",0755,0,0);
    linkto("/dev/block/ram0","/dev/block/by-name/misc");
    sc(34,-100,"/dev/pts",0755,0,0);
    sc(40,"devpts","/dev/pts","devpts",0,0);
    init_binder();
    sc(166,0022,0,0,0,0);
    linkto("system/bin","/bin");
    linkto("system/etc","/etc");
    linkto("system/lib","/lib");
    linkto("system/usr","/usr");
    linkto("vendor","/chipset");
    linkto("system/bin/init","/init");
    const char *args[]={"/bin/init","--second-stage","0",0};
    const char *env[]={"PATH=/system/bin:/vendor/bin:/bin","LD_LIBRARY_PATH=/system/lib64:/system/lib64/platformsdk:/system/lib64/ndk:/vendor/lib64",0};
    msg("Macmony: entering /bin/init\n");
    sc(221,args[0],args,env,0,0);
    stop("execve /bin/init");
}
