import argparse,hashlib,json,re,secrets,sys,time
from pathlib import Path
import app_v3, v3_project


def main(argv):
    cmd=argparse.ArgumentParser(prog='brain platform pilot',allow_abbrev=False)
    sub=cmd.add_subparsers(dest='action',required=True)
    for op in ('publish','status','login'):
        item=sub.add_parser(op,allow_abbrev=False)
        item.add_argument('--email',help=argparse.SUPPRESS)
        if op=='status':
            item.add_argument('--v3-upload',help='按上传编号查询自己的 v3 内测投稿')
        if op=='publish':
            item.add_argument('path',type=Path)
            item.add_argument('--channel',choices=['beta'],required=True,help='仅登录桌面内测')
            item.add_argument('--confirm-v3-beta',action='store_true',required=True,help='确认上架后登录的桌面内测用户可见')
            item.add_argument('--confirm-rights',action='store_true',required=True)
    x=cmd.parse_args(argv)
    if x.action=='status' and x.v3_upload is not None and not re.fullmatch('[0-9a-f]{32}',x.v3_upload):
        cmd.error('上传编号格式不符')
    try:
        return online(x.action,getattr(x,'path',None),upload=getattr(x,'v3_upload',None))
    except (OSError,ValueError) as exc:
        cmd.error(str(exc))


def online(action,path,*,upload=None):
    import transport
    from transport import call
    if action=='publish':
        if path.suffix!='.omniapp' or not v3_project.is_v3(path):
            raise ValueError('请指定一个已验过的 v3 原包。')
        info=app_v3.verify(path)
        info['digest']=app_v3.sha256(path)
        print(info['id'],info['version'],info['digest'],'beta')
    verifier=secrets.token_urlsafe(32)
    def request(sid,op,csrf='',**fields):
        for attempt in range(5):
            res=call(sid,dict(op=op,**fields),csrf)
            if res['status']!=429 or not op.startswith('uploadV3') or attempt==4:
                break
            delay=res.get('retryAfter','')
            seconds=int(delay) if delay.isdecimal() and len(delay)<=3 else 2**attempt
            if seconds>60:
                sys.exit('当前请求受限，请稍后用原包续传。')
            time.sleep(max(1,seconds))
        if op=='pair' and res['status']==400:
            sys.exit('官网拒绝 Skill 配对（HTTP 400），尚未上传。请检查服务版本和权限：'+transport.server+'/store')
        if res['status']!=200:sys.exit(res['data']['error'])
        return res
    pair=request('','pair',challenge=hashlib.sha256(verifier.encode()).hexdigest())['data']
    import webbrowser
    pin=pair['pin']
    if transport.server==transport.DEFAULT:
        webbrowser.open(transport.server+'/store#connect/skill/'+pair['requestId'])
    print('核对官网标识',pair['requestId'][:8],'并确认。若未打开，请手动授权。')
    if sys.stdout.isatty():
        print('打开',transport.server+'/store#device','授权码',pin,'（3 分钟，仅自己输入，不要分享）',flush=True)
    else:print('请在本机浏览器完成授权。未打开请在交互终端重试。',flush=True)
    for i in range(60):
        time.sleep(3)
        sid=request('','exchange',verifier=verifier)['session']
        if sid:break
    else:sys.exit('授权超时，请重新运行')
    csrf=''
    try:
        user=request(sid,'identity')['data']['user']
        if not user:sys.exit('授权已失效，请重新登录')
        csrf=user['csrf']
        view=request(sid,'view')['data']
        if view['user']!=user:sys.exit('账号状态已改变，请重新授权')
        if action=='status' and upload:
            result=request(sid,'uploadV3Status',csrf,upload=upload)['data']
            fields=('upload','offset','expires','app','version','digest','build','state','channels')
            print(json.dumps({k:result[k] for k in fields if k in result},ensure_ascii=False))
        elif action=='publish':
            v3_project.upload(request,sid,csrf,path,info)
        elif action=='login':print('官网登录授权已验证，本次会话即将退出。')
        else:print(json.dumps([{k:b[k] for k in ('app','id','version','digest','channels','state','report')} for b in view['builds']],ensure_ascii=False))
    finally:
        if csrf:
            try:call(sid,dict(op='logout'),csrf)
            except OSError:print('请在官网撤销全部会话')
