"""Read completed short OmniBCI BDF+C recordings. Never infer labels."""
import argparse
import json
from pathlib import Path
from signal_io import check, session, process, features, PRESETS


def read_bdf(path):
    path = Path(path)
    meta = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
    check(meta.get('status') == 'complete' and not meta.get('error'), '记录尚未正常结束')
    check(meta.get('files') == [path.name], '需要对应的单段 BDF 和同名 JSON')
    check(all(meta.get(k) == 0 for k in ('lost_samples','invalid_frames','gap_events')),
          '存在丢样、无效帧或质量信息缺失，请复查后补录')
    cfg = meta['config']
    with path.open('rb') as f:
        head = f.read(256)
        check(head.startswith(b'\xffBIOSEMI') and head[192:197] == b'BDF+C', '需要连续 OmniBCI BDF+')
        n, records = int(head[252:256]), int(head[236:244])
        check(3 <= n <= 66 and n == cfg['channel_count'] + 2 and int(head[184:192]) == 256*(n+1),
              '通道数量或文件头异常')
        check(float(head[244:252]) == 1 and records > 0, '需要每记录一秒并完成保存的文件')
        def fields(size):
            return [f.read(size).decode('ascii').strip() for _ in range(n)]
        labels = fields(16)
        fields(80)
        units = fields(8)
        check(labels[-2:] == ['Status','BDF Annotations'] and units[:-2] == ['uV']*(n-2),
              '未识别状态通道或微伏单位')
        low, high, dmin, dmax = [list(map(float,fields(8))) for _ in range(4)]
        fields(80)
        sizes = list(map(int,fields(8)))
        fields(32)
        hz = cfg['sample_rate_hz']
        check(100 <= hz <= 4096 and sizes[:-1] == [hz]*(n-1) and 0 < sizes[-1] <= 65536,
              '通道采样率不一致')
        count = meta['timeline_samples']
        check(count == meta['received_frames'] and 0 <= meta['padding_samples'] < hz
              and records*hz == count + meta['padding_samples'], '样本数量与记录不符')
        check(path.stat().st_size == f.tell()+records*3*sum(sizes), '文件长度异常')
        check(count*(n-2) <= 4000000, '记录过长，请分段分析')
        channels = [[] for _ in labels[:-2]]
        for _ in range(records):
            for i, size in enumerate(sizes):
                data = f.read(size*3)
                if i >= len(channels):
                    continue
                check(high[i]>low[i] and dmax[i]>dmin[i], '通道量程异常')
                scale = (high[i]-low[i])/(dmax[i]-dmin[i])
                for j in range(0,size*3,3):
                    if len(channels[i]) >= count:
                        break
                    v = int.from_bytes(data[j:j+3],'little',signed=True)
                    check(dmin[i] < v < dmax[i], '存在触及量程边界的样本，请检查削顶')
                    channels[i].append(low[i]+(v-dmin[i])*scale)
    for name, xs in zip(labels, channels):
        check(xs and max(xs)>min(xs), f'{name} 平线，先检查通道')
    source = '模拟回放' if cfg['transport']=='VIRTUAL_DEMO' or cfg.get('device_name')=='OmniBCI-DEMO' else '工作站回放'
    rows = [[j/hz,*values,'',''] for j,values in enumerate(zip(*channels))]
    return session(path.name,source,hz,labels[:-2],rows,{'padding_removed':meta['padding_samples']})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('file')
    parser.add_argument('--preset', choices=PRESETS)
    args = parser.parse_args()
    try:
        s = read_bdf(args.file)
        result = dict(source=s['source'],hz=s['hz'],channels=s['channels'],samples=len(s['t']),
                      seconds=len(s['t'])/s['hz'],**s['extra'],labels=False)
        if args.preset:
            blocks = features(process(s,args.preset))
            alpha = [b['bands'][2] for b in blocks]
            result.update(preset=args.preset, windows=len(blocks),alpha_range=[min(alpha),max(alpha)])
        print(json.dumps(result,ensure_ascii=False))
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError) as err:
        raise SystemExit('工作站记录未通过检查：'+str(err))
