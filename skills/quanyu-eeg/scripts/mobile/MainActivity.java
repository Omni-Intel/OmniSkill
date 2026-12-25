package com.omni.nightlocal;
import android.app.Activity;
import android.os.*;
import android.bluetooth.*;
import android.bluetooth.le.*;
import android.webkit.*;
import android.util.Base64;
import android.Manifest;
import android.content.pm.PackageManager;
import java.util.*;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private WebView web;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final HashMap<String,BluetoothDevice> found=new HashMap<>();
    private BluetoothLeScanner scanner;
    private BluetoothGatt gatt;
    private BluetoothGattCharacteristic data,control,status;
    private boolean sending=false,foreground=false;
    private final ArrayDeque<byte[]> queue=new ArrayDeque<>();
    private static final UUID CCC=UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    private static UUID id(int n){return UUID.fromString("79f60000-3a7d-4b11-9f4e-4c57a50d000"+n);}
    private static final String[] permissions={Manifest.permission.BLUETOOTH_SCAN,Manifest.permission.BLUETOOTH_CONNECT};
    private void event(String kind,String json){
        if(web!=null) web.evaluateJavascript("window.omniEvent&&omniEvent("+JSONObject.quote(kind)+","+json+")",null);
    }
    private void note(String msg){event("notice",JSONObject.quote(msg));}
    private void fail(String msg){stop();event("error",JSONObject.quote(msg));}
    public void onCreate(Bundle saved){
        super.onCreate(saved);
        web=new WebView(this);
        setContentView(web);
        web.setOnApplyWindowInsetsListener((v,i)->{
            android.graphics.Insets in=i.getInsets(WindowInsetsCompatTypes());
            v.setPadding(in.left,in.top,in.right,in.bottom);return i;
        });
        WebSettings s=web.getSettings();
        s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);s.setBlockNetworkLoads(true);
        web.setWebViewClient(new WebViewClient(){
            public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
        });
        web.addJavascriptInterface(new Object(){
            @JavascriptInterface public void send(String kind,String arg){
                ui.post(()->{
                    if(!foreground)return;
                    try{
                        if(kind.equals("stop"))stop();
                        if(kind.equals("scan"))scan();
                        if(kind.equals("connect")&&found.containsKey(arg)){
                            stop();
                            gatt=found.get(arg).connectGatt(MainActivity.this,false,cb,BluetoothDevice.TRANSPORT_LE);
                        }
                        if(kind.equals("write")&&control!=null){
                            byte[] b=Base64.decode(arg,Base64.DEFAULT);
                            if(!(b.length==1&&(b[0]==98||b[0]==99)||b.length==18&&b[0]==(byte)186&&b[1]==67))return;
                            if(queue.size()>60){fail("蓝牙发送拥堵，请重新连接");return;}
                            queue.add(b);pump();
                        }
                    }catch(Exception e){fail("请检查蓝牙权限和设备连接");}
                });
            }
        },"OmniNative");
        try(java.io.InputStream in=getAssets().open("index.html")){
            java.io.ByteArrayOutputStream out=new java.io.ByteArrayOutputStream();
            byte[] b=new byte[8192];int n;
            while((n=in.read(b))!=-1)out.write(b,0,n);
            web.loadDataWithBaseURL("https://runtime.invalid/",out.toString("UTF-8"),"text/html","UTF-8",null);
        }catch(Exception e){finish();}
    }
    private int WindowInsetsCompatTypes(){return android.view.WindowInsets.Type.systemBars()|android.view.WindowInsets.Type.displayCutout();}
    private final Runnable scanEnd=()->{stopScan();note(found.isEmpty()?"没有发现 OmniBCI-8CH，请检查电源。":"请确认设备并连接。");};
    private final ScanCallback scans=new ScanCallback(){
        public void onScanResult(int type,ScanResult result){
            if(scanner==null||result.getScanRecord()==null)return;
            String name=result.getScanRecord().getDeviceName();
            if(!"OmniBCI-8CH".equals(name))return;
            String address=result.getDevice().getAddress();
            if(found.put(address,result.getDevice())==null)
                event("device","{name:'OmniBCI-8CH',id:"+JSONObject.quote(address)+"}");
        }
        public void onScanFailed(int error){fail("蓝牙扫描失败，请检查蓝牙状态");}
    };
    private void scan(){
        stopScan();found.clear();
        for(String perm:permissions)if(checkSelfPermission(perm)!=PackageManager.PERMISSION_GRANTED){
            requestPermissions(permissions,10);return;
        }
        BluetoothAdapter adapter=getSystemService(BluetoothManager.class).getAdapter();
        if(adapter==null||!adapter.isEnabled()){note("请先开启系统蓝牙");return;}
        scanner=adapter.getBluetoothLeScanner();scanner.startScan(scans);ui.postDelayed(scanEnd,10000);
    }
    public void onRequestPermissionsResult(int code,String[] names,int[] result){
        super.onRequestPermissionsResult(code,names,result);
        for(String p:permissions)if(checkSelfPermission(p)!=PackageManager.PERMISSION_GRANTED){note("请允许附近设备权限后再扫描");return;}
        if(code==10)scan();
    }
    private void stopScan(){
        ui.removeCallbacks(scanEnd);
        if(scanner!=null){try{scanner.stopScan(scans);}catch(Exception ignored){}scanner=null;}
    }
    private void pump(){
        if(sending||queue.isEmpty()||gatt==null)return;
        control.setWriteType(BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE);
        control.setValue(queue.remove());sending=true;
        if(!gatt.writeCharacteristic(control))fail("蓝牙写入失败");
    }
    private void subscribe(BluetoothGatt g,BluetoothGattCharacteristic ch){
        BluetoothGattDescriptor desc=ch.getDescriptor(CCC);
        if(desc==null||!g.setCharacteristicNotification(ch,true)){fail("无法订阅设备数据");return;}
        desc.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
        if(!g.writeDescriptor(desc))fail("无法打开蓝牙通知");
    }
    private final BluetoothGattCallback cb=new BluetoothGattCallback(){
        public void onConnectionStateChange(BluetoothGatt g,int result,int state){
            ui.post(()->{
                if(g!=gatt)return;
                if(result!=0||state!=BluetoothProfile.STATE_CONNECTED){fail("蓝牙已断开");return;}
                if(!g.requestMtu(517))g.discoverServices();
            });
        }
        public void onMtuChanged(BluetoothGatt g,int mtu,int result){ui.post(()->{if(g==gatt)g.discoverServices();});}
        public void onServicesDiscovered(BluetoothGatt g,int result){
            ui.post(()->{
                if(g!=gatt)return;
                BluetoothGattService svc=g.getService(id(1));
                if(svc==null||result!=0){fail("未找到全域八导服务");return;}
                data=svc.getCharacteristic(id(2));control=svc.getCharacteristic(id(3));status=svc.getCharacteristic(id(4));
                if(data==null||control==null||status==null){fail("八导特征不完整");return;}
                subscribe(g,status);
            });
        }
        public void onDescriptorWrite(BluetoothGatt g,BluetoothGattDescriptor d,int result){
            ui.post(()->{
                if(g!=gatt)return;
                if(result!=0){fail("蓝牙订阅失败");return;}
                if(d.getCharacteristic()==status)subscribe(g,data);else event("ready","null");
            });
        }
        public void onCharacteristicChanged(BluetoothGatt g,BluetoothGattCharacteristic c){
            String value=JSONObject.quote(Base64.encodeToString(c.getValue(),Base64.NO_WRAP));
            ui.post(()->{if(g==gatt)event(c==data?"data":"config",value);});
        }
        public void onCharacteristicWrite(BluetoothGatt g,BluetoothGattCharacteristic c,int result){
            ui.post(()->{if(g==gatt){sending=false;if(result!=0)fail("发送失败");else pump();}});
        }
    };
    private void stop(){
        stopScan();queue.clear();sending=false;
        BluetoothGatt g=gatt;gatt=null;
        if(g!=null){
            try{
                if(control!=null){control.setWriteType(BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE);control.setValue(new byte[]{115});g.writeCharacteristic(control);}
                g.disconnect();
            }catch(Exception ignored){}finally{g.close();}
        }
        control=data=status=null;
    }
    protected void onResume(){super.onResume();foreground=true;}
    protected void onStop(){foreground=false;stop();if(web!=null)web.evaluateJavascript("window.pauseOmni&&pauseOmni()",null);super.onStop();}
    protected void onDestroy(){stop();if(web!=null){web.destroy();web=null;}super.onDestroy();}
}
