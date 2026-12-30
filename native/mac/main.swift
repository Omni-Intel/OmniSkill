import Foundation
import Darwin

do {
    exit(try launchSkill { home,transfer in
        try RuntimeLatest.install(home:home,transfer:transfer)
    })
} catch is CancellationError {
    report("已取消准备，未授权设备。")
    exit(130)
} catch {
    report(error.localizedDescription)
    exit(2)
}
