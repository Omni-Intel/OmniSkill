"""One bounded subscription. Only this local host shows a desktop reminder."""
import argparse,subprocess,sys,time
import brain_lab as lab


def prompt(hint):
    script='''on run argv
    set answer to display dialog (item 1 of argv) with title "全域脑电 · 休息提醒" buttons {"继续工作","休息一下"} default button "继续工作" giving up after 8
    if gave up of answer then return "到时自动关闭"
    return button returned of answer
end run'''
    try:
        p=subprocess.run(['/usr/bin/osascript','-e',script,hint],capture_output=True,text=True,timeout=12)
        return p.stdout.strip() if p.returncode==0 else '桌面弹窗未显示，请查看终端提示。'
    except (OSError,subprocess.TimeoutExpired):
        return '桌面弹窗不可用，请查看终端提示。'


def main(session_type,argv):
    parser=argparse.ArgumentParser(description='一次休息提醒测试。没有自动续订。')
    src=parser.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',choices=['tired','focus','poor','unknown'])
    src.add_argument('--port')
    parser.add_argument('--seconds',type=int,choices=[6,20,60],default=6)
    parser.add_argument('--popup',action='store_true',help='在本机弹出一次询问，8 秒自动关闭')
    a=parser.parse_args(argv)
    session=session_type(a.port,a.demo)
    def call(name,args=None):
        result=session.call(name,args)
        if 'error' in result:
            sys.exit(result['error'])
        return result
    try:
        call(lab.SUB,dict(seconds=a.seconds,rest_check=True))
        started=time.monotonic()
        print('模拟测试，不读取本人脑电。' if a.demo else '正在检查信号变化，不能据此判断疲劳。',flush=True)
        print(f'本次最多 {a.seconds} 秒，按 Ctrl+C 可提前停止。',flush=True)
        while True:
            packet=call(lab.READ)
            for event in packet['events']:
                kind=event['event']
                if kind in ('poor_signal','disconnected'):
                    sys.exit('信号不可用，已停止。请检查佩戴、设备电源和连接。')
                if kind=='rest_check' and lab.fresh(session) and time.time()<event['expires_at_unix']:
                    call(lab.STOP)
                    print(f"第 {time.monotonic()-started:.2f} 秒 · {event['hint']}",flush=True)
                    if a.popup and lab.fresh(session):
                        print('弹窗结果 ·',prompt(event['hint']))
                    return
            if not packet['running']:
                print('本次未触发提醒。')
                return
            time.sleep(.1)
    except KeyboardInterrupt:
        print('已取消。')
    finally:
        session.reset()
        print('本次订阅已结束。')
