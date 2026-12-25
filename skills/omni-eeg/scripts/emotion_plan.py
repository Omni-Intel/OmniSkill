"""Chinese simulation requests -> explicit, reviewable timelines."""
import re
import unicodedata
from emotion_archive import MUSMET,GAMER,CREDITS,LICENSE

# Deliberate test profiles, not psychological associations.
PROFILES={'平静':(10,10),'放松':(17,4),'开心':(7,15),'难过':(12,6),'紧张':(4,17),
          '愤怒':(5,19),'专注':(8,13),'走神':(13,9),'疲劳':(15,5),'清醒':(9,12)}
ALIASES={'快乐':'开心','高兴':'开心','喜悦':'开心','愉快':'开心','悲伤':'难过','伤心':'难过',
         '悲哀':'难过','生气':'愤怒','愤慨':'愤怒','平和':'平静','冷静':'平静','松弛':'放松',
         '疲倦':'疲劳',**{k:k for k in PROFILES}}
DIGITS='零一二三四五六七八九'
UNIT={'千':1000,'百':100,'十':10}


def number(m):
    s=m.group().replace('两','二').replace('〇','零')
    if not any(c in UNIT for c in s):
        return ''.join(str(DIGITS.index(c)) for c in s)
    total=0
    digit=None
    for c in s:
        if c in UNIT:
            total+=(digit or 1)*UNIT[c]
            digit=None
        else:
            digit=DIGITS.index(c)
    return str(total+(digit or 0))


