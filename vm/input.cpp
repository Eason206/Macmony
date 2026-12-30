// Adapter for the recovery HDI v1 input ABI. Linux owns the key state.
// This module lives only in the transient recovery initramfs.
#include <linux/input.h>
#include <fcntl.h>
#include <unistd.h>
#include <dlfcn.h>
#include <sys/ioctl.h>
#include <stdint.h>
#include <stdio.h>
#include <pthread.h>
#include <poll.h>
#include <string.h>
#include <errno.h>
#undef errno
extern "C" int *__errno_location();
#define errno (*__errno_location())
#define EXPORT __attribute__((visibility("default")))
static int logfd=-1;
__attribute__((constructor)) static void initAdapter(){
    logfd=open("/dev/kmsg",O_WRONLY|O_CLOEXEC);
    dprintf(logfd,"Macmony: HDI adapter ready\n");
}
namespace OHOS {
class RefBase {
    unsigned char storage[96];
public:
    RefBase();
    virtual ~RefBase();
    virtual void RefPtrCallback();
    virtual void OnFirstStrongRef(const void*);
    virtual void OnLastStrongRef(const void*);
    virtual void OnLastWeakRef(const void*);
    virtual bool OnAttemptPromoted(const void*);
    virtual bool CanPromote();
    void IncStrongRef(const void*);
};
}
struct Node {unsigned id,kind;};
template<class T> struct Span {T *begin,*end,*limit;};
struct Packet { unsigned type,code; int value; uint64_t usec; };
static_assert(sizeof(Packet)==24);
struct Handler : virtual OHOS::RefBase {
    virtual ~Handler() = default;
    virtual int report(const Span<Packet>&,unsigned)=0;
};
static constexpr unsigned keyboard=1;
static unsigned panelWidth,panelHeight;
static void deliver(Handler &listener,Packet *p,unsigned n){
    Span<Packet> batch{p,p+n,p+n};
    listener.report(batch,keyboard);
}
static void *readKeys(void *context) {
    auto &listener=*static_cast<Handler*>(context);
    pollfd sources[2]={{-1,POLLIN,0},{-1,POLLIN,0}};
    for(int i=0;i<10;i++){
        char path[]="/dev/input/event0";
        path[16]+=i;
        int fd=open(path,O_RDONLY|O_CLOEXEC);
        if(fd<0)continue;
        char label[80]={};
        ioctl(fd,EVIOCGNAME(sizeof(label)),label);
        if(strstr(label,"Virtio Keyboard"))sources[0].fd=fd;
        else if(strstr(label,"Virtio Tablet"))sources[1].fd=fd;
        else close(fd);
    }
    if(sources[0].fd<0){dprintf(logfd,"Macmony: no Virtio keyboard\n");return nullptr;}
    dprintf(logfd,"Macmony: keyboard connected\n");
    input_absinfo range[2]={};
    for(int i=0;i<2;i++)ioctl(sources[1].fd,EVIOCGABS(i),&range[i]);
    int xy[2]={};
    bool pressed=false;
    while(true) {
        if(poll(sources,2,-1)<0){if(errno==EINTR)continue;break;}
        for(int i=0;i<2;i++) {
            if(!(sources[i].revents&POLLIN))continue;
            input_event event;
            if(read(sources[i].fd,&event,sizeof(event))!=sizeof(event))continue;
            uint64_t stamp=1000000ULL*event.time.tv_sec+event.time.tv_usec;
            if(i==0 && event.type==EV_KEY && event.value!=2){
                Packet pair[]={{EV_KEY,event.code,event.value,stamp},{EV_SYN,SYN_REPORT,0,stamp}};
                dprintf(logfd,"Macmony: key %d state %d\n",event.code,event.value);
                deliver(listener,pair,2);
            }
            if(i!=1)continue;
            if(event.type==EV_ABS && event.code<=ABS_Y && range[event.code].maximum>0){
                unsigned extent=event.code==ABS_X?panelWidth:panelHeight;
                xy[event.code]=int((extent-1)*event.value/range[event.code].maximum);
            }
            if(event.type==EV_KEY && event.code==BTN_LEFT) {
                pressed=event.value!=0;
                Packet touch[]={{EV_KEY,BTN_TOUCH,int(pressed),stamp},{EV_ABS,ABS_MT_POSITION_X,xy[0],stamp},
                    {EV_ABS,ABS_MT_POSITION_Y,xy[1],stamp},{EV_SYN,SYN_REPORT,0,stamp}};
                deliver(listener,touch,4);
                if(pressed){usleep(18000);deliver(listener,touch+1,3);}
            }
        }
    }
    for(auto &source:sources)if(source.fd>=0)close(source.fd);
    return nullptr;
}
class Input : virtual public OHOS::RefBase {
    bool started=false;
public:
    virtual ~Input() =default;
    virtual int list(Span<Node>& nodes){
        if(!nodes.begin) {
            nodes.begin=new Node{keyboard,0};
            nodes.limit=nodes.end=nodes.begin+1;
        }
        return 0;
    }
    virtual int enable(unsigned) {return 0;}
    virtual int disable(unsigned){return 0;}
    virtual int device(){return -ENOTSUP;}
    virtual int powerMode(){return -ENOTSUP;}
    virtual int getPower(){return -ENOTSUP;}
    virtual int type(){return -ENOTSUP;}
    virtual int chip(){return -ENOTSUP;}
    virtual int vendor(){return -ENOTSUP;}
    virtual int test(){return -ENOTSUP;}
    virtual int gesture(){return -ENOTSUP;}
    virtual int capacitor(){return -ENOTSUP;}
    virtual int extra(){return -ENOTSUP;}
    virtual int config(){return -ENOTSUP;}
    virtual int subscribe(unsigned id,Handler *const& handler) {
        if(!handler || started || id!=keyboard) return 0;
        handler->IncStrongRef(this);
        pthread_t thread;
        if(pthread_create(&thread,nullptr,readKeys,handler)!=0) return -EIO;
        pthread_detach(thread);
        started=true;
        return 0;
    }
    virtual int unsubscribe(){return 0;}
    virtual int hotplug(){return -ENOTSUP;}
    virtual int endHotplug(){return 0;}
    virtual int version(){return -ENOTSUP;}
};
struct Result {
    Input *value;
    ~Result(){}
};
namespace OHOS::HDI::Input::V1_0 {
struct IInputInterfaces {static EXPORT Result Get(bool);};
Result IInputInterfaces::Get(bool) {
    static ::Input *device=nullptr;
    if(!device) {
        device=new ::Input();
        device->IncStrongRef(&device);
    }
    device->IncStrongRef(nullptr);
    return {device};
}
}
#include <drm/drm.h>
#include <drm/drm_mode.h>
extern "C" EXPORT int drmModeAddFB2(int fd,unsigned width,unsigned height,unsigned fmt,unsigned *handles,unsigned *pitches,unsigned *offsets,unsigned *id,unsigned flags){
    auto add=reinterpret_cast<decltype(&drmModeAddFB2)>(dlsym(RTLD_NEXT,"drmModeAddFB2"));
    if(!add) return -ENOSYS;
    panelWidth=width;panelHeight=height;
    // The virtual display has no alpha plane. The recovery primary buffer
    // is opaque, so XRGB8888 preserves the colour bytes without conversion.
    if(fmt!=0x34325241) return add(fd,width,height,fmt,handles,pitches,offsets,id,flags);
    unsigned h[4]={*handles},p[4]={*pitches},o[4]={*offsets};
    int r=add(fd,width,height,0x34325258,h,p,o,id,0);
    dprintf(logfd,"Macmony: fb %u x %u fmt %x h %u pitch %u off %u id %u flags %u result %d\n",width,height,fmt,*handles,*pitches,*offsets,*id,flags,r);
    return r;
}
static int drmfd;
static unsigned screen;
static void *flush(void *) {
    drm_mode_fb_dirty_cmd dirty{};
    dirty.fb_id=screen;
    while(true){
        usleep(50000);
        if(ioctl(drmfd,DRM_IOCTL_MODE_DIRTYFB,&dirty)!=0){
            dprintf(logfd,"Macmony: dirtyfb error %d\n",errno);
            return nullptr;
        }
    }
}
extern "C" EXPORT int drmModeSetCrtc(int fd,unsigned id,unsigned fb,unsigned x,unsigned y,unsigned *con,int n,void *mode) {
    auto real=reinterpret_cast<decltype(&drmModeSetCrtc)>(dlsym(RTLD_NEXT,"drmModeSetCrtc"));
    if(!real)return -1;
    int rc=real(fd,id,fb,x,y,con,n,mode);
    if(rc) dprintf(logfd,"Macmony: display error %d\n",rc);
    if(!rc && fb && !screen){
        drmfd=fd;screen=fb;
        pthread_t t;
        if(!pthread_create(&t,nullptr,flush,nullptr)){
            pthread_detach(t);
            dprintf(logfd,"Macmony: live display connected\n");
        }
    }
    return rc;
}
