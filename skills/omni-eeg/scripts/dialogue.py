"""Small deterministic conversation prototype for the first EEG music task."""
import contextlib, io, json, math, re, shlex
from pathlib import Path
import cli

ROADMAP = """我们分五步把想法做成能用的应用。
第一步，想创意。给谁用，在什么时刻用？
第二步，设计互动。选脑电数据，决定应用怎么回应。
第三步，准备数据和环境。选设备、学佩戴、检查信号。模拟可跳过佩戴。
第四步，动手开发。做出第一版，亲自试一试。
第五步，测试交付。验证效果，交付本地应用。
"""

class Session:
    def __init__(self):
        self.step='start'
        self.local=False
        self.out=None
        self.file=None
        self.mode='basic'
        self.music=False
        self.demo_requested=False
        self.guided=False
        self.hold=False
        self.fit_device=None
        self.fit_index=0
        self.fit_task=None
        self.sound_attempts=0

    def say(self,step,message):
        self.step=step
        return message

    def intro(self,s):
        self.guided=True
        overview='' if '只告诉我一步' in s or '只展示一步' in s else ROADMAP
        return self.say('goal',overview+'现在只做第一步，想创意。比如，睡前听一首跟着脑电变化的曲子。你想试这个，还是有自己的点子？')

    def propose(self):
        self.music=True
        data='已选的本地文件' if self.file else '12 秒模拟脑电'
        return self.say('ready',f'用{data}做音乐播放器，α 波占比越高，节拍越慢。全程在本机运行。回复「开始生成」，或先问我如何处理信号。')

    def build(self,matrix=False,preview=False):
        args=['run','--title','节律花园','--models','ratio,strict','--preset',self.mode,'--test',str(cli.ROOT/'music_test.py')]
        if preview:args.extend(['--deploy','none'])
        if self.file:args.extend(['--file',str(self.file)])
        if matrix:args.append('--matrix')
        with contextlib.redirect_stdout(io.StringIO()):
            dest=cli.pipeline(cli.parser().parse_args(args))
        self.out=dest
        data=json.loads((dest/'app-data.json').read_text())
        bpms=[math.floor(120-65*w['bands'][2]+.5) for w in data['blocks']]
        if preview:
            return self.say('preview',f'第四步，动手开发。已生成{data["source"]}音乐预览。打开 {dest}/app.html，点「播放声音」，拖动进度条比较节拍（{min(bpms)}–{max(bpms)} BPM）。听到快慢变化了吗？')
        if matrix:
            rows=json.loads((dest/'benchmark.json').read_text())
            cases=json.loads((dest/'app-tests.json').read_text())
            return self.say('done',f'完成 {len(rows)} 组对比，{len(cases)} 条节拍范围检查通过。查看 {dest}/index.html 的「模型对比」。模拟分数不能用于选择真实硬件。')
        return self.say('done',f'已生成{data["source"]}音乐应用，{len(bpms)} 个片段，节拍范围 {min(bpms)}–{max(bpms)} BPM。打开 {dest}/app.html，点「播放声音」，拖动滑块比较不同片段。听到节奏变化了吗？')

    def preview_reply(self,s):
        def has(*words):return any(w in s for w in words)
        if has('别发布','不要发布','不发布','不交付','先别','暂停','等等','不满意','不太满意','别交付','别打包','不想发布'):
            self.hold=True
        if has('没声音','听不到','没有声音','不出声','没听到','没听见','没有听到','没声'):
            self.sound_attempts+=1
            if self.sound_attempts>1:
                return '第四步，先不发布。检查浏览器标签页是否静音，再看看音量和耳机输出。播放时进度条在动吗？'
            return '第四步，先点页面下方的「播放声音」。按钮变成「暂停」了吗？'
        if has('打不开','在哪','哪里','找不到','怎么打开'):
            return f'第四步，用浏览器打开 {self.out}/app.html，点「播放声音」。能看到按钮吗？'
        if has('不满意','不太满意','太快','太慢','调整','不好','没变化','没区别'):
            self.hold=True
            return '第四步，先不发布。你想调整节奏，还是听不出快慢变化？'
        if has('不上传','未上传','不要上传','只在本机','只在本地','别上传','不要联网','不联网') and not has('确认发布','测试交付','确认交付'):
            self.local=True
            return '第四步，预览只在本机，未上传。可以继续试听。'
        if has('先别','不要发布','不要交付','不发布','不交付','暂时不','等一下','等等','暂停','别发布','别交付','先不','不想','别做','不用发布','不用交付'):
            self.hold=True
            return '第四步，已暂停，未发布。可以继续试听，准备好后说「确认发布」。'
        if s in ('重新生成','再做一次','重试生成'):
            return self.make_preview()
        if s in ('听到了','现在听到了','听到了变化','有声音了','这次听到了','好了能听到了'):
            if self.hold:
                return '第四步，继续试听。要交付请说「确认发布」。'
        elif self.hold and s in ('满意了','听到了变化'):
            return '第四步，尚未发布。确定交付请说「确认发布」。'
        elif not re.fullmatch(r'(?:我听到变化了|听到了)?(?:我很满意|满意了)?(?:现在)?(?:请|帮我)?(?:测试并交付|测试交付|确认发布|确认交付)(?:本机版|只留在本机|只在本机|不要上传|不上传)?',s) and s not in ('本地发布','发布','测试交付','确认发布','没问题可以交付','可以交付','交付','满意了帮我交付','满意了','确认交付'):
            return '第四步，预览未发布。请先试听，满意后回复「确认发布」。'
        from release_check import verify
        try:
            count=verify(self.out)
            with contextlib.redirect_stdout(io.StringIO()):
                cli.deploy(self.out,'local')
        except (OSError,ValueError,KeyError,TypeError,IndexError) as e:
            self.hold=True
            return f'第五步，未发布，{e}。说「重新生成」可在新目录重做预览。'
        return self.say('done',f'第五步，测试交付。已验证 {count} 条测试。用浏览器打开 {self.out}/dist/index.html。未上传。之后还可以对比模型。')

    def make_preview(self):
        self.hold=False
        self.sound_attempts=0
        try:return self.build(preview=True)
        except (OSError,ValueError,ZeroDivisionError,IndexError,OverflowError) as e:
            self.file=None
            self.out=None
            return self.say('data',f'生成未完成，{e}。请换一份记录，或说「用模拟数据」。')

    def guide(self,t,s):
        def has(*words):return any(w in s for w in words)
        yes=s in ('好','好呀','好啊','好的','嗯','是','是的','没问题','可以','就它吧','就这个','就这样吧','行','继续','下一步','确认','那就按默认来吧','按默认来','开始','开始生成','开始做吧','生成','生成吧','开始做')
        if has('回到第一步','重新想','重新选创意','换个创意'):
            self.out=self.file=None
            self.music=False
            self.hold=False
            return self.say('goal','第一步，重新想创意。你想在什么时候用这个应用？')
        if self.step=='preview':
            if has('不要模拟','不用模拟','只要真机','换成真机','换成文件','改用模拟','换成模拟','换成本地记录','换成海浪','换成星空','不想做音乐','换灯光','换成灯光'):
                self.out=None
                self.step='data'
                self.hold=False
            else:return self.preview_reply(s)
        if has('先别','先不','不要执行','暂时不','等等','暂停','别生成','不要生成','只讲','别运行','不要运行','别动电脑','别安装','不安装'):
            self.hold=True
            return '已暂停，保留当前选择。不生成文件、不安装。'
        if self.hold:
            if s in ('继续','下一步','好','可以','恢复'):
                self.hold=False
                if self.step=='prepare':return '第三步，环境已就绪。准备好后说「开始生成」。'
                if self.step!='goal':return '已回到原来的选择。可以接着说你的想法。'
            elif s in ('开始生成','开始做吧','生成预览'):self.hold=False
            else:return '仍在暂停，没有执行。想恢复之前的步骤时说「继续」。'
        if has('不上传','别上传','不要上传','只在本机','只在本地','不同意联网','不联网'):
            self.local=True
            if not has('模拟','头环','文件','记录','音乐','节拍'):return '记住了，只在本机处理，未上传。'
        if has('上传','上线','分享到','发给'):
            return '当前向导仅支持本机应用，未上传。'
        if has('不要音乐','不想听音乐','别做音乐','不想做音乐','控制灯','灯光','灯泡','换成海浪','换成星空'):
            return self.say('custom','已停下音乐示例。这个本地向导只演示音乐。灯光或画面等创意可以交给编程助手。')
        if has('不要模拟','不用模拟','拒绝模拟','别用模拟','不要虚拟','不想用模拟','只用真机','只要真机','不要用模拟','不接受模拟','必须真机','不想模拟','不模拟','不想要模拟'):
            self.demo_requested=False
            self.file=None
            return self.say('hardware','不会用模拟替代。请告诉我设备型号和连接方式，尚未连接设备。')
        if has('真机','有头环','有设备','有硬件','蓝牙','openbci','cyton') and not has('没有设备','没有头环','没有硬件','改用模拟','换成模拟'):
            self.file=None
            self.demo_requested=False
            return self.say('hardware','请告诉我设备型号和连接方式。尚未连接设备。')
        if self.step=='hardware':
            if not has('改用模拟','换成模拟','同意模拟','改成模拟','还是用模拟','先用模拟','用模拟吧','可以模拟'):
                return '尚未连接设备。需要设备型号才能继续，未启用模拟。'
            self.step='data' if self.music else 'goal'
        if has('情绪','焦虑','读心','心情','放松','专注'):
            return '不能用这个示例判断你的真实心情或放松程度。它只能让节拍跟着信号变化。要继续试音乐吗？'
        demo=has('模拟','没设备','没有设备','没头环','没有头环','没有硬件','没硬件')
        if demo:self.demo_requested=True
        if self.step=='goal':
            if has('听不懂','不会编程','我不懂','不懂编程') and not has('音乐','睡前','节奏'):
                return '第一步，想创意。你只需要选一个想法，不用写代码。想做睡前音乐吗？'
            if yes or has('音乐','节拍','节奏','睡前','你决定','默认','不知道','没想好','你推荐','你来定') or demo:
                self.music=True
                return self.say('interaction','第二步，设计互动。可以先用模拟信号，让音乐节拍跟着信号变快或变慢。真机建议选覆盖后脑 O1/O2 的帽或头带，对比睁眼和闭眼的 α 节律。其他位置也能先测节拍联动。想试这个变化吗？')
            return '第一步，想创意。这个本地向导可以带你试做睡前音乐。想试试吗？'
        if self.step=='interaction':
            if has('能不能','可不可以','怎么用','要花钱','可以吗','能用吗','怎么办'):
                return '第二步，可以用模拟信号体验节拍变化，先不用连接设备。要试这个规则吗？'
            if has('没看懂','不明白','不懂','什么意思','听不懂','为什么','人话','什么是','是什么','怎么变'):
                return '第二步，想象一下跟着音乐拍手，有时快，有时慢。我们只改变节拍的快慢。要试一下吗？'
            if not (yes or demo or s in ('节拍','节奏','符合','就让节拍变快变慢吧','可以就让节拍变快变慢吧')) or has('不行','不要','不想','不确定','不符合'):
                return '第二步，当前本地示例支持改变节拍。要试一下这个规则吗？'
            self.step='data'
        if has('预处理','滤波','工频'):return None
        if has('不知道','怎么选','不懂','不明白','什么意思','怎么用') and self.step=='data':
            return '第三步，建议用模拟数据。电脑会生成一段示例信号，不能测到你的真实状态。用模拟数据吗？'
        record=has('csv','回放','txt','文件','已有记录','本地记录')
        if self.step=='prepare' and not (demo or record):
            if self.hold:return '已暂停。准备好后说「开始生成」。'
            if yes or s=='生成预览':return self.make_preview()
            return '第三步，尚未生成。回复「开始生成」制作本机预览。'
        if demo or s=='按默认来' or (yes and self.demo_requested and self.step=='data'):
            self.file=None
        elif self.step=='record' or record:
            path=Path(t.strip('"')).expanduser()
            if path.suffix.lower() not in ('.csv','.txt') or not path.is_file():
                return self.say('record','第三步，找不到可用的记录。请把 CSV 或 TXT 文件拖到这里填入路径，也可以说「改用模拟」。')
            self.file=path
            self.demo_requested=False
        else:
            return '第三步，建议先用模拟数据，不用连接设备。用模拟数据还是已有记录？'
        import env_plan
        plan=env_plan.plan(cli.parser().parse_args(['env','plan','--need','replay' if self.file else 'demo']))
        if plan['status']!='ready':return self.say('data','第三步，环境未就绪。'+' '.join(plan['blocked']))
        source='本地记录' if self.file else '模拟数据'
        return self.say('prepare',f'第三步，{source}所需环境已就绪。要开始生成本机预览吗？')

    def fit_reply(self,s):
        pair,data,trial={
            'valence':('左右额区 F3/F4','把看图时的逐路脑电、图片编号和起止时间与看完后的本人自评配对。不能凭额区强弱判断情绪。','测图片和标注对时，用手动标签试浇水和刮风'),
            'motor':('中央区 C3/C4','记录左右手想象与休息时的脑电及提示时间，比较节律变化。','测提示对时和左右转向'),
            'alpha':('枕区 O1/O2','记录睁眼和闭眼两段脑电，比较 α 节律。','测信号与节拍联动')
        }[self.fit_task]
        link=f"佩戴图见 {cli.ROOT/'fit.html'}#{self.fit_task}"
        if self.fit_task=='alpha' and '模拟' in s and s.startswith(('改用','用','试试')):
            self.fit_task=None
            self.step='data'
            return self.guide(s,s)
        if '暂停' in s or '先别' in s:return '已暂停，没有操作设备。'
        if '电极帽' in s or '10-20' in s:
            self.fit_device='cap'
            self.fit_index=0
        elif 'fp1' in s or '前额头带' in s:
            self.fit_device='fixed'
            self.fit_index=0
        elif '散装' in s or '换设备了' in s:
            self.fit_device=None
            return self.say('fit','先核对厂商定位图和接线表，不凭示意图估距离。'+link)
        elif self.fit_device and s in ('继续','下一步','找到了','戴好了','好了','已确认','好'):
            self.fit_index=min(3,self.fit_index+1)
        if self.fit_device:
            steps={
                'cap':['按说明书找出电极帽朝向鼻尖的前端。','按厂家说明核对头顶 Cz 的位置。','按印字核对实际通道与左右，缺少推荐位置也可继续。'],
                'fixed':['固定头带按原厂方向戴，不要挪动来代替推荐位置。','按说明书调整松紧，确认前额接触舒适。','按印字记录实际位置，标记眨眼、皱眉等干扰。']
            }[self.fit_device]
            steps.append('用厂商工具检查接触质量。本地向导未启动采集。')
            msg=steps[self.fit_index]+f'推荐{pair}，现有配置可先{trial}，结果仅适用于当前配置。'
        else:
            msg=f'{data}推荐覆盖{pair}的电极帽。现有设备也能先{trial}。你手上是头带、电极帽还是散装电极？'
        return self.say('fit',msg+' '+link)

    def reply(self,text):
        t=text.strip()
        s=re.sub(r'[，。？！、,.!？?\s]','',t.lower())
        has=lambda *xs:any(x in s for x in xs)
        if self.step=='exit':return '会话已结束。'
        if s in ('停','退出','停止','取消','先不做了','算了','q','exit'):
            return self.say('exit','已结束，已有文件保留在本机。')
        if has('不要上传','不上传','别上传','仅本地','只在本地','不出本机','不联网','不许上传','不能上传'):
            self.local=True
        if self.step in ('start','goal','fit','interaction','data','hardware'):
            if has('浇花','心花','浇水','浇灌') and has('开心','难过','情绪','正面','负面'):
                self.fit_task='valence'
                self.fit_index=0
            elif has('左右手想象','运动想象','想象左手','想象右手'):
                self.fit_task='motor'
                self.fit_index=0
            elif has('怎么戴','怎么佩戴','电极位置','fp1') and self.music:
                self.fit_task='alpha'
            elif self.step=='fit' and has('回到第一步','睡前音乐','重新想创意'):
                self.fit_task=None
                return self.intro(s)
            if self.fit_task:
                return self.fit_reply(s)
        if self.guided and self.step in ('goal','interaction','data','record','prepare','preview','hardware'):
            answer=self.guide(t,s)
            if answer is not None:return answer
        if self.step=='done' and self.out and has('找不到','在哪','怎么打开','打不开'):
            if not (self.out/'dist/index.html').is_file():
                return '找不到本地交付页，原预览可能仍在。请先确认文件是否移走。'
            return f'请用浏览器打开 {self.out}/dist/index.html。'
        if has('不要生成','别生成','先别做','不要执行','先不生成','先别运行','只讲','先别生成','暂时不要','别运行','先不跑','不要运行'):
            return self.say('explain','先只讲步骤，不生成文件。第一步，确定希望脑电改变什么，例如音乐速度。你想改变什么？')
        if has('没声音','听不到','没有声音','不出声'):
            return '先打开 app.html，点击「播放声音」，再检查浏览器标签是否静音。滑动进度条时 BPM 数字会变吗？'
        if has('报错','连不上','连接失败','找不到设备','没装','打不开','没有安装'):
            return self.say('source','先保留当前进度。若是官方 GUI，运行 ./brain gui doctor 检查依赖。要先用模拟数据继续吗？')
        if has('区块链','不是脑电','不做脑电'):
            return self.say('clarify','我先停下脑电流程。你说的「脑链」具体指哪种应用？')
        if has('脑链','脑店','脑点') and not has('脑电','eeg'):
            self.music=has('音乐','节奏')
            return self.say('clarify','你说的「脑链」是指脑电（EEG）应用吗？确认后我再继续。')
        if self.step=='start' and has('脑电','eeg') and has('别动电脑','只咨询','只想了解','不操作'):
            return ROADMAP+'可以先从生活里的一个场景开始，不会检查电脑或生成文件。'
        if self.step=='start' and has('脑电','脑机','eeg') and has('开发','做个','做一个','从零','带我') and not has('音乐','灯光','真机','回放','csv','设备型号','openbci','情绪','不要模拟','不用模拟','拒绝模拟'):
            self.demo_requested=has('模拟','没头环','没有头环','没设备','没有设备','没有硬件')
            return self.intro(s)
        if has('情绪','焦虑','抑郁','读心','心情','放松','专注'):
            return self.say('scope','当前示例只能让信号控制节拍。α 波占比不能直接证明情绪或放松程度。要先体验音乐联动，还是了解如何采集自评标签？')
        if has('标签','怎么采集','微调','训练','不满意'):
            return self.say('training','先给每段任务记录时间和本人自评，按人或场次留出独立测试数据。./brain guide 可查看标注格式。你已有带标签的 CSV 吗？')
        if has('发布','部署','上线','发给朋友','发给同事','分享','上传到云'):
            if has('云','上线') and self.local:return '你要求数据留在本机，未上传。云端目前仅支持模拟回执。'
            if not self.out:return '还没生成应用。云端只提供模拟回执。想先做一个本地音乐示例吗？'
            return f'可用本地发布文件 {self.out}/dist/index.html。含特征和预测标签，分享前请检查授权。没有上传，云端暂不提供真实网址。'
        if has('批量','对比模型','模型对比','几个模型','换个模型','比较模型','不同设备','多种设备'):
            if not self.out:return '先准备一份输入。你要用模拟数据还是本地 CSV？'
            return self.say('matrix','可以在本机比较两种规则和多种模拟设备。只检验流程与节拍范围。回复「开始对比」执行。')
        if self.step=='matrix' and s in ('开始对比','确认','开始','好','可以','继续'):
            try:return self.build(True)
            except (OSError,ValueError,ZeroDivisionError) as e:
                return self.say('done',f'对比未完成，{e}。原应用保留。')
        if has('怎么处理','滤波','预处理','怎么选','区别','为什么','什么是α','什么意思'):
            if has('不滤波','不要滤波','不做预处理','原始'):self.mode='raw'
            elif has('60hz','60赫兹'):self.mode='us'
            elif has('平均参考'):self.mode='clean'
            elif has('默认'):self.mode='basic'
            explanation={'basic':'默认保留 1–40 Hz，抑制 50 Hz 工频干扰','raw':'保留原始数据，不滤波','clean':'使用平均参考，至少需要两个通道','us':'使用 60 Hz 陷波'}[self.mode]
            return explanation+'。每两秒计算一次 α 波功率占比。'+('准备好后回复「开始生成」。' if self.step in ('ready','prepare') else '想试音乐示例吗？')
        if has('不要音乐','不想听音乐','别做音乐','不想做音乐','控制灯','灯光','灯泡'):
            return self.say('custom','已停下音乐示例。当前向导不能直接生成灯光控制应用。你希望灯光随频带功率改变亮度还是颜色？可将这个目标交给编程助手。')
        if has('不要模拟','不用模拟','拒绝模拟','别用模拟','不要虚拟','不想用模拟','只用真机','只要真机','不要用模拟'):
            self.file=None
            return self.say('hardware','不使用模拟数据。请告诉我设备型号和连接方式，或提供真实记录文件。尚未连接设备。')
        if self.step=='hardware' and s in ('继续','好','是的','下一步','可以','开始','开始生成'):
            return '需要先确认设备型号。请提供型号与连接方式，或用 ./brain gui doctor 检查 GUI 环境。'
        if self.step=='custom' and s in ('继续','下一步','开始','可以','好'):
            return '本入口只支持音乐示例。请说明自定义应用的输入和输出，我不会自动创建音乐项目。'
        if has('没有设备','没设备','没硬件','没有硬件','没有脑电仪','模拟','虚拟','没买','不用硬件','不接设备','没头环','没有头环'):
            self.file=None
            return self.propose()
        if has('openbci','cyton','真机','有设备','有头环','有硬件','蓝牙','连接设备','接设备','全域sdk') and not has('csv','.txt','文件'):
            self.file=None
            return self.say('hardware','先确认设备型号和连接方式。官方 GUI 可用 ./brain gui doctor 排查，全域 SDK 需厂商适配。尚未连接设备。想使用哪款设备，或改用模拟数据？')
        if has('csv','.txt','文件','历史数据','回放','本地数据') or self.step=='file':
            path=Path(t.strip('"\'')).expanduser()
            if path.suffix.lower() not in ('.csv','.txt') or not path.is_file():
                return self.say('file','请单独输入已有 CSV 或 OpenBCI TXT 的路径。文件找不到时，可以说「改用模拟数据」。')
            self.file=path
            return self.propose()
        if self.step=='ready' and s in ('开始生成','生成','开始','好','可以','确认','下一步','继续','按默认来','直接做','执行'):
            try:return self.build()
            except (OSError,ValueError,ZeroDivisionError) as e:
                self.file=None
                return self.say('file',f'生成未完成，{e}。请换一份有效文件，或说「改用模拟数据」。')
        if self.step=='done' and has('听到','成功','好了','下一步','继续','变了'):
            return '接下来可以「对比模型」或「本地发布」。想先做哪一项？'
        if self.step=='explain' and s in ('继续','下一步','好','可以'):
            return '下一步，确定输入来源。没有设备可以用模拟数据，已有记录可以用 CSV。你的目标是哪一种？'
        if has('音乐','节奏','播放器','默认','你决定','你推荐','不会选','不知道','没想好','都行','随便','你来定','先体验'):
            return self.propose()
        if self.step=='source' and s in ('好','是','可以','继续','行'):return self.propose()
        if self.step=='clarify' and s in ('是','是的','对','对的','嗯','没错') and self.music:return self.propose()
        if has('脑电','eeg','脑机','小白','一步一步','入门','新手','从零') or (self.step=='clarify' and s in ('是','是的','对','对的','嗯','没错')):
            return self.intro(s)
        if self.local and has('本地','上传','联网'):return '已记住，只在本机处理。可以继续选择数据来源或说「模拟」。'
        if self.step=='ready':return '我还没有执行。回复「开始生成」才会创建本地应用，也可以说「退出」。'
        return '我还没理解你的目标。这个测试向导能演示脑电音乐、文件回放和模型对比。你希望应用做什么？'

def run(prompt):
    session=Session()
    print('全域 CLI · 本地规则对话测试版，输入退出结束')
    while True:
        try:text=prompt or input('你 › ')
        except EOFError:return
        prompt=None
        print('向导 ›',session.reply(text))
        if session.step=='exit':return
