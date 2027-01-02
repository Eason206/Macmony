import AppKit
import Metal
import SwiftUI
import Darwin

// Local RFB client for QEMU. Only raw rectangles are negotiated. No TCP listener.
enum ScreenError:Error { case disconnected, protocolMismatch }

// Keep one mutable backing allocation for RFB deltas. Copy-on-write Data
// snapshots made every update clone the entire 2.5K framebuffer while the
// previous frame was still queued for display.
final class FramePixels {
    private let lock=NSLock()
    private var data:Data
    let upload:FrameUpload?

    convenience init(width:Int,height:Int) {
        self.init(Data(count:width*height*4))
    }
    init(_ data:Data) {
        self.data=data;upload=nil
    }
    // Native frames arrive complete and stay immutable once published.
    fileprivate init(_ upload:FrameUpload) {
        self.upload=upload;data=Data()
    }
    func withUnsafeBytes<T>(_ body:(UnsafeRawBufferPointer)throws->T) rethrows -> T {
        if let upload {
            return try withExtendedLifetime(upload) {
                try body(UnsafeRawBufferPointer(start:upload.buffer.contents(),count:upload.length))
            }
        }
        lock.lock();defer {lock.unlock()}
        return try data.withUnsafeBytes(body)
    }
    func withUnsafeMutableBytes<T>(_ body:(UnsafeMutableRawBufferPointer)throws->T) rethrows -> T {
        precondition(upload==nil)
        lock.lock();defer {lock.unlock()}
        return try data.withUnsafeMutableBytes(body)
    }
    func snapshot()->Data {
        withUnsafeBytes { Data($0) }
    }
}

// Each update carries display metadata; pixel reads and RFB writes are
// serialized by FramePixels. Recovery and non-Metal fallback can snapshot it.
final class ScreenFrame {
    let width:Int, height:Int
    private let storage:FramePixels
    let rgb:Bool
    var upload:FrameUpload? {storage.upload}
    var bytesPerRow:Int {width*4}
    var pixels:Data {storage.snapshot()}
    init(_ width:Int,_ height:Int,_ pixels:FramePixels,_ rgb:Bool) {
        self.width=width;self.height=height;self.storage=pixels;self.rgb=rgb
    }
    convenience init(_ width:Int,_ height:Int,_ pixels:Data,_ rgb:Bool) {
        self.init(width,height,FramePixels(pixels),rgb)
    }
    func withPixels<T>(_ body:(UnsafeRawBufferPointer)throws->T) rethrows -> T {
        try storage.withUnsafeBytes(body)
    }
    lazy var image:CGImage? = {
        let pixels=storage.snapshot()
        let flags=rgb
            ? CGBitmapInfo.byteOrder32Big.union(CGBitmapInfo(rawValue:CGImageAlphaInfo.noneSkipLast.rawValue))
            : CGBitmapInfo.byteOrder32Little.union(CGBitmapInfo(rawValue:CGImageAlphaInfo.noneSkipFirst.rawValue))
        guard let provider=CGDataProvider(data:pixels as CFData) else {return nil}
        return CGImage(width:width,height:height,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:bytesPerRow,
                       space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:flags,provider:provider,
                       decode:nil,shouldInterpolate:true,intent:.defaultIntent)
    }()
}

// One pending snapshot per connection. Always apply RFB deltas before
// coalescing, so the last update survives even when drawing falls behind.
final class LatestFrame {
    private let lock=NSLock()
    private var pending:(ScreenFrame,Bool)?
    func offer(_ frame:ScreenFrame,_ visible:Bool)->Bool {
        lock.lock();defer {lock.unlock()}
        let schedule=pending==nil
        pending=(frame,visible)
        return schedule
    }
    func take()->(ScreenFrame,Bool)? {
        lock.lock();defer {pending=nil;lock.unlock()}
        return pending
    }
}

