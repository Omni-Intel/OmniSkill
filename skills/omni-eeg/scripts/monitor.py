"""Live terminal inspection and optional forwarding on loopback only."""
import math,statistics,sys,time,json,socket,csv
from contextlib import contextmanager,ExitStack
from signal_io import check,sim,DEVICES
@contextmanager
def source(a):
    if a.device=='sdk':
        from omni_device import source as sdk_source
        with sdk_source(a.port,a.seconds) as stream:yield stream
    elif a.live:
        from brainflow.board_shim import BoardShim,BrainFlowInputParams
        bid={'cyton':0,'ganglion':1,'daisy':2,'synthetic':-1}[a.device]
        params=BrainFlowInputParams()
        params.serial_port=a.port
        board=BoardShim(bid,params)
        hz=BoardShim.get_sampling_rate(bid)
        idx=BoardShim.get_eeg_channels(bid)
        def samples():
            j=0;start=time.monotonic()
            while j<hz*a.seconds:
                check(time.monotonic()-start<a.seconds+5,'采集超时，请检查连接')
                time.sleep(.05)
                data=board.get_board_data()
                for k in range(data.shape[1]):
                    yield j/hz,list(map(float,data[idx,k]))
                    j+=1
                    if j>=hz*a.seconds:return
        board.prepare_session()
        try:
            board.start_stream()
            try: yield hz,['CH%d'%(i+1) for i in range(len(idx))],samples()
            finally: board.stop_stream()
        finally: board.release_session()
    else:
        check(a.device in DEVICES,'此设备需要 --live')
        hz=DEVICES[a.device][1]
        def samples():
            start=time.monotonic()
            for sec in range(0,a.seconds,2):
                s=sim(a.device,2,7+sec//2)
                for j,x in enumerate(zip(*s['data'])):
                    t=sec+j/hz
                    if t>=a.seconds:return
                    if j%10==0:time.sleep(max(0,start+t-time.monotonic()))
                    yield t,x
        yield hz,['CH%d'%(j+1) for j in range(DEVICES[a.device][0])],samples()

def monitor(a):
    check(2<=a.seconds<=600,'时长 2–600 秒')
    check(a.live or a.device!='sdk','连接 SDK 需要 --live')
    print('○ 初始化',a.device,'设备' if a.live else '模拟')
    with ExitStack() as stack:
        hz,channels,stream=stack.enter_context(source(a))
        f=stack.enter_context(open(a.out,'x',newline=''))
        writer=csv.writer(f);writer.writerow(['time',*channels,'label','marker'])
        if a.udp:sock=stack.enter_context(socket.socket(socket.AF_INET,socket.SOCK_DGRAM))
        chunk=[];count=0
        for t,x in stream:
            vals=list(map(float,x))
            check(len(vals)==len(channels) and all(map(math.isfinite,vals)),'无效信号')
            writer.writerow([t,*vals,'',''])
            if a.udp:
                packet=json.dumps(dict(time=float(t),hz=hz,channels=channels,uv=vals)).encode()
                sock.sendto(packet,('127.0.0.1',a.udp))
            count+=1;chunk.append(vals)
            if len(chunk)>=hz//4:
                f.flush()
                if sys.stdout.isatty():print('\033[2J\033[H',end='')
                print(f'● {a.device}  {"采集" if a.live else "模拟"}  {hz} Hz   {count} 点   {float(t):.2f} s   RMS (μV)')
                for name,xs in zip(channels,zip(*chunk)):
                    rms=math.sqrt(statistics.mean(x*x for x in xs))
                    print(f'{name:>8} {rms:8.2f}  '+('▰'*min(42,round(rms))))
                chunk.clear()
        check(count>=2*hz,'数据不足，已保留部分采集文件')
    print('○ 采集结束。回放命令 ./brain run --file',a.out,'--open')
