import AppKit

@main struct GeometryTests {
    static func main() throws {
        let url=URL(fileURLWithPath:"App/Devices/PhoneFrame.png")
        let bitmap=NSBitmapImageRep(data:try Data(contentsOf:url))!
        let canvas=PhoneLayout.bezel
        precondition(bitmap.pixelsWide==Int(canvas.width) && bitmap.pixelsHigh==Int(canvas.height))
        var edges=[CGPoint]()
        // Trace both sides of the aperture, ignoring the camera and outer margin.
        for y in 20..<1820 {
            guard bitmap.colorAt(x:330,y:y)!.alphaComponent<0.5 else {continue}
            for (start,step) in [(330,-1),(520,1)] {
                var x=start
                while (1..<854).contains(x),bitmap.colorAt(x:x+step,y:y)!.alphaComponent<0.5 {x+=step}
                edges.append(CGPoint(x:CGFloat(x)+0.5,y:CGFloat(y)+0.5))
            }
        }
        precondition(edges.count>3500)
        for size in [CGSize(width:554,height:480),CGSize(width:750,height:566),
                     CGSize(width:880,height:721),CGSize(width:1200,height:1199)] {
            let layout=PhoneLayout(available:size,framed:true)
            let k=layout.body.width/canvas.width
            let center=CGPoint(x:layout.body.width/2,y:layout.body.height/2+layout.offset)
            let area=CGRect(x:center.x-layout.display.width/2,y:center.y-layout.display.height/2,
                            width:layout.display.width,height:layout.display.height)
            let r=layout.radius
            let shape=CGPath(roundedRect:area.insetBy(dx:1,dy:1),cornerWidth:r-1,cornerHeight:r-1,transform:nil)
            for edge in edges {
                precondition(shape.contains(CGPoint(x:edge.x*k,y:edge.y*k)), "gap at \(edge) for \(size)")
            }
            for frame in [true,false] {
                let screen=PhoneLayout(available:size,framed:frame)
                precondition(abs(screen.display.height/screen.display.width-2.25)<0.0001)
                let mid=CGPoint(x:screen.display.width/2,y:screen.display.height/2)
                precondition(screen.normalized(mid)==CGPoint(x:0.5,y:0.5))
            }
        }
        print("Bezel coverage verified at four window sizes, including 1 pt of overlap")
    }
}