final class LocalDisplay {
    private let fd:Int32
    private let nativeStream:Bool
    private let harmonyScanout:Bool
    init(path:String,harmonyScanout:Bool=true,nativeTimeout:Int=180) throws {
        nativeStream=path.hasSuffix("/venus.sock") || path.hasSuffix("/scanout.sock")
        self.harmonyScanout=harmonyScanout
        fd = socket(AF_UNIX,SOCK_STREAM,0)
        guard fd>=0 else { throw ScreenError.disconnected }
        var timeout=timeval(tv_sec:nativeStream ? nativeTimeout : 12,tv_usec:0)
        setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,socklen_t(MemoryLayout<timeval>.size))
        var addr=sockaddr_un()
        addr.sun_family=sa_family_t(AF_UNIX)
        addr.sun_len=UInt8(MemoryLayout<sockaddr_un>.size)
        let bytes=path.utf8CString
        guard bytes.count<=MemoryLayout.size(ofValue:addr.sun_path) else {
            Darwin.close(fd);throw ScreenError.protocolMismatch
        }
        withUnsafeMutableBytes(of:&addr.sun_path) { raw in raw.copyBytes(from:bytes.map{UInt8(bitPattern:$0)}) }
        var flag:Int32=1
        setsockopt(fd,SOL_SOCKET,SO_NOSIGPIPE,&flag,socklen_t(MemoryLayout.size(ofValue:flag)))
        var capacity:Int32=8<<20
        setsockopt(fd,SOL_SOCKET,SO_RCVBUF,&capacity,socklen_t(MemoryLayout.size(ofValue:capacity)))
        let connected=withUnsafePointer(to:&addr) { ptr in
            ptr.withMemoryRebound(to:sockaddr.self,capacity:1) {
                Darwin.connect(fd,$0,socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        if connected != 0 { Darwin.close(fd);throw ScreenError.disconnected }
    }
    deinit { Darwin.close(fd) }
    // Batch small rectangle headers and rows. Read large spans directly
    // into their final positions without staging a second rectangle.
    private var cache=[UInt8](repeating:0,count:65536)
    private var cursor=0, limit=0
    private func fill(_ dst:UnsafeMutableRawPointer,_ size:Int,allowIdle:Bool=false) throws {
        var offset=0
        while offset<size {
            let remaining=size-offset
            if cursor<limit {
                let count=min(limit-cursor,remaining)
                cache.withUnsafeBytes { src in
                    _ = memcpy(dst+offset,src.baseAddress!+cursor,count)
                }
                cursor+=count;offset+=count
            } else {
                let direct=remaining>=8192
                let count=direct ? Darwin.read(fd,dst+offset,remaining) :
                    cache.withUnsafeMutableBytes { Darwin.read(fd,$0.baseAddress!,$0.count) }
                if count<0 && (errno==EINTR || (allowIdle && offset==0 && errno==EAGAIN)) {continue}
                guard count>0 else {throw ScreenError.disconnected}
                if direct {offset+=count} else {cursor=0;limit=count}
            }
        }
    }
    func read(_ n:Int,allowIdle:Bool=false) throws -> [UInt8] {
        guard n>0 else {return []}
        var data=[UInt8](repeating:0,count:n)
        try data.withUnsafeMutableBytes {try fill($0.baseAddress!,n,allowIdle:allowIdle)}
        return data
    }
    func send(_ data:[UInt8]) throws {
        let count=data.withUnsafeBytes { Darwin.write(fd,$0.baseAddress!,data.count) }
        guard count==data.count else { throw ScreenError.disconnected }
    }
    func number(_ n:Int) throws -> Int {
        var value:UInt32=0
        try withUnsafeMutableBytes(of:&value) {try fill($0.baseAddress!+(4-n),n)}
        return Int(UInt32(bigEndian:value))
    }
    // Venus and QEMU's VNC backend cannot own the same display. The guest
    // compositor forwards the latest RGBX frame over a private virtio port.
    private func receiveNative(_ deliver:(ScreenFrame,Bool)->Void) throws {
        let pool=MTLCreateSystemDefaultDevice().map(UploadPool.init)
        var receivedFrame=false
        while true {
            // A static desktop has no heartbeat. Keep the timeout for startup
            // and partial frames, but allow silence between complete frames.
            let header=try read(16,allowIdle:receivedFrame)
            func field(_ i:Int)->Int {
                header[i..<i+4].reversed().reduce(0){$0*256+Int($1)}
            }
            let w=field(4),h=field(8),n=field(12)
            guard field(0)==0x5852474d,(1...4096).contains(w),(1...4096).contains(h),
                  w*h<=4096*2160,n==w*h*4 else {throw ScreenError.protocolMismatch}
            let pixels:FramePixels
            if let upload=pool?.take(n) {
                // The Metal blit consumes this same buffer without a UI-thread copy.
                try fill(upload.buffer.contents(),n)
                pixels=FramePixels(upload)
            } else {
                pixels=FramePixels(width:w,height:h)
                try pixels.withUnsafeMutableBytes {try fill($0.baseAddress!,n)}
            }
            let image=ScreenFrame(w,h,pixels,true)
            let visible=image.withPixels { (buf:UnsafeRawBufferPointer)->Bool in
                for i in stride(from:0,to:n-3,by:388) {
                    if buf[i]>12 || buf[i+1]>12 || buf[i+2]>12 {return true}
                }
                return false
            }
            deliver(image,visible)
            receivedFrame=true
        }
    }
    func receive(_ deliver:(ScreenFrame,Bool)->Void) throws {
        if nativeStream {return try receiveNative(deliver)}
        let version=Array("RFB 003.008\n".utf8)
        guard try read(12)==version else {throw ScreenError.protocolMismatch}
        try send(version)
        guard try read(number(1)).contains(1) else {throw ScreenError.protocolMismatch}
        try send([1])
        guard try number(4)==0 else {throw ScreenError.protocolMismatch}
        try send([1])
        var w=try number(2),h=try number(2)
        func valid(_ x:Int,_ y:Int)->Bool { x>0 && y>0 && x<=4096 && y<=4096 && x*y<=4096*2160 }
        guard valid(w,h) else {throw ScreenError.protocolMismatch}
        _=try read(16)
        let length=try number(4)
        guard length<4096 else {throw ScreenError.protocolMismatch}
        _=try read(length)
        try send([0,0,0,0,32,24,0,1,0,255,0,255,0,255,16,8,0,0,0,0])
        // Virtio GPU starts with a firmware resolution, then switches modes.
        try send([2,0,0,2,0,0,0,0,255,255,255,33])
        var pixels=FramePixels(width:w,height:h)
        var rectangle=Data()
        var incremental:UInt8=0
        while true {
            try send([3,incremental,0,0,0,0,UInt8(w>>8),UInt8(w&255),UInt8(h>>8),UInt8(h&255)])
            // An incremental request can legally stay pending on a static
            // screen. Resync before the read timeout, never mid-rectangle.
            if incremental==1 && cursor==limit {
                var item=pollfd(fd:fd,events:Int16(POLLIN),revents:0)
                var result=Darwin.poll(&item,1,5000)
                while result<0 && errno==EINTR {result=Darwin.poll(&item,1,5000)}
                if result==0 {incremental=0;continue}
                if result<0 {throw ScreenError.disconnected}
            }
            incremental=1
            while true {
                let type=try number(1)
                if type==0 { break }
                if type==2 {continue}
                guard type==3 else {throw ScreenError.protocolMismatch}
                _=try read(3)
                let n=try number(4)
                guard n<=1048576 else {throw ScreenError.protocolMismatch}
                _=try read(n)
            }
            _=try read(1)
            let count=try number(2)
            for _ in 0..<count {
                let x=try number(2),y=try number(2),rw=try number(2),rh=try number(2)
                let encoding=try number(4)
                if encoding==0xffffff21 {
                    guard valid(rw,rh) else {throw ScreenError.protocolMismatch}
                    w=rw;h=rh
                    pixels=FramePixels(width:w,height:h)
                    incremental=0
                    continue
                }
                guard encoding==0, x+rw<=w,y+rh<=h, rw>0,rh>0 else { throw ScreenError.protocolMismatch }
                let rowBytes=rw*4, byteCount=rowBytes*rh
                if rw==w && rh==h {
                    let frame=FramePixels(width:w,height:h)
                    try frame.withUnsafeMutableBytes {try fill($0.baseAddress!,byteCount)}
                    pixels=frame
                } else {
                    // Finish the socket read before taking the shared lock:
                    // the main thread may upload the preceding frame meanwhile.
                    if rectangle.count<byteCount {rectangle=Data(count:byteCount)}
                    try rectangle.withUnsafeMutableBytes {try fill($0.baseAddress!,byteCount)}
                    pixels.withUnsafeMutableBytes { dst in
                        rectangle.withUnsafeBytes { src in
                            let start=dst.baseAddress!+(y*w+x)*4
                            if rw==w {
                                _=memcpy(start,src.baseAddress!,byteCount)
                            } else {
                                for row in 0..<rh {
                                    memcpy(start+row*w*4,src.baseAddress!+row*rowBytes,rowBytes)
                                }
                            }
                        }
                    }
                }
            }
            if incremental != 0,count>0 {
                let image=ScreenFrame(w,h,pixels,harmonyScanout)
                let visible=pixels.withUnsafeBytes { (buf:UnsafeRawBufferPointer)->Bool in
                    for i in stride(from:0,to:buf.count-3,by:388) {
                        if buf[i]>12 || buf[i+1]>12 || buf[i+2]>12 {return true}
                    }
                    return false
                }
                deliver(image,visible)
            }
        }
    }
}

struct PhoneDisplay: View {
    @ObservedObject var session:Session
    @Binding var settings:Bool
    @State private var started:Date?
    @AppStorage("phoneBezel") private var showFrame=true
    private static let frame=NSImage(contentsOf:assets.appendingPathComponent("PhoneFrame.png"))
    var body: some View {
        VStack(spacing:12) {
            GeometryReader { geo in
                let framed=showFrame && Self.frame != nil
                let layout=PhoneLayout(available:geo.size,framed:framed)
                ZStack {
                    ZStack {
                        Color.black
                        GuestFrame(feed:session.frames,preview:session.action=="preview").allowsHitTesting(false)
                    }.frame(width:layout.display.width,height:layout.display.height)
                     .clipShape(RoundedRectangle(cornerRadius:layout.radius,style:.circular))
                     .contentShape(RoundedRectangle(cornerRadius:layout.radius,style:.circular))
                     .gesture(DragGesture(minimumDistance:0,coordinateSpace:.local)
                         .onChanged { value in
                             if started==nil {started=value.time}
                         }
                         .onEnded { value in
                             let t=value.time.timeIntervalSince(started ?? value.time)
                             started=nil
                             let begin=layout.normalized(value.startLocation)
                             let end=layout.normalized(value.location)
                             if hypot(value.translation.width,value.translation.height)<5 {
                                 session.tap(begin.x,begin.y)
                             } else if session.action != "preview" {
                                 session.swipe(from:begin,to:end,duration:t)
                             }
                         })
                     .offset(y:layout.offset)
                    if framed,let frame=Self.frame {
                        Image(nsImage:frame).resizable().interpolation(.high)
                            .frame(width:layout.body.width,height:layout.body.height).allowsHitTesting(false)
                    }
                }.shadow(color:.black.opacity(0.21),radius:9,y:5)
                 .frame(width:geo.size.width,height:geo.size.height)
                 .overlay(alignment:.trailing) {
                     SideKeys(session:session,settings:$settings)
                        .padding(.trailing,max(0,(geo.size.width-layout.body.width)/2-87))
                 }
            }
            HStack {
                Toggle("手机边框",isOn:$showFrame).toggleStyle(.checkbox)
                NetworkStatus(session:session,settings:$settings)
                Spacer()
                Text(session.feedback.isEmpty ? session.status:session.feedback).font(.callout).foregroundStyle(.secondary).lineLimit(2)
                Spacer()
                Button("停止"){session.stop()}
            }
        }.padding(18)
    }
}

struct ComputerDisplay: View {
    @ObservedObject var session:Session
    @Binding var settings:Bool
    let full:Bool
    @State private var confirmRestart=false
    private var panel:some View {
        GeometryReader { geo in
            let w=max(1,session.guestSize.width)
            let h=max(1,session.guestSize.height)
            let scale=min(geo.size.width/w,geo.size.height/h)
            // Keep the guest and the input surface coincident, including on display changes.
            let fill=full
            ZStack {
                Color.black
                GuestFrame(feed:session.frames,preview:session.action=="preview").allowsHitTesting(false)
                DesktopPanel(session:session)
                if session.waitingForDisplay {
                    VStack(spacing:14) {
                        ProgressView().controlSize(.regular)
                        Text(session.status).font(.callout)
                        Button("停止"){session.stop()}
                    }.environment(\.colorScheme,.dark).foregroundStyle(.white)
                }
            }
            .frame(width:fill ? geo.size.width : scale*w,height:fill ? geo.size.height : scale*h)
            .frame(maxWidth:.infinity,maxHeight:.infinity)
        }.background(.black)
        .overlay(alignment:.top) {
            if session.rendererFailed || session.frameStalled {
                HStack {
                    Text(session.rendererFailed ? "Vulkan 渲染进程已退出。" : "连续点击后，虚拟机已超过 8 秒没有新画面。")
                    Button(session.rendererFailed ? "切回 MetalFX 并重启…":"重启…"){confirmRestart=true}
                    Button("关闭提示"){session.frameStalled=false;session.rendererFailed=false}
                }.padding(12).background(.regularMaterial,in:RoundedRectangle(cornerRadius:12)).padding()
            }
        }
        .alert("重新启动 MateBook？",isPresented:$confirmRestart){
            Button("取消",role:.cancel){}
            Button("重启"){session.restartAfterStall()}
        } message:{Text("保留数据盘，未保存的内容可能丢失。")}
    }
    var body:some View {
        VStack(spacing:0){
            panel
            if !full {
                HStack {
                    NetworkStatus(session:session,settings:$settings)
                    Text(session.status).font(.callout).lineLimit(2)
                    Spacer()
                    Button("电源"){ session.send("power") }
                    Button("设置"){settings=true}
                    Button("停止"){session.stop()}
                }.padding(12)
            }
        }
    }
}

final class FrameFeed:ObservableObject {
    @Published var image:ScreenFrame?
}

private struct GuestFrame: View {
    @ObservedObject var feed:FrameFeed
    let preview:Bool
    @State private var failed=false
    var body: some View {
        if let image=feed.image {
            if preview || failed {
                if let cg=image.image {Image(decorative:cg,scale:1).resizable().interpolation(.high)}
            } else {
                MetalDisplay(frame:image,failed:$failed)
            }
        }
    }
}
