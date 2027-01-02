import SwiftUI

// macOS virtual key code -> Linux EV_KEY. Physical positions, independent of IME.
let evKeys: [UInt16:Int] = [
 0:30,1:31,2:32,3:33,4:35,5:34,6:44,7:45,8:46,9:47,10:86,11:48,12:16,13:17,14:18,15:19,
 16:21,17:20,18:2,19:3,20:4,21:5,22:7,23:6,24:13,25:10,26:8,27:12,28:9,29:11,30:27,31:24,
 32:22,33:26,34:23,35:25,36:28,37:38,38:36,39:40,40:37,41:39,42:43,43:51,44:53,45:49,46:50,
 47:52,48:15,49:57,50:41,51:14,53:1,54:126,55:125,56:42,57:58,58:56,59:29,60:54,61:100,62:97,
 63:464,64:187,65:83,67:55,69:78,71:69,75:98,76:96,78:74,79:188,80:189,81:117,82:82,83:79,
 84:80,85:81,86:75,87:76,88:77,89:71,90:190,91:72,92:73,93:124,94:89,95:121,96:63,97:64,
 98:65,99:61,100:66,101:67,102:123,103:87,104:122,105:183,106:186,107:184,109:68,111:88,
 113:185,114:110,115:102,116:104,117:111,118:62,119:107,120:60,121:109,122:59,123:105,124:106,125:108,126:103
]

struct KeyProbe: NSViewRepresentable {
    let report: (String)->Void
    func makeNSView(context: Context) -> Pad {
        let pad = Pad()
        pad.report = report
        DispatchQueue.main.async { pad.window?.makeFirstResponder(pad) }
        return pad
    }
    func updateNSView(_ view: Pad, context: Context) {}
    class Pad: NSView {
        var report: ((String)->Void)?
        var held = Set<UInt16>()
        override var acceptsFirstResponder: Bool { true }
        override func mouseDown(with event: NSEvent) { window?.makeFirstResponder(self) }
        override func keyDown(with event: NSEvent) { send(event, true) }
        override func keyUp(with event: NSEvent) { send(event, false) }
        override func flagsChanged(with event: NSEvent) { send(event, !held.contains(event.keyCode)) }
        override func resignFirstResponder() -> Bool { held.removeAll(); return true }
        func send(_ event:NSEvent, _ down:Bool) {
            let code = event.keyCode
            if down { held.insert(code) } else { held.remove(code) }
            let state = down ? (event.type == .keyDown && event.isARepeat ? L("重复") : L("按下")) : L("松开")
            report?("\(state)   macOS \(code)   →   EV_KEY \(evKeys[code].map(String.init) ?? L("未映射"))")
        }
    }
}

