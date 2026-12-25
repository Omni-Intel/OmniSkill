import UIKit
import CoreBluetooth
import WebKit

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    private let controller = NightController()
    func application(_ application: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        window = UIWindow(frame: UIScreen.main.bounds)
        window?.rootViewController = controller
        window?.makeKeyAndVisible()
        return true
    }
    func applicationDidEnterBackground(_ application: UIApplication) {
        controller.pause()
    }
}

final class NightController: UIViewController, WKScriptMessageHandler, WKNavigationDelegate, CBCentralManagerDelegate, CBPeripheralDelegate {
    private var web: WKWebView!
    private var central: CBCentralManager?
    private var devices = [UUID:CBPeripheral]()
    private var current: CBPeripheral?
    private var control: CBCharacteristic?
    private var subscribed = Set<CBUUID>()
    private var writes = [Data]()
    private var scanTimeout: Timer?
    private var wantsScan = false
    private let service = CBUUID(string:"79f60000-3a7d-4b11-9f4e-4c57a50d0001")
    private let samples = CBUUID(string:"79f60000-3a7d-4b11-9f4e-4c57a50d0002")
    private let command = CBUUID(string:"79f60000-3a7d-4b11-9f4e-4c57a50d0003")
    private let status = CBUUID(string:"79f60000-3a7d-4b11-9f4e-4c57a50d0004")
    override func viewDidLoad() {
        super.viewDidLoad()
        let cfg = WKWebViewConfiguration()
        cfg.userContentController.add(self,name:"omni")
        web = WKWebView(frame:.zero,configuration:cfg)
        web.navigationDelegate = self
        web.translatesAutoresizingMaskIntoConstraints = false
        view.backgroundColor = .black
        view.addSubview(web)
        let guide = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([web.topAnchor.constraint(equalTo:guide.topAnchor),
            web.bottomAnchor.constraint(equalTo:guide.bottomAnchor),web.leadingAnchor.constraint(equalTo:guide.leadingAnchor),
            web.trailingAnchor.constraint(equalTo:guide.trailingAnchor)])
        guard let file = Bundle.main.url(forResource:"index",withExtension:"html") else { return }
        web.loadFileURL(file,allowingReadAccessTo:file)
    }
    func webView(_ webView: WKWebView,decidePolicyFor action: WKNavigationAction,decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(action.request.url?.isFileURL == true ? .allow : .cancel)
    }
    private func event(_ kind:String,_ value:Any = "") {
        guard let json = try? JSONSerialization.data(withJSONObject:[kind,value]),
              let args = String(data:json,encoding:.utf8) else { return }
        web.evaluateJavaScript("window.omniEvent&&omniEvent(...\(args))",completionHandler:nil)
    }
    private func fail(_ message:String) { stop(); event("error",message) }
    func userContentController(_ userContentController: WKUserContentController,didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, UIApplication.shared.applicationState != .background,
              let payload = message.body as? [String:String], let data = payload["data"] else { return }
        switch payload["type"] {
        case "stop": stop()
        case "scan":
            devices.removeAll()
            wantsScan = true
            if central == nil {central = CBCentralManager(delegate:self, queue:.main)}
            else if let manager = central {centralManagerDidUpdateState(manager)}
        case "connect":
            guard let id = UUID(uuidString:data),let device = devices[id],central?.state == .poweredOn else {
                fail("请再次扫描蓝牙设备");return
            }
            stop()
            current = device
            device.delegate = self
            central?.connect(device)
        case "write":
            guard let packet = Data(base64Encoded:data), (packet.count==1 && [98,99].contains(Int(packet[0]))) ||
                    (packet.count==18 && packet[0]==186 && packet[1]==67) else { return }
            if writes.count>60 {fail("蓝牙发送拥堵");return}
            writes.append(packet);pump()
        default: break
        }
    }
    func centralManagerDidUpdateState(_ central:CBCentralManager) {
        if central.state == .poweredOn {
            guard wantsScan else { return }
            central.scanForPeripherals(withServices:nil)
            scanTimeout = Timer.scheduledTimer(withTimeInterval:10,repeats:false){ [weak self] _ in
                self?.stopScan()
                self?.event("notice",self?.devices.isEmpty == true ? "未找到设备，请核对电源和型号" : "请选择设备")
            }
        } else if central.state != .unknown && central.state != .resetting {
            fail("请允许蓝牙权限并打开蓝牙。")
        }
    }
    func centralManager(_ central:CBCentralManager,didDiscover peripheral:CBPeripheral,advertisementData:[String:Any],rssi RSSI:NSNumber) {
        guard wantsScan,(advertisementData[CBAdvertisementDataLocalNameKey] as? String ?? peripheral.name) == "OmniBCI-8CH" else {return}
        devices[peripheral.identifier] = peripheral
        event("device",["name":"OmniBCI-8CH","id":peripheral.identifier.uuidString])
    }
    func centralManager(_ central:CBCentralManager,didConnect peripheral:CBPeripheral){
        guard peripheral === current else {return}
        peripheral.discoverServices([service])
    }
    func centralManager(_ central:CBCentralManager,didDisconnectPeripheral peripheral:CBPeripheral,error:Error?){
        if peripheral === current {fail("设备已断开")}
    }
    func centralManager(_ central:CBCentralManager,didFailToConnect peripheral:CBPeripheral,error:Error?){
        if peripheral === current {fail("蓝牙连接失败")}
    }
    func peripheral(_ peripheral:CBPeripheral,didDiscoverServices error:Error?) {
        guard peripheral === current else {return}
        guard let target = peripheral.services?.first(where:{$0.uuid==service}) else {fail("未发现全域服务");return}
        peripheral.discoverCharacteristics([samples,command,status],for:target)
    }
    func peripheral(_ peripheral:CBPeripheral,didDiscoverCharacteristicsFor service:CBService,error:Error?) {
        guard peripheral === current else {return}
        let items = service.characteristics ?? []
        control = items.first(where:{$0.uuid==command})
        guard control?.properties.contains(.writeWithoutResponse)==true else {fail("控制接口不支持");return}
        for c in items where c.uuid==samples || c.uuid==status {peripheral.setNotifyValue(true,for:c)}
    }
    func peripheral(_ peripheral:CBPeripheral,didUpdateNotificationStateFor characteristic:CBCharacteristic,error:Error?) {
        guard peripheral === current else {return}
        guard characteristic.isNotifying else {fail("设备通知不可用");return}
        subscribed.insert(characteristic.uuid)
        if subscribed.count==2 {event("ready")}
    }
    func peripheral(_ peripheral:CBPeripheral,didUpdateValueFor characteristic:CBCharacteristic,error:Error?) {
        guard peripheral === current,let value=characteristic.value,error==nil else {return}
        event(characteristic.uuid==samples ? "data":"config",value.base64EncodedString())
    }
    func peripheralIsReady(toSendWriteWithoutResponse peripheral:CBPeripheral){pump()}
    private func pump(){
        guard let device=current,let c=control else {return}
        while device.canSendWriteWithoutResponse && !writes.isEmpty {
            device.writeValue(writes.removeFirst(),for:c,type:.withoutResponse)
        }
    }
    private func stopScan(){
        wantsScan=false
        scanTimeout?.invalidate()
        if central?.isScanning==true {central?.stopScan()}
    }
    private func stop(){
        stopScan()
        if let device=current {
            if let c=control,device.state == .connected,device.canSendWriteWithoutResponse {
                device.writeValue(Data([115]),for:c,type:.withoutResponse)
            }
            central?.cancelPeripheralConnection(device)
        }
        current=nil;control=nil;subscribed.removeAll();writes.removeAll()
    }
    func pause(){stop();web?.evaluateJavaScript("window.pauseOmni&&pauseOmni()",completionHandler:nil)}
}
