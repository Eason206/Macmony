// Macmony adaptation for the PC product. Compiled in iDroidmony's guest
// preparation translation unit. Everything written here is in its generated
// overlay; Huawei's mounted images remain read-only.
#include "usbport.inc"
static void macmony_pc_drivers() {
    using std::string;
    const string gl="vendor/lib64/passthrough/";
    // Software graphics only. The Venus adapter has its own Vulkan front.
    const auto adapter=read_file("/pc-vulkan.so");
    if(!adapter.empty())write_file(gen(gl+"vulkan.msh.so"),adapter,0755);
    // Use Mesa's CL_PLATFORM_NOT_FOUND_KHR response instead of calling
    // the physical GPU loader on a VM with no OpenCL device.
    mkdirs(gen(gl));
    link_to(gen(gl+"libOpenCL_impl.so"),"libEGL_impl.so");
    const string directory = "vendor/etc/vulkan/icd.d";
    const auto icd=read_file("/g/files/"+directory+"/vulkan_driver_v200.json");
    if(!icd.empty()) {
        empty_dir(directory);
        write_file(gen(directory+"/vulkan_driver_v210.json"),icd);
    }
    const string hosts = "vendor/etc/init.msh.cfg";
    string cfg=read_file("/g/files/"+hosts);
    string firmware=read_file("/fw/chip_prod/etc/init/hdf_devhost.cfg");
    auto imports=array_of(firmware,"import");
    if(imports!=string::npos) {
        size_t end;
        string paths=firmware;
        for(auto [a,b]:pieces(paths,imports,end)) {
            auto name=paths.substr(a,b-a);
            auto first=name.find("/chip_prod/etc/init/");
            auto last=name.rfind(".cfg");
            if(first==string::npos || last==string::npos || first>=last || name.find("..")!=string::npos) continue;
            firmware+="\n"+read_file("/fw"+name.substr(first,last+4-first));
        }
    }
    // Take only the numeric device ID from each matching vendor entry.
    // Do not import credentials, capabilities, identities or extra programs.
    auto numbers=[](const string &s) {
        std::map<string,std::pair<size_t,size_t>> result;
        size_t pos=0;
        while((pos=array_of(s,"path",pos))!=string::npos) {
            size_t end;
            auto args=pieces(s,pos++,end);
            if(end==string::npos || args.size()<5)continue;
            auto value=[&](int index){
                auto [a,b]=args[index];
                return s.substr(a,b-a);
            };
            if(value(0).find("/hdf_devhost")==string::npos || value(1).find("\"-i\"")==string::npos ||
               value(3).find("\"-n\"")==string::npos)continue;
            auto strip=[](string text){
                size_t start=text.find_first_not_of(" \t\r\n\"");
                return start==string::npos ? string{} : text.substr(start,text.find_last_not_of(" \t\r\n\"")-start+1);
            };
            auto name=strip(value(4)),id=strip(value(2));
            if(name.empty() || id.empty() || id.find_first_not_of("0123456789")!=string::npos)continue;
            auto at=s.find(id,args[2].first);
            if(at<args[2].second)result[name]={at,id.size()};
        }
        return result;
    };
    auto original=numbers(firmware);
    std::map<size_t,std::pair<size_t,string>,std::greater<size_t>> changes;
    for(auto &[name,range]:numbers(cfg)){
        auto it=original.find(name);
        if(it==original.end())continue;
        changes[range.first]={range.second,firmware.substr(it->second.first,it->second.second)};
    }
    for(auto &[at,r]:changes)cfg.replace(at,r.first,r.second);
    if(auto usb=original.find("usb_host"); usb!=original.end()){
        auto [at,len]=usb->second;
        macmony_usb_port(cfg,firmware.substr(at,len));
    }
    auto atGL=cfg.find("\"export MESA_LOG_FILE ");
    if(!adapter.empty() && atGL!=string::npos)cfg.insert(atGL,"\"export LIBGL_ALWAYS_SOFTWARE true\", ");
    if(!cfg.empty())write_file(gen(hosts),cfg);
    say("Macmony PC: %zu driver mappings",changes.size());
}
