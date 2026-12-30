import SwiftUI
import UniformTypeIdentifiers

@main struct Macmony: App {
    var body: some Scene {
        Window("Macmony", id:"main") {
            Launcher().frame(minWidth:840,minHeight:620)
        }.defaultSize(width:1000,height:724).windowToolbarStyle(.unified)
    }
}
let home = FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0].appendingPathComponent("Macmony")
let assets = Bundle.main.resourceURL!

final class Session: ObservableObject {
    let device:String
    init(_ device:String){ self.device=device }
    @Published var screen:CGImage?
    @Published var displaying=false
    private func connectDisplay(_ path:String, task:Process) {
        guard !pc, !displaying, path.hasPrefix("/tmp/macmony-"), path.hasSuffix("/display.sock"),
              !path.contains("..") else {return}
        displaying=true
        status="等待虚拟机画面…"
        DispatchQueue.global(qos:.userInitiated).async {
            do {
                let connection=try LocalDisplay(path:path)
                try connection.receive { image in
                    DispatchQueue.main.async {
                        if self.process === task { self.screen=image }
                    }
                }
            } catch {
                DispatchQueue.main.async {
                    if self.process === task && task.isRunning {self.status="显示连接已中断"}
                }
            }
        }
    }
    @Published var rate:Double = -1
    var speedLabel:String {
        if rate<0 { return "测速中…" }
        if rate==0 { return "0 KB/s · 等待数据" }
        let speed=rate>=1e6 ? String(format:"%.2f MB/s",rate/1e6) : String(format:"%.0f KB/s",rate/1000)
        let seconds=Int((Double(size)*(1-(progress ?? 0))/rate).rounded(.up))
        let eta=seconds>=3600 ? "\(seconds/3600) 小时 \(seconds%3600/60) 分钟" : (seconds>=60 ? "\(seconds/60) 分钟" : "\(seconds) 秒")
        return speed+"   ·   约剩 "+eta
    }
    @Published var log = ""
    @Published var action = ""
    @Published var status = ""
    @Published var progress: Double?
    var process: Process?
    var running:Bool { !action.isEmpty }
    var pc:Bool { device == "pc" }
    var base:URL { home.appendingPathComponent("devices/\(device)") }
    var model:String { pc ? "MateBook Pro" : "Pura 70 Pro+" }
    var size:Int64 { pc ? 11960779168 : 7050120690 }
    var ready:Bool { exists("recovery/bin/sh") }
    var installed:Bool { exists("installed") }
    var kernel:Bool { FileManager.default.fileExists(atPath:home.appendingPathComponent("kernel/Image").path) }
    var hasImage:Bool { exists(pc ? "updater_ramdisk_a.img":"updater_ramdisk.img") }
    var cached:Bool { exists("downloads/\(size).zip") }
    var partial:Double {
        let url=base.appendingPathComponent("downloads/\(size).partial")
        let bytes = (try? url.resourceValues(forKeys:[.fileSizeKey]).fileSize) ?? 0
        return Double(bytes)/Double(size)
    }
    func exists(_ name:String)->Bool { FileManager.default.fileExists(atPath:base.appendingPathComponent(name).path) }
    func start(_ mode:String, command:String="", zip:URL?=nil) {
        guard !running else { return }
        let task = Process()
        task.executableURL = assets.appendingPathComponent("worker/worker")
        task.currentDirectoryURL = home
        var args = [mode,device]
        if mode=="run" {
            args += [assets.appendingPathComponent("msh").path,command]
            log += "$ " + command + "\n"
        } else {
            log = ""
            if mode != "prepare" { args.append(assets.path) }
            if let zip { args.append(zip.path) }
        }
        task.arguments = args
        rate = -1
        progress = nil
        status = mode == "install" ? "正在准备安装…" : "正在执行…"
        let pipe = Pipe()
        task.standardOutput = pipe
        task.standardError = pipe
        task.standardInput = FileHandle.nullDevice
        do {
            try FileManager.default.createDirectory(at:home,withIntermediateDirectories:true)
            try task.run()
        } catch { status = error.localizedDescription; return }
        process = task
        action = mode
        DispatchQueue.global().async {
            let reader = pipe.fileHandleForReading
            var buffer = Data()
            while true {
                let data = reader.availableData
                buffer.append(data)
                let end:Data.Index
                if data.isEmpty || buffer.count>65536 { end=buffer.endIndex }
                else if let newline=buffer.lastIndex(of:10){ end=buffer.index(after:newline) }
                else { continue }
                let chunk = String(decoding:buffer[..<end],as:UTF8.self)
                buffer.removeSubrange(..<end)
                DispatchQueue.main.async {
                    self.log = String((self.log+chunk).suffix(48000))
                    for line in chunk.split(separator:"\n") {
                        let parts = line.split(separator:" ")
                        if parts.first=="@download", parts.count>=3, let n=Double(parts[1]),let total=Double(parts[2]) {
                            self.progress=n/total
                            self.rate = parts.count>3 ? Double(parts[3]) ?? -1 : -1
                            self.status=String(format:"正在下载   %.2f / %.2f GB",n/1e9,total/1e9)
                        } else if line.hasPrefix("@screen ") {
                            self.connectDisplay(String(line.dropFirst(8)),task:task)
                        } else if line.contains("recovery snapshot presented") {
                            self.status="已显示恢复首帧（静态预览）"
                        } else if line.contains("SAMGR: insert SA:") && self.action != "preview" {
                            self.status="鸿蒙服务注册中，等待图形输出"
                        } else if line.contains("ProcessCriticalProcessFault") {
                            self.status="关键服务退出，请查看运行日志"
                        } else if line.contains("Macmony: entering /bin/init") {
                            self.status="正在执行系统 init…"
                        } else if line.hasPrefix("正在") {
                            self.status=String(line)
                            self.progress=nil
                        }
                    }
                }
                if data.isEmpty { break }
            }
            task.waitUntilExit()
            DispatchQueue.main.async {
                if task.terminationReason == .uncaughtSignal { self.status = "已停止" }
                else if task.terminationStatus == 75 { self.status = "init 已退出，未收到系统画面" }
                else if task.terminationStatus != 0 {
                    self.status = String(self.log.split(separator:"\n").last ?? "操作失败")
                } else { self.status = mode == "prepare" ? "恢复环境已就绪" : (mode=="run" ? "执行完成":"虚拟机已停止") }
                self.displaying=false
                self.screen=nil
                self.process=nil
                self.action=""
                self.progress=nil
            }
        }
    }
    func stop(){ if let p=process,p.isRunning { p.terminate() } }
}

