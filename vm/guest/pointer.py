"""Connect the desktop guest's fourth virtual input slot to the local display."""
from pathlib import Path
p=Path('ios/guest/host.cc')
s=p.read_text()
marker="switch(k){ case 'T':"
assert s.count(marker)==1
p.write_text(s.replace(marker,r'''switch(k){
    case 'M': {
        std::lock_guard<std::mutex> guard(im);
        if(conf.get("device.model")!="HAD-W24") return;
        if(input[3]<0) {
            input[3]=input_device(3,"msh mouse","PROP=0\nEV=7\nKEY=70000 0 0 0 0\nREL=103\n");
            if(input[3]>=0) { usleep(1200000); app_event("pointer ready"); }
        }
        if(input[3]<0 || sscanf(r,"%d %d %d",&a,&b,&c)!=3) return;
        if(a==0 && b>=-4096 && b<=4096 && c>=-4096 && c<=4096)
            tell(3,{{EV_REL,REL_X,b},{EV_REL,REL_Y,c}});
        if(a==1 && b>=0 && b<3 && (c==0 || c==1))tell(3,{{EV_KEY,BTN_LEFT+b,c}});
        if(a==2 && b>=-20 && b<=20)tell(3,{{EV_REL,REL_WHEEL,b}});
        return;
    }
    case 'T':'''))
