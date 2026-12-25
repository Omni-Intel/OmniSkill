"""Read only selected EEG members from two pinned CC BY 4.0 Zenodo archives."""
import csv
import hashlib
import io
import json
import math
import urllib.request
import zlib
from functools import lru_cache

# Compressed member offset, compressed length and SHA256 of the original member.
MUSMET={
 '开心':('Happy',1028793351,1059498,'185ce69275da1040d18bef55536fe8996250caf9ba4af48780bd1ede6a65bfbb',212),
 '难过':('sad',844595942,962227,'a4f913b84a1c4a46268f7df3cfedebd88f2874a8baf46a643980780d5c360fae',196),
 '放松':('Relaxed',1030524075,614600,'73d85e4cb68f6554a31dea6f87acd60f65860575eeaa960dd2a6ff67e9acddeb',168),
 '愤怒':('Anger',1110180920,906477,'82e5d74fadab0a286ddead3542c61545364e109fadd13ae1408bd19f9a6c75c0',182)
}
# Keep only whole seconds common to either possible sign of video offset.
GAMER={'开心':('Happy',854,12),'难过':('Sad',1424,17),'愤怒':('Angry',632,16)}
CREDITS={
 'MUSMET':'R. Ortner & Guger Technologies (Austria), MUSMET - Multimodal dataset in VR, https://doi.org/10.5281/zenodo.18642655',
 'GamER':'A. Papadopoulos et al., GamER, https://doi.org/10.5281/zenodo.8191877'}
LICENSE='https://creativecommons.org/licenses/by/4.0/'


def fetch(record,name,sha,offset=None,length=None):
    url=f'https://zenodo.org/api/records/{record}/files/{name}/content'
    req=urllib.request.Request(url)
    if offset is not None:
        req.add_header('Range',f'bytes={offset}-{offset+length-1}')
    with urllib.request.urlopen(req,timeout=90) as res:
        if offset is not None and (res.status!=206 or not res.headers.get('Content-Range','').startswith(f'bytes {offset}-{offset+length-1}/')):
            raise ValueError('数据源未返回指定范围，已停止。请检查 Zenodo 连接')
        data=res.read((length or 30000)+1)
    if offset is not None:
        if len(data)!=length:
            raise ValueError('数据下载不完整')
        dec=zlib.decompressobj(-15)
        data=dec.decompress(data,30000000)
        if not dec.eof:
            raise ValueError('公开数据成员不完整')
    if hashlib.sha256(data).hexdigest()!=sha:
        raise ValueError('公开数据版本或摘要不符，禁止回放')
    return data


def musmet(label,n):
    tag,pos,size,sha,seconds=MUSMET[label]
    buf=fetch(18642655,'VR%20MUSMET%20recording%20'+tag+'.zip',sha,pos,size)
    # Pinned BDF: 9 x signed int24 per 4ms, last is a trigger. Skip 10s settling.
    if (buf[:8]!=b'\xffBIOSEMI' or int(buf[184:192])!=2560 or float(buf[244:252])!=.004
            or int(buf[252:256])!=9 or len(buf)!=2560+27*int(buf[236:244])):
        raise ValueError('BDF 头不符合预期')
    data=[]
    for i in range(2500,2500+seconds*250):
        start=2560+i*27
        data.append([(int.from_bytes(buf[j:j+3],'little',signed=True)+.5)*1500000/16777215
                     for j in range(start,start+3*n,3)])
    return data


def gamer(labels):
    annotations=fetch(8191877,'emotion_annotation.csv','4b924de31456ea37396294f278773c6e37649e7f1a4ac28d7abc8eb0ccf40ca8')
    offsets=fetch(8191877,'video_offsets.csv','1def91cd1d49ba28d2b10932804305432734a85e58193ec38dc6a5ed5677786e')
    delta=abs(float(dict(csv.reader(io.StringIO(offsets.decode()),delimiter=';'))['8']))
    def secs(ts):
        m,s=map(int,ts.split(':'))
        return 60*m+s
    ranges=set()
    for row in csv.DictReader(io.StringIO(annotations.decode())):
        if row['SUB_ID']=='8':
            a,b=map(secs,row['INTERVAL'].split('-'))
            ranges.add((row['EMOTION'],math.ceil(a+delta),math.floor(b-delta)))
    for label in labels:
        tag,start,count=GAMER[label]
        if (tag,start,start+count) not in ranges:
            raise ValueError('标注区间与偏移量不一致')
    buf=fetch(8191877,'data.zip','4ac9c293ee25587dc73676a76c41e506376f6bb1cd74ceee2bfef64ab9572432',420089931,9454305)
    f=io.BytesIO(buf)
    next(f)
    meta=next(iter(json.loads(next(f)[2:]).values()))
    if (meta['sensor'][0]!='EEG' or meta['column'][2]!='CH1' or meta['resolution'][0]!=16
            or meta['sampling rate']!=400 or meta['convertedValues']):
        raise ValueError('OpenSignals 头不符合预期')
    next(f)
    picked={label:[] for label in labels}
    intervals=[(GAMER[k][1]*400,sum(GAMER[k][1:])*400,k) for k in labels]
    for i,line in enumerate(f):
        for start,end,label in intervals:
            if start<=i<end:
                fields=line.split()
                if int(fields[0])!=i:
                    raise ValueError('EEG 样本序号中断')
                # PLUX nominal VCC=3V, gain=40000.
                picked[label].append([(int(fields[2])/65536-.5)*75])
    if any(len(v)!=GAMER[k][2]*400 for k,v in picked.items()):
        raise ValueError('真实试次长度不足')
    return picked


@lru_cache(maxsize=2048)
def kernel(hz,target,phase):
    # Windowed sinc interpolation. Apply anti-aliasing before decimation.
    scale=min(1,target/hz)
    radius=math.ceil(12/scale)
    coeff=[]
    for k in range(-radius+1,radius+1):
        u=k-phase/target
        x=math.pi*u*scale
        coeff.append((math.sin(x)/x if x else 1)*(.5+.5*math.cos(math.pi*u/radius)))
    total=sum(coeff)
    return tuple((j-radius+1,v/total) for j,v in enumerate(coeff))


def resample(rows,hz,target,count):
    if hz==target:
        yield from rows[:count]
        return
    for i in range(count):
        j,phase=divmod(i*hz,target)
        pairs=[(rows[min(len(rows)-1,max(0,j+k))],w) for k,w in kernel(hz,target,phase)]
        yield [sum(r[c]*w for r,w in pairs) for c in range(len(rows[0]))]
