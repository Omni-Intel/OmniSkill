import Foundation
import CryptoKit
import Darwin

struct SetupIssue:LocalizedError {
    let message:String
    init(_ message:String){self.message=message}
    var errorDescription:String?{message}
}

enum MacTrust {
    // System-wide entry points only. Never execute an interpreter from cwd,
    // a project virtualenv or a login shell before validating its identity.
    static let candidates = ["/usr/local/bin/python3","/opt/homebrew/bin/python3","/usr/bin/python3","/usr/local/bin/python3.12","/opt/homebrew/bin/python3.12","/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12"]
    static func locate(_ paths:[String]=candidates) throws -> URL? {
        var seen=Set<String>()
        var last:Error?
        for path in paths {
            let entry=URL(fileURLWithPath:path).resolvingSymlinksInPath()
            guard entry.lastPathComponent=="python3.12",fm.isExecutableFile(atPath:entry.path),seen.insert(entry.path).inserted else{continue}
            let base=entry.deletingLastPathComponent().deletingLastPathComponent()
            guard entry.path==base.appendingPathComponent("bin/python3.12").path else {continue}
            do{
                try verifyFramework(base)
                let report=try check(entry.path,["-ISB","-X","pycache_prefix=/dev/null","-c","import sys,platform;print(sys.implementation.name,sys.version_info[:2]==(3,12),platform.machine())"],"无法使用此 Python，请检查运行环境。")
                guard report.trimmingCharacters(in:.whitespacesAndNewlines)=="cpython True arm64" else {throw fail("当前设备组件需要 Apple 芯片版 Python 3.12。")}
                return entry
            }catch{last=error}
        }
        if let last=last {throw last}
        return nil
    }
    static let publisher="Python Software Foundation (BMM5U3QVKW)"
    static var fm: FileManager { FileManager.default }
    static func fail(_ message:String) -> SetupIssue { SetupIssue(message) }

