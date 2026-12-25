"""Read-only inventory of local viewing trials. No recording values in reports."""
import argparse
import csv
import json
import math
from pathlib import Path


def inspect_trial(folder):
    meta = folder / 'rating.json'
    eeg = folder / 'eeg.csv'
    if meta.is_symlink() or eeg.is_symlink():
        raise ValueError
    r = json.loads(meta.read_text(encoding='utf-8'))
    if r.get('source') != 'OmniBCI-8CH' or r.get('label') not in ('positive','negative'):
        return None
    hz = r['hz']
    if (hz not in (250,500,1000) or r['trial'] != folder.name or
            not isinstance(r['image'],str) or not r['image'].strip() or r['units'] != 'uV'):
        raise ValueError
    channels = ['CH'+str(i) for i in range(1,9)]
    changed = set()
    count = 0
    with eeg.open(encoding='utf-8',newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ['time',*channels,'label','marker']:
            raise ValueError
        for i,row in enumerate(reader):
            if (i >= 4*hz or None in row or row['label'] != r['label'] or
                    row['marker'] != (folder.name if i==0 else '') or
                    not math.isclose(float(row['time']),i/hz,abs_tol=1e-8)):
                raise ValueError
            samples = [float(row[k]) for k in channels]
            if not all(map(math.isfinite,samples)):
                raise ValueError
            if not i:
                first = samples
            changed.update(j for j in range(8) if samples[j]!=first[j])
            count += 1
    if count != 4*hz or len(changed)!=8:
        raise ValueError
    return r['label'],r['image'],hz


def inventory(root):
    if not root.is_dir():
        raise ValueError('找不到场次目录，请核对保存位置。')
    counts = dict(positive=0,negative=0,notes=0,excluded=0,invalid=0)
    images,rates = set(),set()
    notes = root if root.name=='补记' else root/'补记'
    if notes.is_dir() and not notes.is_symlink():
        counts['notes']=sum(p.is_file() and not p.is_symlink() for p in notes.glob('*.json'))
    for folder in root.iterdir():
        if folder.is_symlink() or not folder.is_dir() or folder==notes:
            continue
        if not any((folder/f).exists() for f in ('rating.json','eeg.csv')):
            continue
        try:
            result=inspect_trial(folder)
        except (ValueError,KeyError,AttributeError,TypeError,OSError,csv.Error):
            counts['invalid']+=1
            continue
        if not result:
            counts['excluded']+=1
            continue
        label,image,hz=result
        counts[label]+=1
        images.add(image)
        rates.add(hz)
    return counts,images,rates


def report(train,validation=None):
    groups=[inventory(train)]
    if validation is not None:
        groups.append(inventory(validation))
    lines=[]
    issues=[]
    for name,(c,_,_) in zip(('训练','验证'),groups):
        lines.append(name+'候选记录  正面 {positive}，负面 {negative}，补记文件 {notes}，非目标标签或来源 {excluded}，格式、配对或波形异常 {invalid}。'.format(**c))
        if c['invalid']:
            issues.append(name+'记录有异常，请先核对原始文件和电极接触。')
        missing=[label for key,label in [('positive','正面'),('negative','负面')] if not c[key]]
        if missing:
            issues.append(name+'缺少'+'、'.join(missing)+'同步自评。先试一次看图同步记录，按真实感受选择。')
    if validation is None:
        issues.append('还需要另一次采集，用新图片做独立验证。')
    elif train.samefile(validation) or groups[0][1]&groups[1][1]:
        issues.append('目录相同或图片编号有重叠，请用独立场次和新图片。')
    if len(set.union(*(g[2] for g in groups)))>1:
        issues.append('采样率不同，请先核对采集配置。')
    lines.append(issues[0] if issues else '两组均有两类候选。请再核对场次独立性、图片内容、通道布局与信号质量。')
    lines.append('仅检查文件，不判断样本是否充足或模型是否有效。')
    return '\n'.join(lines)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('train',type=Path)
    parser.add_argument('validation',type=Path,nargs='?')
    args=parser.parse_args()
    try:
        print(report(args.train,args.validation))
    except (ValueError,OSError):
        parser.error('无法读取场次目录，请核对位置和权限。')
