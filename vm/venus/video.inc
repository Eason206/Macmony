// Native OHOS video buffers are semiplanar. The translated Vulkan backend
// cannot share this DMA layout directly. Import as a linear RGBA texture.
#ifdef __ARM_NEON
#include <arm_neon.h>
// Eight Y samples share four UV pairs. Keep the scalar BT.709 coefficients
// in 32-bit accumulators. The rounded shift includes the scalar +128.
static inline void unpackFilm8(unsigned char*dst,const unsigned char*y,
                              const unsigned char*uv,unsigned unit,bool swap){
    auto load=[unit](const unsigned char*p){
        return unit==1?vld1_u8(p):vld2_u8(p).val[1]; // high bytes of P010
    };
    auto center=[](uint8x8_t samples,unsigned char offset){
        return vreinterpretq_s16_u16(vsubl_u8(samples,vdup_n_u8(offset)));
    };
    auto pack=[](int32x4_t low,int32x4_t high){
        return vqmovn_u16(vcombine_u16(vqrshrun_n_s32(low,8),vqrshrun_n_s32(high,8)));
    };
    const uint8x8_t even={0,0,2,2,4,4,6,6},odd={1,1,3,3,5,5,7,7};
    auto pairs=load(uv);
    auto l=center(load(y),16);
    auto u=center(vtbl1_u8(pairs,swap?odd:even),128);
    auto v=center(vtbl1_u8(pairs,swap?even:odd),128);
    auto lo=vmull_n_s16(vget_low_s16(l),298),hi=vmull_n_s16(vget_high_s16(l),298);
    uint8x8x4_t rgba;
    rgba.val[0]=pack(vmlal_n_s16(lo,vget_low_s16(v),459),vmlal_n_s16(hi,vget_high_s16(v),459));
    rgba.val[1]=pack(vmlsl_n_s16(vmlsl_n_s16(lo,vget_low_s16(u),55),vget_low_s16(v),136),
                     vmlsl_n_s16(vmlsl_n_s16(hi,vget_high_s16(u),55),vget_high_s16(v),136));
    rgba.val[2]=pack(vmlal_n_s16(lo,vget_low_s16(u),541),vmlal_n_s16(hi,vget_high_s16(u),541));
    rgba.val[3]=vdup_n_u8(255);
    vst4_u8(dst,rgba);
}
#endif

static bool filmFormat(int f){return f==24||f==25||f==35||f==36;}
static unsigned char clampVideo(int v){return (unsigned char)(v<0?0:v>255?255:v);}
static bool unpackFilm(unsigned char*dst,size_t capacity,size_t pitch,
                       const unsigned char*src,size_t bytes,size_t stride,
                       unsigned width,unsigned height,int format){
    if(!filmFormat(format)||!width||!height||width>16384||height>16384)return false;
    const unsigned unit=format>=35?2:1;
    const size_t rows=(height+1u)&~1u;
    if(stride<((width+1u)&~1u)*unit||pitch<width*4u||
       bytes/stride<rows+rows/2||capacity/pitch<height)return false;
    const unsigned char*chroma=src+stride*rows;
    const unsigned swap=(format==25||format==36);
    for(unsigned y=0;y<height;y++){
        const auto*luma=src+y*stride;
        const auto*uv=chroma+(y/2)*stride;
        auto*out=dst+y*pitch;
        unsigned x=0;
#ifdef __ARM_NEON
        for(;x+8<=width;x+=8)
            unpackFilm8(out+x*4,luma+x*unit,uv+x*unit,unit,swap);
#endif
        // Scalar tail, or the complete row on non-NEON targets.
        luma+=unit-1;
        uv+=unit-1;
        for(;x<width;x+=2){
            int u=uv[(x+swap)*unit]-128,v=uv[(x+1-swap)*unit]-128;
            // BT.709 limited range, as reported by the OHOS adapter.
            for(unsigned j=x;j<x+2&&j<width;j++){
                int l=298*(int(luma[j*unit])-16)+128;
                out[4*j]=clampVideo((l+459*v)>>8);
                out[4*j+1]=clampVideo((l-55*u-136*v)>>8);
                out[4*j+2]=clampVideo((l+541*u)>>8);
                out[4*j+3]=255;
            }
        }
    }
    return true;
}