    @discardableResult
    static func check(_ cmd:String,_ args:[String],_ message:String) throws ->String {
        let task=Process(),pipe=Pipe(),done=DispatchSemaphore(value:0)
        task.executableURL=URL(fileURLWithPath:cmd)
        task.arguments=args
        task.environment=["PATH":"/usr/bin:/bin","LC_ALL":"C","LANG":"C"]
        task.standardInput=FileHandle.nullDevice
        task.standardOutput=pipe;task.standardError=pipe
        task.terminationHandler={_ in done.signal()}
        try task.run()
        guard done.wait(timeout:.now()+40) == .success else {
            task.terminate()
            throw fail("系统验证超时，请联网重试。")
        }
        let report=String(decoding:pipe.fileHandleForReading.readDataToEndOfFile(),as:UTF8.self)
        guard task.terminationStatus==0 else {throw fail(message)}
        return report
    }
    static func verifyCode(_ file:URL,team:String,id:String) throws {
        guard !team.isEmpty else {throw fail("无法确认组件发行者。")}
        let req="anchor apple generic and certificate leaf[subject.OU] = \"\(team)\" and identifier \"\(id)\" and notarized"
        try check("/usr/bin/codesign", ["--verify","--strict","--all-architectures","-R="+req,file.path],
                  "软件来源、完整性或 Apple 公证未通过验证。请保留系统保护。")
    }
    static func assess(_ file:URL,kind:String,origin:String) throws {
        let message="macOS 未认可此软件的发行者或公证。请停止安装。"
        let report=try check("/usr/sbin/spctl",["--assess","--type",kind,"-vv",file.path],message)
        guard report.contains("source=Notarized Developer ID"),report.contains("origin=Developer ID "+origin) else {throw fail(message)}
    }
    // The Python.org installer adds documentation, pip and caches after the
    // signed framework is extracted. Pin the executable tree of that exact
    // notarized package. Invoke it in isolation, without site or cache imports.
    static func verifyFramework(_ dir:URL) throws {
        let app=dir.appendingPathComponent("Resources/Python.app")
        guard dir.resolvingSymlinksInPath().path == dir.path else { throw fail("Python 安装目录指向了其他位置，已保留现有安装。") }
        let mismatch=fail("本机 无法核验现有 Python 3.12 的核心文件。请检查来源或更新现有环境，不要关闭系统保护。")
        func hex(_ bytes:SHA256.Digest)->String { bytes.map {String(format:"%02x",$0)}.joined() }
        var records=[String]()
        func visit(_ folder:URL,_ prefix:String)throws{
            for name in try fm.contentsOfDirectory(atPath:folder.path){
                let key=prefix+name
                let file=folder.appendingPathComponent(name)
                let attrs=try fm.attributesOfItem(atPath:file.path)
                switch attrs[.type] as? FileAttributeType {
                case .typeDirectory:
                    if key=="Resources/English.lproj/Documentation" || key=="lib/python3.12/site-packages" || name=="__pycache__" {continue}
                    try visit(file,key+"/")
                case .typeSymbolicLink:
                    let target=try fm.destinationOfSymbolicLink(atPath:file.path)
                    if key=="share/doc/python3.12/html" && target=="../../../Resources/English.lproj/Documentation" {continue}
                    records.append(key+"\0link:"+target+"\0")
                case .typeRegular:
                    if key=="bin/pip3" || key=="bin/pip3.12" {continue}
                    let h=hex(SHA256.hash(data:try Data(contentsOf:file,options:.mappedIfSafe)))
                    records.append(key+"\0"+h+"\0")
                default:throw mismatch
                }
            }
        }
        try visit(dir,"")
        let bytes=Data(records.sorted{$0.utf8.lexicographicallyPrecedes($1.utf8)}.joined().utf8)
        if hex(SHA256.hash(data:bytes)) != "1e463683d9e3fb168ec15a1d33a4643462bcb9942097fd5b779dec391ffd49e1" {
            // Other compatible signed PSF builds must independently satisfy the
            // original strict framework signature and notarization check.
            do { try verifyCode(dir.appendingPathComponent("Python"),team:"BMM5U3QVKW",id:"org.python.python") }
            catch {throw mismatch}
        }
        try verifyCode(dir.appendingPathComponent("bin/python3.12"),team:"BMM5U3QVKW",id:"python3")
        try verifyCode(app,team:"BMM5U3QVKW",id:"org.python.python")
        try assess(app,kind:"execute",origin:"Application: "+publisher)
    }

}
// Check every existing parent with lstat. Foundation's private/tmp alias
// rewriting must neither accept a symlink nor reject a canonical installer path.
func canonicalDirectory(_ url:URL)->Bool {
    guard url.path.hasPrefix("/"), !url.pathComponents.contains(".."), !url.pathComponents.contains(".") else{return false}
    var entry=url
    while entry.path != "/" {
        var st=stat()
        if lstat(entry.path,&st)==0 {
            guard st.st_mode & S_IFMT == S_IFDIR else{return false}
        }else if errno != ENOENT{return false}
        entry=entry.deletingLastPathComponent()
    }
    return true
}

final class ComponentTransfer: @unchecked Sendable {
    private let lock=NSLock()
    private var stopped=false
    var update:(String,Double?)->Void={_,_ in}
    func cancel(){lock.lock();stopped=true;lock.unlock()}
    var cancelled:Bool{lock.lock();defer{lock.unlock()};return stopped}
    func check()throws {
        lock.lock();defer{lock.unlock()}
        if stopped{throw CancellationError()}
    }
}


struct RuntimeInUse: LocalizedError {
    var errorDescription:String? {"其他应用正在使用 Runtime，请等本次连接结束后重试。"}
}

final class DeviceComponent {
    let root:URL
    let fm=FileManager.default
    init(root:URL) {self.root=root}
    private func safe(_ file:URL,_ type:FileAttributeType)->Bool{
        guard let meta=try? fm.attributesOfItem(atPath:file.path),
              meta[.type] as? FileAttributeType==type,
              (meta[.ownerAccountID] as? NSNumber)?.uint32Value==getuid(),
              let mask=meta[.posixPermissions] as? NSNumber,mask.intValue & 0o022==0 else{return false}
        return type != .typeRegular || (meta[.referenceCount] as? NSNumber)?.intValue==1
    }
    func checksum(_ data:Data)->String{SHA256.hash(data:data).map{String(format:"%02x",$0)}.joined()}
    // Test only for actual competing ownership. A stale zero-length file is not a lease.
    // Don't open data streams or alter the foreign runtime's record, lock, or process.
    func checkOtherServices()throws{
        let unavailable=SetupIssue("无法确认其他设备组件的状态。请检查组件权限后重试。")
        for name in try fm.contentsOfDirectory(atPath:root.path)
            where name=="service" || name.range(of:#"\Ainternal-[0-9]+(?:\.[0-9]+){3}\z"#,options:.regularExpression) != nil {
            let parent=root.appendingPathComponent(name)
            let folder=name=="service" ? parent:parent.appendingPathComponent("service")
            guard safe(parent,.typeDirectory) else {throw unavailable}
            var info=stat()
            if lstat(folder.path,&info) != 0 {if errno==ENOENT {continue};throw unavailable}
            guard safe(folder,.typeDirectory) else {throw unavailable}
            let file=folder.appendingPathComponent("owner.lock")
            if lstat(file.path,&info) != 0 {if errno==ENOENT {continue};throw unavailable}
            guard safe(file,.typeRegular) else{throw unavailable}
            let fd=open(file.path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK)
            guard fd>=0 else{throw unavailable}
            defer{Darwin.close(fd)}
            var opened=stat()
            guard fstat(fd,&opened)==0,opened.st_dev==info.st_dev,opened.st_ino==info.st_ino else{throw unavailable}
            if flock(fd,LOCK_SH|LOCK_NB) != 0 {
                if errno==EWOULDBLOCK{throw RuntimeInUse()}
                throw unavailable
            }
            _=flock(fd,LOCK_UN)
        }
    }
}

