// show() holds pm while drawing into panel. Only the sender copies pixels,
// and only when the previous write has finished. A burst of frames becomes
// one snapshot, including the last frame if the compositor goes idle.
#include <condition_variable>
#include <fcntl.h>

static std::condition_variable scanoutWake;
static bool scanoutOnline=false, scanoutPending=false; // protected by pm

static int scanout_port() {
    for(int attempt=0;attempt<50;attempt++){
        for(auto& p:list_dir("/sys/class/virtio-ports")){
            if(read_file("/sys/class/virtio-ports/"+p+"/name")!="macmony.screen\n") continue;
            int fd=open(("/dev/"+p).c_str(),O_WRONLY|O_CLOEXEC);
            if(fd>=0) return fd;
        }
        usleep(40000);
    }
    return -1;
}

static bool scanout_write(int fd,const std::vector<uint32_t>& image) {
    size_t size=image.size()*4, i=0;
    while(i<size){
        auto n=write(fd,(const char*)image.data()+i,size-i);
        if(n<0 && errno==EINTR) continue;
        if(n<0 && errno==EAGAIN){ usleep(2000); continue; }
        if(n<=0){
            say("scanout disconnected: %s",n<0?strerror(errno):"zero write");
            return false;
        }
        i+=(size_t)n;
    }
    return true;
}

static void scanout_send() {
    // The panel dimensions and pitch are fixed at screen_open().
    int fd=scanout_port();
    if(fd<0) return;
    say("scanout ready: %d",fd);
    const size_t pixels=(size_t)W*H;
    std::vector<uint32_t> image(pixels+4);
    image[0]=0x5852474d;
    image[1]=(uint32_t)W;
    image[2]=(uint32_t)H;
    image[3]=(uint32_t)pixels*4;
    std::unique_lock<std::mutex> lock(pm);
    scanoutOnline=scanoutPending=true;
    for(;;){
        scanoutWake.wait(lock,[]{return scanoutPending;});
        scanoutPending=false;
        if(panel.row==(size_t)W){
            memcpy(image.data()+4,panel.p,pixels*4);
        } else {
            for(int y=0;y<H;y++)
                memcpy(image.data()+4+(size_t)y*W,panel.p+(size_t)y*panel.row,(size_t)W*4);
        }
        lock.unlock();
        bool sent=scanout_write(fd,image);
        if(!sent){
            close(fd);
            usleep(250000);
            fd=scanout_port();
        }
        lock.lock();
        if(fd<0){
            scanoutOnline=false;
            flush(0,H);
            return;
        }
        // A new connection must start with a complete frame header, even
        // if the old connection stopped partway through a static frame.
        if(!sent) scanoutPending=true;
    }
}

static void macmony_present(const DMsg&,bool) {
    // The Mac checks the same bounds before accepting a packed RGBX frame.
    if(W<=0 || H<=0 || W>4096 || H>4096 || W*H>4096*2160 || panel.row<(size_t)W){
        flush(0,H);
        return;
    }
    static bool started=false;
    if(!started){
        std::thread(scanout_send).detach();
        started=true;
    }
    if(!scanoutOnline){
        // VNC needs the entire panel. Even when no layer covers a row,
        // show() cleared that row and the previous content must disappear.
        flush(0,H);
    } else if(!scanoutPending){
        scanoutPending=true;
        scanoutWake.notify_one();
    }
}
