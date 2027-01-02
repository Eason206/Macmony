import SwiftUI

struct VMSettings: View {
    @ObservedObject var session:Session
    @Environment(\.dismiss) private var dismiss
    @State private var cores:Int
    @State private var ram:Int
    @State private var glass:Bool
    @State private var quality:String
    @State private var lite:Bool
    @State private var network:Bool
    init(session:Session){
        self.session=session
        _cores=State(initialValue:session.cpus)
        _glass=State(initialValue:session.glass)
        _quality=State(initialValue:session.quality)
        _lite=State(initialValue:session.lite)
        _network=State(initialValue:session.network)
        _ram=State(initialValue:session.memory)
    }
    var body:some View {
        VStack(alignment:.leading,spacing:14){
            Label("虚拟机设置",systemImage:"gearshape").font(.title2.bold())
            Text(session.model).foregroundStyle(.secondary)
            Form {
                Picker("处理器",selection:$cores){
                    ForEach([2,4,6,8],id:\.self){ Text(L("%d 核",$0)).tag($0) }
                }
                Picker("内存",selection:$ram){
                    ForEach([3072,4096,6144,8192],id:\.self){ Text("\($0/1024) GiB").tag($0) }
                }
                if session.pc {
                    Picker("显示清晰度",selection:$quality) {
                        if Session.supportsVenus {
                            Text("Vulkan → MetalFX · 流畅 · 实验性").tag("venus-fx")
                            Text("Vulkan → Metal · 实验性").tag("venus")
                        }
                        Text("兼容 · 1080 × 720 · 触控").tag("compat")
                        Text("流畅 · 最高 1440 × 720").tag("lite")
                        Text("均衡 · 最高 1600 × 1000").tag("balanced")
                        Text("MetalFX · 2.5K 超分").tag("metal")
                        Text("原生 2.5K · 长边 2560 像素").tag("sharp")
                    }
                }
                if session.pc {
                    if Session.usesVenus(quality) {
                        Text("虚拟 GPU · Venus → KosmicKrisp → Metal")
                            .font(.caption).foregroundStyle(.secondary)
                        Text("首次使用约需 400 MB 空间。实验驱动可能花屏或在登录时退出，遇到问题请切回 MetalFX。")
                            .font(.callout).foregroundStyle(.secondary)
                    } else {
                        Text("鸿蒙使用 CPU 渲染，Mac 使用 Metal 显示。")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                    Toggle("界面动画和玻璃效果（按渲染器支持）",isOn:$glass)
                    if glass {
                        Text("增加渲染负载，可能导致卡顿或黑屏。").font(.caption).foregroundStyle(.secondary)
                    }
                }
                if !session.pc { Toggle("流畅模式（480 × 1080）",isOn:$lite) }
                Toggle("允许 HarmonyOS 通过 Mac 联网",isOn:$network)
            }
            if session.displaying && session.action != "preview" {
                Text(session.sessionNetwork ? L("本次启动允许联网。") : L("本次启动处于离线模式，无法连接激活服务。"))
                    .font(.callout)
            }
            Text("设置仅适用于这台虚拟机，停止后再次启动生效。").font(.callout).foregroundStyle(.secondary)
            Divider()
            HStack {
                Button("恢复默认"){cores=Session.defaultCores(for:session.device);ram=4096;network=false;lite=true;glass=false;quality=session.pc ? "metal":"balanced"}
                Spacer()
                Button("取消"){dismiss()}.keyboardShortcut(.cancelAction)
                Button("保存"){session.saveSettings(cores,ram,network,lite,quality,glass);dismiss()}.keyboardShortcut(.defaultAction)
            }
        }.padding(24).frame(width:410)
    }
}

struct SideKeys: View {
    @ObservedObject var session:Session
    @Binding var settings:Bool
    @State private var hover=""
    private func key(_ title:String,_ icon:String,enabled:Bool=true,help:String="",action:@escaping ()->Void)->some View {
        Button(action:action){
            VStack(spacing:4){
                Image(systemName:icon).font(.system(size:17,weight:.medium)).frame(height:20)
                Text(title).font(.system(size:11))
            }.frame(width:56,height:49)
             .contentShape(Rectangle())
             .background(hover==title && enabled ? Color.primary.opacity(0.08):Color.clear,in:RoundedRectangle(cornerRadius:9))
        }.buttonStyle(.plain).disabled(!enabled)
        .opacity(enabled ? 1:0.35)
        .onHover { hover=$0 ? title:"" }
        .accessibilityLabel(title).help(help.isEmpty ? title:help)
    }
    var body:some View {
        let live=session.acceptsInput
        let system=live && session.action != "preview"
        VStack(spacing:3){
            key(L("音量＋"),"speaker.wave.3",enabled:live){session.send("volumeUp")}
            key(L("音量－"),"speaker.wave.1",enabled:live){session.send("volumeDown")}
            key(L("电源"),"power",enabled:live,help:session.action=="preview" ? L("确认当前选项"):L("短按电源键")){session.send("power")}
            Divider().padding(.horizontal,7)
            key("Home","house",enabled:system,help:system ? L("发送主页键"):L("恢复模式没有桌面")){session.send("home")}
            key(L("后台"),"square.on.square",enabled:system,help:system ? L("切换应用"):L("恢复模式没有后台任务")){session.send("recent")}
            key(L("上一页"),"chevron.backward",enabled:live){session.back()}
            Divider().padding(.horizontal,7)
            key(L("设置"),"gearshape",help:L("虚拟机设置")){settings=true}
        }.padding(6).frame(width:68)
         .background(.regularMaterial,in:RoundedRectangle(cornerRadius:18))
         .overlay(RoundedRectangle(cornerRadius:18).stroke(.quaternary))
    }
}

struct NetworkStatus: View {
    @ObservedObject var session:Session
    @Binding var settings:Bool
    var body:some View {
        if session.action != "preview" {
            let online=session.sessionNetwork
            Button {settings=true} label:{
                Label(online ? L("允许联网"):L("离线"),systemImage:online ? "network":"wifi.slash")
                    .font(.callout)
            }.buttonStyle(.plain)
             .foregroundStyle(online ? Color.secondary:Color.orange)
             .help(online ? L("已允许虚拟机联网，实际连接状态请在系统中查看") : L("离线时无法访问激活服务。点击打开虚拟机设置，修改后重启生效。"))
        }
    }
}
