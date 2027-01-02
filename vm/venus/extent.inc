// Metal aborts the renderer on zero-sized descriptors. Fail only the
// malformed allocation, before dispatching either native or private images.
static bool validImageExtent(unsigned w,unsigned h,unsigned depth,unsigned levels,unsigned layers){
    if(!w||!h||!depth||!levels||!layers)return false;
    unsigned longest=w>h?w:h;
    if(depth>longest)longest=depth;
    return levels<=32 && (longest>>(levels-1))!=0;
}
