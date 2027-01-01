"""Bind Vulkan queries while the ICD instance is alive, before applications
create and destroy additional Vulkan instances on different threads."""
from pathlib import Path
p=Path('drivers/vulkan/icd.cc')
s=p.read_text()
a=s.index('API VkResult x_vkEnumerateDeviceExtensionProperties')
b=s.index('API VkResult x_vkCreateDevice',a)
s=s[:a]+'''API VkResult x_vkEnumerateDeviceExtensionProperties(VkPhysicalDevice p,const char*layer,u32*n,VkExtensionProperties*o) {
    if (!n || !p) return VK_ERROR_INITIALIZATION_FAILED;
    auto f=__atomic_load_n(&enumerateExt,__ATOMIC_ACQUIRE);
    if (!f) return VK_ERROR_INITIALIZATION_FAILED;
    if (layer && *layer) return f(p,layer,n,o);
    u32 count=0;
    VkResult r=f(p,nullptr,&count,nullptr);
    if (r!=VK_SUCCESS) return r;
    if (count>65536) return VK_ERROR_OUT_OF_HOST_MEMORY;
    if (!o) { *n=count+2; return VK_SUCCESS; }
    u32 capacity=*n,written=capacity<count ? capacity:count;
    r=f(p,nullptr,&written,o);
    if (r!=VK_SUCCESS) { *n=written; return r; }
    for (const auto& extra:own) {
        if (written==capacity) { *n=written; return VK_INCOMPLETE; }
        o[written++]=extra;
    }
    *n=written;
    return VK_SUCCESS;
}
'''+s[b:]
assert s.count('if(!r)inst=*o;')==1
s=s.replace('API VkResult x_vkCreateInstance(', 'static PFN_vkEnumerateDeviceExtensionProperties enumerateExt;\nAPI VkResult x_vkCreateInstance(')
s=s.replace('if(!r)inst=*o;', '''if(!r){
    inst=*o;
    auto f=(PFN_vkEnumerateDeviceExtensionProperties)tu_gipa(*o,"vkEnumerateDeviceExtensionProperties");
    if(f)__atomic_store_n(&enumerateExt,f,__ATOMIC_RELEASE);
}''')
p.write_text(s)