// Focus belongs to the guest display only. No global event tap or keyboard monitor.
struct DesktopPanel: NSViewRepresentable {
    @ObservedObject var session:Session
    func makeNSView(context:Context)->Panel {
        let v=Panel()
        v.session=session
        return v
    }
    func updateNSView(_ panel:Panel, context:Context) {
        panel.session=session
    }
    static func dismantleNSView(_ view:Panel, coordinator:()) { view.detach();view.session=nil }
    final class Panel:NSView {
        weak var session:Session?
        private var pressed=Set<UInt16>()
        private var active=false
        private var lastScroll:TimeInterval=0
        private var scrollOrigin:CGPoint?
        private var scrollOffset=CGPoint.zero
        private var scrolling=false
        private var lastMove:TimeInterval=0
        private func finishScroll() {
            if scrolling {session?.send("lift")}
            scrolling=false
            scrollOrigin=nil
            scrollOffset = .zero
            lastMove=0
        }
        // Host cursor stays visible. Clicks are absolute contacts, so the
        // guest's cursor speed or acceleration cannot displace a click.
        override func resetCursorRects() {
            super.resetCursorRects()
            addCursorRect(bounds,cursor:.arrow)
        }
        override func acceptsFirstMouse(for event:NSEvent?)->Bool { true }
        override var acceptsFirstResponder:Bool {true}
        override var isFlipped:Bool {true}
        @objc private func focusPanel(){
            DispatchQueue.main.async { [weak self] in
                guard let self,let w=self.window,w.isKeyWindow,w.attachedSheet==nil,
                      self.session?.displaying==true,!self.isHiddenOrHasHiddenAncestor,
                      !(w.firstResponder is NSTextView) else {return}
                w.makeFirstResponder(self)
            }
        }
        // SwiftUI can move first responder back to the hosting view when a
        // full-screen transition completes. Consume physical keys only inside
        // this app's active VM window, before the input method handles them.
        private var localKeys:Any?
        func detach(){
            if let localKeys {NSEvent.removeMonitor(localKeys);self.localKeys=nil}
            NotificationCenter.default.removeObserver(self)
            releaseHeld()
        }
        func routeKey(_ event:NSEvent)->NSEvent? {
            guard let w=window,w.isKeyWindow,event.window === w,w.attachedSheet==nil,
                  let session,session.displaying,session.acceptsInput,
                  !isHiddenOrHasHiddenAncestor,!visibleRect.isEmpty,
                  !(w.firstResponder is NSText),!(w.firstResponder is NSControl),
                  !event.modifierFlags.contains(.command),
                  ![54,55,63].contains(event.keyCode),
                  let mapped=evKeys[event.keyCode],mapped<249 else {return event}
            switch event.type {
            case .keyDown: keyDown(with:event)
            case .keyUp: keyUp(with:event)
            case .flagsChanged: flagsChanged(with:event)
            default:return event
            }
            return nil
        }
        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            detach()
            if let window {
                localKeys=NSEvent.addLocalMonitorForEvents(matching:[.keyDown,.keyUp,.flagsChanged]) { [weak self] event in
                    guard let self else {return event}
                    return self.routeKey(event)
                }
                for event in [NSWindow.didBecomeKeyNotification,NSWindow.didEnterFullScreenNotification,NSWindow.didExitFullScreenNotification] {
                    NotificationCenter.default.addObserver(self,selector:#selector(focusPanel),name:event,object:window)
                }
                focusPanel()
                NotificationCenter.default.addObserver(self,selector:#selector(releaseHeld),
                    name:NSWindow.didResignKeyNotification,object:window)
            }
        }
        @objc func releaseHeld(){
            finishScroll()
            for code in pressed {
                if let key=evKeys[code]{ session?.send("key \(key) 0") }
            }
            pressed.removeAll()
            if active { session?.send("lift"); active=false }
        }
        override func resignFirstResponder()->Bool {releaseHeld();return true}
        func deliver(_ event:NSEvent,_ down:Bool){
            let code=event.keyCode
            guard let k=evKeys[code], k<249 else{return}
            if down {pressed.insert(code)} else {pressed.remove(code)}
            session?.send("key \(k) \(down ? 1:0)")
        }
        override func keyDown(with event:NSEvent){if !event.isARepeat {deliver(event,true)}}
        override func keyUp(with event:NSEvent){deliver(event,false)}
        override func flagsChanged(with event:NSEvent){deliver(event,!pressed.contains(event.keyCode))}
        private func contact(_ event:NSEvent){
            contact(convert(event.locationInWindow,from:nil))
        }
        private func contact(_ p:CGPoint){
            guard bounds.width>0,bounds.height>0 else{return}
            func unit(_ pos:CGFloat,_ size:CGFloat)->Int { Int(max(0,min(1,pos/size))*32767) }
            session?.send("point \(unit(p.x,bounds.width)) \(unit(p.y,bounds.height))")
        }
        override func mouseDown(with event:NSEvent){
            window?.makeFirstResponder(self)
            finishScroll()
            active=true
            contact(event)
        }
        override func mouseDragged(with event:NSEvent){if active {contact(event)}}
        override func mouseUp(with event:NSEvent){
            if active {session?.send("lift");active=false;focusPanel()}
        }
        override func scrollWheel(with event:NSEvent){
            guard !active,bounds.width>0,bounds.height>0 else{return}
            let p=convert(event.locationInWindow,from:nil)
            // Trackpads deliver a stream of deltas. Let the guest handle inertia
            // after lift instead of queueing timed swipes in the input pipe.
            if !event.momentumPhase.isEmpty {finishScroll();return}
            if event.hasPreciseScrollingDeltas && !event.phase.isEmpty {
                if event.phase.contains(.cancelled) {finishScroll();return}
                if event.phase.contains(.mayBegin) {return}
                if event.phase.contains(.began) {finishScroll()}
                let end=event.phase.contains(.ended)
                defer {if end {finishScroll()}}
                if scrollOrigin==nil {scrollOrigin=p}
                guard let origin=scrollOrigin else{return}
                scrollOffset.x += event.scrollingDeltaX
                scrollOffset.y += event.scrollingDeltaY
                if !scrolling {
                    // Do not turn a resting finger into a tap.
                    guard hypot(scrollOffset.x,scrollOffset.y)>=6 else{return}
                    contact(origin)
                    scrolling=true
                }
                if end || event.timestamp-lastMove>=1.0/60 {
                    contact(CGPoint(x:origin.x+scrollOffset.x,y:origin.y+scrollOffset.y))
                    lastMove=event.timestamp
                }
                return
            }
            finishScroll()
            guard abs(event.scrollingDeltaY)>0,event.timestamp-lastScroll>0.17 else{return}
            lastScroll=event.timestamp
            let x=max(0.02,min(0.98,p.x/bounds.width))
            let y=max(0.15,min(0.85,p.y/bounds.height))
            let delta:CGFloat=event.scrollingDeltaY>0 ? 0.12 : -0.12
            session?.swipe(from:CGPoint(x:x,y:y),to:CGPoint(x:x,y:y+delta),duration:0.12)
        }
    }
}
