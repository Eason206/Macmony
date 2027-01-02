#include <initializer_list>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <random>
#include "../vm/venus/video.inc"
#include "../vm/venus/extent.inc"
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

static void testFilm(unsigned w,unsigned h,int f,size_t padding,std::mt19937& random){
    const size_t unit=f>=35?2:1,rows=(h+1u)&~1u;
    const size_t stride=((w+1u)&~1u)*unit+padding,pitch=w*4+padding;
    // Offset both buffers to exercise unaligned loads/stores. Random low
    // bits in 10-bit source words must not affect the eight-bit decode.
    std::vector<unsigned char> src(1+stride*(rows+rows/2)),dst(3+pitch*h,0xab),expected=dst;
    for(auto& byte:src) byte=(unsigned char)random();
    const auto* input=src.data()+1;
    auto sample=[&](size_t row,unsigned x){return int(input[row*stride+x*unit+unit-1]);};
    auto channel=[](int value){
        int n=(value+128)>>8;
        return (unsigned char)(n<0?0:n>255?255:n);
    };
    // Scalar reference, independently indexing each pixel in the two planes.
    for(unsigned y=0;y<h;++y) for(unsigned x=0;x<w;++x){
        unsigned pair=x&~1u,swap=f==25||f==36;
        int l=298*(sample(y,x)-16);
        int u=sample(rows+y/2,pair+swap)-128;
        int v=sample(rows+y/2,pair+1-swap)-128;
        auto* p=expected.data()+3+y*pitch+x*4;
        p[0]=channel(l+459*v);
        p[1]=channel(l-55*u-136*v);
        p[2]=channel(l+541*u);
        p[3]=255;
    }
    assert(unpackFilm(dst.data()+3,dst.size()-3,pitch,input,src.size()-1,stride,w,h,f));
    assert(dst==expected); // includes prefix and row padding
}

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

    std::mt19937 random(709);
    for(int f:{24,25,35,36}){
        for(unsigned w=1;w<=33;w++) testFilm(w,3,f,0,random);
        for(int i=0;i<64;i++){
            unsigned w=random()%257+1,h=random()%31+1;
            testFilm(w,h,f,random()%32,random);
        }
        testFilm(16384,1,f,1,random);
        testFilm(1,16384,f,1,random);

        // Non-square source, padded rows, odd display height and distinct pitches.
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
