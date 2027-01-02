// A disconnected USB service requests idle unload. On this guest a cold
// restart can exceed both of Settings' 4 s waits for system ability 4201.
// Use SAMGR's memory-pressure policy on the known single-service profile.
static std::string macmony_usb_profile(const std::string& profile) {
    using std::string;
    if(profile.find("\"recycle-strategy\"")!=string::npos) return profile;
    const auto array=array_of(profile,"systemability");
    if(array==string::npos) return profile;
    size_t end;
    auto entries=pieces(profile,array,end);
    if(end==string::npos || entries.size()!=1) return profile;
    auto field=[](const string& obj,const string& key,const string& value){
        auto pos=obj.find(key);
        if(pos==string::npos || obj.find(key,pos+key.size())!=string::npos) return false;
        pos=obj.find_first_not_of(" \t\r\n",pos+key.size());
        if(pos==string::npos || obj[pos]!=':') return false;
        pos=obj.find_first_not_of(" \t\r\n",pos+1);
        if(pos==string::npos || obj.compare(pos,value.size(),value)!=0) return false;
        pos=obj.find_first_not_of(" \t\r\n",pos+value.size());
        return pos!=string::npos && (obj[pos]==',' || obj[pos]=='}');
    };
    auto first=profile.find_first_not_of(" \t\r\n",array+1);
    if(first>=end || profile[first]!='{') return profile;
    const auto ability=profile.substr(first,end-first);
    if(!field(profile,"\"process\"","\"usb_service\"") ||
       !field(ability,"\"name\"","4201") ||
       !field(ability,"\"libpath\"","\"libusbservice.z.so\"")) return profile;
    return string(profile).insert(first+1,"\"recycle-strategy\":\"low-memory\",");
}

// The MateBook's PcUsbDebugSwitchController reads the first USB port's id
// during page setup. Match the PC sysfs layout from Droidmony's tools/stage.sh
// and also serve OpenHarmony's multi-port HDI (usbd_ports.cpp).
static void macmony_usb_port(std::string& cfg, const std::string& id) {
    using std::string;
    if(id.empty() || id.size()>9 || id.find_first_not_of("0123456789")!=string::npos) return;
    if(!exists("/fw/vendor/lib64/libusb_port_driver.z.so")) return;
    auto services=array_of(cfg,"services");
    if(services==string::npos) return;
    size_t end;
    auto entries=pieces(cfg,services,end);
    if(end==string::npos) return;

    // The stock USB host initializes its PnP listener only after successfully
    // scanning this directory. An absent directory leaves the listener
    // uninitialized when the port and device HDIs register their callbacks.
    for(auto dir:{ROOT "/sys/bus/usb/devices",ROOT "/dev/bus/usb/001"}){
        mkdirs(dir);
        if(!is_dir(dir)) return;
    }
    const string devices=ROOT "/sys/devices/virtual/";
    const string gadget="gadget_usb/gadget0", port="dual_role_pd/port0";
    // No physical controller or attached cable. Use both HDI attribute
    // spellings. The multi-port parser requires exact strings, no newlines.
    if(!write_file(devices+gadget+"/state","DISCONNECTED\n",0444) ||
       !write_file(devices+port+"/mode","ufp",0444) ||
       !write_file(devices+port+"/supported_modes","ufp dfp",0444) ||
       !write_file(devices+port+"/port_mode","UFP",0444) ||
       !write_file(devices+port+"/supported_mode","none",0444) ||
       !write_file(devices+port+"/power_role","sink",0444) ||
       !write_file(devices+port+"/data_role","device",0444)) return;
    for(auto& node:{gadget,port}){
        const string link=ROOT "/sys/class/"+node;
        mkdirs(parent(link));
        link_to(link,"../../devices/virtual/"+node);
        if(!is_dir(link)) return;
    }

    // init.msh.cfg omits the USB HDI host. Use only its numeric ID from the
    // firmware. Keep the original system USB service, permissions and HDC
    // settings untouched. Do not import physical-device USB init scripts.
    if(cfg.find("\"usb_host\"")==string::npos){
        const string service=R"({"name":"usb_host","path":["/vendor/bin/hdf_devhost","-i",")"
            +id+R"(","-n","usb_host"],"uid":"usb_host","gid":["usb_host"],"secon":"u:r:usb_host:s0"})";
        cfg.insert(end,(entries.empty()?"":",")+service);
    }
    amend("system/profile/usb_service.json",macmony_usb_profile);
    say("Macmony PC: disconnected USB port 0, HDF host %s (empty bus)",id.c_str());
}
