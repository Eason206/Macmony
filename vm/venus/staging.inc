static VkDeviceSize filmSize(const BufferHandle*h){
    return (VkDeviceSize)((h->width*4u+255u)&~255u)*h->height;
}
static u32 hostBits;
struct Shared {
    VkDevice dev;
    VkDeviceMemory mem;
    void *mapping,*native;
    size_t n;
    size_t capacity; int format;
    Shared*next;
    VkImage image;
    u32 height,stride,width;
    size_t start,pitch; // byte offset and row pitch of the bound linear image
};
static Shared *list=nullptr;
static Lock guard;
static void uploadFilm(Shared*v){
    if(!v->image||!v->pitch)return;
    unpackFilm((unsigned char*)v->mapping+v->start,v->capacity-v->start,v->pitch,
               (const unsigned char*)v->native,v->n,v->stride,v->width,v->height,v->format);
}
static size_t activeBytes(const Shared*v){
    switch(v->format){
        case 3:return (size_t)v->width*2;
        case 11:case 12:case 19:case 20:case 34:return (size_t)v->width*4;
        case 13:return (size_t)v->width*3;
        case 39:return (size_t)v->width*8;
        default:return 0;
    }
}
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
    if(filmFormat(bh->format)){
        if(bh->width>16384||bh->height>16384)return VK_ERROR_INVALID_EXTERNAL_HANDLE;
        if(size<filmSize(bh))size=filmSize(bh);
    }
    VkMemoryAllocateInfo ai={VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,nullptr,size,(u32)__builtin_ctz(mask)};
    VkResult r=D(vkAllocateMemory)(d,&ai,nullptr,out);
    note("alloc",r,size,mask);
    if(r)return r;
    void *m=nullptr;
    r=D(vkMapMemory)(d,*out,0,size,0,&m);
    if(r){note("map",r);D(vkFreeMemory)(d,*out,nullptr);return r;}
    void *native=mmap(nullptr,n,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(native==MAP_FAILED){D(vkUnmapMemory)(d,*out);D(vkFreeMemory)(d,*out,nullptr);return VK_ERROR_MEMORY_MAP_FAILED;}

    Shared *v=new Shared{d,*out,m,native,(size_t)n,(size_t)size,bh->format,nullptr};
    v->height=bh->height; v->width=bh->width; v->stride=bh->stride;
    if(!filmFormat(v->format)&&(!img||!activeBytes(v)))memcpy(m,native,n);
    note("mapped",img!=VK_NULL_HANDLE,bh->stride,bh->format);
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

// A linear image has a fixed layout for the lifetime of its binding. Query
// it once after a successful bind, not on every present or video barrier.
static void associate(VkDevice d,VkImage img,VkDeviceMemory mem,size_t off){
    guard.lock();
    for(Shared*v=list;v;v=v->next)if(v->dev==d&&v->mem==mem){
        VkImageSubresource sub{VK_IMAGE_ASPECT_COLOR_BIT,0,0};
        VkSubresourceLayout layout{};
        D(vkGetImageSubresourceLayout)(d,img,&sub,&layout);
        v->image=VK_NULL_HANDLE;
        if(!layout.rowPitch||off>=v->capacity||layout.offset>=v->capacity-off)break;
        v->image=img;
        v->start=off+layout.offset;
        v->pitch=layout.rowPitch;
        if(filmFormat(v->format))uploadFilm(v);
        else if(size_t width=activeBytes(v))
            copyRows((char*)v->mapping+v->start,v->capacity-v->start,v->pitch,
                     v->native,v->n,v->stride,width,v->height);
        break;
    }
    guard.unlock();
}
static void forgetImage(VkDevice d,VkImage img){
    guard.lock();
    for(Shared*v=list;v;v=v->next)
        if(v->dev==d&&v->image==img)v->image=VK_NULL_HANDLE;
    guard.unlock();
}
API VkResult x_vkBindImageMemory(VkDevice d,VkImage img,VkDeviceMemory mem,VkDeviceSize off){
    auto r=D(vkBindImageMemory)(d,img,mem,off);
    if(!r)associate(d,img,mem,off);
    return r;
}
static VkResult bindNative(VkDevice d,VkImage img,const BufferHandle*h,VkDeviceMemory*out){
    VkDeviceMemory mem=VK_NULL_HANDLE;
    VkResult r=import(d,h->fd,nullptr,&mem,h,img);
    if(r)return r;
    r=x_vkBindImageMemory(d,img,mem,0);
    if(r)x_vkFreeMemory(d,mem,nullptr);
    else *out=mem;
    return r;
}
static void publish(VkImage img){
    guard.lock();
    for(Shared*v=list;v;v=v->next)if(img&&v->image==img&&!filmFormat(v->format)){
        size_t width=activeBytes(v);
        if(!width)width=v->pitch<v->stride?v->pitch:v->stride;
        copyRows(v->native,v->n,v->stride,(char*)v->mapping+v->start,
                 v->capacity-v->start,v->pitch,width,v->height);
        break;
    }
    guard.unlock();
}

// A decoder recycles native buffers. Refresh the linear copy when the
// consumer takes ownership again, without touching ordinary RGB attachments.
API void x_vkCmdPipelineBarrier(VkCommandBuffer cb,VkPipelineStageFlags src,VkPipelineStageFlags dst,
    VkDependencyFlags flags,u32 nm,const VkMemoryBarrier*m,u32 nb,const VkBufferMemoryBarrier*b,
    u32 ni,const VkImageMemoryBarrier*i){
    if(ni){
        guard.lock();
        for(u32 j=0;j<ni;j++){
            if(i[j].newLayout!=VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL&&
               i[j].newLayout!=VK_IMAGE_LAYOUT_GENERAL)continue;
            for(Shared*v=list;v;v=v->next)
                if(v->image==i[j].image&&filmFormat(v->format))uploadFilm(v);
        }
        guard.unlock();
    }
    D(vkCmdPipelineBarrier)(cb,src,dst,flags,nm,m,nb,b,ni,i);
}
