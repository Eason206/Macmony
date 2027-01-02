// Exercise the guest's USB overlay without loading a VM or Huawei libraries.
#include <cassert>
#include <map>
#include <string>
#include <set>
#include <vector>

namespace test {
using std::string;
#define ROOT "/test-root"
static std::map<string,string> files;
static bool haveDriver=true, writable=true;
static std::set<string> directories;
static string parent(const string& path) { return path.substr(0,path.rfind('/')); }
static void mkdirs(const string& path) { if(writable)directories.insert(path); }
static bool is_dir(const string& path) { return directories.count(path)!=0; }
static void link_to(const string& path,const string& target) {
    assert(is_dir(parent(path)));
    assert(path==ROOT "/sys/class/gadget_usb/gadget0" || path==ROOT "/sys/class/dual_role_pd/port0");
    assert(target=="../../devices/virtual/"+path.substr(string(ROOT "/sys/class/").size()));
    directories.insert(path);
}
static bool exists(const string& path) {
    assert(path=="/fw/vendor/lib64/libusb_port_driver.z.so");
    return haveDriver;
}
static bool write_file(const string& path,const string& value,unsigned mode) {
    assert(mode==0444);
    if(!writable)return false;
    files[path]=value;
    return true;
}
static void say(const char*,...) {}
static const string profile=R"({"process":"usb_service","systemability":[
    {"name" : 4201, "libpath": "libusbservice.z.so", "run-on-create":false,
     "min_hdi_proxy_version":["libusb_proxy_2.0.z.so","libserial_proxy_1.0.z.so"]}
]})";
static string overlay;
static void amend(const string& path,string (*edit)(const string&)) {
    assert(path=="system/profile/usb_service.json");
    overlay=edit(profile);
}

// Stand in for prepare.cc's array helpers on these fixture arrays of objects.
static size_t array_of(const string& cfg,const string& key) {
    auto start=cfg.find("\""+key+"\"");
    return cfg.find('[',start);
}
static std::vector<int> pieces(const string& cfg,size_t start,size_t& end) {
    int depth=0;
    std::vector<int> entries;
    end=string::npos;
    for(size_t i=start;i<cfg.size();i++) {
        if(cfg[i]=='{' && depth==1)entries.push_back(1);
        if(cfg[i]=='[' || cfg[i]=='{')++depth;
        if((cfg[i]==']'||cfg[i]=='}') && --depth==0){end=i;break;}
    }
    return entries;
}

#include "../vm/guest/usbport.inc"

static void run() {
    const string empty=R"({"services":[]})";
    string cfg=empty;
    for(auto id:{"","-1","7,8","7\"","9999999999"})macmony_usb_port(cfg,id);
    haveDriver=false;
    macmony_usb_port(cfg,"7");
    haveDriver=true;
    writable=false;
    macmony_usb_port(cfg,"7");
    writable=true;
    for(string malformed:{"{}",R"({"services":[)"})macmony_usb_port(malformed,"7");
    assert(files.empty() && cfg==empty && overlay.empty());

    macmony_usb_port(cfg,"7");
    const string policy=R"("recycle-strategy":"low-memory",)";
    const auto insert=profile.find("{",profile.find('['))+1;
    assert(overlay==string(profile).insert(insert,policy));
    assert(macmony_usb_profile(overlay)==overlay);
    for(const string& other:{
        string("{}"),profile.substr(0,profile.size()-2),
        string(profile).replace(profile.find("4201"),4,"42010"),
        string(profile).replace(profile.find("usb_service"),11,"other"),
        string(profile).replace(profile.find("libusbservice"),13,"libother"),
        string(profile).insert(insert,R"("recycle-strategy":"immediately",)"),
        string(profile).insert(insert-1,R"({"name":4202},)")})
        assert(macmony_usb_profile(other)==other);
    assert(files.size()==7);
    assert(is_dir(ROOT "/sys/bus/usb/devices"));
    assert(is_dir(ROOT "/dev/bus/usb/001"));
    assert(is_dir(ROOT "/sys/class/gadget_usb/gadget0"));
    assert(is_dir(ROOT "/sys/class/dual_role_pd/port0"));
    assert(files.at(ROOT "/sys/devices/virtual/gadget_usb/gadget0/state")=="DISCONNECTED\n");
    const string port=ROOT "/sys/devices/virtual/dual_role_pd/port0/";
    assert(files.at(port+"mode")=="ufp");
    assert(files.at(port+"supported_modes")=="ufp dfp");
    assert(files.at(port+"port_mode")=="UFP");
    assert(files.at(port+"supported_mode")=="none");
    assert(files.at(port+"data_role")=="device");
    assert(files.at(port+"power_role")=="sink");

    // Only the stock HDI process and numeric id are added. No capabilities,
    // startup actions or debugging settings should be inherited.
    const string service=R"({"name":"usb_host","path":["/vendor/bin/hdf_devhost","-i","7","-n","usb_host"],"uid":"usb_host","gid":["usb_host"],"secon":"u:r:usb_host:s0"})";
    assert(cfg=="{\"services\":["+service+"]}");
    const string first=cfg;
    macmony_usb_port(cfg,"7");
    assert(cfg==first);

    cfg=R"({"services":[{"name":"power_host"}]})";
    macmony_usb_port(cfg,"14");
    assert(cfg.find(R"({"services":[{"name":"power_host"},{"name":"usb_host",)")==0);
    assert(cfg.find(R"("-i","14","-n")")!=string::npos);
}
}

int main() { test::run(); }
