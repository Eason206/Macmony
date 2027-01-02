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
 VkPipelineStageFlags st[64];for(u32 j=0;j<n;j++)st[j]=VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
 VkSubmitInfo info={VK_STRUCTURE_TYPE_SUBMIT_INFO,nullptr,n,w,st,0,nullptr,0,nullptr};
 VkResult r=n ? D(vkQueueSubmit)(q,1,&info,VK_NULL_HANDLE) : VK_SUCCESS;
 if(!r)r=D(vkQueueWaitIdle)(q);
 note("wait",r);
 if(!r)publish(img);
 return r;}
'''+s[b:]
# Bind through the same staging path for direct, dedicated and deferred
# imports. A failed bind must release both mappings and the device memory.
def replace_once(old,new):
    global s
    if s.count(old)!=1:
        raise ValueError('Unexpected Vulkan source: '+old)
    s=s.replace(old,new)

replace_once('import(d,h->fd,w.head,o)','import(d,h->fd,w.head,o,h)')
replace_once('import(d,h->fd,nullptr,&own); if(!r)r=D(vkBindImageMemory)(d,*o,own,0)',
             'bindNative(d,*o,h,&own)')
replace_once('if(own)D(vkFreeMemory)(d,own,nullptr);','')
replace_once('import(d,nb->handle->fd,nullptr,&m); if(!r)r=D(vkBindImageMemory)(d,b[i].image,m,0)',
             'bindNative(d,b[i].image,nb->handle,&m)')
replace_once('if(VkResult r=D(vkBindImageMemory2)(d,1,b+i))return r;',
             'if(VkResult r=D(vkBindImageMemory2)(d,1,b+i))return r; '
             'associate(d,b[i].image,b[i].memory,b[i].memoryOffset);')
replace_once('const VkSemaphore*w,VkImage,int*fd','const VkSemaphore*w,VkImage img,int*fd')
replace_once('E(vkBindImageMemory2)','E(vkBindImageMemory),E(vkBindImageMemory2)')
replace_once('D(vkDestroyImage)(d,i,c);','if(k&&!p.own)forgetImage(d,i); D(vkDestroyImage)(d,i,c);')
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
if "macmony_present(" not in s and "mirror_frame();" not in s:
    assert s.count("flush(0,H); } } if(!frames++")==1
    s=s.replace('static void show(DMsg',(root/'stream.inc').read_text()+'\nstatic void show(DMsg')
    s=s.replace("flush(0,H); } } if(!frames++","mirror_frame(); } } if(!frames++")
p.write_text(s)
