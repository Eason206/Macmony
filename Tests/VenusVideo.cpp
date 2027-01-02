#include <initializer_list>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include "../vm/venus/video.inc"

#include "../vm/venus/rows.inc"
#include <vector>
static void testRows(size_t srcPitch,size_t dstPitch,size_t rowBytes,size_t h){
    std::vector<unsigned char> src(srcPitch*h,0x55),dst(13+dstPitch*h,0xbb),back(src.size(),0x55);
    for(size_t y=0;y<h;++y)for(size_t x=0;x<rowBytes;++x)src[y*srcPitch+x]=(x+y*17)&255;
    const size_t capacity=(h-1)*dstPitch+rowBytes;
    assert(!copyRows(dst.data()+13,capacity-1,dstPitch,src.data(),src.size(),srcPitch,rowBytes,h));
    assert(copyRows(dst.data()+13,capacity,dstPitch,src.data(),src.size(),srcPitch,rowBytes,h));
    for(size_t y=0;y<h;++y){
        assert(!memcmp(dst.data()+13+dstPitch*y,src.data()+srcPitch*y,rowBytes));
        for(size_t x=rowBytes;x<dstPitch;++x)assert(dst[13+y*dstPitch+x]==0xbb);
    }
    assert(copyRows(back.data(),back.size(),srcPitch,dst.data()+13,capacity,dstPitch,rowBytes,h));
    assert(src==back);
}
#include "../vm/venus/extent.inc"
int main(){
    assert(!validImageExtent(2560,0,1,1,1));
    assert(!validImageExtent(0,1,1,1,1));
    assert(!validImageExtent(1,1,1,2,1));
    assert(!validImageExtent(64,64,1,0,1));
    assert(!validImageExtent(64,64,1,33,1));
    assert(validImageExtent(1,1,1,1,1));
    assert(validImageExtent(2560,1,1,12,1));
    assert(validImageExtent(2560,1610,1,1,1));
    assert(validImageExtent(2,2,1,2,6));
    testRows(512,320,67*4,67);
    testRows(256,384,48*4,11);
    testRows(10240,10240,10240,1610);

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
