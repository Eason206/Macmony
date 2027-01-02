// The native allocator and Metal can pad the same image differently.
// Copy only active pixels. The last row need not include trailing padding.
static bool copyRows(void*dst,size_t capacity,size_t pitch,const void*src,
                     size_t bytes,size_t stride,size_t width,size_t height){
    if(!width||!height||width>pitch||width>stride||width>bytes||width>capacity||
       height-1>(capacity-width)/pitch||height-1>(bytes-width)/stride)return false;
    if(width==stride && pitch==width)memcpy(dst,src,width*height);
    else for(size_t row=0;row<height;row++)
        memcpy((char*)dst+row*pitch,(const char*)src+row*stride,width);
    return true;
}
