// c++ -std=c++20 -pthread Tests/FastScanTest.cpp -o /tmp/fastscan-test && /tmp/fastscan-test
#include <cassert>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <mutex>
#include <string>
#include <thread>
#include <unistd.h>
#include <vector>

namespace test {
using namespace std::chrono_literals;

// screen.cc owns the panel and holds pm through composition and presentation.
struct DMsg {};
static constexpr int W=3, H=2;
static uint32_t pixels[(W+2)*H];
static struct { uint32_t *p; size_t row; } panel{pixels,W+2};
static std::mutex pm;
static int flushes=0;
static size_t copied=0;
static void *memcpy(void* dst,const void* src,size_t n) {
    copied+=n;
    return std::memcpy(dst,src,n);
}
static std::condition_variable flushed;
static void flush(int first,int last) {
    assert(first==0 && last==H);
    ++flushes;
    flushed.notify_one();
}

static void say(const char*,...) {}
static std::vector<std::string> list_dir(const std::string&) { return {"vport0p2"}; }
static std::string read_file(const std::string&) { return "macmony.screen\n"; }
static int open(const char*,int) {
    static int attempts=0;
    return ++attempts<=2 ? 42 : -1;
}
static int usleep(useconds_t) { return 0; }
static int close(int fd) { assert(fd==42); return 0; }

// Hold the first write while the compositor submits more frames. Split
// headers and pixels across writes, interrupt one write, then lose the port.
static std::mutex port;
static std::condition_variable changed;
static bool stalled=false, resume=false;
static std::vector<uint8_t> bytes;
static constexpr size_t frameBytes=(4+W*H)*4;
static ssize_t write(int fd,const void* p,size_t n) {
    assert(fd==42);
    std::unique_lock lock(port);
    if(!stalled){
        stalled=true;
        changed.notify_one();
        bool released=changed.wait_for(lock,5s,[]{return resume;});
        assert(released);
        errno=EINTR;
        return -1;
    }
    if(bytes.size()==3*frameBytes+7){
        static bool retried=false;
        if(!retried){
            retried=true;
            bytes.resize(3*frameBytes); // discard the disconnected client's partial header
            errno=EIO;
            return -1;
        }
    }
    if(bytes.size()==4*frameBytes){ errno=EIO; return -1; }
    size_t count=n<7?n:7;
    const auto *data=static_cast<const uint8_t*>(p);
    bytes.insert(bytes.end(),data,data+count);
    changed.notify_one();
    return (ssize_t)count;
}

#include "../vm/guest/fastscan.inc"

static void show(uint32_t value) {
    std::lock_guard lock(pm);
    for(int y=0;y<H;y++) for(int x=0;x<W;x++)
        panel.p[y*panel.row+x]=value+y*W+x;
    macmony_present(DMsg{},false);
}

static void check(size_t index,uint32_t value) {
    std::unique_lock lock(port);
    bool sent=changed.wait_for(lock,5s,[&]{return bytes.size()>=(index+1)*frameBytes;});
    assert(sent);
    uint32_t expected[4+W*H]={0x5852474d,W,H,W*H*4};
    for(int i=0;i<W*H;i++) expected[i+4]=value+i;
    assert(!memcmp(bytes.data()+index*frameBytes,expected,frameBytes));
}

static void run() {
    show(10);
    {
        std::unique_lock lock(port);
        bool blocked=changed.wait_for(lock,5s,[]{return stalled;});
        assert(blocked);
    }
    for(int i=11;i<=100;i++) show(i);
    {
        std::lock_guard lock(port);
        resume=true;
        changed.notify_one();
    }
    check(0,10);
    check(1,100); // no backlog, and idle after the burst still delivers the last frame
    {
        std::lock_guard lock(pm);
        assert(flushes==1); // only the initial frame went through DRM
        assert(copied==2*W*H*4); // 91 updates, two snapshots, no padding in either
        panel.row=W; // also exercise the contiguous copy
    }
    show(101);
    check(2,101);
    show(102);
    check(3,102); // after losing the first seven bytes, the next client gets a full frame
    show(103);
    {
        std::unique_lock lock(pm);
        bool fallback=flushed.wait_for(lock,5s,[]{return flushes==2;});
        assert(fallback);
    }
    show(104);
    assert(flushes==3);
}
}

int main() { test::run(); }