def timeline(s):
    tokens=[]
    for m in re.finditer(r'(?P<num>\d+)个?(?P<unit>分钟|分|秒钟|秒)|'+'|'.join(ALIASES),s):
        if m['num']:
            tokens.append(int(m['num'])*(60 if m['unit'].startswith('分') else 1))
        else:
            tokens.append(ALIASES[m.group()])
    names=[t for t in tokens if isinstance(t,str)]
    times=[t for t in tokens if isinstance(t,int)]
    if not names or not times or not all(times):
        raise ValueError('请说明情绪和正整数时长，例如“开心 10 秒，然后难过 5 秒”')
    if len(times)==1:
        total=times[0]
        if re.search(r'各|每种|每段|分别持续',s):
            times*=len(names)
        elif total%len(names)==0:
            times=[total//len(names)]*len(names)
        else:
            raise ValueError('请分别给出每个阶段的整数秒数')
    else:
        if len(times)==len(names)+1:
            if tokens[0]==sum(times[1:]):
                tokens=tokens[1:]
                times=times[1:]
            elif tokens[-1]==sum(times[:-1]):
                tokens=tokens[:-1]
                times=times[:-1]
            else:
                raise ValueError('总时长与分段时长不符')
        if len(times)!=len(names) or tokens not in ([x for pair in zip(times,names) for x in pair],
                                                     [x for pair in zip(names,times) for x in pair]):
            raise ValueError('请按顺序写明每段时长，例如“平静10秒，开心20秒”')
    return list(zip(names,times))


def parse(text,level=None,dataset=None,seed=7,loop=False):
    s=unicodedata.normalize('NFKC',text).lower()
    s=re.sub(r'l([123])(?!\d)',r'l\1,',s)
    s=re.sub(r'\s+','',s)
    s=re.sub(r'[零〇一二两三四五六七八九十百千]+(?=个?(?:导|通道|路|赫兹|hz|秒|分))',number,s)
    if re.search(r'\d\.\d|[-负]\d|小时|毫秒|半分|不要|随机|眨眼|肌电|渐变|伪迹|恐惧|厌恶|惊讶|焦虑|害怕|兴奋|中性',s):
        raise ValueError('含未支持或含糊条件，请确认整数参数、分段情绪或单独处理干扰要求')
    def param(pattern,default):
        vals=re.findall(pattern,s)
        if len(set(vals))>1:
            raise ValueError('通道数或采样率不唯一')
        return int(vals[0]) if vals else default
    if re.search(r'l[0-9]',s) and re.search(r'l(?![123],)[0-9]',s):
        raise ValueError('请选择 L1、L2 或 L3')
    s=re.sub(r'(?:采样率|采样频率)(?:为|是|设为|[:=])?(\d+)(?![\d.]|hz|赫兹|次/秒)',r',\1hz',s)
    s=re.sub(r'通道数(?:为|是|设为|[:=])?(\d+)(?!\d|通道)',r',\1通道',s)
    sources={k for k in CREDITS if k.lower() in s}
    if dataset:sources.add(dataset)
    levels={'L'+v for v in re.findall(r'l([123])(?!\d)',s)}
    if level:levels.add(level)
    if sources or re.search('真实数据|真实脑电|真人|公开数据|真实回放',s):levels.add('L3')
    if '标签模拟' in s or '只要标签' in s:levels.add('L1')
    if '合成波形' in s:levels.add('L2')
    if not levels and '回放' in s and '模拟' not in s:levels.add('L3')
    if re.search(r'标签模拟|只要标签|合成波形|模拟数据',s) and 'L3' in levels:
        raise ValueError('真实回放与模拟数据请分别指定')
    if len(levels)>1 or len(sources)>1:
        raise ValueError('请选择一个等级和一个来源')
    level=next(iter(levels),'L2')
    dataset=next(iter(sources),'MUSMET') if level=='L3' else None
    n=param(r'(\d+)个?(?:导|通道|路)',1 if dataset=='GamER' else 8)
    hz=param(r'(\d+)(?:hz|赫兹|次/秒)',400 if dataset=='GamER' else 250)
    if not 1<=n<=64 or not 100<=hz<=1000 or n*hz>32000:
        raise ValueError('需要 1–64 通道、100–1000 Hz，每秒最多 32000 个数值')
    steps=timeline(s)
    total=sum(t for _,t in steps)
    if not 2<=total<=3600 or total*n*hz>12000000 or len(steps)>100:
        raise ValueError('需要总时长 2–3600 秒，最多 100 段、1200 万个通道样本')
    result=dict(level=level,channels=n,hz=hz,seconds=total,samples=total*hz,unit='uV',
                names=[f'CH{i+1}' for i in range(n)],segments=[],dataset=dataset,seed=seed)
    if dataset:
        mus=dataset=='MUSMET'
        maximum,native=(8,250) if mus else (1,400)
        if n>maximum:raise ValueError(f'{dataset} 只有 {maximum} 个脑电通道，不能补造通道')
        result.update(native_hz=native,native_channels=maximum,credit=CREDITS[dataset],license=LICENSE,
                      names=[f'EEG {i+1}' for i in range(n)] if mus else ['CH1'],
                      meaning='演奏表达条件，非自评' if mus else '心理学家结合自评与录像标注',
                      conversion='V1 BDF 24位线性换算，跳过前10秒，保留直流偏置' if mus else
                      'CH1，按 PLUX 标称 3 V、增益 40000 换算。按正负时间偏移交集截取整秒',
                      resampling='none' if native==hz else 'windowed sinc, per clip',
                      changes='截取前 N 导、裁剪、按请求顺序拼接，非连续实测')
    else:
        result.update(meaning='脚本标签，背景波形与标签独立' if level=='L1' else '人为定义的频点幅度，非情绪生理模型')
    cursor=0
    for label,seconds in steps:
        cap=seconds
        offset=0
        if dataset:
            catalog=MUSMET if mus else GAMER
            if label not in catalog:
                raise ValueError(f'{dataset} 没有“{label}”标注，可选 '+ '、'.join(catalog))
            cap=catalog[label][-1]
            offset=10 if mus else catalog[label][1]
            if seconds>cap and not loop:
                raise ValueError(f'{label} 仅有 {cap} 秒可选。请缩短或明确同意循环后使用 --loop')
        for i in range(0,seconds,cap):
            span=min(cap,seconds-i)
            segment=dict(label=label,start=cursor,seconds=span,repeat=i>0)
            if dataset:
                segment.update(source_start_sec=offset,original_label=catalog[label][0])
            elif level=='L2':
                segment['amplitude_10_20_uV']=PROFILES[label]
            result['segments'].append(segment)
            cursor+=span*hz
    if len(result['segments'])>200:
        raise ValueError('切换太频繁，请缩短回放')
    return result
