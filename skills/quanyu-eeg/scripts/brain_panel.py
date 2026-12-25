"""MCP UI, temporary observation handles and local self-report labels."""
import json,os,time
from pathlib import Path
import brain_journal as journal
import brain_reference as ref

URI='ui://quanyu/brain-check.html'
MIME='text/html;profile=mcp-app'
PANEL='show_brain_panel'
LABEL='label_brain_window'
GUIDE=('继续项目时先调用 resume_brain_project，待评分先补评，项目不明确先询问，不自动恢复授权。'
       '先查信号，区分虚拟演示和真机。信号异常、过期、撤销立即停止判断。不得凭脑电诊断、推测意愿或替用户标注。'
       '无设备可模拟。想看卡片用 show_brain_panel，想给两秒片段标注用 label_brain_window，按本人回答保存。'
       '导出、上传、部署和常驻监测逐次确认。默认本地免费，云端部署仅演练。')
TOOLS={PANEL:'采集两秒，展示信号质量和自评卡。无内嵌界面时请用文字转述并等本人选择。',
       LABEL:'无参数采集两秒并询问心情。已有片段时传 window_id 和 mood、intensity 或 skip=true。仅按本人选择操作。'}
FORM=dict(type='object',properties=dict(mood=dict(type='string',title='刚才的感受',enum=['开心','平静','难过','紧张']),
          intensity=dict(type='integer',title='强度（1 最弱，5 最强）',minimum=1,maximum=5)),required=['mood','intensity'])
journal.OPTIONAL[LABEL]=dict(**FORM['properties'],window_id=journal.ID,skip=dict(type='boolean'))
PROMPT='给刚才两秒的信号标注感受和强度？保存在本机，回答可能进入助手上下文。可取消。'
RISK={'export_raw_eeg','start_brain_monitor','deploy_personal_model','undeploy_personal_model','delete_personal_experiment',
      'forget_brain_observation','undo_experiment_round','train_personal_model','get_brain_history','get_brain_timeline',
      'generate_brain_report','set_reminder_policy','get_personal_pattern','get_feedback_history','get_brain_profile'}
READ={'resume_brain_project','get_brain_training','list_brain_skills','list_authorizations','get_monitor_status','get_signal_quality','get_brain_state','compare_brain_reference',
      'get_feedback_history','get_brain_history','get_brain_profile','get_brain_timeline','get_personal_pattern','get_data_provenance'}

def describe(k,v):
    schema=dict(type='object',properties={'error':{'type':'string'},'quanyu_ok':{'type':'boolean'}},required=['quanyu_ok'],additionalProperties=True)
    if k in (PANEL,LABEL,'get_signal_quality','get_brain_state'):
        schema['properties'].update(source=dict(type='string',enum=['demo','sdk']),quality=dict(type='string',enum=['pass','check']),
                                    demo=dict(type='boolean'),measured_at_unix=dict(type='integer'))
    item=dict(name=k,description=v,inputSchema=journal.schema(k),outputSchema=schema,
              annotations=dict(readOnlyHint=k in READ,destructiveHint=k in {'delete_personal_experiment','forget_brain_observation','undo_experiment_round','undeploy_personal_model'},openWorldHint=False))
    if k==PANEL:item['_meta']={'ui':{'resourceUri':URI},'ui/resourceUri':URI}
    return item

def content():
    return dict(uri=URI,mimeType=MIME,text=Path(__file__).with_name('brain_panel.html').read_text(),
                _meta={'ui':{'csp':{'connectDomains':[],'resourceDomains':[]}}})

def form():
    return dict(mode='form',message=PROMPT,requestedSchema=FORM)

def run(s,name,args):
    if not args:
        s.pending_label=None
        s.window=None  # A retry must not reuse a cached sample.
        result=s.call('get_brain_state')
        if 'error' in result:return result
        info={k:result[k] for k in ('source','demo','quality','measured_at_unix','channel_count','suspect_channels')}
        if result['quality']!='pass':return dict(info,decision='stop',message='信号不稳，本轮不标注。请检查佩戴后重试。')
        token=os.urandom(12).hex()
        s.pending_label=(token,time.monotonic()+90,result)
        return dict(info,window_id=token,expires_at_unix=int(time.time()+90),message='请在 90 秒内选择开心、平静、难过或紧张及强度 1–5，也可跳过。')
    pending=s.pending_label
    if not pending or args.get('window_id')!=pending[0] or time.monotonic()>=pending[1]:
        return dict(error='片段已过期或不属于当前连接，请重新采集。')
    if args.get('skip') is True:
        s.pending_label=None
        return dict(saved=False,source=s.mode,message='已跳过，未保存。')
    if set(args)!={'window_id','mood','intensity'} or not journal.valid(LABEL,args):
        return dict(error='请选择感受和 1–5 的强度。')
    if s.port and not s.consent('将本人选择的感受、强度和两秒频段摘要保存到本机？不保存原始波形。'):
        s.pending_label=None
        return dict(error='未授权保存。')
    with journal.locked(s.mode):
        if ref.generation()!=s.generation or time.monotonic()>=pending[1]:return dict(error='授权或片段已过期。')
        path=ref.root()/('labels-'+s.mode+'.json')
        rows=json.loads(path.read_text()) if path.exists() else []
        row={k:pending[2][k] for k in ('source','measured_at_unix','alpha_fraction','beta_fraction','method')}
        rows.append(dict(row,**args,labeled_at_unix=int(time.time())))
        ref.write(path,json.dumps(rows[-200:],ensure_ascii=False))
    s.pending_label=None
    return dict(source=s.mode,saved=True,message='本次自评已保存在本机。')

def interactive(session):
    data=session.call(PANEL,{})
    print('模拟演示' if not session.port else '真机自评',data.get('error',data.get('message')))
    if 'window_id' not in data:return
    token=data['window_id']
    try:
        while True:
            mood=input('刚才是什么感受？回车跳过：').strip()
            if not mood:
                args=dict(window_id=token,skip=True)
                break
            if mood not in FORM['properties']['mood']['enum']:
                print('可以选开心、平静、难过、紧张。')
                continue
            n=input('强度 1–5（1 最弱）：').strip()
            if n in ('1','2','3','4','5'):
                args=dict(window_id=token,mood=mood,intensity=int(n))
                break
            print('请重新选择感受，强度用数字 1 到 5。')
    except (KeyboardInterrupt,EOFError):
        args=dict(window_id=token,skip=True)
    out=session.call(LABEL,args)
    print(out.get('message',out.get('error')))
