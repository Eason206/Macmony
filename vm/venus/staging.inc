static u32 hostBits;
struct Shared {
    VkDevice dev;
    VkDeviceMemory mem;
    void *mapping,*native;
    size_t n;
    Shared*next;
    VkImage image;
    u32 height,stride,width;
};
static Shared *list=nullptr;
static Lock guard;
static VkResult import(VkDevice d,int fd,const void*next,VkDeviceMemory*out,const BufferHandle*bh,VkImage img=VK_NULL_HANDLE){
    off_t n=lseek(fd,0,SEEK_END);
    if(n<=0||n>512*1024*1024||!hostBits||bh->height<=0||bh->stride<=0||bh->width<=0)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
    auto a=(const VkMemoryDedicatedAllocateInfo*)find(next,VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO);
    VkMemoryRequirements req{};
    if(!img && a)img=a->image;
    if(img)D(vkGetImageMemoryRequirements)(d,img,&req);
    u32 mask=hostBits & (req.memoryTypeBits?req.memoryTypeBits:~0u);
    if(!mask)return VK_ERROR_FEATURE_NOT_PRESENT;
    VkDeviceSize size=(((VkDeviceSize)n>req.size?(VkDeviceSize)n:req.size)+65535)&~65535ull;
    VkMemoryAllocateInfo ai={VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,nullptr,size,(u32)__builtin_ctz(mask)};
    VkResult r=D(vkAllocateMemory)(d,&ai,nullptr,out);
    note("alloc",r,size,mask);
    if(r)return r;
    void *m=nullptr;
    r=D(vkMapMemory)(d,*out,0,size,0,&m);
    if(r){note("map",r);D(vkFreeMemory)(d,*out,nullptr);return r;}
    void *native=mmap(nullptr,n,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(native==MAP_FAILED){D(vkUnmapMemory)(d,*out);D(vkFreeMemory)(d,*out,nullptr);return VK_ERROR_MEMORY_MAP_FAILED;}
    memcpy(m,native,n);
    Shared *v=new Shared{d,*out,m,native,(size_t)n,nullptr};
    v->image=img?img:(a?a->image:VK_NULL_HANDLE);
    v->height=bh->height; v->width=bh->width; v->stride=bh->stride;
    note("mapped",v->image!=VK_NULL_HANDLE,bh->stride,bh->format);
    guard.lock();v->next=list;list=v;guard.unlock();
    return VK_SUCCESS;
}
static void releaseMapping(VkDevice d,VkDeviceMemory mem){
    guard.lock();
    for(Shared**it=&list;*it;it=&(*it)->next){
        auto *v=*it;
        if(v->dev==d&&v->mem==mem){
            *it=v->next;guard.unlock();
            D(vkUnmapMemory)(d,mem);munmap(v->native,v->n);delete v;return;
        }
    }
    guard.unlock();
}
API void x_vkFreeMemory(VkDevice d,VkDeviceMemory m,const VkAllocationCallbacks*c){
    releaseMapping(d,m);D(vkFreeMemory)(d,m,c);
}

static void associate(VkDevice d,VkImage img,VkDeviceMemory mem){
    guard.lock();
    for(Shared*v=list;v;v=v->next)if(v->dev==d&&v->mem==mem)v->image=img;
    guard.unlock();
}
API VkResult x_vkBindImageMemory(VkDevice d,VkImage img,VkDeviceMemory mem,VkDeviceSize off){
    auto r=D(vkBindImageMemory)(d,img,mem,off);
    if(!r)associate(d,img,mem);
    return r;
}
static void publish(VkImage img){
    guard.lock();
    for(Shared*v=list;v;v=v->next)if(img && v->image==img){
        VkImageSubresource sub{VK_IMAGE_ASPECT_COLOR_BIT,0,0};
        VkSubresourceLayout layout{};
        D(vkGetImageSubresourceLayout)(v->dev,img,&sub,&layout);
        note("publish",layout.rowPitch,layout.offset,v->stride);
        size_t n=layout.rowPitch<v->stride?layout.rowPitch:v->stride;
        if(n&&layout.offset<=v->n&&layout.rowPitch<=(v->n-layout.offset)/v->height&&v->stride<=v->n/v->height){
            for(u32 i=0;i<v->height;i++)memcpy((char*)v->native+(size_t)v->stride*i,(char*)v->mapping+layout.offset+layout.rowPitch*i,n);
        }
        guard.unlock();return;
    }
    guard.unlock();
    note("unbound");
}
