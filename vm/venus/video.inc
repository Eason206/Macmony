// Native OHOS video buffers are semiplanar. The translated Vulkan backend
// cannot share this DMA layout directly. Import as a linear RGBA texture.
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
    // P010 stores its ten significant bits in the high bits of each word.
    for(unsigned y=0;y<height;y++){
        const auto*luma=src+y*stride+unit-1;
        const auto*uv=chroma+(y/2)*stride+unit-1;
        auto*out=dst+y*pitch;
        for(unsigned x=0;x<width;x+=2){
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