struct Hardware: View {
    let pc: Bool
    var body: some View {
        // The supplied square MateBook export contains transparent margins.
        // Preserve both originals, adjusting only layout and optical alignment.
        Group {
            if let photo = NSImage(contentsOf: assets.appendingPathComponent(pc ? "MateBook.png" : "Pura70.png")) {
                Image(nsImage:photo)
                    .resizable().interpolation(.high).scaledToFit()
                    .frame(height:pc ? 406:202)
                    .offset(y:pc ? 1:0)
                    .shadow(color:.black.opacity(0.14),radius:8,y:6)
            } else {
                Image(systemName:pc ? "laptopcomputer" : "iphone")
                    .font(.system(size:100,weight:.ultraLight)).foregroundStyle(.secondary)
            }
        }
        .frame(height:220)
        .allowsHitTesting(false)
        .accessibilityLabel(pc ? "MateBook Pro" : "Pura 70 Pro+")
    }
}

struct Launcher: View {
    @StateObject private var phone=Session("phone")
    @StateObject private var laptop=Session("pc")
    @AppStorage("selectedModel") private var selected="pc"
    var s:Session { selected=="phone" ? phone : laptop }
    func row(_ session:Session)->some View {
        HStack {
            Label(session.model,systemImage:session.pc ? "laptopcomputer":"iphone")
            Spacer()
            if let fraction=session.progress {
                Text(String(format:"%.0f%%",fraction*100)).font(.caption.monospacedDigit()).foregroundStyle(.secondary)
            } else if session.running {
                ProgressView().controlSize(.small)
            }
        }.tag(session.device)
    }
    @State var keys=false
    @State var events=""
    @State var shell=false
    @State var logs=false
    @State var full=false
    @State var input=""
    @State var confirm=false
    @State var columns:NavigationSplitViewVisibility = .all
    @FocusState var typing:Bool
    var body: some View {
        NavigationSplitView(columnVisibility:$columns) {
            List(selection:Binding<String?>(get:{s.device},set:{ value in
                if let d=value, d != s.device {
                    selected=d; shell=false;logs=false;input=""
                }
            })) {
                Section("设备") {
                    row(laptop)
                    row(phone)
                }
            }.listStyle(.sidebar).navigationTitle("Macmony")
            .navigationSplitViewColumnWidth(min:180,ideal:205,max:250)
            .safeAreaInset(edge:.bottom) {
                Button {
                    try? FileManager.default.createDirectory(at:home,withIntermediateDirectories:true)
                    NSWorkspace.shared.open(home)
                } label:{Label("设备文件",systemImage:"folder").frame(maxWidth:.infinity,alignment:.leading)}
                .buttonStyle(.plain).foregroundStyle(.secondary).padding()
            }
        } detail:{
            Group {
                if s.displaying { PhoneDisplay(session:s) }
                else if shell { terminal }
                else { dashboard }
            }.navigationTitle(s.model)
            .toolbar {
                if s.pc {
                    Button { events=""; keys=true } label:{ Image(systemName:"keyboard") }.help("键盘映射测试")
                }
                Button { logs=true } label:{Image(systemName:"text.alignleft")}.help("查看日志")
                Button { NSApp.keyWindow?.toggleFullScreen(nil) } label:{
                    Image(systemName:full ? "arrow.down.right.and.arrow.up.left":"arrow.up.left.and.arrow.down.right")
                }.help("切换全屏")
            }
        }
        .sheet(isPresented:$keys) {
            VStack(spacing:18) {
                Image(systemName:"keyboard").font(.system(size:42)).foregroundStyle(.secondary)
                Text("键盘映射测试").font(.title2.bold())
                Text("按键以预览 EV_KEY 键码。系统保留快捷键可能无法捕获。").foregroundStyle(.secondary)
                Text(events).font(.body.monospaced()).frame(width:410,height:86).background(.quaternary,in:RoundedRectangle(cornerRadius:10))
                    .overlay(KeyProbe { line in events = ([line]+events.components(separatedBy:"\n")).prefix(4).joined(separator:"\n") })
                Button("完成"){ keys=false }.keyboardShortcut(.cancelAction)
            }.padding(28)
        }
        .sheet(isPresented:$logs) {
            VStack(alignment:.leading) {
                HStack { Text("运行日志").font(.title2.bold());Spacer();Button("完成"){logs=false}.keyboardShortcut(.cancelAction) }
                console(s.log.isEmpty ? "暂无日志" : s.log)
            }.frame(width:640,height:390).padding(20)
        }
        .alert("下载并安装 HarmonyOS？",isPresented:$confirm) {
            Button("取消",role:.cancel){}
            Button("继续"){ s.start("install") }
        } message:{
            Text("将从华为服务器下载完整更新包，校验分区后尝试启动。请预留 \(s.pc ? 34:19) GB。当前运行时尚不能显示鸿蒙桌面。")
        }
        .onReceive(NotificationCenter.default.publisher(for:NSWindow.didEnterFullScreenNotification)){ _ in full=true;columns = .detailOnly }
        .onReceive(NotificationCenter.default.publisher(for:NSWindow.didExitFullScreenNotification)){ _ in full=false;columns = .all }
        .onReceive(NotificationCenter.default.publisher(for:NSApplication.willTerminateNotification)){ _ in phone.stop();laptop.stop() }
    }
    var dashboard:some View {
        ScrollView {
            VStack(spacing:12) {
                Hardware(pc:s.pc)
                Text(s.model).font(.system(size:27,weight:.semibold))
                Text(s.pc ? "HarmonyOS 7.0.0.105   ·   HAD-W24" : "HarmonyOS 7.0.0.107   ·   HBN-AL").foregroundStyle(.secondary)
                VStack(spacing:0) {
                    HStack(spacing:12) {
                        Image(systemName:"internaldrive").font(.title2).foregroundStyle(.blue).frame(width:30)
                        VStack(alignment:.leading,spacing:5) {
                            Text("系统固件").font(.headline)
                            Text(s.installed ? "已安装" : (s.cached ? "已下载，待安装" : "华为更新服务器  ·  "+(s.pc ? "11.96 GB":"7.05 GB"))).foregroundStyle(.secondary)
                        }
                        Spacer()
                        if !s.running {
                            if s.installed { Button("尝试启动"){s.start("boot")}.buttonStyle(.borderedProminent) }
                            else {
                                Button(s.cached ? "安装并尝试启动" : (s.partial>0 ? "继续下载":"下载并安装")){confirm=true}.buttonStyle(.borderedProminent)
                                Menu {
                                    Button("从本地 ZIP 安装并尝试启动…"){
                                        let p=NSOpenPanel();p.allowedContentTypes=[.zip]
                                        if p.runModal() == .OK, let url=p.url {s.start("install",zip:url)}
                                    }
                                } label:{ Image(systemName:"ellipsis.circle") }.menuStyle(.borderlessButton).fixedSize()
                            }
                        }
                    }.padding(16)
                    if s.running || !s.status.isEmpty || (!s.cached && s.partial>0) {
                        VStack(alignment:.leading,spacing:8) {
                            if let progress=s.progress {
                                ProgressView(value:progress)
                                HStack {
                                    Text(s.speedLabel)
                                    Spacer()
                                    Text(String(format:"%.1f%%",progress*100))
                                }.monospacedDigit().foregroundStyle(.secondary).font(.callout)
                            }
                            else if !s.running && !s.cached && s.partial>0 { ProgressView(value:s.partial) }
                            HStack {
                                if s.running && s.progress==nil { ProgressView().controlSize(.small) }
                                Text(s.status.isEmpty ? String(format:"已下载 %.1f%%",s.partial*100):s.status).font(.callout).lineLimit(3)
                                Spacer()
                                if s.running { Button(s.progress==nil ? "停止":"暂停"){s.stop()} }
                                else if !s.log.isEmpty { Button("查看日志"){logs=true}.buttonStyle(.link) }
                            }
                        }.padding([.horizontal,.bottom],16)
                    }
                    Divider().padding(.leading,56)
                    HStack(spacing:12) {
                        Image(systemName:"terminal").font(.title2).foregroundStyle(.secondary).frame(width:30)
                        VStack(alignment:.leading,spacing:5) {
                            Text("恢复工具").font(.headline)
                            Text(s.ready ? "原版 Shell 已就绪" : "仅提取恢复环境").foregroundStyle(.secondary)
                        }
                        Spacer()
                        if s.ready {
                            if s.hasImage {
                                Button("预览恢复画面"){s.start("preview")}.disabled(!s.kernel)
                            } else {
                                Button("测试 init"){s.start("probe")}
                            }
                            Button("打开 Shell"){shell=true;s.start("run",command:"echo 'HarmonyOS · \(s.model)'");typing=true}
                        } else { Button("在线准备"){s.start("prepare")} }
                    }.disabled(s.running).padding(16)
                }.background(Color(nsColor:.controlBackgroundColor),in:RoundedRectangle(cornerRadius:13))
                .overlay(RoundedRectangle(cornerRadius:13).stroke(.quaternary))
                .padding(.top,12)
                if !s.kernel {
                    Text("虚拟机需要 QEMU、dtc、e2fsprogs 和兼容的 ARM64 Linux 内核。请将 Image 和匹配的驱动放入设备文件夹下的 kernel 目录。").foregroundStyle(.secondary)
                }
                Label("恢复预览只显示首帧。系统首次设置和桌面仍在适配中。",systemImage:"info.circle")
                    .font(.callout).foregroundStyle(.secondary).frame(maxWidth:.infinity,alignment:.leading)
            }.frame(maxWidth:630).padding(32).frame(maxWidth:.infinity)
        }.background(Color(nsColor:.windowBackgroundColor))
    }
    func console(_ text:String)->some View {
        ScrollViewReader { proxy in
            ScrollView {
                Text(text).font(.body.monospaced()).textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading).padding()
                Color.clear.frame(height:1).id("end")
            }.background(Color(nsColor:.textBackgroundColor),in:RoundedRectangle(cornerRadius:10))
            .onChange(of:s.log){ _ in proxy.scrollTo("end") }
        }
    }
    var terminal:some View {
        VStack {
            HStack {
                Button("返回设备"){shell=false;s.status=""}.disabled(s.running)
                Spacer()
                Text(s.status).foregroundStyle(.secondary)
                if s.running {Button("停止"){s.stop()}}
            }
            console(s.log.components(separatedBy:"\n").filter{ !$0.hasPrefix("msh: /lib/ld-musl") && !$0.hasPrefix("HiLogAdapter_init:") }.joined(separator:"\n"))
            TextField("输入单条命令，每次执行会新建进程",text:$input).focused($typing).textFieldStyle(.roundedBorder).controlSize(.large)
                .onSubmit { if !input.isEmpty && !s.running {s.start("run",command:input);input=""} }
        }.padding()
    }
}
