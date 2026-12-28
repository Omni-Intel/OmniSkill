import argparse,sys,os,hashlib,secrets,time,json,base64,subprocess
from pathlib import Path
import runtime_apps as a,recipe as r
def main(argv):
    if argv[:1]==['journey']:return journey(argv[1:])
    cmd=argparse.ArgumentParser(prog='brain platform pilot')
    sub=cmd.add_subparsers(dest='action',required=True)
    for op in ('create','revise','publish','status','login'):
        item=sub.add_parser(op)
        if op not in ('status','login'):item.add_argument('path',type=Path,nargs='+' if op=='publish' else None)
        if op=='create':
            for k in ('id','name','author'):item.add_argument('--'+k,required=True)
        if op in ('create','revise'):
            item.add_argument('--style',choices=['aurora','sunset','ocean'],default='aurora')
            item.add_argument('--points',required=True)
            item.add_argument('--version',default='1.0.0',required=op=='revise')
        else:item.add_argument('--email',help=argparse.SUPPRESS)
        if op=='publish':
            item.add_argument('--channel',choices=['beta','public'],required=True,help='beta 开放内测和 public 均面向所有访客')
            item.add_argument('--confirm-rights',action='store_true',required=True)
            item.add_argument('--confirm-open-beta',action='store_true',help='确认开放内测上架后所有访客可见')
    x=cmd.parse_args(argv)
    if x.action=='publish' and x.channel=='beta' and not x.confirm_open_beta:
        cmd.error('开放内测对所有访客可见。取得公开授权后添加 --confirm-open-beta')
    if x.action in ('create','revise'):
        import contextlib,io
        if x.action=='create':
            with contextlib.redirect_stdout(io.StringIO()):a.main(['create',str(x.path),'--id',x.id,'--name',x.name,'--author',x.author,'--kind','trigger'])
        points=[int(k) for k in x.points.split(',')]
        r.configure(x.path,x.version,x.style,points)
        r.verify(a.pack(x.path))
        print('声明式应用已生成',x.version)
        return
    return online(x.action,x.path if x.action=='publish' else None,getattr(x,'channel',None))

def journey(args):
    if len(args)!=1:sys.exit('请指定新的工程目录或上次创建的目录')
    path=Path(args[0])
    if not path.exists():
        main(['create',str(path),'--id','lab.star.a'+secrets.token_hex(6),'--name',input('作品名：'),
              '--author',input('公开署名：'),'--points',input('格点（回车采用 0,6,12,18,24）：') or '0,6,12,18,24'])
    a.main(['check',str(path)])
    data=a.pack(path)
    board=r.verify(data)
    info=a.check(data)
    target=path.parent/(path.name+'-'+info['version']+'.omniapp')
    if not target.exists():a.main(['pack',str(path),'--out',str(target)])
    a.main(['check',str(target)])
    if a.read(target)!=data:sys.exit('同版包已变更，请提升版本号再运行')
    print(info['name'],info['author'],info['version'],board['style'],'本地路径预览 · 桌面使用触发事件，真机未测')
    for i in range(0,25,5):
        print(' '.join('%2d'%(board['points'].index(n)+1) if n in board['points'] else ' ·' for n in range(i,i+5)))
    channel=input('确认拥有发布权后输入 public 公开或 beta 开放内测（两者上架后均对所有访客可见），回车仅保存：').strip()
    if channel not in ('beta','public'):return
    return online('publish',target,channel,data)

def online(action,path,channel,expected=None):
    import transport
    from transport import call
    batch=[]
    if action=='publish':
        paths=path if isinstance(path,list) else [path]
        if not 1<=len(paths)<=8:sys.exit('每批 1–8 款')
        for item in paths:
            raw=a.read(item)
            if expected is not None and raw!=expected:sys.exit('预览后文件变化，请重新确认')
            r.verify(raw)
            info=a.check(raw)
            if any(m['id']==info['id'] for _,m in batch):sys.exit('同批每款仅一个版本')
            batch.append((raw,info))
            print(info['id'],info['version'],info['digest'],channel)
    verifier=secrets.token_urlsafe(32)
    def request(sid,op,csrf='',**fields):
        res=call(sid,dict(op=op,**fields),csrf)
        if op=='pair' and res['status']==400:
            sys.exit('官网拒绝 Skill 配对（HTTP 400），尚未上传。请检查服务版本和权限：'+transport.server+'/store')
        if res['status']!=200:sys.exit(res['data']['error'])
        return res
    pair=request('','pair',challenge=hashlib.sha256(verifier.encode()).hexdigest())['data']
    import webbrowser
    pin=pair['pin']
    if not os.environ.get('OMNI_QA_CA') and transport.server==transport.DEFAULT:
        webbrowser.open(transport.server+'/store#connect/skill/'+pair['requestId'])
    print('核对官网标识',pair['requestId'][:8],'并确认。若未打开，请手动授权。')
    if sys.stdout.isatty() or os.getenv('OMNI_QA_CA'):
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
        if action=='publish':
            if channel=='beta' and view.get('openBeta') is not True:
                sys.exit('官网尚不支持开放内测，未上传。')
            for raw,info in batch:
                def matches(v):
                    return next((b for b in v['builds'] if (b['app'],b['version'],b['digest'])==(info['id'],info['version'],info['digest'])),None)
                if not matches(view):
                    try:
                        request(sid,'upload',csrf,app=info['id'],digest=info['digest'],package=base64.b64encode(raw).decode(),confirm=True,confirmPublic=True,**r.metadata(info,channel))
                    except OSError:print('提交未确认，正在回读')
                view=request(sid,'view')['data']
                row=matches(view)
                if not row:sys.exit('未发现回执，网络恢复后用同一工程重试')
                print(json.dumps({k:row[k] for k in ('app','version','digest','channels','state','report')},ensure_ascii=False))
                if channel not in row['channels'] or (channel=='beta' and not row.get('openBeta')):
                    print('待处理，尚未在所选范围上架。请查看审核意见。')
                    continue
                print(info['name'],'已上架',channel)
                if channel in ('public','beta'):
                    key='/'.join((info['id'],info['version'],info['digest']))
                    print(transport.server+'/store#play/'+key,'omniwave://play/'+key)
        elif action=='login':print('官网登录授权已验证，本次会话即将退出。')
        else:print(json.dumps([{k:b[k] for k in ('app','id','version','digest','channels','state','report')} for b in view['builds']],ensure_ascii=False))
    finally:
        if csrf:
            try:call(sid,dict(op='logout'),csrf)
            except OSError:print('请在官网撤销全部会话')
