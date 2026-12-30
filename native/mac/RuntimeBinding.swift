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
    static let key="MIIBigKCAYEA5gsn9cuz8o8n40THemcQETlpKKykojy0OhC6v+NxvjIQHejNjx8hZ1NKp/WN2MWFq3dQ5GY//SErk7mytSOcSz/7al7Qm+0gPO1sYpAnfADJ+Gs01KZqp/i7i+sWXsbUt52ZxaKIWL+fkkLWTHsTMfSJhDXcrVZOBb/miTFlGVLtLScIA619DlkZZ+WTsEeY77ZnCupqtk/ppwP2bWL2+Cra3c5Z9C4/zUG1ykh/pnsDS+mQAkq6dk2NS9OagHPgr13aH3h/V6ZM85ruPAxps/FACoMjfw1XUxweORly7RID4Dz/UkhmmuXCJl2fQ53l32FFg8t2EPI7uWAJSUhBsAlS6An+8vLiY5Xqqh+finyf9Wa7JaCKNj0mae3DbDYDPQrgO/OA88bd8paTB2n0/5ETs6GNuRxNp84rsUEFMMqxgewf00uS3NVWrbjTtuHCLOmwQOQ9FIOaPwGlT2kShulXpNLngQjpd9HewpadF13frGNIee57KMiTkq0Kbm7/AgMBAAE="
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
    private static func read(_ path:URL,_ limit:Int=8388608)throws->Data{
        try checked(path,S_IFREG)
        let fd=open(path.path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK)
        guard fd>=0 else{throw Issue.invalid}
        let f=FileHandle(fileDescriptor:fd,closeOnDealloc:true)
        defer{try? f.close()}
        var s=stat()
        guard fstat(fd,&s)==0,s.st_uid==getuid(),s.st_mode & S_IFMT == S_IFREG,s.st_mode & 0o022 == 0,
              s.st_nlink==1,s.st_size>0,s.st_size<=limit,
              let bytes=try f.read(upToCount:limit+1),bytes.count==s.st_size else{throw Issue.invalid}
        return bytes
    }
    static func discover(_ root:URL)throws->[String:Any]? {
        guard try exists(root) else{return nil}
        try checked(root,S_IFDIR)
        let receipt=root.appendingPathComponent("api-1.json"),sig=root.appendingPathComponent("api-1.sig")
        guard try exists(receipt) else{
            if try exists(sig){throw Issue.invalid}
            return nil
        }
        let raw=try read(receipt,4096),signature=try read(sig,384)
        let attrs=[kSecAttrKeyType:kSecAttrKeyTypeRSA,kSecAttrKeyClass:kSecAttrKeyClassPublic] as CFDictionary
        guard let der=Data(base64Encoded:key),let pub=SecKeyCreateWithData(der as CFData,attrs,nil),
              SecKeyVerifySignature(pub,.rsaSignatureMessagePKCS1v15SHA256,raw as CFData,signature as CFData,nil),
              let obj=try JSONSerialization.jsonObject(with:raw) as? [String:Any],obj.count==8,
              obj["schema"] as? String=="omni.runtime.binding/1",obj["api"] as? String=="1.0",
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
        return obj
    }
}
