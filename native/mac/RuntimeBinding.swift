import Foundation
import CryptoKit
import Security
import Darwin

/// Installation boundary. Only API requirements cross into application code.
enum RuntimeBinding {
    enum Issue:LocalizedError {
        case invalid
        var errorDescription:String? {"无法验证本机 Runtime 登记或文件。已保留现有安装，请修复组件后重试。"}
    }
    private static func exists(_ path:URL)throws->Bool {
        var info=stat()
        if lstat(path.path,&info)==0{return true}
        guard errno==ENOENT else{throw Issue.invalid}
        return false
    }
    private static func checked(_ path:URL,_ kind:mode_t)throws {
        var info=stat()
        guard lstat(path.path,&info)==0,info.st_mode & S_IFMT == kind,
              info.st_uid==getuid(),info.st_mode & 0o022 == 0 else{throw Issue.invalid}
    }
    private static func read(_ path:URL,_ limit:Int=8388608,allowEmpty:Bool=false)throws->Data{
        try checked(path,S_IFREG)
        let fd=open(path.path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK)
        guard fd>=0 else{throw Issue.invalid}
        let f=FileHandle(fileDescriptor:fd,closeOnDealloc:true)
        defer{try? f.close()}
        var s=stat()
        guard fstat(fd,&s)==0,s.st_uid==getuid(),s.st_mode & S_IFMT == S_IFREG,s.st_mode & 0o022 == 0,
              s.st_nlink==1,s.st_size>=0,(allowEmpty || s.st_size>0),s.st_size<=limit else{throw Issue.invalid}
        let bytes=try f.read(upToCount:limit+1) ?? Data()
        guard bytes.count==s.st_size else{throw Issue.invalid}
        return bytes
    }
    static func discover(_ root:URL)throws->[String:Any]? {
        guard try exists(root) else{return nil}
        try checked(root,S_IFDIR)
        let receipt=root.appendingPathComponent("api-1.json")
        guard try exists(receipt) else{return nil}
        let raw=try read(receipt,4096)
        guard let obj=try JSONSerialization.jsonObject(with:raw) as? [String:Any],
              Set(obj.keys)==Set(["schema","api","platform","abi","version","manifest","inventory","relay"]),
              ["omni.runtime.binding/1","omni.runtime.binding/2"].contains(obj["schema"] as? String ?? ""),obj["api"] as? String=="1.0",
              obj["platform"] as? String=="Mac",obj["abi"] as? String=="312",
              let number=obj["inventory"] as? NSNumber, CFGetTypeID(number) != CFBooleanGetTypeID(),
              let count=Int(number.stringValue),(1...100000).contains(count),
              let version=obj["version"] as? String,version.range(of:#"\A[0-9]{1,8}(?:\.[0-9]{1,8}){3}\z"#,options:.regularExpression) != nil,
              let digest=obj["relay"] as? String,digest.range(of:#"\A[a-f0-9]{64}\z"#,options:.regularExpression) != nil else{throw Issue.invalid}
        let engine=root.appendingPathComponent(version),clients=root.appendingPathComponent("clients"),client=clients.appendingPathComponent(digest)
        for dir in [engine,clients,client]{try checked(dir,S_IFDIR)}
        for (path,field) in [(engine.appendingPathComponent("runtime.json"),"manifest"),(client.appendingPathComponent("runtime_link.pyc"),"relay")] {
            let sum=SHA256.hash(data:try read(path)).map{String(format:"%02x",$0)}.joined()
            guard sum==obj[field] as? String else{throw Issue.invalid}
        }
        let metadata=try read(engine.appendingPathComponent("runtime.json"))
        guard let m=try JSONSerialization.jsonObject(with:metadata) as? [String:Any],
              m["version"] as? String==version,let files=m["files"] as? [String:String],files.count==count else{throw Issue.invalid}
        let fm=FileManager.default
        var actual=Set<String>()
        guard let iterator=fm.enumerator(atPath:engine.path) else{throw Issue.invalid}
        for case let rel as String in iterator {
            let f=engine.appendingPathComponent(rel)
            var st=stat()
            guard lstat(f.path,&st)==0 else{throw Issue.invalid}
            if st.st_mode & S_IFMT == S_IFDIR{try checked(f,S_IFDIR);continue}
            if rel=="runtime.json"{continue}
            guard let expected=files[rel],SHA256.hash(data:try read(f,536870912,allowEmpty:true)).map({String(format:"%02x",$0)}).joined()==expected else{throw Issue.invalid}
            actual.insert(rel)
        }
        guard actual==Set(files.keys) else{throw Issue.invalid}
        return obj
    }
}
