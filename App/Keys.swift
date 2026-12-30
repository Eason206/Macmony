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
            let state = down ? (event.type == .keyDown && event.isARepeat ? "重复" : "按下") : "松开"
            report?("\(state)   macOS \(code)   →   EV_KEY \(evKeys[code].map(String.init) ?? "未映射")")
        }
    }
}