private enum Standalone {
    static let folder="host-cpython-3.12.16-macos-arm64-608715a98474"
    static let inventory="81975b910198f3522323da2e238bc9885028147d327d66f416528d01978378d5"
    static let invalid=SetupIssue("本机运行组件的文件或权限不符。已保留原件，请检查后重试。")
}

extension DeviceComponent {
    private var host:URL{root.appendingPathComponent(Standalone.folder)}

    // No new trust based on a path or a receipt. Hash every file, directory
    // and exact sibling link at each launch before executing any local bytes.
    private func verifyHost(_ folder:URL,_ transfer:ComponentTransfer?)throws->URL {
        var records=[String]()
        let issue=Standalone.invalid
        guard safe(folder,.typeDirectory),canonicalDirectory(folder) else{throw issue}
        var total:Int64=0
        func visit(_ parent:URL,_ prefix:String)throws{
            for name in try fm.contentsOfDirectory(atPath:parent.path) {
                try transfer?.check()
                guard records.count<1917,prefix.utf8.count<1024 else{throw issue}
                let child=parent.appendingPathComponent(name),key=prefix+name
                var st=stat()
                guard lstat(child.path,&st)==0,st.st_uid==getuid() else{throw issue}
                let item:String
                switch st.st_mode & S_IFMT {
                case S_IFDIR:
                    guard safe(child,.typeDirectory) else{throw issue}
                    item="dir"
                    try visit(child,key+"/")
                case S_IFLNK:
                    let target=try fm.destinationOfSymbolicLink(atPath:child.path)
                    guard !target.contains("/"),target != ".",target != ".." else{throw issue}
                    item="link:"+target
                case S_IFREG:
                    total+=st.st_size
                    guard total<=128*1024*1024,safe(child,.typeRegular) else{throw issue}
                    item=checksum(try Data(contentsOf:child,options:.mappedIfSafe))
                default:throw issue
                }
                records.append(key+"\0"+item+"\0")
            }
        }
        try visit(folder,"")
        guard records.count==1917,checksum(Data(records.sorted{$0.utf8.lexicographicallyPrecedes($1.utf8)}.joined().utf8))==Standalone.inventory else{throw issue}
        try transfer?.check()
        let exe=folder.appendingPathComponent("bin/python3.12")
        try MacTrust.check("/usr/bin/codesign",["--verify","--strict","--all-architectures",exe.path],"系统未通过运行组件完整性检查，已停止。")
        let probe="import sys,platform,ssl,ctypes,sqlite3;print(sys.implementation.name,sys.version_info[:3]==(3,12,16),platform.machine(),sys.base_prefix)"
        let result=try MacTrust.check(exe.path,["-ISB","-X","pycache_prefix=/dev/null","-c",probe],"运行环境不可用，请保留系统保护并重试。")
        guard result=="cpython True arm64 "+folder.path+"\n" else{throw issue}
        return exe
    }


    func launchHost()throws->URL {
        var st=stat()
        if lstat(host.path,&st)==0{return try verifyHost(host,nil)}
        guard errno==ENOENT else{throw Standalone.invalid}
        // A previous signed deployment may rely on a trusted PSF host.
        if let framework=try MacTrust.locate(){return framework}
        throw SetupIssue("已登记的运行环境缺失，请检查本机安装。")
    }
}
