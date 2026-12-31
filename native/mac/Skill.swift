import Foundation
import Darwin

func report(_ message:String) {
    FileHandle.standardError.write(Data((message+"\n").utf8))
}

/// The same bootstrap is compiled for the offline installer check with
/// a local transport. The distributed entry has no URL or key override.
func launchSkill(install:(URL,ComponentTransfer)throws->Void)throws->Int32 {
    let argv=Array(CommandLine.arguments.dropFirst())
    let check=argv.first=="--virtual-check" && argv.count<=2
    let scene=argv.first=="--scene" && argv.count>1
    let setup=argv.isEmpty || argv==["--confirm"]
    guard setup || scene || (argv.first=="--brain" && argv.count>1) || check else{
        throw SetupIssue("请使用 setup-mac.command [--confirm] 或 --brain <命令>。")
    }
    guard let path=ProcessInfo.processInfo.environment["HOME"],path.hasPrefix("/") else{
        throw RuntimeBinding.Issue.invalid
    }
    let home=URL(fileURLWithPath:path,isDirectory:true)
    let base=home.appendingPathComponent("Library/Application Support/OmniRuntime")
    guard canonicalDirectory(base),home.path==path else{throw RuntimeBinding.Issue.invalid}
    let component=DeviceComponent(root:base)
    var installed=false
    if try RuntimeBinding.discover(base)==nil {
        if FileManager.default.fileExists(atPath:base.path) {try component.checkOtherServices()}
        guard argv==["--confirm"] else {
            throw SetupIssue("MISSING · 需要共享运行组件，本次没有下载。请确认是否自动获取最新稳定版。")
        }
        let transfer=ComponentTransfer()
        transfer.update={text,_ in report(text)}
        let cancel=DispatchSource.makeSignalSource(signal:SIGINT,queue:.global())
        signal(SIGINT,SIG_IGN)
        cancel.setEventHandler{transfer.cancel()}
        cancel.resume()
        defer{cancel.cancel();signal(SIGINT,SIG_DFL)}
        report("正在核对适用于此 Mac 的最新稳定版…")
        try install(home,transfer)
        try transfer.check()
        installed=true
        report("组件已安装，正在核验本机服务和 API。")
    }
    guard let before=try RuntimeBinding.discover(base) else{throw RuntimeBinding.Issue.invalid}
    let host=try component.launchHost()
    guard let after=try RuntimeBinding.discover(base),NSDictionary(dictionary:before).isEqual(to:after) else {
        throw RuntimeBinding.Issue.invalid
    }
    let dir=URL(fileURLWithPath:CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent()
    let script=dir.appendingPathComponent(check ? "virtual_check.py" : scene ? "scene.py" : "brain")
    var info=stat()
    guard lstat(script.path,&info)==0,info.st_mode & S_IFMT==S_IFREG,info.st_nlink==1,
          (info.st_uid==getuid() || info.st_uid==0),info.st_mode & 0o022==0 else{throw RuntimeBinding.Issue.invalid}
    let arguments=setup ? ["runtime","setup"]+(installed ? []:argv) : Array(argv.dropFirst())
    let child=Process()
    child.executableURL=host
    child.arguments=["-ISB","-X","utf8","-X","pycache_prefix=/dev/null",script.path]+arguments
    child.environment=["HOME":path,"CFFIXED_USER_HOME":path,"PATH":"/usr/bin:/bin:/usr/sbin:/sbin"]
    // Propagate interactive CLI I/O. Preserve the developer's project cwd.
    child.standardInput=FileHandle.standardInput
    let capture=installed ? Pipe() : nil
    if let pipe=capture {child.standardOutput=pipe}
    else {child.standardOutput=FileHandle.standardOutput}
    child.standardError=FileHandle.standardError
    try child.run()
    let output=capture?.fileHandleForReading.readDataToEndOfFile()
    child.waitUntilExit()
    if child.terminationStatus==0,let output=output {
        guard var result=try JSONSerialization.jsonObject(with:output) as? [String:Any],
              result["health"] as? String=="ready",result["state"] as? String=="reused",
              result["version"] as? String==after["version"] as? String,
              let service=result["service"] as? [String:Any],service["api_version"] as? String=="1.0",
              service["link_sha256"] as? String==after["relay"] as? String,
              service["permission"] as? String=="no-control" else {throw RuntimeBinding.Issue.invalid}
        result["state"]="installed"
        FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:result)+Data([10]))
    }
    return child.terminationStatus
}
