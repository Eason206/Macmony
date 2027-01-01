import SwiftUI
import MetalKit
import MetalFX

// The guest delivers RGBX. Preserve channel order, discard X when presenting.
// All texture reuse is serialized by a single command queue per display.
final class DisplayGPU {
    let device: MTLDevice
    let queue: MTLCommandQueue
    private let present: MTLComputePipelineState
    private var input: MTLTexture?
    private var output: MTLTexture?
    private var scaler: MTLFXSpatialScaler?
    private var size = [Int]()
    // Completion handlers run on a Metal queue. Only completed uploads
    // are reusable, even when the window changes size mid-frame.
    private let poolLock=NSLock()
    private var idle=[MTLBuffer]()
    private func takeUpload(_ length:Int)->MTLBuffer? {
        poolLock.lock()
        let candidate=idle.popLast()
        poolLock.unlock()
        if let candidate,candidate.length>=length {return candidate}
        return device.makeBuffer(length:length,options:.storageModeShared)
    }
    private func recycle(_ upload:MTLBuffer) {
        poolLock.lock()
        if idle.count<2 {idle.append(upload)}
        poolLock.unlock()
    }
    var usesFX: Bool { scaler != nil }

    init?() {
        guard let gpu=MTLCreateSystemDefaultDevice(), let q=gpu.makeCommandQueue(),
              let lib=try? gpu.makeLibrary(source:"""
              #include <metal_stdlib>
              using namespace metal;
              kernel void displayRGB(texture2d<float,access::sample> src [[texture(0)]],
                                      texture2d<float,access::write> dst [[texture(1)]],
                                      uint2 p [[thread_position_in_grid]]) {
                  constexpr sampler linearFilter(coord::normalized,address::clamp_to_edge,filter::linear);
                  float2 uv=(float2(p)+0.5)/float2(dst.get_width(),dst.get_height());
                  dst.write(float4(src.sample(linearFilter,uv).rgb,1.0),p);
              }
              """,options:nil),
              let kernel=lib.makeFunction(name:"displayRGB"),
              let pipeline=try? gpu.makeComputePipelineState(function:kernel) else {return nil}
        device=gpu;queue=q;present=pipeline
    }

    func encode(_ image:CGImage, into target:MTLTexture)->MTLCommandBuffer? {
        let w=image.width,h=image.height
        guard image.bitsPerPixel==32,image.bytesPerRow>=w*4,
              let data=image.dataProvider?.data,CFDataGetLength(data)>=image.bytesPerRow*h,
              let bytes=CFDataGetBytePtr(data),let cmd=queue.makeCommandBuffer() else {return nil}
        let ow=min(target.width,w*2),oh=min(target.height,h*2)
        let key=[w,h,ow,oh]
        if size != key {
            scaler=nil;output=nil
            if ow>w && oh>h && MTLFXSpatialScalerDescriptor.supportsDevice(device) {
                let d=MTLFXSpatialScalerDescriptor()
                d.inputWidth=w;d.inputHeight=h;d.outputWidth=ow;d.outputHeight=oh
                d.colorTextureFormat = .rgba8Unorm;d.outputTextureFormat = .rgba8Unorm
                d.colorProcessingMode = .perceptual
                if let fx=d.makeSpatialScaler(device:device) {
                    let o=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:ow,height:oh,mipmapped:false)
                    o.storageMode = .private
                    o.usage=fx.outputTextureUsage.union(.shaderRead)
                    output=device.makeTexture(descriptor:o)
                    if output != nil {scaler=fx}
                }
            }
            let i=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:w,height:h,mipmapped:false)
            i.storageMode = .private
            i.usage=(scaler?.colorTextureUsage ?? []).union(.shaderRead)
            input=device.makeTexture(descriptor:i)
            if input != nil {size=key}
        }
        guard let src=input,let upload=takeUpload(image.bytesPerRow*h),
              let copy=cmd.makeBlitCommandEncoder() else {return nil}
        memcpy(upload.contents(),bytes,image.bytesPerRow*h)
        cmd.addCompletedHandler { [weak self] _ in self?.recycle(upload) }
        copy.copy(from:upload,sourceOffset:0,sourceBytesPerRow:image.bytesPerRow,sourceBytesPerImage:image.bytesPerRow*h,
                  sourceSize:MTLSize(width:w,height:h,depth:1),to:src,destinationSlice:0,destinationLevel:0,destinationOrigin:MTLOrigin())
        copy.endEncoding()
        if let fx=scaler,let dst=output {
            fx.colorTexture=src;fx.outputTexture=dst;fx.encode(commandBuffer:cmd)
        }
        guard let enc=cmd.makeComputeCommandEncoder() else {return nil}
        enc.setComputePipelineState(present)
        enc.setTexture(output ?? src,index:0);enc.setTexture(target,index:1)
        enc.dispatchThreads(MTLSize(width:target.width,height:target.height,depth:1),threadsPerThreadgroup:MTLSize(width:16,height:16,depth:1))
        enc.endEncoding()
        return cmd
    }
}

struct MetalDisplay:NSViewRepresentable {
    let frame:CGImage
    @Binding var failed:Bool
    func makeNSView(context:Context)->Surface {
        let surface=Surface(frame:.zero,device:nil)
        surface.device=surface.renderer?.device
        surface.framebufferOnly=false
        surface.isPaused=true;surface.enableSetNeedsDisplay=true
        surface.onError={failed=true}
        if surface.renderer==nil {DispatchQueue.main.async {failed=true}}
        return surface
    }
    func updateNSView(_ v:Surface,context:Context) {
        if v.image !== frame {v.image=frame;v.needsDisplay=true}
    }
    final class Surface:MTKView {
        let renderer=DisplayGPU()
        var image:CGImage?
        var onError:(()->Void)?
        private var inFlight=0
        private var pending=false
        private var missedDrawables=0
        override func draw(_ dirtyRect:NSRect) {
            guard let renderer,let image,window != nil,!bounds.isEmpty else {return}
            guard inFlight<2 else {pending=true;return}
            pending=false
            guard let drawable=currentDrawable else {
                // A display change can invalidate a drawable even though the
                // guest is idle and no new frame will arrive to trigger a draw.
                missedDrawables+=1
                let attempt=missedDrawables
                DispatchQueue.main.asyncAfter(deadline:.now()+0.1) { [weak self] in
                    guard let self,self.missedDrawables==attempt else {return}
                    if attempt>=5 {self.onError?()} else {self.needsDisplay=true}
                }
                return
            }
            missedDrawables=0
            guard let cmd=renderer.encode(image,into:drawable.texture) else {
                DispatchQueue.main.async {self.onError?()};return
            }
            inFlight+=1
            cmd.addCompletedHandler { [weak self] buffer in
                let failed=buffer.status == .error
                DispatchQueue.main.async {
                    guard let self else {return}
                    self.inFlight-=1
                    if failed {self.onError?()}
                    else if self.pending {self.needsDisplay=true}
                }
            }
            cmd.present(drawable);cmd.commit()
        }
    }
}
