#include <condition_variable>
static void mirror_frame() {
    static std::mutex gate;
    static std::condition_variable wake;
    static std::vector<uint32_t> nextFrame;
    static bool ready=false;
    static bool listening=[](){
        std::thread([]{
            int fd=-1;
            for(auto&p:list_dir("/sys/class/virtio-ports")){
                if(read_file("/sys/class/virtio-ports/"+p+"/name")=="macmony.screen\n")
                    fd=open(("/dev/"+p).c_str(),O_WRONLY|O_CLOEXEC);
            }
            say("mirror ready: %d",fd);
            if(fd<0)return;
            std::vector<uint32_t> image;
            for(;;){
                std::unique_lock<std::mutex> lock(gate);
                wake.wait(lock,[]{return ready;});
                image.swap(nextFrame);
                ready=false;
                lock.unlock();
                size_t size=image.size()*4,i=0;
                while(i<size){
                    auto n=write(fd,((char*)image.data())+i,size-i);
                    if(n<=0){if(errno==EINTR)continue;usleep(25000);continue;}
                    i+=(size_t)n;
                }
            }
        }).detach();
        return true;
    }();
    std::unique_lock<std::mutex> lock(gate,std::try_to_lock);
    if(!lock)return;
    nextFrame.resize((size_t)W*H+4);
    nextFrame[0]=0x5852474d; nextFrame[1]=W; nextFrame[2]=H; nextFrame[3]=W*H*4;
    for(int i=0;i<H;i++) memcpy(nextFrame.data()+4+(size_t)i*W,panel.p+(size_t)i*panel.row,W*4);
    ready=true;
    wake.notify_one();
}
