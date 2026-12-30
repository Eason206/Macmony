import Foundation

/// Coordinates use the original silver bezel's 855 × 1840 pixel canvas.
/// Its clear aperture spans x ≈ 34…821 and y ≈ 31…1801. Draw a few pixels
/// under the rim so independent rounding at different backing scales is safe.
struct PhoneLayout {
    static let bezel = CGSize(width:855,height:1840)
    let body:CGSize
    let display:CGSize
    let offset:CGFloat
    let radius:CGFloat

    init(available:CGSize, framed:Bool) {
        let width:CGFloat = framed ? 798 : 784
        let panel = CGSize(width:width,height:width*9/4)
        let outer = framed ? Self.bezel : panel
        let scale = max(0,min((available.width-176)/outer.width,available.height/outer.height))
        body = CGSize(width:outer.width*scale,height:outer.height*scale)
        display = CGSize(width:panel.width*scale,height:panel.height*scale)
        offset = framed ? -4*scale : 0
        radius = framed ? 103*scale : 0
    }

    func normalized(_ point:CGPoint) -> CGPoint {
        guard display.width>0,display.height>0 else {return .zero}
        return CGPoint(x:point.x/display.width,y:point.y/display.height)
    }
}
