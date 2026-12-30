// Single-connector KMS setup for simpledrm when no VT console is configured.
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <asm/unistd.h>
#include <sys/mman.h>
#include <errno.h>
static long invoke(long nr, long a,long b,long c,long d,long e,long f) {
    register long n asm("x8")=nr;
    register long p asm("x0")=a,q asm("x1")=b,r asm("x2")=c,t asm("x3")=d,u asm("x4")=e,v asm("x5")=f;
    asm volatile("svc 0":"+r"(p):"r"(n),"r"(q),"r"(r),"r"(t),"r"(u),"r"(v):"memory");
    return p;
}
#define open(path,mode) invoke(__NR_openat,AT_FDCWD,(long)(path),mode,0,0,0)
#define close(fd) invoke(__NR_close,fd,0,0,0,0,0)
#define read(fd,buf,size) invoke(__NR_read,fd,(long)(buf),size,0,0,0)
#define control(fd,op,arg) invoke(__NR_ioctl,fd,op,(long)(arg),0,0,0)
#define message(str) invoke(__NR_write,log,(long)(str),sizeof(str)-1,0,0,0)
static void sleep_ms(int ms){
    long ts[]={ms/1000,(ms%1000)*1000000L};
    invoke(__NR_nanosleep,(long)ts,0,0,0,0,0);
}
static int show(void) {
    int log=open("/dev/kmsg",O_WRONLY);
    int fd=open("/dev/dri/card0",O_RDWR);
    if(fd<0) {message("Macmony: no card0");return 1;}
#define RUN(op,arg) if(control(fd,DRM_IOCTL_MODE_##op,&arg)<0){message("Macmony: failed " #op);return 1;}
    unsigned connector=0,crtc=0;
    struct drm_mode_card_res r={.connector_id_ptr=(unsigned long)&connector,.count_connectors=1,.crtc_id_ptr=(unsigned long)&crtc,.count_crtcs=1};
    RUN(GETRESOURCES,r)
    struct drm_mode_modeinfo m={0};
    struct drm_mode_get_connector c={.connector_id=connector,.modes_ptr=(unsigned long)&m,.count_modes=1};
    RUN(GETCONNECTOR,c)
    struct drm_mode_crtc state={.crtc_id=crtc};
    RUN(GETCRTC,state)
    if(!m.hdisplay) return 1;
    struct drm_mode_create_dumb buf={.width=m.hdisplay,.height=m.vdisplay,.bpp=32};
    RUN(CREATE_DUMB,buf)
    struct drm_mode_fb_cmd frame={.handle=buf.handle,.width=buf.width,.height=buf.height,.bpp=32,.depth=24,.pitch=buf.pitch};
    RUN(ADDFB,frame)
    struct drm_mode_map_dumb map={.handle=buf.handle};
    RUN(MAP_DUMB,map)
    unsigned *px=(unsigned *)invoke(__NR_mmap,0,buf.size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,map.offset);
    if((unsigned long)px >= (unsigned long)-4095) return 1;
    state.fb_id=frame.fb_id;
    state.set_connectors_ptr=(unsigned long)&connector;
    state.count_connectors=1;
    state.mode_valid=1;
    state.mode=m;
    for(int attempt=0;attempt<120;attempt++){
        sleep_ms(250);
        int input=open("/tmp/mainpage.png",O_RDONLY);
        if(input<0) continue;
        unsigned char h[54];
        if(read(input,h,54)!=54||h[0]!='B'||h[1]!='M'||h[28]!=32){ close(input);continue;}
        int w=0,y=0;
        __builtin_memcpy(&w,h+18,4);
        __builtin_memcpy(&y,h+22,4);
        if(w!=m.hdisplay||(y!=m.vdisplay && y!=-m.vdisplay)) return 1;
        int row=0;
        for(;row<m.vdisplay;row++){
            unsigned dst=y<0?row:m.vdisplay-row-1;
            if(read(input,px+dst*(buf.pitch/4),4*w)!=4*w)break;
        }
        close(input);
        if(row!=m.vdisplay)continue;
        RUN(SETCRTC,state)
        message("Macmony: recovery snapshot presented");
        for(;;)sleep_ms(60000);
    }
    message("Macmony: no matching guest recovery frame");
    return 1;
}
void _start(void){
    invoke(__NR_exit,show(),0,0,0,0,0);
}
void *memcpy(void *to, const void *from, unsigned long count){
    for(unsigned long i=0;i<count;i++) ((char*)to)[i]=((const char*)from)[i];
    return to;
}
