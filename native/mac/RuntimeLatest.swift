import Foundation
import Darwin
import Security
import CryptoKit

/// Trusted installer transport only. Does not select a source or grant access.
enum RuntimeLatest {
    static let base = "https://github.com/Omni-Intel/OmniRuntime/releases/"
    static let index = URL(string:base+"latest/download/omni-runtime-api1-mac-arm64.json")!
    struct Asset {
        let version,sha,manifest,relay:String
        let size:Int
        var url:URL {URL(string:base+"download/v"+version+"/OmniRuntime-"+version+"-mac-arm64.zip")!}
    }
    static func parse(_ bytes:Data,now:Int=Int(Date().timeIntervalSince1970))throws->Asset{
        func number(_ v:Any?)->Int? {
            guard let n=v as? NSNumber,CFGetTypeID(n) != CFBooleanGetTypeID() else{return nil}
            return Int(n.stringValue)
        }
        guard bytes.count<=16384,let top=try? JSONSerialization.jsonObject(with:bytes) as? [String:String],
              top.count==2,let body=Data(base64Encoded:top["payload"] ?? ""),let signature=Data(base64Encoded:top["signature"] ?? ""),
              let der=Data(base64Encoded:RuntimeBinding.key),
              let pub=SecKeyCreateWithData(der as CFData,[kSecAttrKeyType:kSecAttrKeyTypeRSA,kSecAttrKeyClass:kSecAttrKeyClassPublic] as CFDictionary,nil),
              SecKeyVerifySignature(pub,.rsaSignatureMessagePKCS1v15SHA256,body as CFData,signature as CFData,nil),
              let row=try? JSONSerialization.jsonObject(with:body) as? [String:Any],row.count==10,
              row["schema"] as? String=="omni.runtime.latest/1",row["api"] as? String=="1.0",row["platform"] as? String=="mac-arm64",
              let v=row["version"] as? String,v.range(of:#"\A[0-9]{1,8}(?:\.[0-9]{1,8}){3}\z"#,options:.regularExpression) != nil,
              let size=number(row["size"]),(1...268435456).contains(size),
              let issued=number(row["issued"]),let expires=number(row["expires"]),issued>0,issued<=now+300,expires>now,expires>issued,expires-issued<=604800,
              let sha=row["sha256"] as? String,let manifest=row["manifest"] as? String,let relay=row["relay"] as? String,
              [sha,manifest,relay].allSatisfy({$0.range(of:#"\A[0-9a-f]{64}\z"#,options:.regularExpression) != nil})
        else{throw SetupIssue("无法核验最新兼容版清单或清单已过期，请稍后重试。")}
        return Asset(version:v,sha:sha,manifest:manifest,relay:relay,size:size)
    }
    private final class Fetch:NSObject,URLSessionDataDelegate,@unchecked Sendable {
        let transfer:ComponentTransfer,cap:Int
        let done=DispatchSemaphore(value:0)
        var bytes=Data(),valid=false,redirects=0
        init(_ t:ComponentTransfer,_ max:Int){transfer=t;cap=max}
        func urlSession(_ session:URLSession,task:URLSessionTask,willPerformHTTPRedirection response:HTTPURLResponse,newRequest request:URLRequest,completionHandler:@escaping(URLRequest?)->Void){
            redirects+=1
            guard redirects<=5,let u=request.url,u.scheme=="https",u.user==nil,u.password==nil,u.port==nil,u.fragment==nil,
                  let host=u.host,["github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"].contains(host),
                  host != "github.com" || u.path.hasPrefix("/Omni-Intel/OmniRuntime/releases/download/") else{completionHandler(nil);return}
            completionHandler(URLRequest(url:u))
        }
        func urlSession(_ session:URLSession,dataTask:URLSessionDataTask,didReceive response:URLResponse,completionHandler:@escaping(URLSession.ResponseDisposition)->Void){
            valid=(response as? HTTPURLResponse)?.statusCode==200 && response.expectedContentLength<=Int64(cap)
            completionHandler(valid ? .allow:.cancel)
        }
        func urlSession(_ session:URLSession,dataTask:URLSessionDataTask,didReceive data:Data){
            guard valid,data.count<=cap-bytes.count else{valid=false;dataTask.cancel();return}
            bytes.append(data)
            if cap>16384 {transfer.update("正在下载最新兼容版 · \(bytes.count) / \(cap) 字节",Double(bytes.count)/Double(cap))}
        }
        func urlSession(_ session:URLSession,task:URLSessionTask,didCompleteWithError error:Error?){
            valid=valid && error==nil;done.signal()
        }
        func get(_ u:URL)throws->Data{
            let cfg=URLSessionConfiguration.ephemeral
            cfg.httpCookieStorage=nil;cfg.urlCredentialStorage=nil;cfg.urlCache=nil
            cfg.timeoutIntervalForRequest=25;cfg.timeoutIntervalForResource=900
            let session=URLSession(configuration:cfg,delegate:self,delegateQueue:nil)
            defer{session.invalidateAndCancel()}
            try transfer.check()
            session.dataTask(with:u).resume()
            while done.wait(timeout:.now()+0.2) == .timedOut{try transfer.check()}
            try transfer.check()
            guard valid else{throw SetupIssue("无法获取最新兼容版，请检查网络或稍后重试。未切换已有组件。")}
            return bytes
        }
    }
    static func install(home:URL,transfer:ComponentTransfer)throws {
        try perform(home:home,transfer:transfer){url,size in try Fetch(transfer,size).get(url)}
    }
    static func perform(home:URL,transfer:ComponentTransfer,fetch:(URL,Int)throws->Data)throws {
        try transfer.check()
        transfer.update("正在查询最新兼容的 Runtime…",nil)
        let root=home.appendingPathComponent("Library/Application Support/OmniRuntime")
        let before=try RuntimeBinding.discover(root)
        let envelope=try fetch(index,16384),asset=try parse(envelope)
        try transfer.check()
        if let prior=before?["version"] as? String,
           asset.version.split(separator:".").compactMap({Int($0)}).lexicographicallyPrecedes(prior.split(separator:".").compactMap({Int($0)})){
            throw SetupIssue("最新清单指向更早版本，已保留当前安装。")
        }
        let data=try fetch(asset.url,asset.size)
        guard data.count==asset.size,SHA256.hash(data:data).map({String(format:"%02x",$0)}).joined()==asset.sha else{throw SetupIssue("下载不完整或安装包校验失败，请重试。")}
        try transfer.check()
        _=try parse(envelope)
        let fm=FileManager.default
        let stage=fm.temporaryDirectory.resolvingSymlinksInPath().appendingPathComponent("Omni-"+UUID().uuidString)
        guard mkdir(stage.path,0o700)==0 else{throw SetupIssue("无法创建临时安装目录。")}
        defer{try? fm.removeItem(at:stage)}
        let zip=stage.appendingPathComponent("package.zip"),dir=stage.appendingPathComponent("payload")
        try data.write(to:zip,options:.withoutOverwriting)
        func run(_ command:URL,_ args:[String])throws{
            try transfer.check()
            let p=Process()
            p.executableURL=command;p.currentDirectoryURL=stage;p.arguments=args
            p.environment=["HOME":home.path,"CFFIXED_USER_HOME":home.path,"PATH":"/usr/bin:/bin"]
            p.standardInput=FileHandle.nullDevice;p.standardOutput=FileHandle.nullDevice;p.standardError=FileHandle.nullDevice
            try p.run()
            let until=ProcessInfo.processInfo.systemUptime+900
            while p.isRunning {
                if transfer.cancelled || ProcessInfo.processInfo.systemUptime>until {p.terminate();break}
                Thread.sleep(forTimeInterval:0.12)
            }
            p.waitUntilExit()
            try transfer.check()
            guard p.terminationStatus==0 else{throw SetupIssue("未能完成安装。请检查磁盘空间、系统保护和正在使用的设备服务，再重试。")}
        }
        transfer.update("正在核验并安装 Runtime "+asset.version,nil)
        try run(URL(fileURLWithPath:"/usr/bin/ditto"),["-x","-k",zip.path,dir.path])
        let exe=dir.appendingPathComponent("runtime-install")
        var st=stat()
        guard try fm.contentsOfDirectory(atPath:dir.path)==["runtime-install"],lstat(exe.path,&st)==0,
              st.st_mode & S_IFMT == S_IFREG,st.st_uid==getuid(),st.st_nlink==1,st.st_mode & 0o022==0,fm.isExecutableFile(atPath:exe.path)
        else{throw SetupIssue("安装文件不完整，请重新下载。")}
        let current=try RuntimeBinding.discover(root)
        guard NSDictionary(dictionary:current ?? [:]).isEqual(to:before ?? [:]) else{
            throw SetupIssue("准备期间本机组件有变化，请重新检查。")
        }
        try run(exe,[])
        guard let b=try RuntimeBinding.discover(home.appendingPathComponent("Library/Application Support/OmniRuntime")),
              b["version"] as? String==asset.version,b["manifest"] as? String==asset.manifest,b["relay"] as? String==asset.relay
        else{throw SetupIssue("未能确认安装结果，请检查设备组件。")}
    }
}
