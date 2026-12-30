import AppKit
import SwiftUI
import Darwin

// Local RFB client for QEMU. Only raw rectangles are negotiated. No TCP listener.
enum ScreenError:Error { case disconnected, protocolMismatch }

final class LocalDisplay {
    private let fd:Int32
    init(path:String) throws {
        fd = socket(AF_UNIX,SOCK_STREAM,0)
        guard fd>=0 else { throw ScreenError.disconnected }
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
        let connected=withUnsafePointer(to:&addr) { ptr in
            ptr.withMemoryRebound(to:sockaddr.self,capacity:1) {
                Darwin.connect(fd,$0,socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        if connected != 0 { Darwin.close(fd);throw ScreenError.disconnected }
    }
    deinit { Darwin.close(fd) }
    func read(_ n:Int) throws -> [UInt8] {
        var data=[UInt8](repeating:0,count:n)
        try data.withUnsafeMutableBytes { raw in
            var offset=0
            while offset<n {
                let count=Darwin.read(fd,raw.baseAddress!+offset,n-offset)
                if count<0 && errno==EINTR { continue }
                guard count>0 else { throw ScreenError.disconnected }
                offset+=count
            }
        }
        return data
    }
    func send(_ data:[UInt8]) throws {
        let count=data.withUnsafeBytes { Darwin.write(fd,$0.baseAddress!,data.count) }
        guard count==data.count else { throw ScreenError.disconnected }
    }
    func number(_ n:Int) throws -> Int { try read(n).reduce(0){$0*256+Int($1)} }
    func receive(_ deliver:(CGImage)->Void) throws {
        let version=Array("RFB 003.008\n".utf8)
        guard try read(12)==version else {throw ScreenError.protocolMismatch}
        try send(version)
        guard try read(number(1)).contains(1) else {throw ScreenError.protocolMismatch}
        try send([1])
        guard try number(4)==0 else {throw ScreenError.protocolMismatch}
        try send([1])
        let w=try number(2),h=try number(2)
        guard w==720 && h==1620 else {throw ScreenError.protocolMismatch}
        _=try read(16)
        let length=try number(4)
        guard length<4096 else {throw ScreenError.protocolMismatch}
        _=try read(length)
        try send([0,0,0,0,32,24,0,1,0,255,0,255,0,255,16,8,0,0,0,0])
        try send([2,0,0,1,0,0,0,0])
        var pixels=Data(count:w*h*4)
        var incremental:UInt8=0
        while true {
            try send([3,incremental,0,0,0,0,UInt8(w>>8),UInt8(w&255),UInt8(h>>8),UInt8(h&255)])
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
                guard try number(4)==0, x+rw<=w,y+rh<=h, rw>0,rh>0 else { throw ScreenError.protocolMismatch }
                let raw=try read(rw*rh*4)
                pixels.withUnsafeMutableBytes { dst in raw.withUnsafeBytes { src in
                    for row in 0..<rh {
                        memcpy(dst.baseAddress!+((y+row)*w+x)*4,src.baseAddress!+row*rw*4,rw*4)
                    }
                }}
            }
            let flags=CGBitmapInfo.byteOrder32Little.union(CGBitmapInfo(rawValue:CGImageAlphaInfo.noneSkipFirst.rawValue))
            if count>0,let provider=CGDataProvider(data:pixels as CFData),
               let image=CGImage(width:w,height:h,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:w*4,
                                 space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:flags,provider:provider,
                                 decode:nil,shouldInterpolate:true,intent:.defaultIntent) { deliver(image) }
        }
    }
}

struct PhoneDisplay: View {
    @ObservedObject var session:Session
    @AppStorage("phoneBezel") private var showFrame=true
    private static let frame=NSImage(contentsOf:assets.appendingPathComponent("PhoneFrame.png"))
    var body: some View {
        VStack(spacing:12) {
            GeometryReader { geo in
                let framed=showFrame && Self.frame != nil
                let k=min(geo.size.width/(framed ? 855:784),geo.size.height/(framed ? 1840:1764))
                ZStack {
                    ZStack {
                        Color.black
                        if let image=session.screen {
                            Image(decorative:image,scale:1).resizable().interpolation(.high).scaledToFit()
                        }
                    }.frame(width:784*k,height:1764*k)
                     .clipShape(RoundedRectangle(cornerRadius:framed ? 89*k:0))
                    if framed,let frame=Self.frame {
                        Image(nsImage:frame).resizable().interpolation(.high)
                            .frame(width:855*k,height:1840*k).allowsHitTesting(false)
                    }
                }.shadow(color:.black.opacity(0.21),radius:9,y:5)
                 .frame(width:geo.size.width,height:geo.size.height)
            }
            HStack {
                Toggle("手机边框",isOn:$showFrame).toggleStyle(.checkbox)
                Spacer()
                Text(session.status).font(.callout).foregroundStyle(.secondary).lineLimit(2)
                Spacer()
                Button("停止"){session.stop()}
            }
        }.padding(18)
    }
}
