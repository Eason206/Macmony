#include <initializer_list>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include "../vm/venus/video.inc"

int main(){
    // Non-square source, padded rows, odd display height and distinct pitches.
    for(int f:{24,25,35,36}){
        unsigned char src[96]={},dst[72];
        memset(dst,0xab,sizeof dst);
        int unit=f>=35?2:1;
        auto sample=[&](int row,int x,int value){src[16*row+(x+1)*unit-1]=value;};
        for(int i=0;i<3;i++){
            sample(i,0,16);sample(i,1,235);sample(i,2,63);sample(i,3,63);
        }
        for(int i=4;i<6;i++){
            sample(i,0,128);sample(i,1,128);
            sample(i,2+(f==25||f==36),102);
            sample(i,3-(f==25||f==36),240);
        }
        assert(unpackFilm(dst,sizeof dst,24,src,sizeof src,16,4,3,f));
        for(int row=0;row<3;row++){
            auto p=dst+row*24;
            assert(!p[0]&&!p[1]&&!p[2]&&p[3]==255);
            assert(p[4]==255&&p[5]==255&&p[6]==255);
            assert(p[8]>=254&&p[9]<=1&&p[10]<=1&&p[11]==255);
            assert(p[16]==0xab);
        }
        assert(!unpackFilm(dst,71,24,src,96,16,4,3,f));
        assert(!unpackFilm(dst,72,24,src,95,16,4,3,f));
        assert(!unpackFilm(dst,72,24,src,96,16,4,3,12));
    }
}
