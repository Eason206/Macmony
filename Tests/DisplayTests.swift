import Foundation
import Metal
@testable import DisplayTestApp

// Run with Tests/test-display.py. All output goes to offscreen textures.
@main struct DisplayTests {
    static func texture(_ gpu:DisplayGPU,_ width:Int,_ height:Int)->MTLTexture {
        let desc=MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba8Unorm,width:width,height:height,mipmapped:false)
        desc.storageMode = .shared
        desc.usage=[.shaderRead,.shaderWrite]
        return gpu.device.makeTexture(descriptor:desc)!
    }
    static func verify(_ command:MTLCommandBuffer,_ target:MTLTexture,_ expected:[UInt8],tolerance:Int=0) {
        command.commit()
        command.waitUntilCompleted()
        precondition(command.status == .completed)
        var rgba=[UInt8](repeating:0,count:4)
        target.getBytes(&rgba,bytesPerRow:4,from:MTLRegionMake2D(0,0,1,1),mipmapLevel:0)
        precondition(zip(rgba,expected).allSatisfy { abs(Int($0)-Int($1))<=tolerance },
                     "received \(rgba), expected \(expected)")
    }
    static func check(_ gpu:DisplayGPU,_ frame:ScreenFrame,_ expected:[UInt8],scale:Int=1) {
        let dst=texture(gpu,frame.width*scale,frame.height*scale)
        verify(gpu.encode(frame,into:dst)!,dst,expected,tolerance:scale==1 ? 0 : 5)
        print("Rendered \(frame.width)×\(frame.height) at \(scale)×, MetalFX \(gpu.usesFX)")
    }
    // Exclude warmup and command completion. This measures CPU encoding, not FPS.
    static func benchmark(_ gpu:DisplayGPU,_ frame:ScreenFrame) {
        let dst=texture(gpu,frame.width,frame.height)
        var times=[Double]()
        for _ in 0..<55 {
            autoreleasepool {
                let start=DispatchTime.now().uptimeNanoseconds
                let cmd=gpu.encode(frame,into:dst)!
                times.append(Double(DispatchTime.now().uptimeNanoseconds-start)/1e6)
                cmd.commit()
                cmd.waitUntilCompleted()
                precondition(cmd.status == .completed)
            }
        }
        let trimmed=times.dropFirst(5).sorted()
        let source=frame.upload==nil ? "mutable" : "shared"
        print("2560×1600 \(source) CPU encode, median \(trimmed[25]) ms, p90 \(trimmed[45]) ms")
    }
    static func main() throws {
        let gpu=DisplayGPU()
        if MTLCreateSystemDefaultDevice() != nil {precondition(gpu != nil,"Metal shader setup failed")}
        print(gpu?.device.name ?? "Metal unavailable, skipping GPU checks")
        let dir=CommandLine.arguments[1]
        var frames=[ScreenFrame]()
        do {
            try LocalDisplay(path:dir+"/scanout.sock",nativeTimeout:1).receive { frame,visible in
                precondition(visible)
                if let gpu {precondition(frame.upload?.buffer.device === gpu.device)}
                frames.append(frame)
            }
            fatalError("Malformed frame was accepted")
        } catch ScreenError.protocolMismatch {}
        precondition(frames.count==3 && frames[2].image?.width==2560)
        if let gpu {
            check(gpu,frames[0],[250,40,10,255])
            check(gpu,frames[1],[16,90,15,255],scale:2)
            check(gpu,frames[2],[33,44,55,255])
            let staged=ScreenFrame(2560,1600,frames[2].pixels,true)
            check(gpu,staged,[33,44,55,255])
            benchmark(gpu,frames[2])
            benchmark(gpu,staged)
        }

        // Hold the first GPU command uncommitted while the queue discards
        // intermediate frames. Pool reuse must not overwrite that first upload.
        let queue=LatestFrame()
        var held:(MTLCommandBuffer,MTLTexture)?
        var count=0
        do {
            try LocalDisplay(path:dir+"/venus.sock",nativeTimeout:1).receive { frame,visible in
                if count==0,let gpu {
                    let dst=texture(gpu,frame.width,frame.height)
                    held=(gpu.encode(frame,into:dst)!,dst)
                }
                precondition(queue.offer(frame,visible)==(count==0))
                count+=1
            }
        } catch ScreenError.disconnected {}
        precondition(count==20)
        if let (cmd,dst)=held {verify(cmd,dst,[35,22,33,255])}
        let latest=queue.take()!.0
        precondition(latest.pixels.count==64*64*4 && latest.pixels.first==54)
        if let gpu {check(gpu,latest,[54,22,33,255])}

        var received=0
        do {
            try LocalDisplay(path:dir+"/display.sock",harmonyScanout:false).receive { frame,_ in
                precondition(!frame.rgb && frame.upload==nil && frame.image != nil)
                if received==0 {precondition(frame.pixels.first==88)}
                if received==1 {precondition(frame.pixels.first==17 && frame.pixels[4]==88)}
                received+=1
            }
        } catch ScreenError.disconnected {}
        precondition(received==2)
        print("Verified scanout, Venus, VNC deltas and CGImage fallback")
    }
}
