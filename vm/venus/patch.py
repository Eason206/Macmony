from pathlib import Path
# Adapt the pinned upstream Vulkan front only in a disposable source tree.
root=Path(__file__).resolve().parent
p=Path('drivers/vulkan/icd.cc')
s=p.read_text().replace('#define API static', '#define note(...) ((void)0)\n#define API static')
s=s[:s.index('static VkResult import(')]+(root/'video.inc').read_text()+(root/'rows.inc').read_text()+(root/'staging.inc').read_text()+s[s.index('API VkResult x_vkAllocateMemory'):]
s=s.replace('if(!dev0)dev0=*o;', '''if(!dev0)dev0=*o;
 VkPhysicalDeviceMemoryProperties mp{};
 I(vkGetPhysicalDeviceMemoryProperties)(p,&mp);
 for(u32 z=0;z<mp.memoryTypeCount;z++)if((mp.memoryTypes[z].propertyFlags&6)==6)hostBits|=1u<<z;
 note("mask",hostBits);''').replace('o->memoryTypeBits=fd_types(d,h->fd);','o->memoryTypeBits=hostBits;')
s=s.replace('k.pNext=&e; k.tiling=VK_IMAGE_TILING_DRM_FORMAT_MODIFIER_EXT;', 'k.pNext=nullptr; k.tiling=VK_IMAGE_TILING_LINEAR;')
s=s.replace('D(vkFreeMemory)(d,p.own,nullptr)','x_vkFreeMemory(d,p.own,nullptr)').replace('E(vkAllocateMemory),','E(vkAllocateMemory),E(vkFreeMemory),E(vkCmdPipelineBarrier),')
a=s.index('static VkSemaphore ring')
b=s.index('API VkResult x_vkSetFrontWindow',a)
s=s[:a]+'''if(fd)*fd=-1;
 if(n>64)return VK_ERROR_TOO_MANY_OBJECTS;
 VkPipelineStageFlags st[64];for(auto&x:st)x=VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
 VkSubmitInfo info={VK_STRUCTURE_TYPE_SUBMIT_INFO,nullptr,n,w,st,0,nullptr,0,nullptr};
 VkResult r=D(vkQueueSubmit)(q,1,&info,VK_NULL_HANDLE);
 if(!r)r=D(vkQueueWaitIdle)(q);
 note("wait",r);
 if(!r)publish(img);
 return r;}
'''+s[b:]
s=s.replace('import(d,h->fd,w.head,o)','import(d,h->fd,w.head,o,h)').replace('import(d,h->fd,nullptr,&own)','import(d,h->fd,nullptr,&own,h,*o)').replace('import(d,nb->handle->fd,nullptr,&m)','import(d,nb->handle->fd,nullptr,&m,nb->handle,b[i].image)').replace('const VkSemaphore*w,VkImage,int*fd','const VkSemaphore*w,VkImage img,int*fd').replace('E(vkBindImageMemory2)','E(vkBindImageMemory),E(vkBindImageMemory2)').replace('if(!b[i].memory)continue;', 'if(!b[i].memory)continue; associate(d,b[i].image,b[i].memory,b[i].memoryOffset);')
assert 'f->format=yuv?VK_FORMAT_UNDEFINED:vkfmt(m)' in s
s=s.replace('f->format=yuv?VK_FORMAT_UNDEFINED:vkfmt(m)', 'if(yuv){o->allocationSize=filmSize(h);yuv=false;} f->format=filmFormat(m)?VK_FORMAT_R8G8B8A8_UNORM:vkfmt(m)')
assert s.count('u32 px=yuv?')==1
s=s.replace('u32 px=yuv?', 'if(filmFormat(fmt)){k.format=VK_FORMAT_R8G8B8A8_UNORM;yuv=false;} u32 px=yuv?')
entry='API VkResult x_vkCreateImage(VkDevice d,const VkImageCreateInfo*ci,const VkAllocationCallbacks*c,VkImage*o){'
assert s.count(entry)==1
s=s.replace(entry,(root/'extent.inc').read_text()+entry+"""
 if(!ci||!o)return VK_ERROR_INITIALIZATION_FAILED;
 const auto extent=ci->extent;
 if(!validImageExtent(extent.width,extent.height,extent.depth,ci->mipLevels,ci->arrayLayers)){
    *o=VK_NULL_HANDLE;
    LOG(5,"Skipped invalid image %{public}ux%{public}u",extent.width,extent.height);
    return VK_ERROR_FORMAT_NOT_SUPPORTED;
 }
""")
p.write_text(s)

p=Path("ios/guest/prepare.cc")
s=p.read_text()
marker='if(!write_file(gen(p+"vulkan.tu.so")'
assert s.count(marker)==1
p.write_text(s.replace(marker,'write_file(gen(p+"vulkan.msh.so"),read_file("/front.so"),0755); '+marker))
p=Path("ios/guest/host.cc")
s=p.read_text()
if 'unlink("/dev/dma_heap/system");' in s:
    s=s.replace('unlink("/dev/dma_heap/system");','/* Keep the CPU-visible DMA heap for the bridge. */')
p.write_text(s)
p=Path("ios/guest/screen.cc")
s=p.read_text()
if "mirror_frame();" not in s:
    assert s.count("flush(0,H); } } if(!frames++")==1
    s=s.replace('static void show(DMsg',(root/'stream.inc').read_text()+'\nstatic void show(DMsg')
    s=s.replace("flush(0,H); } } if(!frames++","mirror_frame(); } } if(!frames++")
p.write_text(s)
